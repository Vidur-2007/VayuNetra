"""/api/health and /api/meta/* (master §8.1)."""
from typing import Literal

from fastapi import APIRouter, Query

from .. import CONTRACT_VERSION, __version__, replay
from .. import fixtures as fx
from .. import schemas as s
from ..backends import backend

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health", response_model=s.Health, response_model_exclude_none=True)
def health() -> s.Health:
    from .. import integration
    versions = {"api": __version__, "contract": CONTRACT_VERSION, "fixtures": fx.load("meta.json").generator}
    if integration.mounted():
        versions["intel"] = integration.intel_version() or "mounted"
    return s.Health(ok=True, mode=backend().mode, replay=replay.state(), versions=versions)


@router.get("/meta/wards", response_model=s.WardCollection, response_model_exclude_none=True)
def wards() -> s.WardCollection:
    return backend().wards()


@router.get("/meta/features", response_model=s.MapFeatureCollection, response_model_exclude_none=True)
def features(kind: Literal["roads_major", "industrial", "construction", "school", "hospital"] = Query(...)
             ) -> s.MapFeatureCollection:
    return backend().features(kind)
