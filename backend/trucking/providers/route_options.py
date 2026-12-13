from collections.abc import Iterator
from decimal import Decimal

from trucking.geo.geometry import (
    LonLat, bearing_deg, build_polyline, destination_point, haversine_mi, point_at_mile, similarity,
)
from trucking.providers.mapbox import NoRouteError, RawRoute, fetch_directions, max_weight_tonnes


def _detour_points(primary: RawRoute) -> Iterator[LonLat]:
    line = build_polyline(primary.coords, primary.seg_distance_m, primary.seg_duration_s, max_mph=65)
    offset = min(80, max(15, 0.15 * line.length_mi))
    # Cover both sides of the midpoint and both quarter points within four calls.
    for fraction, turn in ((0.5, 90), (0.5, -90), (0.25, 90), (0.75, -90)):
        mile = fraction * line.length_mi
        center, _ = point_at_mile(line, mile)
        before, _ = point_at_mile(line, mile - 0.1)
        after, _ = point_at_mile(line, mile + 0.1)
        yield destination_point(center, bearing_deg(before, after) + turn, offset)


def _distinct(candidate: RawRoute, accepted: list[RawRoute]) -> bool:
    # Compare Mapbox's decimal meter values exactly at the inclusive distance limit.
    if Decimal(str(candidate.distance_m)) > Decimal("1.5") * Decimal(str(accepted[0].distance_m)):
        return False
    return all(similarity(candidate.coords, other.coords) < 0.85 for other in accepted)


def get_route_options(origin: LonLat, dest: LonLat, load_lb: int,
                      want: int = 3) -> tuple[list[RawRoute], list[str]]:
    if haversine_mi(origin, dest) <= 0.5:
        raise NoRouteError("Origin and destination are the same place.")
    weight = max_weight_tonnes(load_lb)
    primary, *alternates = fetch_directions([origin, dest], alternatives=True, max_weight_t=weight)
    accepted = [primary]
    for route in alternates:
        if len(accepted) >= want:
            break
        if _distinct(route, accepted):
            accepted.append(route)

    if len(accepted) < want:
        for via in _detour_points(primary):
            try:
                candidates = fetch_directions([origin, via, dest], alternatives=False, max_weight_t=weight)
            except NoRouteError:
                continue
            for candidate in candidates:
                if _distinct(candidate, accepted):
                    candidate.source = "detour"
                    accepted.append(candidate)
                    if len(accepted) == want:
                        return accepted, []

    warnings = [f"Only {len(accepted)} distinct route(s) found for this trip."] if len(accepted) < want else []
    return accepted, warnings
