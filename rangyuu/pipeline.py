# pipeline.py: the vertical slice, end to end. Fixture or webhook payload -> Observation ->
# occupancy grid -> can_traverse() -> verdict with evidence. No network, no Ring credentials:
# the same entry point serves a recorded fixture and a live event.

import json
from dataclasses import dataclass, field
from pathlib import Path

from .occupancy import CellState, OccupancyGrid
from .policy import Verdict, can_traverse
from .ring import Observation, observation_from_event


@dataclass
class SpatialContext:
    """Holds the grid and the calibration, and answers traversal questions about it."""

    grid: OccupancyGrid
    homography: list
    free_area: tuple | None = None
    devices: set = field(default_factory=set)

    def prime_free(self, at: float, device_id: str = "PRIOR", confidence: float = 1.0) -> None:
        """Declare the mapped area observed-free at `at`. Without this the grid is all unknown."""
        if self.free_area is None:
            raise ValueError("no free area declared")
        lower, upper = self.free_area
        self.grid.mark_area(lower, upper, CellState.FREE, confidence, at, device_id)

    def ingest_event(self, event: dict, at: float | None = None) -> list:
        observation = observation_from_event(event)
        return self.ingest(observation, at)

    def ingest(self, observation: Observation, at: float | None = None) -> list:
        self.devices.add(observation.device_id)
        when = at if at is not None else _epoch(observation.timestamp)
        return self.grid.ingest(observation, self.homography, when)

    def can_traverse(self, start, end, now: float, **kwargs) -> Verdict:
        return can_traverse(self.grid, start, end, now, **kwargs)


def load_events(path) -> list:
    """Read a fixture file: either a JSON array of events or one JSON object per line."""
    text = Path(path).read_text(encoding="utf-8").strip()
    if text.startswith("["):
        return json.loads(text)
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def _epoch(timestamp: str) -> float:
    from datetime import datetime, timezone

    if not timestamp:
        return 0.0
    try:
        return datetime.fromisoformat(timestamp.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0
