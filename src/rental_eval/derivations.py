from __future__ import annotations

from math import asin, cos, radians, sin, sqrt


def distance_miles(
    latitude: float,
    longitude: float,
    target_latitude: float,
    target_longitude: float,
) -> float:
    """Return rounded great-circle distance between two coordinates."""
    latitude_delta = radians(latitude - target_latitude)
    longitude_delta = radians(longitude - target_longitude)
    haversine = sin(latitude_delta / 2) ** 2 + (
        cos(radians(target_latitude))
        * cos(radians(latitude))
        * sin(longitude_delta / 2) ** 2
    )
    return round(3958.8 * 2 * asin(sqrt(haversine)), 1)
