from datetime import UTC, datetime, timedelta

import pytest
import responses
from django.core.cache import cache
from django.test import override_settings

from trucking.providers import nws
from trucking.providers.weather import sample_at

BASE = "https://weather.test"
START = datetime(2026, 12, 13, 10, tzinfo=UTC)
END = START + timedelta(hours=1)
POINTS = [(-87.62, 41.88), (-104.99, 39.74)]
# Snapped to 0.1 degrees by fetch_hourly before lookup.
CHICAGO = (-87.6, 41.9)
DENVER = (-105.0, 39.7)


@pytest.fixture
def nws_http():
    with override_settings(
        NWS_BASE_URL=BASE,
        NWS_USER_AGENT="test-agent",
        CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "test-nws",
        }},
    ), responses.RequestsMock() as http:
        cache.clear()
        yield http
        cache.clear()


def point_body(office="LOT", x=76, y=73):
    return {"properties": {"gridId": office, "gridX": x, "gridY": y}}


def values(entries):
    """entries: (valid_time, value) pairs, valid_time like '2026-12-13T10:00:00+00:00/PT1H'."""
    return {"values": [{"validTime": vt, "value": v} for vt, v in entries]}


def grid_body(**fields):
    base = {
        "windSpeed": values([("2026-12-13T10:00:00+00:00/PT1H", 50), ("2026-12-13T11:00:00+00:00/PT1H", None)]),
        "windGust": values([("2026-12-13T10:00:00+00:00/PT1H", 80), ("2026-12-13T11:00:00+00:00/PT1H", 40)]),
        # NWS reports explicit zeros for dry intervals, so the fixtures do too.
        "quantitativePrecipitation": values([("2026-12-13T09:00:00+00:00/PT2H", 0)]),
        "snowfallAmount": values([("2026-12-13T09:00:00+00:00/PT2H", 0)]),
    }
    base.update(fields)
    return {"properties": base}


def add_chicago(http, grid=None):
    http.get(f"{BASE}/points/41.9,-87.6", json=point_body())
    http.get(f"{BASE}/gridpoints/LOT/76,73", json=grid or grid_body())


def test_wind_is_sustained_speed_converted_from_km_h_to_mph(nws_http):
    add_chicago(nws_http)
    series = nws.fetch_hourly(POINTS, START, END)[CHICAGO]
    assert series.times == [START, END]
    assert series.wind[0] == pytest.approx(50 * 0.621371)
    assert series.wind[1] is None  # null from NWS stays unknown
    assert series.gust[0] == pytest.approx(80 * 0.621371)


def test_wind_interval_applies_to_every_hour_it_covers(nws_http):
    # NWS wind is a single value for a 3-hour interval; every hour inside it gets that value.
    add_chicago(nws_http, grid_body(windSpeed=values([("2026-12-13T09:00:00+00:00/PT3H", 36)])))
    series = nws.fetch_hourly(POINTS, START, END)[CHICAGO]
    assert series.wind == [pytest.approx(36 * 0.621371), pytest.approx(36 * 0.621371)]


def test_rain_interval_is_spread_evenly_over_its_hours(nws_http):
    # 5.08 mm (0.20 in) over the 2 hours 09:00-11:00 -> 0.10 in/hr for hour rows 10:00 and 11:00.
    add_chicago(nws_http, grid_body(quantitativePrecipitation=values(
        [("2026-12-13T09:00:00+00:00/PT2H", 5.08)])))
    series = nws.fetch_hourly(POINTS, START, END)[CHICAGO]
    assert series.rain == [pytest.approx(0.10), pytest.approx(0.10)]


def test_snow_interval_is_converted_and_spread(nws_http):
    add_chicago(nws_http, grid_body(snowfallAmount=values([("2026-12-13T10:00:00+00:00/PT1H", 2.54)])))
    series = nws.fetch_hourly(POINTS, START, END)[CHICAGO]
    assert series.snow == [None, pytest.approx(0.10)]  # the 10:00 row covers hour 09-10, which NWS did not report


def test_rain_uses_row_at_end_of_the_hour_it_describes(nws_http):
    add_chicago(nws_http, grid_body(quantitativePrecipitation=values(
        [("2026-12-13T10:00:00+00:00/PT1H", 2.54)])))
    series = nws.fetch_hourly(POINTS, START, END)[CHICAGO]
    assert series.rain == [None, pytest.approx(0.10)]


def test_point_outside_nws_coverage_is_left_out_without_grid_calls(nws_http):
    nws_http.get(f"{BASE}/points/41.9,-87.6", status=404, json={"title": "Not Found"})
    assert nws.fetch_hourly([(-87.62, 41.88)], START, END) == {}
    assert all("/gridpoints/" not in c.request.url for c in nws_http.calls)


def test_grid_failure_logs_status_and_omits_point(nws_http, caplog):
    nws_http.get(f"{BASE}/points/41.9,-87.6", json=point_body())
    nws_http.get(f"{BASE}/gridpoints/LOT/76,73", status=429, json={"detail": "rate limited"})
    with caplog.at_level("WARNING", logger="trucking.providers.nws"):
        assert nws.fetch_hourly([(-87.62, 41.88)], START, END) == {}
    assert "HTTP 429" in caplog.text
    assert "rate limited" not in caplog.text
    assert BASE not in caplog.text


def test_points_in_the_same_grid_cell_share_one_grid_fetch(nws_http):
    nws_http.get(f"{BASE}/points/41.9,-87.6", json=point_body())
    nws_http.get(f"{BASE}/points/41.9,-87.5", json=point_body())
    nws_http.get(f"{BASE}/gridpoints/LOT/76,73", json=grid_body())
    result = nws.fetch_hourly([(-87.6, 41.9), (-87.5, 41.9)], START, END)
    assert set(result) == {(-87.6, 41.9), (-87.5, 41.9)}
    grid_calls = [c for c in nws_http.calls if "/gridpoints/" in c.request.url]
    assert len(grid_calls) == 1


def test_repeat_request_uses_cache(nws_http):
    add_chicago(nws_http)
    first = nws.fetch_hourly([(-87.62, 41.88)], START, END)
    nws_http.calls.reset()
    assert nws.fetch_hourly([(-87.62, 41.88)], START, END) == first
    assert len(nws_http.calls) == 0


def test_requests_identify_the_app_with_a_user_agent(nws_http):
    add_chicago(nws_http)
    nws.fetch_hourly([(-87.62, 41.88)], START, END)
    assert all(c.request.headers["User-Agent"] == "test-agent" for c in nws_http.calls)


def test_sample_at_combines_wind_and_rain_for_the_eta(nws_http):
    add_chicago(nws_http, grid_body(quantitativePrecipitation=values(
        [("2026-12-13T10:00:00+00:00/PT1H", 2.54)])))
    series = nws.fetch_hourly([CHICAGO], START, END)[CHICAGO]
    sample = sample_at(series, START + timedelta(minutes=20))  # wind from 10:00, rain from 11:00 row
    assert sample.wind_mph == pytest.approx(50 * 0.621371)
    assert sample.rain_in == pytest.approx(0.10)


def test_unknown_wind_makes_the_checkpoint_unknown(nws_http):
    add_chicago(nws_http, grid_body(quantitativePrecipitation=values(
        [("2026-12-13T10:00:00+00:00/PT1H", 2.54)])))
    series = nws.fetch_hourly([CHICAGO], START, END)[CHICAGO]
    assert sample_at(series, START + timedelta(minutes=40)) is None  # 11:00 wind is null
