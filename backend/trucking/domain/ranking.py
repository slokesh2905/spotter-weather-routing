from dataclasses import dataclass

from .risk import Level, level_name


@dataclass
class RouteSummary:
    route_id: str
    name: str
    miles_by_level: dict[str, float]
    avg_risk: float | None
    duration_s: float


def summarize(route_id: str, name: str, items: list[tuple[float, Level | None]],
              duration_s: float) -> RouteSummary:
    miles_by_level = {level.json_name: 0.0 for level in Level}
    miles_by_level[level_name(None)] = 0.0
    known_miles = 0.0
    weighted_risk = 0.0
    for miles, level in items:
        miles_by_level[level_name(level)] += miles
        if level is not None:
            known_miles += miles
            weighted_risk += miles * level
    avg_risk = weighted_risk / known_miles if known_miles else None
    return RouteSummary(route_id, name, miles_by_level, avg_risk, duration_s)


def rank_key(s: RouteSummary) -> tuple:
    miles = s.miles_by_level
    return (
        round(miles["no_travel"], 1),
        round(miles["severe"], 1),
        round(miles["high"], 1),
        round(s.avg_risk if s.avg_risk is not None else 4, 2),
        s.duration_s,
    )


def rank(summaries: list[RouteSummary]) -> list[RouteSummary]:
    return sorted(summaries, key=rank_key)


def _travel_time(seconds: float) -> str:
    hours, minutes = divmod(int(seconds // 60), 60)
    return f"{hours}h {minutes:02d}m"


def recommendation_reason(ranked: list[RouteSummary]) -> str:
    if len(ranked) == 1:
        return "Only route available."
    winner, runner_up = ranked[:2]
    first = rank_key(winner)
    second = rank_key(runner_up)
    for i, label in enumerate(("No Travel", "Severe", "High")):
        if first[i] != second[i]:
            return f"Fewest {label} miles: {first[i]:.1f} vs {second[i]:.1f} on {runner_up.name}."
    if first[3] != second[3]:
        return f"Lowest average risk: {first[3]:.2f} vs {second[3]:.2f} on {runner_up.name}."
    if winner.duration_s != runner_up.duration_s:
        winner_time = _travel_time(winner.duration_s)
        runner_up_time = _travel_time(runner_up.duration_s)
        return f"Shortest travel time: {winner_time} vs {runner_up_time} on {runner_up.name}."
    return f"Routes tie on every criterion; {winner.name} listed first."
