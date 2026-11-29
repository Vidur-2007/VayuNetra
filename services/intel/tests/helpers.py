"""Shared test helpers: build the evidence context for the stub Diwali event from real tool calls."""
from vayunetra_intel.engines.evidence import build_context, fuse
from vayunetra_intel.tools import call

KKP = (17.4849, 78.4138)


def diwali_fusion(with_citizen: bool = False):
    lat, lng = KKP
    local = call("get_readings", lat=lat, lng=lng, radius_km=5, hours=24)
    regional = call("get_readings", lat=lat, lng=lng, radius_km=15, hours=24)
    wind = call("get_wind", lat=lat, lng=lng, hours=6)
    d = wind.data["mean_dir_deg"]
    traj = call("back_trajectory", lat=lat, lng=lng, hours=6)
    feats = call("nearby_features", lat=lat, lng=lng, radius_km=3, kinds=["construction", "industrial", "roads_major"],
                 wind_from_deg=d)
    fires = call("get_fires", lat=lat, lng=lng, radius_km=25, hours=24, wind_from_deg=d)
    traffic = call("traffic_load", lat=lat, lng=lng)
    cit = call("citizen_reports_near", lat=lat, lng=lng, radius_km=2, hours=2) if with_citizen else None
    ctx = build_context(clock="2025-10-20T16:30:00Z", local=local.summary(), regional=regional.summary(),
                        wind=wind.summary(), trajectory=traj.summary(), features=feats.data, fires=fires.data,
                        traffic=traffic.data, citizen=cit.data if cit else {"count": 0, "kinds": {}},
                        inputs={"readings": "ev_neighbour", "origins": local.data["origins"]})
    return fuse(ctx, cit.evidence if cit else [])
