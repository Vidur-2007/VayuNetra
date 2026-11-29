"""A7: anomaly engine — robust z + Isolation Forest, confirmation rules, sensor-fault separation, one event per episode."""
from datetime import timedelta

import pytest

from vayunetra_api import geodata, pipeline, replay, store
from vayunetra_api.backends import FixtureBackend, LiveBackend, set_backend
from vayunetra_api.core import clock, events
from vayunetra_api.engines import anomaly

from .builders import add_cams, add_series, add_station, add_weather

W = geodata.ward("W091")
BASE = [40.0 + (i % 5) for i in range(80)]  # 80 h of ordinary PM2.5


def _store():
    st = store.Store("test")
    now = clock.now().replace(minute=0, second=0, microsecond=0)
    add_weather(st, now)
    return st, now


def _station(st, sid, kind, lat, lng, last_pm25, now, last_pm10=None, health="ok"):
    add_station(st, sid, lat, lng, kind=kind, provider="openaq" if kind == "reference" else "sensor-sim", health=health)
    add_series(st, sid, "pm25", BASE[:-1] + [last_pm25], now, is_simulated=kind == "simulated")
    pm10 = [2 * v for v in BASE[:-1]] + [last_pm10 if last_pm10 is not None else 2 * last_pm25]
    add_series(st, sid, "pm10", pm10, now, is_simulated=kind == "simulated")


@pytest.fixture
def bus():
    got = []
    off = events.on("pollution_event", got.append)
    yield got
    off()


def test_robust_z():
    z, med, sd = anomaly.robust_z(140, [40, 42, 38, 41, 39, 40, 43, 37] * 4, "pm25")
    assert med == 40 and sd == pytest.approx(4.0) and z == pytest.approx(25)
    z, _, sd = anomaly.robust_z(60, [50] * 30, "pm25")   # flat baseline: floored sd, not a division by zero
    assert sd == 5.0 and z == 2


def test_one_reference_station_is_enough(bus):
    st, now = _store()
    _station(st, "ref-1", "reference", W.lat, W.lng, 180, now)
    det = anomaly.detect(st, now)
    assert len(det.events) == 1 and bus == det.events
    e = det.events[0]
    assert (e.ward_id, e.pollutant, e.value, e.station_ids, e.is_replay) == ("W091", "pm25", 180, ["ref-1"], False)
    assert e.baseline == pytest.approx(42, abs=1) and e.z > 10 and e.severity == "severe"
    assert st.derived["event_method"][e.id]["isolation_forest"] is True


def test_single_low_cost_sensor_is_not_enough(bus):
    st, now = _store()
    _station(st, "sim-a", "simulated", W.lat, W.lng, 180, now)
    det = anomaly.detect(st, now)
    assert det.candidates and not det.events and not bus


def test_two_agreeing_low_cost_sensors_confirm(bus):
    st, now = _store()
    _station(st, "sim-a", "simulated", W.lat, W.lng, 180, now)
    _station(st, "sim-b", "simulated", W.lat + 0.01, W.lng, 150, now)
    _station(st, "sim-far", "simulated", W.lat + 0.3, W.lng, 160, now)   # 33 km away: does not agree
    det = anomaly.detect(st, now)
    assert len(det.events) == 1 and set(det.events[0].station_ids) == {"sim-a", "sim-b"}


@pytest.mark.parametrize("case", ["flatline", "drift", "pm25_gt_pm10"])
def test_injected_sensor_faults_produce_no_event(case, bus):
    st, now = _store()
    if case == "pm25_gt_pm10":
        _station(st, "ref-x", "reference", W.lat, W.lng, 300, now, last_pm10=120)
    else:
        _station(st, "ref-x", "reference", W.lat, W.lng, 300, now, health=case)
    det = anomaly.detect(st, now)
    assert not det.events and not bus
    assert det.faults and det.faults[0][0] == "ref-x"


