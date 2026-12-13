from datetime import UTC, datetime, timedelta

import pytest
import responses

from trucking.geo.geometry import METERS_PER_MILE
from trucking.providers import open_meteo
from trucking.providers.mapbox import NoRouteError, RawRoute, UpstreamError
from trucking.services import plan


NOW = datetime(2026, 3, 7, 12, tzinfo=UTC)
ORIGIN, DEST = (-88.0, 41.0), (-87.0, 41.0)
PAYLOAD = {
    "origin": {"lon": ORIGIN[0], "lat": ORIGIN[1], "label": "Origin"},
    "destination": {"lon": DEST[0], "lat": DEST[1], "label": "Destination"},
    "departure": "2026-03-08T01:30:00-06:00", "load_lb": 38000, "interval_mi": 25,
}


def route(mid_lat, seconds, source):
    coords = [ORIGIN, (-87.5, mid_lat), DEST]
    return RawRoute(coords, [25 * METERS_PER_MILE] * 2, [seconds] * 2,
                    50 * METERS_PER_MILE, seconds * 2, source)


def fair_weather(points, start, end):
    count = (end - start) // timedelta(hours=1) + 1
    times = [start + timedelta(hours=i) for i in range(count)]
    return {p: open_meteo.HourlySeries(times, [10] * count, [60] * count, [0] * count, [0] * count)
            for p in points}


@pytest.fixture(autouse=True)
def providers(monkeypatch):
    monkeypatch.setattr(plan, "now", lambda: NOW)
    monkeypatch.setattr(plan, "get_route_options", lambda origin, dest, load_lb: (
        [route(41.0, 1800, "mapbox"), route(41.2, 2100, "mapbox"), route(40.8, 2400, "detour")], []
    ))
    monkeypatch.setattr(plan, "fetch_hourly", fair_weather)
    with responses.RequestsMock() as http:
        yield http


def post(client, **changes):
    return client.post("/api/plan", {**PAYLOAD, **changes}, content_type="application/json")


def test_plan_ranks_and_returns_checkpoint_coverage(client, monkeypatch):
    def weather(points, start, end):
        assert set(points) == {ORIGIN, DEST, (-87.5, 41.0), (-87.5, 41.2), (-87.5, 40.8)}
        assert start == datetime(2026, 3, 8, 7, tzinfo=UTC)
        assert end == datetime(2026, 3, 8, 9, tzinfo=UTC)
        forecasts = fair_weather(points, start, end)
        forecasts[(-87.5, 41.0)].wind = [47] * 3
        return forecasts

    monkeypatch.setattr(plan, "fetch_hourly", weather)
    response = post(client)
    assert response.status_code == 200
    payload = response.json()
    assert payload["warnings"] == []
    assert payload["recommendation"]["route_id"] == "b" and payload["recommendation"]["reason"]
    routes = payload["routes"]
    assert [(r["id"], r["rank"], r["recommended"]) for r in routes] == [
        ("b", 1, True), ("c", 2, False), ("a", 3, False)
    ]
    for r in routes:
        assert r["name"] == "Route " + r["id"].upper()
        assert r["source"] == ("detour" if r["id"] == "c" else "mapbox")
        assert sum(r["summary"]["miles_by_level"].values()) == pytest.approx(r["distance_mi"])
        assert r["geometry"]["type"] == "LineString"
        assert len(r["timeline"]) == len(r["geometry"]["coordinates"])
        assert r["timeline"][0] == 0 and r["timeline"][-1] == r["duration_s"]
        assert r["arrival"] == r["checkpoints"][-1]["eta"]
        assert all(cp["eta"].endswith("Z") for cp in r["checkpoints"])
    hazard = routes[-1]
    assert hazard["summary"]["has_no_travel"]
    assert hazard["summary"]["miles_by_level"]["no_travel"] == pytest.approx(25)
    assert hazard["checkpoints"][1]["level"] == "no_travel" and hazard["checkpoints"][1]["reasons"]
    assert hazard["timeline"] == [0, 3600]


