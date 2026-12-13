from datetime import UTC, datetime, timedelta
from itertools import islice
from math import ceil, cos, floor, hypot, radians

from trucking.domain.risk import assess
from trucking.geo.geometry import EARTH_RADIUS_M, METERS_PER_MILE, LonLat, haversine_mi
from trucking.providers.nws import fetch_hourly
from trucking.providers.weather import snap


def _grid_axis(low: float, high: float, step: float):
    return (i * step for i in range(ceil(low / step), floor(high / step) + 1))


def corridor_points(origin: LonLat, dest: LonLat, max_points: int = 120) -> list[LonLat]:
    if max_points < 1:
        raise ValueError("max_points must be positive")
    # Project the straight line into local east/north miles at its mean latitude.
    mid_lat = (origin[1] + dest[1]) / 2
    delta_lon = (dest[0] - origin[0] + 180) % 360 - 180
    mid_lon = (origin[0] + delta_lon / 2 + 180) % 360 - 180
    lat_scale = radians(1) * EARTH_RADIUS_M / METERS_PER_MILE
    lon_scale = lat_scale * cos(radians(mid_lat))
    dx, dy = delta_lon * lon_scale, (dest[1] - origin[1]) * lat_scale
    length = hypot(dx, dy)
    east, north = (dx / length, dy / length) if length else (1, 0)
    half_length = length / 2 + 30
    half_width = max(50, 0.2 * haversine_mi(origin, dest))
    lon_span = min(180, (half_length * abs(east) + half_width * abs(north)) / lon_scale)
    lat_span = (half_length * abs(north) + half_width * abs(east)) / lat_scale

    def grid(step):
        # Split the bounding box at the date line while keeping a single global grid.
        for shift in (-360, 0, 360):
            center = mid_lon + shift
            for lon in _grid_axis(max(-180, center - lon_span), min(180, center + lon_span), step):
                if lon == 180:
                    continue
                x = (lon - center) * lon_scale
                for lat in _grid_axis(max(-90, mid_lat - lat_span), min(90, mid_lat + lat_span), step):
                    y = (lat - mid_lat) * lat_scale
                    if abs(x * east + y * north) <= half_length and abs(y * east - x * north) <= half_width:
                        yield lon, lat

    step = 0.25
    while True:
        points = list(islice(grid(step), max_points + 1))
        if len(points) <= max_points:
            return points
        step *= 1.25


def build_heatmap(origin: LonLat, dest: LonLat, departure: datetime, load_lb: int) -> dict:
    start = departure.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    hours = [start + timedelta(hours=i) for i in range(49)]
    points = corridor_points(origin, dest)
    forecasts = fetch_hourly(points, start, hours[-1])
    layers = {name: [] for name in ("risk", "wind", "rain", "snow")}
    for point in points:
        series = forecasts.get(snap(point))
        rows = {name: [None] * len(hours) for name in layers}
        if series is not None:
            indices = {time: i for i, time in enumerate(series.times)}
            for frame, hour in enumerate(hours):
                i = indices.get(hour)
                if i is None:
                    continue
                wind, rain, snow = series.wind[i], series.rain[i], series.snow[i]
                rows["wind"][frame], rows["rain"][frame], rows["snow"][frame] = wind, rain, snow
                if wind is not None and rain is not None and snow is not None:
                    rows["risk"][frame] = int(assess(wind, rain, snow, load_lb).level)
        for name, row in rows.items():
            layers[name].append(row)
    return {"hours": [hour.strftime("%Y-%m-%dT%H:00:00Z") for hour in hours], "points": points, **layers}
