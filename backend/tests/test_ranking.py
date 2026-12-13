import pytest

from trucking.domain.ranking import rank, rank_key, recommendation_reason, summarize
from trucking.domain.risk import Level


def test_summary_accounts_for_all_miles_and_weights_only_known_levels():
    items = [(10, Level.LOW), (5, Level.HIGH), (20, None), (10, Level.HIGH)]
    summary = summarize("a", "Route A", items, 3600)

    assert (summary.route_id, summary.name, summary.duration_s) == ("a", "Route A", 3600)
    assert summary.miles_by_level == {
        "low": 10, "moderate": 0, "high": 15, "severe": 0, "no_travel": 0, "unknown": 20,
    }
    assert sum(summary.miles_by_level.values()) == sum(miles for miles, _ in items)
    assert summary.avg_risk == pytest.approx(1.2)


@pytest.mark.parametrize(("items_a", "items_b", "reason"), [
    ([(50, Level.SEVERE)], [(25, Level.NO_TRAVEL)],
     "Fewest No Travel miles: 0.0 vs 25.0 on Route B."),
    ([(50, Level.HIGH)], [(25, Level.SEVERE)],
     "Fewest Severe miles: 0.0 vs 25.0 on Route B."),
    ([(25, Level.MODERATE)], [(25, Level.HIGH)],
     "Fewest High miles: 0.0 vs 25.0 on Route B."),
    ([(58, Level.LOW), (42, Level.MODERATE)], [(20, Level.LOW), (80, Level.MODERATE)],
     "Lowest average risk: 0.42 vs 0.80 on Route B."),
])
def test_ranking_and_first_differing_risk_criterion(items_a, items_b, reason):
    a = summarize("a", "Route A", items_a, 7200)
    b = summarize("b", "Route B", items_b, 3600)
    ranked = rank([b, a])
    assert ranked == [a, b]
    assert recommendation_reason(ranked) == reason


def test_shorter_duration_breaks_risk_tie():
    items = [(25, Level.LOW)]
    a = summarize("a", "Route A", items, (14 * 60 + 5) * 60)
    b = summarize("b", "Route B", items, (14 * 60 + 40) * 60)
    ranked = rank([b, a])
    assert ranked == [a, b]
    assert recommendation_reason(ranked) == "Shortest travel time: 14h 05m vs 14h 40m on Route B."


def test_rounded_tie_preserves_input_order():
    a = summarize("a", "Route A", [(100, Level.LOW), (0.04, Level.HIGH)], 3600)
    b = summarize("b", "Route B", [(100, Level.LOW)], 3600)
    assert rank_key(a) == rank_key(b) == (0, 0, 0, 0, 3600)
    assert rank([a, b]) == [a, b]
    assert rank([b, a]) == [b, a]
    assert recommendation_reason([a, b]) == "Routes tie on every criterion; Route A listed first."


def test_unknown_only_ranks_after_known_average_of_3_9_when_mileage_keys_tie():
    unknown = summarize("a", "Route A", [(25, None)], 3600)
    known = summarize("b", "Route B", [(0.036, Level.NO_TRAVEL), (0.004, Level.SEVERE)], 3600)
    assert unknown.avg_risk is None
    assert known.avg_risk == pytest.approx(3.9)
    assert rank_key(unknown) == (0, 0, 0, 4, 3600)
    assert rank([unknown, known]) == [known, unknown]


def test_only_route_reason():
    route = summarize("a", "Route A", [(25, Level.LOW)], 3600)
    assert recommendation_reason([route]) == "Only route available."
