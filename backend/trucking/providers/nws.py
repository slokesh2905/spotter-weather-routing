"""US National Weather Service client (api.weather.gov).

Returns the HourlySeries shape the risk
and checkpoint code is unchanged. Units are converted here: wind km/h -> mph,
rain and snow mm -> in. NWS reports rain and snow per interval (e.g. PT6H), so
each rain or snow total is spread evenly over the hours it covers, and wind
and gust values apply to every hour of their interval.
"""

import logging
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import requests
from django.conf import settings
from django.core.cache import cache

from trucking.geo.geometry import LonLat
from trucking.providers.weather import HourlySeries, snap


logger = logging.getLogger(__name__)
KMH_TO_MPH = 0.621371
MM_TO_IN = 1 / 25.4
POINT_TTL = 7 * 24 * 3600  # grid assignments almost never change
GRID_TTL = 3600
HOUR = timedelta(hours=1)
INTERVAL = re.compile(r"^(?P<start>[^/]+)/P(?:(?P<days>\d+)D)?(?:T(?P<hours>\d+)H)?$")


def _interval(valid_time: str) -> tuple[datetime, int]:
    match = INTERVAL.match(valid_time)
    if not match or not (match["days"] or match["hours"]):
        raise ValueError("unsupported validTime")
    hours = int(match["days"] or 0) * 24 + int(match["hours"] or 0)
    start = datetime.fromisoformat(match["start"]).astimezone(UTC)
    return start.replace(minute=0, second=0, microsecond=0), hours


def _hourly_rows(properties: dict) -> dict[datetime, dict[str, float]]:
    """Map each hour (UTC) to its wind, gust, rain and snow values.

    Wind and gust are one value per interval, so every hour inside it gets that
    value, labelled with the hour's start. Rain and snow are totals over the
    interval, so each hour gets an equal share, labelled with the hour's end (the
    convention the risk rules expect).
    """
    rows: dict[datetime, dict[str, float]] = defaultdict(dict)
    for field, out, factor in (("windSpeed", "wind", KMH_TO_MPH), ("windGust", "gust", KMH_TO_MPH)):
        for entry in properties.get(field, {}).get("values", []):
            start, hours = _interval(entry["validTime"])
            if entry["value"] is None:
                continue
            for k in range(hours):
                rows[start + k * HOUR][out] = entry["value"] * factor
    for field, out in (("quantitativePrecipitation", "rain"), ("snowfallAmount", "snow")):
        for entry in properties.get(field, {}).get("values", []):
            start, hours = _interval(entry["validTime"])
            if entry["value"] is None or hours < 1:
                continue
            share = entry["value"] * MM_TO_IN / hours
            for k in range(hours):
                rows[start + (k + 1) * HOUR][out] = share
    return dict(rows)


def _get_json(url: str, headers: dict) -> dict:
    response = requests.get(url, headers=headers, timeout=15)
    response.raise_for_status()
    return response.json()


def _log_failure(what: str, exc: Exception) -> None:
    # Never log the URL or the body: they can contain request details we don't need.
    response = getattr(exc, "response", None)
    status = f", HTTP {response.status_code}" if response is not None else ""
    logger.warning("NWS %s failed (%s%s)", what, type(exc).__name__, status)


def _resolve_cell(point: LonLat, headers: dict):
    """Return (office, x, y) for a point, False if outside NWS coverage, or None on failure."""
    lon, lat = point
    try:
        body = _get_json(f"{settings.NWS_BASE_URL}/points/{lat},{lon}", headers)
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 404:
            return False
        _log_failure("point lookup", exc)
        return None
    except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
        _log_failure("point lookup", exc)
        return None
    props = body["properties"]
    return props["gridId"], props["gridX"], props["gridY"]


def _fetch_cell(cell, headers: dict):
    office, x, y = cell
    try:
        body = _get_json(f"{settings.NWS_BASE_URL}/gridpoints/{office}/{x},{y}", headers)
        return _hourly_rows(body["properties"])
    except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
        _log_failure("grid forecast", exc)
        return None


def fetch_hourly(points: list[LonLat], start: datetime, end: datetime) -> dict[LonLat, HourlySeries]:
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    first = start.replace(minute=0, second=0, microsecond=0)
    last = end.replace(minute=0, second=0, microsecond=0)
    times = [first + i * HOUR for i in range((last - first) // HOUR + 1)]
    headers = {"User-Agent": settings.NWS_USER_AGENT, "Accept": "application/geo+json"}

    snapped = list(dict.fromkeys(snap(p) for p in points))
    point_keys = {p: f"nws:point:{p[0]}:{p[1]}" for p in snapped}
    cells = cache.get_many(point_keys.values())
    missing = [p for p in snapped if point_keys[p] not in cells]
    with ThreadPoolExecutor(max_workers=4) as pool:
        resolved = list(pool.map(lambda p: _resolve_cell(p, headers), missing))
    for p, cell in zip(missing, resolved, strict=True):
        if cell is not None:  # failures are not cached, so the next request retries them
            cells[point_keys[p]] = cell
            cache.set(point_keys[p], cell, timeout=POINT_TTL)

    unique_cells = {v for v in cells.values() if v}
    grid_keys = {c: f"nws:grid:{c[0]}:{c[1]}:{c[2]}" for c in unique_cells}
    cached_grids = cache.get_many(grid_keys.values())
    missing_cells = [c for c in unique_cells if grid_keys[c] not in cached_grids]
    with ThreadPoolExecutor(max_workers=4) as pool:
        fetched = list(pool.map(lambda c: _fetch_cell(c, headers), missing_cells))
    rows_by_cell = {c: cached_grids[grid_keys[c]] for c in unique_cells if grid_keys[c] in cached_grids}
    for cell, rows in zip(missing_cells, fetched, strict=True):
        if rows is not None:
            rows_by_cell[cell] = rows
            cache.set(grid_keys[cell], rows, timeout=GRID_TTL)

    result: dict[LonLat, HourlySeries] = {}
    for p in snapped:
        cell = cells.get(point_keys[p])
        if not cell or cell not in rows_by_cell:
            continue
        rows = rows_by_cell[cell]
        cells_at = [rows.get(t, {}) for t in times]
        result[p] = HourlySeries(
            times,
            [r.get("wind") for r in cells_at],
            [r.get("gust") for r in cells_at],
            [r.get("rain") for r in cells_at],
            [r.get("snow") for r in cells_at],
        )
    return result
