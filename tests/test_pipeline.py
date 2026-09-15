# test_pipeline.py: the B0 vertical slice over a recorded fixture, with no Ring credentials.
# Ring event -> Observation -> ground-plane footprint -> grid -> verdict with evidence.

from rangyuu import (CellState, Decision, OccupancyGrid, SpatialContext, load_events,
                     homography_dlt, observation_from_event)

FIXTURE = "fixtures/ring/package_delivery.json"
# Four measured pixel/ground correspondences; the trapezoid is the camera's view of the floor.
PIXELS = [(100, 480), (540, 480), (400, 300), (240, 300)]
GROUND = [(0, 0), (4, 0), (4, 4), (0, 4)]
NOW = 2_000.0


def context(ttl=30.0):
    grid = OccupancyGrid(width_m=4.0, height_m=4.0, cell_m=0.5, ttl_s=ttl)
    ctx = SpatialContext(grid, homography_dlt(PIXELS, GROUND), free_area=((0.0, 0.0), (3.9, 3.9)))
    ctx.prime_free(NOW)
    return ctx


def test_package_event_blocks_the_path_it_lands_on():
    ctx = context()
    package = [e for e in load_events(FIXTURE) if e["type"] == "package_delivered"][0]
    cells = ctx.ingest_event(package, at=NOW + 1)
    assert cells, "the package footprint must land on the grid"

    blocked = ctx.can_traverse((0.25, 2.98), (3.75, 2.98), NOW + 2)
    assert blocked.decision is Decision.HOLD
    assert "ring-front-01" in blocked.devices and blocked.observed_at == NOW + 1

    clear = ctx.can_traverse((0.25, 0.25), (3.75, 0.25), NOW + 2)
    assert clear.decision is Decision.PROCEED


def test_detection_outside_the_calibrated_floor_is_dropped_not_projected_inward():
    ctx = context()
    motion = [e for e in load_events(FIXTURE) if e["type"] == "motion_detected"][0]
    assert ctx.ingest_event(motion, at=NOW + 1) == []


def test_the_block_expires_and_the_path_goes_back_to_unknown_not_free():
    ctx = context(ttl=5.0)
    package = [e for e in load_events(FIXTURE) if e["type"] == "package_delivered"][0]
    ctx.ingest_event(package, at=NOW + 1)
    late = ctx.can_traverse((0.25, 2.98), (3.75, 2.98), NOW + 20)
    assert late.decision is Decision.UNKNOWN and not late.authorizes


def test_event_timestamps_are_used_when_no_clock_is_supplied():
    ctx = context()
    observation = observation_from_event(load_events(FIXTURE)[1])
    ctx.ingest(observation)
    assert any(c.observed_at for c in
               (ctx.grid.cell_at(cell, 1.0) for cell in ctx.grid.cells_in_area((1.6, 2.9), (3.2, 3.0))))


def test_verdict_serializes_with_its_evidence():
    payload = context().can_traverse((0.25, 0.25), (1.25, 0.25), NOW + 1).as_dict()
    assert payload["decision"] == "PROCEED" and payload["evidence"]["devices"] == ["PRIOR"]
    assert payload["evidence"]["checked_at"] == NOW + 1
