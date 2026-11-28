"""/api/replay/* (master §8.1)."""
from fastapi import APIRouter

from .. import replay
from .. import schemas as s

router = APIRouter(prefix="/api/replay", tags=["replay"])


@router.post("/start", response_model=s.ReplayState, response_model_exclude_none=True)
def start(body: s.ReplayStartBody) -> s.ReplayState:
    return replay.start(body.episode_id)


@router.post("/step", response_model=s.ReplayState, response_model_exclude_none=True)
def step(body: s.ReplayStepBody) -> s.ReplayState:
    return replay.step(body.hours)


@router.post("/stop", response_model=s.ReplayState, response_model_exclude_none=True)
def stop() -> s.ReplayState:
    return replay.stop()


@router.get("/state", response_model=s.ReplayState, response_model_exclude_none=True)
def state() -> s.ReplayState:
    return replay.state()
