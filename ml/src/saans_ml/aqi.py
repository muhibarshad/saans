"""US EPA AQI for PM2.5 (2024 revision, effective 2024-05-06).

Breakpoints (µg/m³, truncated to 0.1) -> AQI:
    0.0–9.0      0–50    Good
    9.1–35.4     51–100  Moderate
    35.5–55.4    101–150 Unhealthy for Sensitive Groups
    55.5–125.4   151–200 Unhealthy
    125.5–225.4  201–300 Very Unhealthy
    225.5–325.4  301–500 Hazardous
Values above 325.4 are reported as AQI 500 ("beyond the AQI").
EPA defines the index on 24-hour averages; Saans applies it to hourly values as a guide.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import IntEnum


class Category(IntEnum):
    GOOD = 0
    MODERATE = 1
    USG = 2
    UNHEALTHY = 3
    VERY_UNHEALTHY = 4
    HAZARDOUS = 5

    @property
    def label(self) -> str:
        return CATEGORY_LABELS[self]


CATEGORY_LABELS = {
    Category.GOOD: "Good",
    Category.MODERATE: "Moderate",
    Category.USG: "Unhealthy for Sensitive Groups",
    Category.UNHEALTHY: "Unhealthy",
    Category.VERY_UNHEALTHY: "Very Unhealthy",
    Category.HAZARDOUS: "Hazardous",
}


@dataclass(frozen=True)
class Breakpoint:
    c_low: float
    c_high: float
    i_low: int
    i_high: int
    category: Category


BREAKPOINTS = (
    Breakpoint(0.0, 9.0, 0, 50, Category.GOOD),
    Breakpoint(9.1, 35.4, 51, 100, Category.MODERATE),
    Breakpoint(35.5, 55.4, 101, 150, Category.USG),
    Breakpoint(55.5, 125.4, 151, 200, Category.UNHEALTHY),
    Breakpoint(125.5, 225.4, 201, 300, Category.VERY_UNHEALTHY),
    Breakpoint(225.5, 325.4, 301, 500, Category.HAZARDOUS),
)
UNHEALTHY_PM25 = 55.5  # 'Unhealthy or worse' starts here


def _truncate(pm25: float) -> float:
    return math.floor(pm25 * 10) / 10


def pm25_to_aqi(pm25: float) -> int:
    """US AQI (0–500) for a PM2.5 concentration in µg/m³."""
    if math.isnan(pm25):
        raise ValueError("pm25 is NaN")
    c = max(0.0, _truncate(pm25))
    for bp in BREAKPOINTS:
        if c <= bp.c_high:
            aqi = (bp.i_high - bp.i_low) / (bp.c_high - bp.c_low) * (c - bp.c_low) + bp.i_low
            return round(aqi)
    return 500


def pm25_category(pm25: float) -> Category:
    c = max(0.0, _truncate(pm25))
    for bp in BREAKPOINTS:
        if c <= bp.c_high:
            return bp.category
    return Category.HAZARDOUS


def is_unhealthy_or_worse(pm25: float) -> bool:
    return pm25_category(pm25) >= Category.UNHEALTHY
