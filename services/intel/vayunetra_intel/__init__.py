"""VayuNetra Part B — AI Intelligence.

Exports `router` (FastAPI APIRouter, prefix /api) for A's app to mount at integration, and
`on_pollution_event` for A's event bus.
"""
__version__ = "0.1.0"


def __getattr__(name):          # lazy, so importing a submodule does not build the whole router
    if name == "router":
        from .api import router
        return router
    if name == "on_pollution_event":
        from .intake import on_pollution_event
        return on_pollution_event
    raise AttributeError(name)


__all__ = ["router", "on_pollution_event", "__version__"]
