import logging
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import requests
from django.conf import settings
from django.core.cache import cache

from trucking.geo.geometry import LonLat


logger = logging.getLogger(__name__)
HOURLY_FIELDS = ("wind_speed_10m", "wind_gusts_10m", "rain", "snowfall")


def snap(p: LonLat, step: float = 0.1) -> LonLat:
    grid = Decimal(str(step))
    lon, lat = p
    return (float(round(Decimal(str(lon)) / grid) * grid),
            float(round(Decimal(str(lat)) / grid) * grid))


@dataclass
class HourlySeries:
    times: list[datetime]
    wind: list[float | None]
    gust: list[float | None]
    rain: list[float | None]
    snow: list[float | None]


@dataclass
class WeatherSample:
    wind_mph: float
    gust_mph: float | None
    rain_in: float
    snow_in: float


def _parse_hourly(hourly: dict) -> HourlySeries:
    # The request specifies UTC. Open-Meteo returns local ISO timestamps without an offset.
    times = [datetime.fromisoformat(value).replace(tzinfo=UTC) for value in hourly["time"]]
    columns = [hourly[field] for field in HOURLY_FIELDS]
    if any(not isinstance(column, list) or len(column) != len(times) for column in columns):
        raise ValueError("Hourly weather columns must match the time axis")
    return HourlySeries(times, *columns)


def _fetch_batch(points: list[LonLat], start: datetime, end: datetime) -> dict[LonLat, HourlySeries]:
    params = {
        "latitude": ",".join(str(lat) for _, lat in points),
        "longitude": ",".join(str(lon) for lon, _ in points),
        "hourly": ",".join(HOURLY_FIELDS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "UTC",
        "start_hour": start.strftime("%Y-%m-%dT%H:00"),
        "end_hour": end.strftime("%Y-%m-%dT%H:00"),
    }
    if settings.OPEN_METEO_API_KEY:
        params["apikey"] = settings.OPEN_METEO_API_KEY
    try:
        response = requests.get(settings.OPEN_METEO_BASE_URL, params=params, timeout=15)
        response.raise_for_status()
        payload = response.json()
        locations = payload if isinstance(payload, list) else [payload]
        return {
            point: _parse_hourly(location["hourly"])
            for point, location in zip(points, locations, strict=True)
        }
    except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
        # Request exception messages can include the API key in the URL.
        # Log the status (e.g. 429 = quota) but never the URL or body.
        response = getattr(exc, "response", None)
        status = f", HTTP {response.status_code}" if response is not None else ""
        logger.warning("Open-Meteo batch of %d points failed (%s%s)", len(points), type(exc).__name__, status)
        return {}


def fetch_hourly(points: list[LonLat], start: datetime, end: datetime) -> dict[LonLat, HourlySeries]:
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    keys = {
        (lon, lat): f"om:{lon}:{lat}:{start:%Y%m%d%H}:{end:%Y%m%d%H}"
        for lon, lat in map(snap, points)
    }
    cached = cache.get_many(keys.values())
    result = {p: cached[key] for p, key in keys.items() if key in cached}
    missing = [p for p in keys if p not in result]
    if missing:
        with ThreadPoolExecutor(max_workers=4) as pool:
            futures = [pool.submit(_fetch_batch, missing[i:i + 100], start, end)
                       for i in range(0, len(missing), 100)]
            for future in futures:
                batch = future.result()
                cache.set_many({keys[p]: series for p, series in batch.items()}, timeout=3600)
                result.update(batch)
    return result


def sample_at(series: HourlySeries, t: datetime) -> WeatherSample | None:
    if not series.times or t < series.times[0] or t > series.times[-1]:
        return None
    t = t.astimezone(UTC)
    hour = t.replace(minute=0, second=0, microsecond=0)
    next_hour = hour if t == hour else hour + timedelta(hours=1)
    nearest = hour if t - hour <= next_hour - t else next_hour
    wind_index = bisect_left(series.times, nearest)
    precip_index = bisect_left(series.times, next_hour)
    if series.times[wind_index] != nearest or series.times[precip_index] != next_hour:
        return None
    wind = series.wind[wind_index]
    rain, snow = series.rain[precip_index], series.snow[precip_index]
    if wind is None or rain is None or snow is None:
        return None
    return WeatherSample(wind, series.gust[wind_index], rain, snow)
