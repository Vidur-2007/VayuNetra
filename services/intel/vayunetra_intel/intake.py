"""Event intake (master §4.1, B5): a PollutionEvent opens or updates an incident and starts an investigation.

Wired to POST /api/intel/dev/inject-event (stub mode), A's /api/stream subscriber (http mode, B5) and A's
in-process event bus (inproc mode, integration I2 registers `vayunetra_intel.on_pollution_event`).
"""
from __future__ import annotations

import logging
from typing import Any

from .schemas import Incident, PollutionEvent
from .store import store

log = logging.getLogger("vayunetra.intel.intake")


def on_pollution_event(event: PollutionEvent | dict[str, Any]) -> Incident:
    """Dedupe: same ward + pollutant within 3 h updates the open incident instead of opening a new one."""
    ev = event if isinstance(event, PollutionEvent) else PollutionEvent.model_validate(
        event.model_dump(mode="json") if hasattr(event, "model_dump") else event)
    inc, created = store.open_incident_for(ev.model_dump(mode="json"))
    log.info("pollution_event %s -> incident %s (%s)", ev.id, inc["id"], "opened" if created else "updated")
    return Incident.model_validate({k: v for k, v in inc.items()})
