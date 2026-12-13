import re
from urllib.parse import parse_qs, unquote, urlsplit

import pytest
import requests
import responses

from trucking.geo.geometry import METERS_PER_MILE, haversine_mi
from trucking.providers.mapbox import NoRouteError, UpstreamError, fetch_directions, max_weight_tonnes
from trucking.providers.route_options import get_route_options


BASE = "https://api.mapbox.com/directions/v5/mapbox/driving/"
URL = re.compile(re.escape(BASE))
ORIGIN, DEST = (-90.0, 0.0), (-86.0, 0.0)
PRIMARY = [ORIGIN, (-88.0, 0.0), DEST]
NORTH = [ORIGIN, (-88.0, 1.0), DEST]
SOUTH = [ORIGIN, (-88.0, -1.0), DEST]


@pytest.fixture
def http(settings):
    settings.MAPBOX_TOKEN = "offline"
    with responses.RequestsMock() as mock:
        yield mock


def route(coords, miles=200, via_index=None):
    count = len(coords) - 1
    distances = [miles * METERS_PER_MILE / count] * count
    durations = list(range(100, 100 + count))
    ends = [count] if via_index is None else [via_index, count]
    legs = []
    start = 0
    for end in ends:
        legs.append({"annotation": {"distance": distances[start:end], "duration": durations[start:end]}})
        start = end
    return {"geometry": {"type": "LineString", "coordinates": coords}, "legs": legs,
            "distance": miles * METERS_PER_MILE, "duration": sum(durations)}


def directions(http, *routes, code="Ok"):
    http.get(URL, json={"code": code, "routes": routes})


def request_parts(call):
    url = urlsplit(call.request.url)
    points = unquote(url.path).rsplit("/", 1)[1].split(";")
    return [tuple(map(float, point.split(","))) for point in points], parse_qs(url.query)


def test_max_weight():
    assert max_weight_tonnes(38000) == 33.11
    assert max_weight_tonnes(250000) == 100


def test_three_mapbox_routes_need_one_call(http):
    directions(http, route(PRIMARY), route(NORTH), route(SOUTH))
    routes, warnings = get_route_options(ORIGIN, DEST, 38000)
    assert len(http.calls) == 1
    assert request_parts(http.calls[0]) == ([ORIGIN, DEST], {
        "alternatives": ["true"], "overview": ["full"], "geometries": ["geojson"],
        "annotations": ["distance,duration"], "max_weight": ["33.11"], "access_token": ["offline"],
    })
    assert [r.coords for r in routes] == [PRIMARY, NORTH, SOUTH]
    assert [r.source for r in routes] == ["mapbox"] * 3
    assert warnings == []


def test_via_concatenates_unequal_legs_and_stops_at_want(http):
    directions(http, route(PRIMARY))
    coords = [ORIGIN, (-89, 1), (-88, 2), DEST]
    candidate = route(coords, miles=300, via_index=1)
    candidate["legs"][0]["annotation"]["distance"][0] -= 10
    candidate["legs"][1]["annotation"]["distance"][0] += 10
    directions(http, candidate)
    routes, warnings = get_route_options(ORIGIN, DEST, 38000, want=2)
    assert len(http.calls) == 2
    points, query = request_parts(http.calls[1])
    assert len(points) == 3 and points[::2] == [ORIGIN, DEST]
    assert query["waypoints"] == ["0;2"] and query["alternatives"] == ["false"]
    primary, detour = routes
    assert (primary.source, detour.source) == ("mapbox", "detour")
    assert detour.coords == coords
    segment = 100 * METERS_PER_MILE
    assert detour.seg_distance_m == pytest.approx([segment - 10, segment + 10, segment])
    assert detour.seg_duration_s == [100, 101, 102]
    assert len(detour.seg_distance_m) == len(detour.seg_duration_s) == len(detour.coords) - 1
    assert detour.distance_m == candidate["distance"] and detour.duration_s == candidate["duration"]
    assert warnings == []


@pytest.mark.parametrize("field", ["distance", "duration"])
def test_missing_via_segment_is_upstream_error(http, field):
    candidate = route(NORTH, via_index=1)
    candidate["legs"][1]["annotation"][field].clear()
    directions(http, candidate)
    with pytest.raises(UpstreamError):
        fetch_directions(NORTH, alternatives=False, max_weight_t=33.11)


@pytest.mark.parametrize(("miles", "offset"), [(40, 15), (200, 30), (600, 80)])
def test_rejected_detours_use_four_calls_then_warn(http, miles, offset):
    directions(http, route(PRIMARY, miles))
    directions(http, route(PRIMARY, miles))
    directions(http, route(NORTH, miles * 1.6))
    directions(http, code="NoSegment")
    directions(http, code="NoRoute")
    routes, warnings = get_route_options(ORIGIN, DEST, 38000)
    assert [r.coords for r in routes] == [PRIMARY]
    assert warnings == ["Only 1 distinct route(s) found for this trip."]
    assert len(http.calls) == 5
    vias = [request_parts(call)[0][1] for call in http.calls[1:]]
    for via, lon in zip(vias, [-88, -88, -89, -87], strict=True):
        assert via[0] == pytest.approx(lon)
        assert haversine_mi((lon, 0), via) == pytest.approx(offset)
    assert vias[0][1] * vias[1][1] < 0


def test_detour_matching_an_accepted_alternative_is_rejected(http):
    directions(http, route(PRIMARY), route(NORTH))
    directions(http, route(NORTH))
    directions(http, route(SOUTH))
    routes, warnings = get_route_options(ORIGIN, DEST, 38000)
    assert [r.coords for r in routes] == [PRIMARY, NORTH, SOUTH]
    assert len(http.calls) == 3 and warnings == []


def test_similarity_cutoff_includes_exactly_85_percent(http):
    directions(http, route(PRIMARY))
    for off_route_count in (3, 4):
        coords = [(-90 + i * 4 / 19, 1 if 1 <= i <= off_route_count else 0) for i in range(20)]
        directions(http, route(coords))
    routes, warnings = get_route_options(ORIGIN, DEST, 38000, want=2)
    assert routes[1].coords == coords
    assert len(http.calls) == 3 and warnings == []


@pytest.mark.parametrize("code", ["NoRoute", "NoSegment"])
def test_unroutable_primary(http, code):
    directions(http, code=code)
    with pytest.raises(NoRouteError):
        get_route_options(ORIGIN, DEST, 38000)


@pytest.mark.parametrize("dest", [ORIGIN, (-90.0, 0.005)])
def test_same_place_skips_mapbox(http, dest):
    with pytest.raises(NoRouteError, match=r"^Origin and destination are the same place\.$"):
        get_route_options(ORIGIN, dest, 38000)
    assert len(http.calls) == 0


@pytest.mark.parametrize("response", [{"status": 503}, {"body": requests.Timeout()}])
def test_upstream_failure(http, response):
    http.get(URL, **response)
    with pytest.raises(UpstreamError):
        get_route_options(ORIGIN, DEST, 38000)


def test_authentication_failure_reports_http_status(http):
    http.get(URL, status=401, json={"message": "Not Authorized"})
    with pytest.raises(UpstreamError, match="HTTP 401"):
        get_route_options(ORIGIN, DEST, 38000)
