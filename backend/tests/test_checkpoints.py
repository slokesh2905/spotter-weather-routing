from trucking.geo.checkpoints import place_checkpoints
from trucking.geo.geometry import Polyline, destination_point


def line(miles):
    origin = (0.0, 0.0)
    end_lon, _ = destination_point(origin, 90, miles)
    return Polyline([origin, (end_lon, 0.0)], [0.0, miles], [0.0, miles * 60])


def test_even_100mi_25():
    cps = place_checkpoints(line(100), 25)
    assert [cp.mile for cp in cps] == [0, 25, 50, 75, 100]
    assert [cp.coverage_mi for cp in cps] == [12.5, 25, 25, 25, 12.5]


def test_uneven_110mi_25():
    cps = place_checkpoints(line(110), 25)
    assert [cp.mile for cp in cps] == [0, 25, 50, 75, 100, 110]
    assert [cp.coverage_mi for cp in cps] == [12.5, 25, 25, 25, 17.5, 5]
    assert sum(cp.coverage_mi for cp in cps) == 110


def test_short_trip_8mi_25():
    cps = place_checkpoints(line(8), 25)
    assert [cp.mile for cp in cps] == [0, 8]
    assert [cp.coverage_mi for cp in cps] == [4, 4]


def test_offsets_monotonic_and_last_equals_duration():
    pl = line(110)
    cps = place_checkpoints(pl, 25)
    assert cps[0].offset_s == 0
    assert all(a.offset_s < b.offset_s for a, b in zip(cps, cps[1:]))
    assert cps[-1].offset_s == pl.duration_s
