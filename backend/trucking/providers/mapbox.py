from dataclasses import dataclass

import requests
from django.conf import settings

from trucking.geo.geometry import LonLat


DIRECTIONS_URL = "https://api.mapbox.com/directions/v5/mapbox/driving"
TRUCK_TARE_LB = 35_000


class NoRouteError(Exception):
    pass


class UpstreamError(Exception):
    pass


@dataclass
class RawRoute:
    coords: list[LonLat]
    seg_distance_m: list[float]
    seg_duration_s: list[float]
    distance_m: float
    duration_s: float
    source: str


def max_weight_tonnes(load_lb: int) -> float:
    return min(100, round((load_lb + TRUCK_TARE_LB) / 2204.62, 2))


def _parse_route(route: dict) -> RawRoute:
    coords = [(lon, lat) for lon, lat in route["geometry"]["coordinates"]]
    distances, durations = [], []
    for leg in route["legs"]:
        annotation = leg["annotation"]
        if len(annotation["distance"]) != len(annotation["duration"]):
            raise ValueError("Unpaired Mapbox leg annotations")
        distances.extend(annotation["distance"])
        durations.extend(annotation["duration"])
    if len(coords) < 2 or len(distances) != len(coords) - 1:
        raise ValueError("Expected one annotation per geometry segment")
    return RawRoute(coords, distances, durations, route["distance"], route["duration"], "mapbox")


def fetch_directions(coords: list[LonLat], *, alternatives: bool, max_weight_t: float) -> list[RawRoute]:
    path = ";".join(f"{lon},{lat}" for lon, lat in coords)
    params = {
        "alternatives": str(alternatives).lower(),
        "geometries": "geojson",
        "overview": "full",
        "annotations": "distance,duration",
        "max_weight": max_weight_t,
        "access_token": settings.MAPBOX_TOKEN,
    }
    if len(coords) == 3:
        params["waypoints"] = "0;2"
    try:
        response = requests.get(f"{DIRECTIONS_URL}/{path}", params=params, timeout=15)
        if response.status_code >= 500:
            raise UpstreamError(f"Mapbox Directions returned HTTP {response.status_code}.")
        payload = response.json()
        if not isinstance(payload, dict):
            raise UpstreamError("Mapbox returned invalid directions data.")
        if payload.get("code") in ("NoRoute", "NoSegment"):
            raise NoRouteError("No driving route found for this trip.")
        if not response.ok or payload["code"] != "Ok":
            raise UpstreamError(f"Mapbox Directions request failed (HTTP {response.status_code}).")
        routes = [_parse_route(route) for route in payload["routes"]]
    except requests.RequestException:
        # The original exception can contain the access token in the request URL.
        raise UpstreamError("Mapbox Directions request failed.") from None
    except (KeyError, TypeError, ValueError):
        raise UpstreamError("Mapbox returned invalid directions data.") from None
    if not routes:
        raise NoRouteError("No driving route found for this trip.")
    return routes
