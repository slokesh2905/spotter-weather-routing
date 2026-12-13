from dataclasses import dataclass
from math import ceil

from .geometry import LonLat, Polyline, point_at_mile


@dataclass
class CheckpointPos:
    mile: float
    lonlat: LonLat
    offset_s: float
    coverage_mi: float


def place_checkpoints(pl: Polyline, interval_mi: int) -> list[CheckpointPos]:
    miles = list(range(0, ceil(pl.length_mi), interval_mi))
    miles.append(pl.length_mi)
    checkpoints = []
    for i, mile in enumerate(miles):
        previous = miles[max(0, i - 1)]
        following = miles[min(i + 1, len(miles) - 1)]
        lonlat, offset_s = point_at_mile(pl, mile)
        checkpoints.append(CheckpointPos(mile, lonlat, offset_s, (following - previous) / 2))
    return checkpoints
