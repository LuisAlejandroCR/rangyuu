# __main__.py: the visible consumer. Replays a fixture through the spatial layer and prints
# one line per step: what the rover asked, what it was told, and the evidence behind it.
# Run: python -m rangyuu fixtures/ring/package_delivery.json

import json
import sys

from . import OccupancyGrid, SpatialContext, homography_dlt, load_events

PIXELS = [(100, 480), (540, 480), (400, 300), (240, 300)]
GROUND = [(0, 0), (4, 0), (4, 4), (0, 4)]
ROUTE = ((0.25, 2.98), (3.75, 2.98))


def main(argv) -> int:
    path = argv[1] if len(argv) > 1 else "fixtures/ring/package_delivery.json"
    grid = OccupancyGrid(width_m=4.0, height_m=4.0, cell_m=0.5, ttl_s=10.0)
    context = SpatialContext(grid, homography_dlt(PIXELS, GROUND), free_area=((0.0, 0.0), (3.9, 3.9)))

    clock = 0.0
    context.prime_free(clock)
    _report(context, clock, "cold floor, just calibrated")

    for event in load_events(path):
        clock += 5.0
        written = context.ingest_event(event, at=clock)
        _report(context, clock, f"{event.get('type')} -> {len(written)} cell(s)")

    clock += 30.0
    _report(context, clock, "no new events; observations expired")
    return 0


def _report(context, clock, note) -> None:
    verdict = context.can_traverse(*ROUTE, clock)
    print(f"[t+{clock:>5.0f}s] {note}")
    print("           " + json.dumps(verdict.as_dict(), separators=(",", ":"))[:200])


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
