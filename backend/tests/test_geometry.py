import pytest

from trucking.geo.geometry import (
    Polyline, build_polyline, haversine_mi, point_at_mile, similarity, simplify,
)


def test_haversine_chicago_to_denver():
    assert haversine_mi((-87.63, 41.88), (-104.99, 39.74)) == pytest.approx(920, abs=5)


def test_truck_speed_cap():
    pl = build_polyline([(0, 0), (1, 0)], [104_607.36], [3000], 65)
    assert pl.cum_s[-1] == pytest.approx(3600)


def test_slower_segment_keeps_car_time():
    pl = build_polyline([(0, 0), (0.5, 0)], [30 * 1609.344], [1800], 65)
    assert pl.cum_s[-1] == 1800


def test_point_at_mile_midpoint_and_end():
    pl = Polyline([(-100, 40), (-98, 41)], [0, 100], [0, 7200])
    assert point_at_mile(pl, 50) == ((-99, 40.5), 3600)
    assert point_at_mile(pl, 999) == (pl.coords[-1], 7200)


def test_similarity():
    line = [(0, 0), (1, 0), (2, 0)]
    shifted_50km = [(lon, lat + 50 / 111.195) for lon, lat in line]
    assert similarity(line, line) == 1.0
    assert similarity(line, shifted_50km) == 0.0


def test_simplify_collinear_points_keeps_endpoint_times():
    coords = [(i / 100, 0) for i in range(100)]
    times = [i * 60 for i in range(100)]
    assert simplify(coords, times) == ([coords[0], coords[-1]], [times[0], times[-1]])
