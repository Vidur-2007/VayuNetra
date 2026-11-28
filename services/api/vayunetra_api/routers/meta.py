"""/api/health and /api/meta/* (master §8.1)."""
from typing import Literal

from fastapi import APIRouter, Query

from .. import CONTRACT_VERSION, __version__, replay
from .. import fixtures as fx
from .. import schemas as s
from ..core.config import get_settings

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/health", response_model=s.Health, response_model_exclude_none=True)
def health() -> s.Health:
    return s.Health(ok=True, mode=get_settings().data_mode, replay=replay.state(),
                    versions={"api": __version__, "contract": CONTRACT_VERSION,
                              "fixtures": fx.load("meta.json").generator})


@router.get("/meta/wards", response_model=s.WardCollection, response_model_exclude_none=True)
def wards() -> s.WardCollection:
    return fx.load("wards.json")


@router.get("/meta/features", response_model=s.MapFeatureCollection, response_model_exclude_none=True)
def features(kind: Literal["roads_major", "industrial", "construction", "school", "hospital"] = Query(...)
             ) -> s.MapFeatureCollection:
    fc: s.MapFeatureCollection = fx.load("features.json")
    return s.MapFeatureCollection(type="FeatureCollection",
                                  features=[f for f in fc.features if f.properties.kind == kind])
