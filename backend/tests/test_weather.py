from datetime import UTC, datetime, timedelta

import pytest

from trucking.providers.weather import HourlySeries, WeatherSample, sample_at

START = datetime(2026, 12, 13, 10, tzinfo=UTC)
END = START + timedelta(hours=1)


@pytest.mark.parametrize(("eta", "expected"), [
    (START + timedelta(minutes=20), WeatherSample(10, 20, 0.2, 0.5)),
    (START + timedelta(minutes=40), WeatherSample(11, 30, 0.2, 0.5)),
    (END + timedelta(minutes=1), None),
])
def test_sample_at(eta, expected):
    series = HourlySeries([START, END], [10, 11], [20, 30], [0.1, 0.2], [0, 0.5])
    assert sample_at(series, eta) == expected
