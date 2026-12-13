import json
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
import responses
from django.core.cache import cache
from django.test import override_settings

from trucking.providers.open_meteo import HourlySeries, WeatherSample, fetch_hourly, sample_at


URL = "https://weather.test/v1/forecast"
START = datetime(2026, 12, 13, 10, tzinfo=UTC)
END = START + timedelta(hours=1)
POINTS = [(-87.62, 41.88), (-104.99, 39.74)]


@pytest.fixture
def weather_http():
    with override_settings(
        OPEN_METEO_BASE_URL=URL,
        OPEN_METEO_API_KEY="",
        CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-open-meteo",
        }},
    ), responses.RequestsMock() as http:
        cache.clear()
        yield http
        cache.clear()


def location(wind):
    return {"hourly": {
        "time": ["2026-12-13T10:00", "2026-12-13T11:00"],
        "wind_speed_10m": [wind, wind + 1],
        "wind_gusts_10m": [20, 30],
        "rain": [0.1, 0.2],
        "snowfall": [0, 0.5],
    }}


def test_two_points_share_request_and_use_point_cache(weather_http):
    weather_http.get(URL, json=[location(10), location(12)])
    result = fetch_hourly(POINTS, START, END)
    assert len(weather_http.calls) == 1
    assert parse_qs(urlsplit(weather_http.calls[0].request.url).query) == {
        "longitude": ["-87.6,-105.0"], "latitude": ["41.9,39.7"],
        "hourly": ["wind_speed_10m,wind_gusts_10m,rain,snowfall"],
        "wind_speed_unit": ["mph"], "precipitation_unit": ["inch"], "timezone": ["UTC"],
        "start_hour": ["2026-12-13T10:00"], "end_hour": ["2026-12-13T11:00"],
    }
    assert result == {
        (-87.6, 41.9): HourlySeries([START, END], [10, 11], [20, 30], [0.1, 0.2], [0, 0.5]),
        (-105.0, 39.7): HourlySeries([START, END], [12, 13], [20, 30], [0.1, 0.2], [0, 0.5]),
    }
    weather_http.calls.reset()
    assert fetch_hourly(POINTS, START, END) == result
    assert len(weather_http.calls) == 0


def test_http_500_omits_failed_batch(weather_http):
    weather_http.get(URL, status=500)
    assert fetch_hourly(POINTS, START, END) == {}
    assert len(weather_http.calls) == 1


@pytest.mark.parametrize("status", [429, 500])
def test_failed_batch_warning_logs_http_status(weather_http, caplog, status):
    weather_http.get(URL, status=status, json={"reason": "Daily API request limit exceeded."})
    with caplog.at_level("WARNING", logger="trucking.providers.open_meteo"):
        assert fetch_hourly(POINTS, START, END) == {}
    assert f"HTTP {status}" in caplog.text
    assert "HTTPError" in caplog.text
    assert "Daily API request limit" not in caplog.text


def test_non_http_failure_warning_has_no_status(weather_http, caplog):
    weather_http.get(URL, json={"unexpected": "shape"})
    with caplog.at_level("WARNING", logger="trucking.providers.open_meteo"):
        assert fetch_hourly(POINTS, START, END) == {}
    assert "KeyError" in caplog.text
    assert "HTTP" not in caplog.text.replace("HTTPError", "")


def test_150_points_use_two_batches(weather_http):
    def respond(request):
        query = parse_qs(urlsplit(request.url).query)
        lons = query["longitude"][0].split(",")
        return 200, {}, json.dumps([location(10) for _ in lons])

    weather_http.add_callback(responses.GET, URL, callback=respond, content_type="application/json")
    points = [(i / 10, 40.0) for i in range(150)]
    assert set(fetch_hourly(points, START, END)) == set(points)
    assert len(weather_http.calls) == 2
    queries = [parse_qs(urlsplit(call.request.url).query) for call in weather_http.calls]
    assert sorted(len(query["longitude"][0].split(",")) for query in queries) == [50, 100]


@pytest.mark.parametrize(("eta", "expected"), [
    (START + timedelta(minutes=20), WeatherSample(10, 20, 0.2, 0.5)),
    (START + timedelta(minutes=40), WeatherSample(11, 30, 0.2, 0.5)),
    (END + timedelta(minutes=1), None),
])
def test_sample_at(eta, expected):
    series = HourlySeries([START, END], [10, 11], [20, 30], [0.1, 0.2], [0, 0.5])
    assert sample_at(series, eta) == expected