def test_dst_departure_and_arrival_are_utc(client):
    response = post(client)
    assert response.status_code == 200
    first = response.json()["routes"][0]
    assert [cp["eta"] for cp in first["checkpoints"]] == [
        "2026-03-08T07:30:00Z", "2026-03-08T08:00:00Z", "2026-03-08T08:30:00Z"
    ]
    assert first["arrival"] == "2026-03-08T08:30:00Z"


@pytest.mark.parametrize(("field", "value"), [
    ("interval_mi", 30), ("load_lb", 0), ("load_lb", 80001),
    ("departure", NOW - timedelta(days=1)), ("departure", NOW + timedelta(days=8)),
    ("destination", {"lat": 91, "lon": 0}), ("origin", {"lat": 0, "lon": -181}),
])
def test_invalid_input_returns_field_error(client, field, value):
    response = post(client, **{field: value})
    assert response.status_code == 400 and field in response.json()


@pytest.mark.parametrize("departure", [NOW - timedelta(minutes=15), NOW + timedelta(days=7)])
def test_departure_at_window_boundary_is_valid(client, departure):
    assert post(client, departure=departure).status_code == 200


@pytest.mark.parametrize(("error", "status"), [
    (NoRouteError("No driving route found for this trip."), 422),
    (UpstreamError("Mapbox Directions returned HTTP 503."), 502),
])
def test_routing_error_returns_readable_detail(client, monkeypatch, error, status):
    def fail(origin, dest, load_lb):
        raise error

    monkeypatch.setattr(plan, "get_route_options", fail)
    response = post(client, origin={"lon": -157.86, "lat": 21.31}, destination={"lon": -104.99, "lat": 39.74})
    assert response.status_code == status and response.json() == {"detail": str(error)}


def test_identical_endpoints_return_422(client, monkeypatch):
    from trucking.providers.route_options import get_route_options

    monkeypatch.setattr(plan, "get_route_options", get_route_options)
    response = post(client, destination=PAYLOAD["origin"])
    assert response.status_code == 422 and response.json() == {"detail": "Origin and destination are the same place."}


@pytest.mark.parametrize("status", [429, 503])
def test_weather_outage_returns_unknown_with_warning(client, providers, monkeypatch, settings, status):
    settings.OPEN_METEO_BASE_URL = "https://weather.test/forecast"
    settings.OPEN_METEO_API_KEY = ""
    providers.get(settings.OPEN_METEO_BASE_URL, status=status)
    monkeypatch.setattr(plan, "fetch_hourly", open_meteo.fetch_hourly)
    response = post(client)
    assert response.status_code == 200
    payload = response.json()
    assert len(providers.calls) == 1
    assert payload["warnings"] == ["Weather unavailable for 9 checkpoint(s); they are excluded from risk scoring."]
    for r in payload["routes"]:
        assert r["summary"]["avg_risk"] is None
        assert r["summary"]["miles_by_level"]["unknown"] == pytest.approx(r["distance_mi"])
        for cp in r["checkpoints"]:
            assert cp["level"] == "unknown" and cp["wind_mph"] is None


def test_partial_weather_excludes_only_missing_coverage(client, monkeypatch):
    def weather(points, start, end):
        forecasts = fair_weather(points, start, end)
        del forecasts[DEST]
        forecasts[ORIGIN].wind = [35] * len(forecasts[ORIGIN].times)
        return forecasts

    monkeypatch.setattr(plan, "fetch_hourly", weather)
    response = post(client)
    assert response.status_code == 200
    payload = response.json()
    assert payload["warnings"] == ["Weather unavailable for 3 checkpoint(s); they are excluded from risk scoring."]
    for r in payload["routes"]:
        assert r["summary"]["avg_risk"] == pytest.approx(2 * 12.5 / 37.5)
        assert r["summary"]["miles_by_level"]["unknown"] == pytest.approx(12.5)
