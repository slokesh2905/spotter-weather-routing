import pytest

from trucking.domain.risk import (
    Assessment, Level as L, apply_load_rules, assess, classify_rain,
    classify_snow, classify_wind, level_name,
)


@pytest.mark.parametrize("w,lvl", [(24.9,L.LOW),(25,L.MODERATE),(34.9,L.MODERATE),(35,L.HIGH),
    (44.9,L.HIGH),(45,L.SEVERE),(54.9,L.SEVERE),(55,L.NO_TRAVEL)])
def test_wind(w,lvl): assert classify_wind(w) == lvl
@pytest.mark.parametrize("r,lvl", [(0.09,L.LOW),(0.10,L.MODERATE),(0.249,L.MODERATE),(0.25,L.HIGH),
    (0.49,L.HIGH),(0.50,L.SEVERE),(1.00,L.SEVERE),(1.01,L.NO_TRAVEL)])
def test_rain(r,lvl): assert classify_rain(r) == lvl
@pytest.mark.parametrize("s,lvl", [(0.49,L.LOW),(0.5,L.MODERATE),(0.99,L.MODERATE),(1.0,L.HIGH),
    (1.99,L.HIGH),(2.0,L.SEVERE),(3.0,L.SEVERE),(3.01,L.NO_TRAVEL)])
def test_snow(s,lvl): assert classify_snow(s) == lvl
@pytest.mark.parametrize("w,load,lvl", [(47,30000,L.SEVERE),(47,30001,L.NO_TRAVEL),(40,40000,L.HIGH),
    (40,40001,L.SEVERE),(55,0,L.NO_TRAVEL),(30,80000,L.MODERATE),(44.9,40001,L.SEVERE)])
def test_load_rules(w,load,lvl): assert apply_load_rules(w,load) == lvl
def test_assess_load_bump_reason():
    a = assess(47, 0.30, 0, 38000)
    assert a.level == L.NO_TRAVEL and a.reasons == ["Wind 47 mph + 38,000 lb → No Travel"]
def test_assess_max_component():
    a = assess(10, 0.30, 0.6, 0)
    assert a.level == L.HIGH and a.reasons == ["Rain 0.30 in/hr → High"]
def test_assess_all_low(): assert assess(5,0,0,0) == Assessment(L.LOW, [])
def test_level_name_unknown(): assert level_name(None) == "unknown"
