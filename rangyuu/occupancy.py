# occupancy.py: 2D ground-plane occupancy grid with per-cell confidence and expiry.
# A cell is FREE only while a fresh, confident observation says so; anything older than
# the declared TTL, occluded, or never seen reads back as UNKNOWN. Never the other way round.

from dataclasses import dataclass, replace
from enum import Enum

from .geometry import project_point


class CellState(str, Enum):
    FREE = "FREE"
    OCCUPIED = "OCCUPIED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class Cell:
    """What the grid believes about one cell, and the evidence behind it."""

    state: CellState = CellState.UNKNOWN
    confidence: float = 0.0
    observed_at: float | None = None
    device_id: str | None = None

    @property
    def unknown(self) -> bool:
        return self.state is CellState.UNKNOWN


UNSEEN = Cell()


class OccupancyGrid:
    """Metric grid over the ground plane. Origin is the bottom-left corner, in meters."""

    def __init__(self, width_m: float, height_m: float, cell_m: float = 0.25, ttl_s: float = 5.0):
        if cell_m <= 0 or width_m <= 0 or height_m <= 0:
            raise ValueError("grid dimensions must be positive")
        self.cell_m = float(cell_m)
        self.ttl_s = float(ttl_s)
        self.cols = int(width_m / cell_m)
        self.rows = int(height_m / cell_m)
        self._cells: dict[tuple[int, int], Cell] = {}

    # --- addressing -------------------------------------------------------

    def cell_of(self, point: tuple[float, float]) -> tuple[int, int]:
        x, y = point
        return (int(x // self.cell_m), int(y // self.cell_m))

    def inside(self, cell: tuple[int, int]) -> bool:
        ix, iy = cell
        return 0 <= ix < self.cols and 0 <= iy < self.rows

    # --- writing ----------------------------------------------------------

    def mark(self, cell, state: CellState, confidence: float, at: float, device_id: str) -> None:
        """Write a cell. A later observation always wins over an earlier one."""
        if not self.inside(cell):
            return
        current = self._cells.get(cell)
        if current is not None and current.observed_at is not None and current.observed_at > at:
            return
        self._cells[cell] = Cell(state, float(confidence), float(at), device_id)

    def mark_occluded(self, cells, at: float, device_id: str) -> None:
        """Occlusion erases belief: an occluded cell is unknown, never free."""
        for cell in cells:
            self.mark(cell, CellState.UNKNOWN, 0.0, at, device_id)

    def mark_area(self, lower, upper, state: CellState, confidence: float, at: float, device_id: str) -> None:
        for cell in self.cells_in_area(lower, upper):
            self.mark(cell, state, confidence, at, device_id)

    # --- reading ----------------------------------------------------------

    def cell_at(self, cell, now: float) -> Cell:
        """Read a cell as of `now`. Expired evidence decays back to UNKNOWN."""
        if not self.inside(cell):
            return UNSEEN
        found = self._cells.get(cell, UNSEEN)
        if found.observed_at is None:
            return UNSEEN
        if now - found.observed_at > self.ttl_s:
            return replace(found, state=CellState.UNKNOWN, confidence=0.0)
        return found

    def cells_in_area(self, lower: tuple[float, float], upper: tuple[float, float]):
        lo, hi = self.cell_of(lower), self.cell_of(upper)
        for ix in range(min(lo[0], hi[0]), max(lo[0], hi[0]) + 1):
            for iy in range(min(lo[1], hi[1]), max(lo[1], hi[1]) + 1):
                if self.inside((ix, iy)):
                    yield (ix, iy)

    def path_cells(self, start: tuple[float, float], end: tuple[float, float]):
        """Supercover traversal: every cell the segment touches, not just the Bresenham core."""
        (x0, y0), (x1, y1) = self.cell_of(start), self.cell_of(end)
        steps = max(abs(x1 - x0), abs(y1 - y0))
        if steps == 0:
            return [(x0, y0)]
        seen, out = set(), []
        for i in range(steps + 1):
            t = i / steps
            cell = (round(x0 + (x1 - x0) * t), round(y0 + (y1 - y0) * t))
            if cell not in seen:
                seen.add(cell)
                out.append(cell)
        return out

    # --- ingestion --------------------------------------------------------

    def ingest(self, observation, homography, at: float, occupied_states=("OCCUPIED",)) -> list:
        """Project an observation's bounding box to the ground plane and write its footprint.

        The bbox is (x, y, w, h) in pixels; its bottom edge is taken as the contact line with
        the ground, which is the only part of the box the homography is valid for.
        """
        if observation.bbox is None:
            return []
        x, y, w, h = (float(v) for v in observation.bbox)
        left = project_point(homography, (x, y + h))
        right = project_point(homography, (x + w, y + h))
        cells = list(self.cells_in_area(left, right))
        for cell in cells:
            self.mark(cell, CellState.OCCUPIED, observation.confidence, at, observation.device_id)
        return cells
