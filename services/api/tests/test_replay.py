"""A6: replay datasets, loader labelling, hour-by-hour reveal, and episodes that are not built."""
from datetime import timedelta

import pytest

from vayunetra_api import replay, store
from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend
from vayunetra_api.core import clock

EP = "construction_synthetic"


@pytest.fixture
def live(client):
    set_backend(LiveBackend())
    yield client
    set_backend(FixtureBackend())
    replay.reset()


def test_episode_index_and_dataset():
    ids = {e.id for e in replay.episodes()}
    assert ids == {"diwali_2025", "bhogi_2025", "construction_synthetic"}
    assert replay.built(EP)
    doc = replay._read(EP)
    assert doc["kind"] == "synthetic" and {x["provider"] for x in doc["sources"]} >= {"open-meteo-weather", "open-meteo-cams", "sensor-sim"}
    first = min(r[0] for rows in doc["readings"]["syn-con-1"].values() for r in rows)
    assert clock.parse(first) <= clock.parse(doc["window"]["start_at"]) - timedelta(hours=71)  # 72 h baseline


def test_loader_labels_every_row_replay():
    st = replay.load(replay.get_episode(EP))
    assert st.is_replay and st.replay_episode == EP
    for ts in st.readings.values():
        for _, r in ts.window(None, clock.parse("2030-01-01T00:00:00Z")):
            assert r.provenance.origin == "replay" and r.provenance.provider == f"replay:{EP}"
            assert r.provenance.lineage
    syn = st.series("syn-con-1", "pm10", 200, clock.parse("2026-11-11T07:00:00Z"))
    assert syn and all(r.provenance.is_simulated for r in syn)
    w = next(iter(st.weather.values())).window(None, clock.parse("2030-01-01T00:00:00Z"))[0][1]
    assert w.provenance.origin == "replay" and "ERA5 archive" in w.provenance.lineage


def test_start_step_reveals_hour_by_hour(live):
    live.post("/api/replay/start", json={"episode_id": EP})
    assert store.current().is_replay
    before = live.get("/api/air/series?station_id=syn-con-1&pollutant=pm10&hours=6").json()
    assert max(r["provenance"]["observed_at"] for r in before) <= "2026-11-10T00:30:00Z"  # nothing after the clock
    live.post("/api/replay/step", json={"hours": 5})
    after = live.get("/api/air/series?station_id=syn-con-1&pollutant=pm10&hours=6").json()
    assert max(r["provenance"]["observed_at"] for r in after) == "2026-11-10T05:00:00Z"
    assert after[-1]["value"] > 3 * before[-1]["value"]          # the synthetic dust spike arrives
    assert after[-1]["provenance"]["is_simulated"] is True
    ward = store.current().stations["syn-con-1"].ward_id
    now = live.get(f"/api/air/now?ward_id={ward}").json()
    assert now["naqi"]["provenance"]["origin"] == "replay"
    assert now["weather"]["provenance"]["origin"] == "replay"
    stations = {x["id"]: x for x in live.get("/api/air/stations").json()}
    assert "syn-con-1" in stations and any(k.startswith("sim-") for k in stations)  # simulated sensors run in replay
    sim = live.get("/api/air/series?station_id=sim-01&pollutant=pm25&hours=3").json()
    assert sim and all(r["provenance"]["origin"] == "replay" and r["provenance"]["is_simulated"] for r in sim)
    assert all(r["provenance"]["lineage"][0] == "simulated:sensor-sim" for r in sim)
    live.post("/api/replay/stop")
    assert not store.current().is_replay


def test_unbuilt_episode_is_refused(live, monkeypatch):
    monkeypatch.setattr(replay, "built", lambda episode_id: False)
    r = live.post("/api/replay/start", json={"episode_id": "diwali_2025"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "episode_not_built"
    assert live.get("/api/replay/state").json() == {"active": False}


def test_history_episodes_are_real_station_data():
    for ep in ("diwali_2025", "bhogi_2025"):
        doc = replay._read(ep)
        assert doc["kind"] == "history" and len(doc["stations"]) >= 10
        assert all(s["kind"] == "reference" and not s["is_simulated"] for s in doc["stations"])
        assert any(x["provider"] == "cpcb" for x in doc["sources"])
