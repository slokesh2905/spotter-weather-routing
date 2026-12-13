from datetime import UTC, datetime, timedelta

from django.conf import settings

from trucking.domain.ranking import rank, recommendation_reason, summarize
from trucking.domain.risk import assess, level_name
from trucking.geo.checkpoints import CheckpointPos, place_checkpoints
from trucking.geo.geometry import LonLat, build_polyline, simplify
from trucking.providers.nws import fetch_hourly
from trucking.providers.weather import HourlySeries, sample_at, snap
from trucking.providers.route_options import get_route_options


def now() -> datetime:
    return datetime.now(UTC)


def _utc_string(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _checkpoint(pos: CheckpointPos, departure: datetime, load_lb: int,
                forecasts: dict[LonLat, HourlySeries]):
    eta = departure + timedelta(seconds=pos.offset_s)
    series = forecasts.get(snap(pos.lonlat))
    sample = sample_at(series, eta) if series is not None else None
    assessment = assess(sample.wind_mph, sample.rain_in, sample.snow_in, load_lb) if sample else None
    level = assessment.level if assessment else None
    lon, lat = pos.lonlat
    return level, {
        "mile": pos.mile, "lon": lon, "lat": lat, "eta": _utc_string(eta),
        "wind_mph": sample.wind_mph if sample else None, "gust_mph": sample.gust_mph if sample else None,
        "rain_in": sample.rain_in if sample else None, "snow_in": sample.snow_in if sample else None,
        "level": level_name(level), "reasons": assessment.reasons if assessment else [],
    }


def plan_trip(origin: LonLat, dest: LonLat, departure: datetime, load_lb: int, interval_mi: int) -> dict:
    departure = departure.astimezone(UTC)
    raw_routes, warnings = get_route_options(origin, dest, load_lb)
    lines = [build_polyline(r.coords, r.seg_distance_m, r.seg_duration_s, settings.TRUCK_MAX_MPH)
             for r in raw_routes]
    positions = [place_checkpoints(line, interval_mi) for line in lines]

    start = departure.replace(minute=0, second=0, microsecond=0)
    latest = departure + timedelta(seconds=max(line.duration_s for line in lines))
    end = latest.replace(minute=0, second=0, microsecond=0)
    if end < latest:
        end += timedelta(hours=1)
    points = dict.fromkeys(snap(pos.lonlat) for route_positions in positions for pos in route_positions)
    forecasts = fetch_hourly(list(points), start, end)

    by_id = {}
    summaries = []
    missing = 0
    for route_id, raw, line, route_positions in zip("abc", raw_routes, lines, positions):
        checkpoints = []
        coverage = []
        for pos in route_positions:
            level, checkpoint = _checkpoint(pos, departure, load_lb, forecasts)
            checkpoints.append(checkpoint)
            coverage.append((pos.coverage_mi, level))
            if level is None:
                missing += 1
        summary = summarize(route_id, f"Route {route_id.upper()}", coverage, line.duration_s)
        summaries.append(summary)
        coords, timeline = simplify(line.coords, line.cum_s)
        by_id[route_id] = {
            "id": route_id, "name": summary.name, "source": raw.source,
            "distance_mi": line.length_mi, "duration_s": line.duration_s,
            "arrival": _utc_string(departure + timedelta(seconds=line.duration_s)),
            "geometry": {"type": "LineString", "coordinates": coords}, "timeline": timeline,
            "summary": {"miles_by_level": summary.miles_by_level, "avg_risk": summary.avg_risk,
                        "has_no_travel": summary.miles_by_level["no_travel"] > 0},
            "checkpoints": checkpoints,
        }
    if missing:
        warnings.append(f"Weather unavailable for {missing} checkpoint(s); they are excluded from risk scoring.")
    ranked = rank(summaries)
    routes = [dict(by_id[s.route_id], rank=i, recommended=i == 1) for i, s in enumerate(ranked, start=1)]
    return {
        "routes": routes, "warnings": warnings,
        "recommendation": {"route_id": ranked[0].route_id, "reason": recommendation_reason(ranked)},
    }
