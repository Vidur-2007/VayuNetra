"""Citizen reports (B17): consent, EXIF-free photo storage, vision label, duplicate clustering, incident linking.

- Consent is required (422 otherwise). Text is PII-masked before it is stored.
- Photos must decode as images; they are re-encoded from pixels only (no EXIF, no GPS), max 1600 px, JPEG.
- Storage: Supabase Storage (bucket `citizen-reports`) when SUPABASE_URL + service key are set, else local
  services/intel/.local/uploads/ served by GET /api/reports/{id}/photo.
- Vision: Gemini `vision_label` → {label, confidence}; deterministic fallback "unclear" / 0.0.
- Duplicate: an earlier non-duplicate report ≤ 300 m and ≤ 2 h → status `duplicate`, `duplicate_of` it.
- Link: the most recent open incident ≤ 2 km → status `linked`, `incident_id`. Otherwise `checked` (vision ran)
  or `received`.
"""
from __future__ import annotations

import hashlib
import io
import logging
import uuid
from datetime import datetime, timezone

import httpx
from sqlalchemy import delete, insert, select

from .ai import gateway
from .ai.fallbacks import VisionResult
from .ai.pii import mask_pii
from .config import LOCAL_DIR, get_settings
from .db import citizen_reports, session_scope
from .engines.geo import haversine_km
from .ports import parse_dt

log = logging.getLogger("vayunetra.intel.reports")
UPLOAD_DIR = LOCAL_DIR / "uploads"
BUCKET = "citizen-reports"
DUP_M, DUP_H = 300, 2
MAX_PX = 1600


class BadImage(ValueError):
    pass


def strip_exif(data: bytes) -> bytes:
    """Decode, drop every metadata block by copying pixels only, downscale, re-encode as JPEG."""
    from PIL import Image, UnidentifiedImageError
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as e:
        raise BadImage("photo is not a readable image") from e
    img = img.convert("RGB")
    clean = Image.new("RGB", img.size)
    clean.paste(img)
    clean.thumbnail((MAX_PX, MAX_PX))
    out = io.BytesIO()
    clean.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue()


def store_photo(report_id: str, jpeg: bytes) -> str:
    s = get_settings()
    path = f"{datetime.now(timezone.utc):%Y/%m/%d}/{report_id}.jpg"
    if s.supabase_url and s.supabase_service_role_key:
        key = s.supabase_service_role_key
        headers = {"apikey": key, "Content-Type": "image/jpeg", "x-upsert": "true"}
        if not key.startswith("sb_"):
            headers["Authorization"] = f"Bearer {key}"
        try:
            r = httpx.post(f"{s.supabase_url.rstrip('/')}/storage/v1/object/{BUCKET}/{path}", content=jpeg,
                           headers=headers, timeout=20)
            r.raise_for_status()
            return f"{s.supabase_url.rstrip('/')}/storage/v1/object/public/{BUCKET}/{path}"
        except Exception as e:       # noqa: BLE001 — fall back to local storage, never lose the report
            log.warning("Supabase storage upload failed (%s); storing locally", type(e).__name__)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    (UPLOAD_DIR / f"{report_id}.jpg").write_bytes(jpeg)
    return f"/api/reports/{report_id}/photo"


def vision_label(jpeg: bytes, kind: str) -> dict:
    out, meta = gateway.generate("vision_label", {"kind": kind}, VisionResult, images=[(jpeg, "image/jpeg")])
    return {"label": out["label"], "confidence": round(float(out["confidence"]), 2), "llm": not meta.get("deterministic")}


def find_duplicate(lat: float, lng: float, created: datetime, reports: list[dict]) -> dict | None:
    near = [r for r in reports if r.get("status") != "duplicate"
            and haversine_km(lat, lng, r["lat"], r["lng"]) * 1000 <= DUP_M
            and abs((created - parse_dt(r["created_at"])).total_seconds()) <= DUP_H * 3600]
    return min(near, key=lambda r: r["created_at"]) if near else None


def create(store, *, kind: str, lat: float, lng: float, lang: str, text: str | None, photo: bytes | None) -> dict:
    rid = f"rpt_{uuid.uuid4().hex[:10]}"
    now = datetime.now(timezone.utc)
    rep: dict = {"id": rid, "kind": kind, "lat": lat, "lng": lng, "lang": lang,
                 "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "status": "received"}
    if text:
        rep["text"] = mask_pii(text)[:1000]
    sha = None
    if photo:
        jpeg = strip_exif(photo)
        sha = hashlib.sha256(jpeg).hexdigest()
        rep["photo_url"] = store_photo(rid, jpeg)
        v = vision_label(jpeg, kind)
        rep["vision"] = {"label": v["label"], "confidence": v["confidence"]}
        rep["status"] = "checked"
    with store.lock:
        dup = find_duplicate(lat, lng, now, list(store.reports.values()))
        if dup:
            rep.update(status="duplicate", duplicate_of=dup["id"])
            if dup.get("incident_id"):
                rep["incident_id"] = dup["incident_id"]
        else:
            inc = store.link_report(lat, lng)
            if inc:
                rep.update(status="linked", incident_id=inc["id"])
        store.reports[rid] = rep
    save(rep, sha)
    return rep


def save(rep: dict, sha: str | None = None) -> None:
    try:
        with session_scope() as db:
            db.execute(delete(citizen_reports).where(citizen_reports.c.id == rep["id"]))
            db.execute(insert(citizen_reports).values(
                id=rep["id"], kind=rep["kind"], lat=rep["lat"], lng=rep["lng"], photo_url=rep.get("photo_url"),
                photo_sha256=sha, text=rep.get("text"), lang=rep["lang"], created_at=parse_dt(rep["created_at"]),
                status=rep["status"], incident_id=rep.get("incident_id"),
                vision_label=(rep.get("vision") or {}).get("label"),
                vision_confidence=(rep.get("vision") or {}).get("confidence"),
                duplicate_of=rep.get("duplicate_of"), consent=True))
    except Exception:
        log.warning("could not persist report %s", rep["id"], exc_info=True)
        return
    from . import shared
    shared.changed()


def load(store) -> int:
    try:
        with session_scope() as db:
            rows = db.execute(select(citizen_reports)).all()
    except Exception:
        return 0
    with store.lock:
        for r in rows:
            d = {"id": r.id, "kind": r.kind, "lat": r.lat, "lng": r.lng, "photo_url": r.photo_url, "text": r.text,
                 "lang": r.lang, "created_at": r.created_at.strftime("%Y-%m-%dT%H:%M:%SZ"), "status": r.status,
                 "incident_id": r.incident_id, "duplicate_of": r.duplicate_of}
            if r.vision_label:
                d["vision"] = {"label": r.vision_label, "confidence": r.vision_confidence or 0.0}
            store.reports[r.id] = {k: v for k, v in d.items() if v is not None}
    return len(rows)
