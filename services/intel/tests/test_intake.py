"""B5 event intake: SSE parsing of A's /api/stream format, subscriber → one incident per event, dedupe."""
import json

import httpx

from vayunetra_intel.intake import StreamSubscriber, on_pollution_event, parse_sse, reset_seen
from vayunetra_intel.store import store

EV = {"id": "evt-a-0001", "ward_id": "kukatpally", "lat": 17.4849, "lng": 78.4138, "pollutant": "pm25",
      "value": 182.0, "baseline": 58.0, "z": 5.9, "detected_at": "2026-04-01T16:30:00Z",
      "station_ids": ["ls_kukatpally_01", "sanathnagar_tspcb"], "severity": "severe", "is_replay": True}


def a_stream(*events) -> str:
    """Exactly A's framing (services/api/vayunetra_api/routers/stream.py on feat/data-ai)."""
    out = ["retry: 5000\n: connected\n\n"]
    for i, (name, data) in enumerate(events, start=1):
        out.append(f"id: {i}\nevent: {name}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n")
        out.append(": heartbeat\n\n")
    return "".join(out)


def test_parse_sse_handles_a_framing():
    text = a_stream(("replay_tick", {"active": True}), ("pollution_event", EV))
    msgs = list(parse_sse(text.split("\n")))
    assert [m["event"] for m in msgs] == ["replay_tick", "pollution_event"]
    assert msgs[1]["id"] == "2" and json.loads(msgs[1]["data"])["id"] == EV["id"]
    assert list(parse_sse(["data: a", "data: b", ""]))[0]["data"] == "a\nb"


def _subscriber(text, seen_headers=None):
    def handler(request):
        if seen_headers is not None:
            seen_headers.append(dict(request.headers))
        assert request.url.path == "/api/stream"
        return httpx.Response(200, text=text, headers={"content-type": "text/event-stream"})
    return StreamSubscriber("http://a.test/api", client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_subscriber_opens_one_incident_per_event(client):
    reset_seen()
    before = len(store.incidents)
    later = {**EV, "id": "evt-a-0002", "value": 205.0, "detected_at": "2026-04-01T17:30:00Z"}   # same ward, +1 h
    other = {**EV, "id": "evt-a-0003", "ward_id": "uppal", "lat": 17.4018, "lng": 78.5602,
             "detected_at": "2026-04-01T17:00:00Z", "station_ids": []}
    sub = _subscriber(a_stream(("replay_tick", {"active": True}), ("pollution_event", EV),
                               ("naqi_updated", {"ward_id": "kukatpally"}), ("pollution_event", later),
                               ("pollution_event", EV),                       # A re-sends after reconnect
                               ("pollution_event", other)))
    sub.run_once()
    assert sub.handled == 4 and sub.errors == 0 and sub.last_event_id == "6" and sub.retry_s == 5.0
    new = [i for i in store.incidents.values() if i["detected_at"].startswith("2026-04-01")]
    assert len(store.incidents) == before + 2 and len(new) == 2
    kkp = next(i for i in new if i["ward_id"] == "kukatpally")
    assert kkp["peak_value"] == 205.0 and kkp["status"] == "awaiting_approval"      # graph ran to approval
    inv = store.investigations[kkp["investigation_id"]]
    assert inv["hypotheses"] and inv["steps"][-1]["kind"] == "awaiting_approval"


def test_subscriber_resumes_with_last_event_id_and_survives_bad_events(client):
    reset_seen()
    headers = []
    sub = _subscriber(a_stream(("pollution_event", {"id": "broken"}),
                               ("pollution_event", {**EV, "id": "evt-a-0100", "detected_at": "2026-05-01T10:00:00Z"})),
                      headers)
    sub.run_once()
    assert sub.errors == 1 and sub.handled == 1
    sub.run_once()
    assert headers[-1].get("last-event-id") == "2"


def test_direct_handler_ignores_repeated_event_ids(client):
    reset_seen()
    ev = {**EV, "id": "evt-a-0200", "detected_at": "2026-06-01T10:00:00Z"}
    a = on_pollution_event(ev)
    n = len(store.incidents)
    b = on_pollution_event(ev)
    assert a.id == b.id and len(store.incidents) == n
    assert len([i for i in store.investigations.values() if i["incident_id"] == a.id]) == 1   # no second run
