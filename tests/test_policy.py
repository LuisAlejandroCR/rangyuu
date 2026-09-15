# test_policy.py: one test per row of the degradation table in docs/perception.md §6.
# Every row must end in a non-authorizing verdict; only a fresh, confident, free path proceeds.

from rangyuu import CellState, Decision, OccupancyGrid, can_traverse

NOW = 1_000.0
START, END = (0.25, 0.25), (1.75, 0.25)


def free_grid(confidence=0.9, at=NOW, ttl=5.0):
    g = OccupancyGrid(width_m=4.0, height_m=4.0, cell_m=0.5, ttl_s=ttl)
    g.mark_area((0.0, 0.0), (3.9, 3.9), CellState.FREE, confidence, at, "ring-01")
    return g


def test_fresh_free_path_proceeds_with_evidence():
    verdict = can_traverse(free_grid(), START, END, NOW)
    assert verdict.decision is Decision.PROCEED and verdict.authorizes
    assert verdict.devices == ("ring-01",) and verdict.observed_at == NOW
    assert verdict.as_dict()["evidence"]["cells"]


def test_camera_offline_is_unknown_not_free():
    verdict = can_traverse(free_grid(), START, END, NOW, coverage=False)
    assert verdict.decision is Decision.UNKNOWN and not verdict.authorizes


def test_unknown_cell_on_the_path_stops_the_vehicle():
    g = free_grid()
    g.mark_occluded([(2, 0)], NOW, "ring-01")
    verdict = can_traverse(g, START, END, NOW)
    assert verdict.decision is Decision.UNKNOWN and verdict.cells == ((2, 0),)


def test_expired_observation_is_unknown_again():
    verdict = can_traverse(free_grid(), START, END, NOW + 6)
    assert verdict.decision is Decision.UNKNOWN and "expired" in verdict.reason


def test_low_confidence_does_not_authorize():
    verdict = can_traverse(free_grid(confidence=0.2), START, END, NOW)
    assert verdict.decision is Decision.UNKNOWN and not verdict.authorizes


def test_occupied_cell_holds():
    g = free_grid()
    g.mark((2, 0), CellState.OCCUPIED, 0.95, NOW, "ring-01")
    verdict = can_traverse(g, START, END, NOW)
    assert verdict.decision is Decision.HOLD and verdict.cells == ((2, 0),)


def test_event_contradicting_the_frame_holds():
    verdict = can_traverse(free_grid(), START, END, NOW, contradiction=True)
    assert verdict.decision is Decision.HOLD and not verdict.authorizes


def test_path_leaving_the_mapped_area_is_unknown():
    verdict = can_traverse(free_grid(), START, (9.0, 0.25), NOW)
    assert verdict.decision is Decision.UNKNOWN and "mapped area" in verdict.reason


def test_cold_start_is_safe_not_permissive():
    empty = OccupancyGrid(width_m=4.0, height_m=4.0, cell_m=0.5, ttl_s=5.0)
    assert can_traverse(empty, START, END, NOW).decision is Decision.UNKNOWN


def test_no_degradation_row_ever_authorizes():
    g = free_grid()
    g.mark((2, 0), CellState.OCCUPIED, 0.95, NOW, "ring-01")
    rows = [
        can_traverse(free_grid(), START, END, NOW, coverage=False),
        can_traverse(free_grid(), START, END, NOW + 6),
        can_traverse(free_grid(confidence=0.2), START, END, NOW),
        can_traverse(g, START, END, NOW),
        can_traverse(free_grid(), START, END, NOW, contradiction=True),
    ]
    assert not any(row.authorizes for row in rows)
