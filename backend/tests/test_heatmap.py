from datetime import UTC, datetime, timedelta

import pytest
import responses

from trucking.geo.geometry import destination_point, haversine_mi
from trucking.providers.open_meteo import HourlySeries, snap
from trucking.services import heatmap, plan


CHICAGO, DENVER = (-87.63, 41.88), (-104.99, 39.74)
START = datetime(2026, 12, 14, 14, tzinfo=UTC)
LAYERS = ("risk", "wind", "rain", "snow")


def test_chicago_denver_corridor():
    points = heatmap.corridor_points(CHICAGO, DENVER)
    assert 50 <= len(points) <= 300
    assert len(points) == len(set(points))
    for end in (CHICAGO, DENVER):
        assert min(haversine_mi(end, p) for p in points) < 30
    assert 0 < len(heatmap.corridor_points(CHICAGO, DENVER, max_points=75)) <= 75


def test_short_corridor_keeps_minimum_width_and_end_extensions():
    origin = (0, 0)
    dest = destination_point(origin, 90, 10)
    points = heatmap.corridor_points(origin, dest)
    assert len(points) >= 9
    assert (-0.25, 0.5) in points and (0.5, -0.5) in points
    assert (-0.5, 0) not in points and (0, 0.75) not in points


def test_heatmap_matches_weather_by_point_and_hour(monkeypatch):
    points = [(-87.75, 41.75), (-88.25, 42.25)]
    monkeypatch.setattr(heatmap, "corridor_points", lambda origin, dest: points)

    def forecasts(requested, start, end):
        assert set(map(snap, requested)) == set(map(snap, points))
        assert (start, end) == (START, START + timedelta(hours=48))
        return {snap(points[0]): HourlySeries(
            [start, start + timedelta(hours=1), start + timedelta(hours=3), end],
            [47, 10, None, 10], [None] * 4, [0, 0.6, 0.25, 0], [0, 0, 0, 1],
        )}

    monkeypatch.setattr(heatmap, "fetch_hourly", forecasts)
    departure = datetime.fromisoformat("2026-12-14T08:37:00-06:00")
    result = heatmap.build_heatmap(CHICAGO, DENVER, departure, 38000)
    assert set(result) == {"hours", "points", *LAYERS}
    assert result["points"] == points
    assert result["hours"] == [(START + timedelta(hours=i)).strftime("%Y-%m-%dT%H:00:00Z") for i in range(49)]
    for layer in LAYERS:
        observed, missing = result[layer]
        assert len(observed) == 49 and missing == [None] * 49
        assert observed[2] is None
    assert result["wind"][0][:4] == [47, 10, None, None]
    assert result["rain"][0][:4] == [0, 0.6, None, 0.25]
    assert result["risk"][0][:4] == [4, 3, None, None]
    assert result["risk"][0][-1] == 2 and result["snow"][0][-1] == 1


@pytest.mark.parametrize(("load", "status"), [(38000, 200), (0, 400)])
def test_endpoint_without_interval(client, monkeypatch, load, status):
    monkeypatch.setattr(plan, "now", lambda: START)
    monkeypatch.setattr(heatmap, "fetch_hourly", lambda points, start, end: {})
    with responses.RequestsMock() as http:
        response = client.post("/api/heatmap", {
            "origin": {"lon": CHICAGO[0], "lat": CHICAGO[1]},
            "destination": {"lon": DENVER[0], "lat": DENVER[1]},
            "load_lb": load, "departure": START.isoformat(),
        }, content_type="application/json")
        assert len(http.calls) == 0
    assert response.status_code == status
    data = response.json()
    if status == 200:
        assert len(data["hours"]) == 49
        assert data["points"] and len(data["risk"]) == len(data["points"])
    else:
        assert "load_lb" in data
