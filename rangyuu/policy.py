# policy.py: the output contract. Turns the occupancy grid into PROCEED / HOLD / UNKNOWN
# plus a readable reason and the evidence behind it (device, timestamp, cells).
# Only PROCEED authorizes movement; UNKNOWN is never read as free.

from dataclasses import dataclass, field
from enum import Enum

from .occupancy import CellState

MIN_CONFIDENCE = 0.5


class Decision(str, Enum):
    PROCEED = "PROCEED"
    HOLD = "HOLD"
    UNKNOWN = "UNKNOWN"

    @property
    def authorizes(self) -> bool:
        return self is Decision.PROCEED


@dataclass(frozen=True)
class Verdict:
    """A decision nobody has to take on faith: reason plus the cells and devices behind it."""

    decision: Decision
    reason: str
    cells: tuple = ()
    devices: tuple = ()
    observed_at: float | None = None
    checked_at: float | None = None

    @property
    def authorizes(self) -> bool:
        return self.decision.authorizes

    def as_dict(self) -> dict:
        return {
            "decision": self.decision.value,
            "reason": self.reason,
            "evidence": {
                "cells": [list(c) for c in self.cells],
                "devices": list(self.devices),
                "observed_at": self.observed_at,
                "checked_at": self.checked_at,
            },
        }


def can_traverse(grid, start, end, now: float, *, min_confidence: float = MIN_CONFIDENCE,
                 coverage: bool = True, contradiction: bool = False) -> Verdict:
    """Decide whether the segment start→end is traversable, as of `now`.

    The order of the checks is the safety argument: anything that is not positively
    observed as free, recently and confidently, stops the vehicle.
    """
    cells = tuple(grid.path_cells(start, end))
    devices, observed = [], []

    if contradiction:
        return Verdict(Decision.HOLD, "event contradicts frame", cells, checked_at=now)
    if not coverage:
        return Verdict(Decision.UNKNOWN, "no camera coverage", cells, checked_at=now)

    outside = [c for c in cells if not grid.inside(c)]
    if outside:
        return Verdict(Decision.UNKNOWN, "path leaves the mapped area", tuple(outside), checked_at=now)

    low_confidence = []
    for cell in cells:
        read = grid.cell_at(cell, now)
        if read.device_id:
            devices.append(read.device_id)
        if read.observed_at is not None:
            observed.append(read.observed_at)
        if read.state is CellState.OCCUPIED:
            return Verdict(Decision.HOLD, "occupied cell on the path", (cell,),
                           tuple(dict.fromkeys(devices)), read.observed_at, now)
        if read.state is CellState.UNKNOWN:
            return Verdict(Decision.UNKNOWN, "unknown or expired cell on the path", (cell,),
                           tuple(dict.fromkeys(devices)), read.observed_at, now)
        if read.confidence < min_confidence:
            low_confidence.append(cell)

    if low_confidence:
        return Verdict(Decision.UNKNOWN, "confidence below threshold", tuple(low_confidence),
                       tuple(dict.fromkeys(devices)), min(observed, default=None), now)

    return Verdict(Decision.PROCEED, "path observed free", cells,
                   tuple(dict.fromkeys(devices)), min(observed, default=None), now)
