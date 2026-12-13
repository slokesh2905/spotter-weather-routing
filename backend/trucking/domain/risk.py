from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def json_name(self) -> str:
        return self.name.lower()


def level_name(l: Level | None) -> str:
    return "unknown" if l is None else l.json_name


WIND_THRESHOLDS = [(25, Level.MODERATE), (35, Level.HIGH), (45, Level.SEVERE), (55, Level.NO_TRAVEL)]
RAIN_THRESHOLDS = [(0.10, Level.MODERATE), (0.25, Level.HIGH), (0.50, Level.SEVERE)]
SNOW_THRESHOLDS = [(0.5, Level.MODERATE), (1.0, Level.HIGH), (2.0, Level.SEVERE)]


def _classify(value: float, thresholds: list[tuple[float, Level]]) -> Level:
    level = Level.LOW
    for minimum, band in thresholds:
        if value < minimum:
            break
        level = band
    return level


def classify_wind(mph: float) -> Level:
    return _classify(mph, WIND_THRESHOLDS)


def classify_rain(in_hr: float) -> Level:
    return Level.NO_TRAVEL if in_hr > 1.00 else _classify(in_hr, RAIN_THRESHOLDS)


def classify_snow(in_hr: float) -> Level:
    return Level.NO_TRAVEL if in_hr > 3.0 else _classify(in_hr, SNOW_THRESHOLDS)


def apply_load_rules(wind_mph: float, load_lb: int) -> Level:
    level = classify_wind(wind_mph)
    if level == Level.SEVERE and load_lb > 30_000:
        return Level.NO_TRAVEL
    if level == Level.HIGH and load_lb > 40_000:
        return Level.SEVERE
    return level


@dataclass(frozen=True)
class Assessment:
    level: Level
    reasons: list[str]


def assess(wind_mph: float, rain_in: float, snow_in: float, load_lb: int) -> Assessment:
    wind = apply_load_rules(wind_mph, load_lb)
    rain = classify_rain(rain_in)
    snow = classify_snow(snow_in)
    level = max(wind, rain, snow)
    reasons = []
    if level == Level.LOW:
        return Assessment(level, reasons)

    label = level.name.replace("_", " ").title()
    if wind == level:
        detail = f"Wind {wind_mph:.0f} mph"
        if wind > classify_wind(wind_mph):
            detail += f" + {load_lb:,} lb"
        reasons.append(f"{detail} → {label}")
    if rain == level:
        reasons.append(f"Rain {rain_in:.2f} in/hr → {label}")
    if snow == level:
        reasons.append(f"Snow {snow_in:.2f} in/hr → {label}")
    return Assessment(level, reasons)
