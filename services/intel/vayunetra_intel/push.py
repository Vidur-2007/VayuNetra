"""Web Push with VAPID (B13).

- Keys: VAPID_PRIVATE_KEY (PEM) / VAPID_PUBLIC_KEY from the environment; without them a dev keypair is generated
  once into services/intel/.local/vapid_private.pem (gitignored). Browsers need the public key as
  `applicationServerKey` → GET /api/push/vapid-public-key.
- Subscriptions: the browser PushSubscription JSON plus optional `ward_id` and `lang` (en/hi/te); stored in
  push_subscriptions (endpoint is the key).
- send_alert(alert): every subscription for the alert's ward (or with no ward) gets the alert in its language.
  404/410 from the push service = expired → the subscription is removed. Never raises.
"""
from __future__ import annotations

import base64
import json
import logging
from dataclasses import dataclass, field
from functools import lru_cache

from sqlalchemy import delete, insert, select

from .config import LOCAL_DIR, get_settings
from .db import push_subscriptions, session_scope

log = logging.getLogger("vayunetra.intel.push")
PEM_PATH = LOCAL_DIR / "vapid_private.pem"


@lru_cache
def vapid():
    """(Vapid02 instance, public key as base64url uncompressed point)."""
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    from py_vapid import Vapid02
    s = get_settings()
    if s.vapid_private_key.strip():
        v = Vapid02.from_pem(s.vapid_private_key.strip().replace("\\n", "\n").encode())
    elif PEM_PATH.exists():
        v = Vapid02.from_pem(PEM_PATH.read_bytes())
    else:
        LOCAL_DIR.mkdir(parents=True, exist_ok=True)
        v = Vapid02()
        v.generate_keys()
        v.save_key(str(PEM_PATH))
        log.info("generated a dev VAPID keypair in %s", PEM_PATH)
    raw = v.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
    return v, base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def public_key() -> str:
    return vapid()[1]


def subscribe(sub: dict) -> None:
    keys = sub.get("keys") or {}
    lang = sub.get("lang") if sub.get("lang") in ("en", "hi", "te") else "en"
    with session_scope() as db:
        db.execute(delete(push_subscriptions).where(push_subscriptions.c.endpoint == sub["endpoint"]))
        db.execute(insert(push_subscriptions).values(endpoint=sub["endpoint"], p256dh=keys.get("p256dh"),
                                                     auth=keys.get("auth"), ward_id=sub.get("ward_id"), lang=lang))


def subscriptions(ward_id: str | None = None) -> list[dict]:
    with session_scope() as db:
        rows = db.execute(select(push_subscriptions)).all()
    return [dict(r._mapping) for r in rows if ward_id is None or r.ward_id in (None, "", ward_id)]


@dataclass
class PushResult:
    sent: int = 0
    failed: int = 0
    removed: int = 0
    langs: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"sent": self.sent, "failed": self.failed, "removed": self.removed, "langs": self.langs}


def payload(alert: dict, lang: str) -> dict:
    msg = alert["message"].get(lang) or alert["message"]["en"]
    title = {"en": "VayuNetra air alert", "hi": "वायुनेत्र वायु चेतावनी", "te": "వాయునేత్ర గాలి హెచ్చరిక"}[lang]
    return {"title": title, "body": msg, "lang": lang, "alert_id": alert["id"], "ward_id": alert["ward_id"],
            "severity": alert["severity"], "url": f"/app/alerts?alert={alert['id']}"}


def send_alert(alert: dict) -> PushResult:
    from pywebpush import WebPushException, webpush
    res = PushResult()
    try:
        v, _ = vapid()
    except Exception:              # noqa: BLE001
        log.warning("VAPID keys unavailable; push skipped")
        return res
    claims = {"sub": get_settings().vapid_subject}
    for sub in subscriptions(alert["ward_id"]):
        lang = sub.get("lang") or "en"
        info = {"endpoint": sub["endpoint"], "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]}}
        try:
            webpush(info, json.dumps(payload(alert, lang), ensure_ascii=False), vapid_private_key=v,
                    vapid_claims=dict(claims), ttl=3600)
            res.sent += 1
            res.langs[lang] = res.langs.get(lang, 0) + 1
        except WebPushException as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status in (404, 410):
                with session_scope() as db:
                    db.execute(delete(push_subscriptions).where(push_subscriptions.c.endpoint == sub["endpoint"]))
                res.removed += 1
            else:
                res.failed += 1
                log.warning("push failed (%s) for one subscription", status)
        except Exception as e:     # noqa: BLE001 — bad keys, network
            res.failed += 1
            log.warning("push failed: %s", type(e).__name__)
    return res
