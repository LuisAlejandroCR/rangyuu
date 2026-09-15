# test_occupancy.py: the grid's memory rules — expiry, occlusion, out-of-bounds and
# last-observation-wins. The invariant under test: nothing ever turns unknown into free.

from rangyuu import CellState, OccupancyGrid

NOW = 1_000.0


def grid(ttl=5.0):
    return OccupancyGrid(width_m=4.0, height_m=4.0, cell_m=0.5, ttl_s=ttl)


def test_unseen_cell_reads_unknown():
    assert grid().cell_at((2, 2), NOW).state is CellState.UNKNOWN


def test_fresh_observation_is_readable_and_expires_into_unknown():
    g = grid()
    g.mark((2, 2), CellState.FREE, 0.9, NOW, "ring-01")
    assert g.cell_at((2, 2), NOW + 4).state is CellState.FREE
    expired = g.cell_at((2, 2), NOW + 6)
    assert expired.state is CellState.UNKNOWN and expired.confidence == 0.0
    assert expired.device_id == "ring-01"


def test_occlusion_erases_belief():
    g = grid()
    g.mark((1, 1), CellState.FREE, 0.9, NOW, "ring-01")
    g.mark_occluded([(1, 1)], NOW + 1, "ring-01")
    assert g.cell_at((1, 1), NOW + 1).state is CellState.UNKNOWN


def test_older_observation_does_not_overwrite_a_newer_one():
    g = grid()
    g.mark((1, 1), CellState.OCCUPIED, 0.9, NOW + 2, "ring-01")
    g.mark((1, 1), CellState.FREE, 0.9, NOW, "ring-02")
    assert g.cell_at((1, 1), NOW + 2).state is CellState.OCCUPIED


def test_out_of_bounds_writes_are_dropped_and_read_unknown():
    g = grid()
    g.mark((99, 99), CellState.FREE, 1.0, NOW, "ring-01")
    assert not g.inside((99, 99))
    assert g.cell_at((99, 99), NOW).state is CellState.UNKNOWN


def test_path_cells_are_contiguous_and_include_both_ends():
    g = grid()
    path = g.path_cells((0.1, 0.1), (1.9, 0.1))
    assert path[0] == (0, 0) and path[-1] == (3, 0) and len(path) == 4
