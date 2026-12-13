from bisect import bisect_left
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from trucking.geo.geometry import LonLat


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


def snap(p: LonLat, step: float = 0.1) -> LonLat:
    grid = Decimal(str(step))
    lon, lat = p
    return (float(round(Decimal(str(lon)) / grid) * grid),
            float(round(Decimal(str(lat)) / grid) * grid))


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
