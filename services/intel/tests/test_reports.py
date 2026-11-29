"""B17 citizen reports: consent, EXIF/GPS stripped, storage, vision label, duplicates, linking to the incident."""
import io

import httpx
import pytest
from PIL import Image

from vayunetra_intel import reports
from vayunetra_intel import schemas as S
from vayunetra_intel.config import get_settings
from vayunetra_intel.store import store

KKP = {"lat": "17.4851", "lng": "78.4140"}


@pytest.fixture(autouse=True)
def uploads(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, "UPLOAD_DIR", tmp_path)
    return tmp_path


def photo_with_gps() -> bytes:
    img = Image.new("RGB", (2400, 1200), (180, 90, 40))
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"                       # Make
    exif[0x8825] = {2: (17.0, 29.0, 6.0), 4: (78.0, 24.0, 50.0)}   # GPSInfo
    b = io.BytesIO()
    img.save(b, "JPEG", exif=exif)
    return b.getvalue()


def post(client, files=None, **form):
    data = {"kind": "smoke", "lang": "te", "consent": "true", **KKP, **form}
    return client.post("/api/reports", data=data, files=files)


def test_exif_and_gps_are_removed_and_image_downscaled():
    raw = photo_with_gps()
    assert Image.open(io.BytesIO(raw)).getexif()
    clean = Image.open(io.BytesIO(reports.strip_exif(raw)))
    assert not clean.getexif() and "exif" not in clean.info and max(clean.size) <= reports.MAX_PX


def test_report_with_photo_is_stored_labelled_and_linked(client, uploads):
    r = post(client, files={"photo": ("p.jpg", photo_with_gps(), "image/jpeg")}, text="call me 9848022338")
    rep = S.CitizenReport.model_validate(r.json())
    assert r.status_code == 201 and rep.status == "linked" and rep.incident_id == "inc_diwali_kkp"
    assert rep.vision.label == "unclear" and rep.vision.confidence == 0.0                # LLMs off in tests
    assert "9848022338" not in rep.text and "[PHONE]" in rep.text
    stored = client.get(rep.photo_url)
    assert stored.status_code == 200 and stored.headers["content-type"] == "image/jpeg"
    assert not Image.open(io.BytesIO(stored.content)).getexif()


def test_consent_and_bad_images_are_rejected(client):
    assert post(client, consent="false").json()["error"]["code"] == "consent_required"
    r = post(client, files={"photo": ("x.jpg", b"not an image", "image/jpeg")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "bad_image"


def test_duplicates_within_300_m_and_2_h(client):
    first = post(client, lat="17.5300", lng="78.3000").json()                     # away from incidents
    near = post(client, lat="17.5315", lng="78.3010").json()                      # ~190 m
    far = post(client, lat="17.5400", lng="78.3000").json()                       # ~1.1 km
    assert first["status"] == "received" and near["status"] == "duplicate" and near["duplicate_of"] == first["id"]
    assert far["status"] == "received"
    assert client.get(f"/api/reports?ids={near['id']}").json()[0]["duplicate_of"] == first["id"]


def test_vision_label_from_gemini(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "k")
    seen = {}

    def gemini(url, json=None, headers=None, timeout=None, **kw):
        seen["parts"] = json["contents"][0]["parts"]
        return httpx.Response(200, request=httpx.Request("POST", url), json={"candidates": [{"content": {"parts": [
            {"text": '{"label": "open_burning", "confidence": 0.83}'}]}}]})
    monkeypatch.setattr(httpx, "post", gemini)
    rep = post(client, lat="17.60", lng="78.20", files={"photo": ("p.jpg", photo_with_gps(), "image/jpeg")}).json()
    assert rep["vision"] == {"label": "open_burning", "confidence": 0.83} and rep["status"] == "checked"
    assert any("inline_data" in p for p in seen["parts"])


def test_supabase_storage_is_used_when_configured(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "supabase_url", "https://proj.supabase.co")
    monkeypatch.setattr(s, "supabase_service_role_key", "sb_secret_test")
    calls = []

    def upload(url, content=None, headers=None, timeout=None, **kw):
        calls.append((url, headers))
        return httpx.Response(200, request=httpx.Request("POST", url), json={"Key": "x"})
    monkeypatch.setattr(httpx, "post", upload)
    rep = post(client, lat="17.61", lng="78.21", files={"photo": ("p.jpg", photo_with_gps(), "image/jpeg")}).json()
    assert rep["photo_url"].startswith("https://proj.supabase.co/storage/v1/object/public/citizen-reports/")
    assert "/storage/v1/object/citizen-reports/" in calls[0][0] and "Authorization" not in calls[0][1]


def test_reports_feed_the_investigation_as_citizen_evidence(client):
    post(client, kind="burning", lat="17.4852", lng="78.4139")
    from vayunetra_intel.tools import call
    out = call("citizen_reports_near", lat=17.4849, lng=78.4138, radius_km=2, hours=2)
    assert out.data["kinds"]["burning"] >= 1 and "waste_burning" in out.evidence[0].supports
    assert any(r["incident_id"] == "inc_diwali_kkp" for r in store.reports.values() if r.get("incident_id"))