def test_city_wide_spike_is_one_event_across_hours(bus):
    st, now = _store()
    start = now - timedelta(hours=5)
    for i, (dlat, dlng) in enumerate(((0, 0), (0.05, 0.05), (-0.06, 0.08))):
        sid = f"ref-{i}"
        add_station(st, sid, W.lat + dlat, W.lng + dlng)
        add_series(st, sid, "pm25", BASE[:75] + [150, 220, 260, 240, 200], now)
        add_series(st, sid, "pm10", [2 * v for v in BASE[:75]] + [260, 380, 450, 420, 330], now)
    for h in range(5):
        anomaly.detect(st, start + timedelta(hours=h))
    assert len(bus) == 1 and len(st.events) == 1
    e = st.events[0]
    assert set(e.station_ids) == {"ref-0", "ref-1", "ref-2"}
    assert e.severity == "critical"  # escalated while the episode continued


def test_ordinary_variation_produces_nothing(bus):
    st, now = _store()
    _station(st, "ref-1", "reference", W.lat, W.lng, 44, now)
    assert not anomaly.detect(st, now).candidates


def test_synthetic_construction_replay_emits_exactly_one_event(client, bus):
    stream = []
    off = events.bus.on("pollution_event", lambda e: stream.append(e))
    set_backend(LiveBackend())
    try:
        client.post("/api/replay/start", json={"episode_id": "construction_synthetic"})
        for _ in range(30):
            client.post("/api/replay/step", json={"hours": 1})
        assert len(bus) == 1 and len(stream) == 1
        e = bus[0]
        assert e.is_replay and e.id.startswith("evt-replay-") and e.pollutant == "pm10"
        assert set(e.station_ids) == {"syn-con-1", "syn-con-2"}
        recent = client.get("/api/events/recent?hours=48").json()
        assert [x["id"] for x in recent] == [e.id]
    finally:
        off()
        set_backend(FixtureBackend())
        replay.reset()


def test_live_first_run_scans_only_latest_hour(bus):
    st, now = _store()
    add_cams(st, now, hours=96)
    add_station(st, "ref-old", W.lat, W.lng)
    add_series(st, "ref-old", "pm25", BASE[:70] + [250] + [42.0] * 9, now)   # a spike 9 h ago
    add_series(st, "ref-old", "pm10", [2 * v for v in BASE[:70]] + [400] + [84.0] * 9, now)
    pipeline.process(st, now)
    assert not bus  # history is a baseline, not news


def test_gas_only_jump_without_pm_needs_a_second_source(bus):
    st, now = _store()
    add_station(st, "ref-co", W.lat, W.lng)
    add_series(st, "ref-co", "pm25", BASE, now)
    add_series(st, "ref-co", "pm10", [2 * v for v in BASE], now)
    add_series(st, "ref-co", "co", [0.9 + 0.05 * (i % 3) for i in range(79)] + [6.0], now)
    det = anomaly.detect(st, now)
    assert det.candidates and not det.candidates[0].strong and not det.events  # likely a CO sensor glitch


def test_diwali_2025_replay_emits_exactly_one_event(bus):
    try:
        replay.start("diwali_2025")
        for _ in range(30):
            replay.step(1)
        assert len(bus) == 1
        e = bus[0]
        assert e.is_replay and e.pollutant in ("pm25", "pm10") and e.detected_at.startswith("2025-10-20")
        final = store.current().events
        assert len(final) == 1 and final[0].severity == "critical" and len(final[0].station_ids) >= 5
    finally:
        replay.reset()


def test_stuck_sensor_stepping_is_a_fault(bus):
    st, now = _store()
    add_station(st, "ref-s", W.lat, W.lng)
    add_series(st, "ref-s", "pm25", BASE[:72] + [30.0] * 7 + [300.0], now)
    add_series(st, "ref-s", "pm10", [2 * v for v in BASE[:72]] + [60.0] * 7 + [420.0], now)
    det = anomaly.detect(st, now)
    assert not det.events and det.faults and "stuck" in det.faults[0][1]


def test_agreement_needs_the_same_pollutant(bus):
    st, now = _store()
    _station(st, "sim-a", "simulated", W.lat, W.lng, 180, now)                       # PM2.5 jump
    add_station(st, "sim-b", W.lat + 0.01, W.lng, kind="simulated", provider="sensor-sim")
    add_series(st, "sim-b", "pm25", BASE, now)
    add_series(st, "sim-b", "pm10", [2 * v for v in BASE], now)
    add_series(st, "sim-b", "co", [0.9 + 0.05 * (i % 3) for i in range(79)] + [6.0], now)   # unrelated CO glitch
    assert not anomaly.detect(st, now).events
