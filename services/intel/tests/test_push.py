"""B13 web push: VAPID key, subscriptions, real RFC 8291 encryption (decrypted here), push on approval."""
import base64
import json
import os

import http_ece
import pytest
import requests
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from vayunetra_intel import push
from vayunetra_intel.store import store


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


class Browser:
    """A browser push subscription: ECDH keypair + auth secret."""
    def __init__(self, endpoint, ward="kukatpally", lang="te"):
        self.priv = ec.generate_private_key(ec.SECP256R1())
        self.auth = os.urandom(16)
        self.sub = {"endpoint": endpoint, "ward_id": ward, "lang": lang,
                    "keys": {"p256dh": b64(self.priv.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)),
                             "auth": b64(self.auth)}}

    def decrypt(self, body: bytes) -> dict:
        return json.loads(http_ece.decrypt(body, private_key=self.priv, auth_secret=self.auth, version="aes128gcm"))


class PushService:
    def __init__(self, monkeypatch, status=201):
        self.calls, self.status = [], status
        monkeypatch.setattr(requests, "post", self.post)

    def post(self, url, data=None, headers=None, timeout=None, **kw):
        self.calls.append({"url": url, "data": data, "headers": headers})
        r = requests.models.Response()
        r.status_code = self.status if not callable(self.status) else self.status(url)
        r._content = b""
        return r


@pytest.fixture(autouse=True)
def clean():
    from sqlalchemy import delete
    from vayunetra_intel.db import push_subscriptions, session_scope
    with session_scope() as db:
        db.execute(delete(push_subscriptions))


def test_vapid_public_key_endpoint(client):
    k = client.get("/api/push/vapid-public-key").json()["public_key"]
    raw = base64.urlsafe_b64decode(k + "==")
    assert len(raw) == 65 and raw[0] == 4                     # uncompressed P-256 point = applicationServerKey


def test_subscribe_validates_and_stores(client):
    assert client.post("/api/push/subscribe", json={"endpoint": "https://push.example/x"}).status_code == 422
    b = Browser("https://push.example/te1")
    assert client.post("/api/push/subscribe", json=b.sub).status_code == 204
    assert client.post("/api/push/subscribe", json=b.sub).status_code == 204          # idempotent
    subs = push.subscriptions("kukatpally")
    assert len(subs) == 1 and subs[0]["lang"] == "te"
    assert push.subscriptions("uppal") == []


EVENT = {"id": "evt_b13", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138, "pollutant": "pm25",
         "value": 224.0, "baseline": 61.0, "z": 6.8, "detected_at": "2026-10-20T16:30:00Z",
         "station_ids": ["ls_kukatpally_01", "sanathnagar_tspcb"], "severity": "severe", "is_replay": True}


def test_approval_pushes_the_telugu_alert_to_the_phone(client, monkeypatch):
    phone = Browser("https://fcm.googleapis.com/fcm/send/phone-1", lang="te")
    laptop = Browser("https://updates.push.services.mozilla.com/wpush/v2/laptop", lang="en")
    other_ward = Browser("https://push.example/elsewhere", ward="uppal", lang="hi")
    for b in (phone, laptop, other_ward):
        assert client.post("/api/push/subscribe", json=b.sub).status_code == 204
    svc = PushService(monkeypatch)
    inc = client.post("/api/intel/dev/inject-event", json=EVENT).json()
    pf = client.get(f"/api/investigations/{inc['investigation_id']}").json()["portfolios"][0]
    done = client.post(f"/api/incidents/{inc['id']}/approve", json={"portfolio_id": pf["id"], "note": "go"}).json()
    sent = {c["url"]: c for c in svc.calls}
    assert set(sent) == {phone.sub["endpoint"], laptop.sub["endpoint"]}               # only the incident's ward
    msg = phone.decrypt(sent[phone.sub["endpoint"]]["data"])
    assert msg["lang"] == "te" and msg["body"] == done["report"]["alerts"]["te"] and "NAQI" in msg["body"]
    assert msg["title"].startswith("వాయునేత్ర")
    assert laptop.decrypt(sent[laptop.sub["endpoint"]]["data"])["body"] == done["report"]["alerts"]["en"]
    h = sent[phone.sub["endpoint"]]["headers"]
    assert h["Content-Encoding"] == "aes128gcm" and h["Authorization"].startswith("vapid t=")
    alert_id = msg["alert_id"]
    assert store.last_push[alert_id] == {"sent": 2, "failed": 0, "removed": 0, "langs": {"te": 1, "en": 1}}


def test_expired_subscriptions_are_removed(client, monkeypatch):
    gone = Browser("https://push.example/gone")
    client.post("/api/push/subscribe", json=gone.sub)
    PushService(monkeypatch, status=410)
    r = client.post("/api/alerts", headers={"X-VayuNetra-Role": "authority"},
                    json={"ward_id": "kukatpally", "kind": "naqi", "severity": "warning",
                          "message_en": "Air quality is poor. Limit outdoor activity."})
    assert r.status_code == 201
    assert store.last_push[r.json()["id"]]["removed"] == 1 and push.subscriptions() == []
