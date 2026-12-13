from bisect import bisect_right
from dataclasses import dataclass
from math import asin, atan2, ceil, cos, degrees, radians, sin, sqrt


LonLat = tuple[float, float]
METERS_PER_MILE = 1609.344
EARTH_RADIUS_M = 6_371_008.8


def haversine_mi(a: LonLat, b: LonLat) -> float:
    lat_a, lat_b = radians(a[1]), radians(b[1])
    h = (sin((lat_b - lat_a) / 2) ** 2
         + cos(lat_a) * cos(lat_b) * sin(radians(b[0] - a[0]) / 2) ** 2)
    return 2 * asin(sqrt(min(1.0, h))) * EARTH_RADIUS_M / METERS_PER_MILE


@dataclass
class Polyline:
    coords: list[LonLat]
    cum_mi: list[float]
    cum_s: list[float]

    @property
    def length_mi(self) -> float:
        return self.cum_mi[-1]

    @property
    def duration_s(self) -> float:
        return self.cum_s[-1]


def build_polyline(coords: list[LonLat], seg_distance_m: list[float],
                   seg_duration_s: list[float], max_mph: float) -> Polyline:
    if len(coords) != len(seg_distance_m) + 1:
        raise ValueError("Expected one distance per segment")
    cum_mi = [0.0]
    cum_s = [0.0]
    for meters, seconds in zip(seg_distance_m, seg_duration_s, strict=True):
        miles = meters / METERS_PER_MILE
        cum_mi.append(cum_mi[-1] + miles)
        cum_s.append(cum_s[-1] + max(seconds, miles / max_mph * 3600))
    return Polyline(coords, cum_mi, cum_s)


def point_at_mile(pl: Polyline, mile: float) -> tuple[LonLat, float]:
    if mile <= 0:
        return pl.coords[0], pl.cum_s[0]
    if mile >= pl.length_mi:
        return pl.coords[-1], pl.duration_s
    end = bisect_right(pl.cum_mi, mile)
    start = end - 1
    fraction = (mile - pl.cum_mi[start]) / (pl.cum_mi[end] - pl.cum_mi[start])
    lon, lat = pl.coords[start]
    end_lon, end_lat = pl.coords[end]
    point = lon + fraction * (end_lon - lon), lat + fraction * (end_lat - lat)
    return point, pl.cum_s[start] + fraction * (pl.cum_s[end] - pl.cum_s[start])


def bearing_deg(a: LonLat, b: LonLat) -> float:
    lat_a, lat_b = radians(a[1]), radians(b[1])
    delta_lon = radians(b[0] - a[0])
    east = sin(delta_lon) * cos(lat_b)
    north = cos(lat_a) * sin(lat_b) - sin(lat_a) * cos(lat_b) * cos(delta_lon)
    return degrees(atan2(east, north)) % 360


def destination_point(a: LonLat, bearing: float, dist_mi: float) -> LonLat:
    lat = radians(a[1])
    angle = dist_mi * METERS_PER_MILE / EARTH_RADIUS_M
    heading = radians(bearing)
    sin_lat = sin(lat) * cos(angle) + cos(lat) * sin(angle) * cos(heading)
    dest_lat = asin(max(-1.0, min(1.0, sin_lat)))
    delta_lon = atan2(sin(heading) * sin(angle) * cos(lat),
                      cos(angle) - sin(lat) * sin(dest_lat))
    return (a[0] + degrees(delta_lon) + 180) % 360 - 180, degrees(dest_lat)


def similarity(a: list[LonLat], b: list[LonLat], tol_km: float = 2.0,
               samples: int = 50) -> float:
    count = min(samples, len(a))
    if count <= 0 or not b:
        return 0.0
    dense = [b[0]]
    for start, end in zip(b, b[1:]):
        miles = haversine_mi(start, end)
        steps = ceil(miles * METERS_PER_MILE / 1000)
        if steps > 1:
            heading = bearing_deg(start, end)
            dense.extend(destination_point(start, heading, miles * i / steps)
                         for i in range(1, steps))
        dense.append(end)

    tol_mi = tol_km * 1000 / METERS_PER_MILE
    indices = (round(i * (len(a) - 1) / max(1, count - 1)) for i in range(count))
    matches = sum(any(haversine_mi(a[i], vertex) <= tol_mi for vertex in dense)
                  for i in indices)
    return matches / count


def _segment_distance_sq(point: LonLat, start: LonLat, end: LonLat) -> float:
    # Project to local meters at the segment's mean latitude.
    lon_scale = EARTH_RADIUS_M * cos(radians((start[1] + end[1]) / 2))
    dx = radians((end[0] - start[0] + 180) % 360 - 180) * lon_scale
    dy = radians(end[1] - start[1]) * EARTH_RADIUS_M
    x = radians((point[0] - start[0] + 180) % 360 - 180) * lon_scale
    y = radians(point[1] - start[1]) * EARTH_RADIUS_M
    length_sq = dx * dx + dy * dy
    fraction = max(0.0, min(1.0, (x * dx + y * dy) / length_sq)) if length_sq else 0.0
    return (x - fraction * dx) ** 2 + (y - fraction * dy) ** 2


def simplify(coords: list[LonLat], times: list[float],
             tol_m: float = 100) -> tuple[list[LonLat], list[float]]:
    if len(coords) != len(times):
        raise ValueError("Expected one time per vertex")
    if len(coords) <= 2:
        return coords[:], times[:]
    last = len(coords) - 1
    keep = {0, last}
    pending = [(0, last)]
    while pending:
        start, end = pending.pop()
        max_distance_sq = tol_m ** 2
        split = None
        for i in range(start + 1, end):
            distance_sq = _segment_distance_sq(coords[i], coords[start], coords[end])
            if distance_sq > max_distance_sq:
                split, max_distance_sq = i, distance_sq
        if split is not None:
            keep.add(split)
            pending.extend([(start, split), (split, end)])
    indices = sorted(keep)
    return [coords[i] for i in indices], [times[i] for i in indices]
