"""Find the pharmacies and parapharmacies closest to a position.

The list comes from OpenStreetMap (python -m badil.crawl.pharmacies). It is small (a few thousand places),
so it stays in memory and each search is a bounding-box filter followed by an exact distance sort.
"""
import heapq
import math
from functools import lru_cache
from typing import Literal

from badil.jsonl import read_jsonl
from badil.paths import PHARMACIES_FILE

Kind = Literal["pharmacie", "parapharmacie"]
KINDS: tuple[Kind, ...] = ("pharmacie", "parapharmacie")
EARTH_RADIUS_KM = 6371.0
KM_PER_DEGREE = 111.32
DEFAULT_LIMIT = 10
MAX_LIMIT = 50
DEFAULT_RADIUS_KM = 25.0
MAX_RADIUS_KM = 100.0


@lru_cache(maxsize=1)
def places() -> tuple[dict, ...]:
    return tuple(read_jsonl(PHARMACIES_FILE))


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle (haversine) distance between two points, in kilometres."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi, d_lambda = phi2 - phi1, math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def maps_url(place: dict) -> str:
    return f"https://www.google.com/maps/dir/?api=1&destination={place['lat']},{place['lon']}"


def nearest(lat: float, lon: float, kind: Kind | None = None, limit: int = DEFAULT_LIMIT,
            radius_km: float = DEFAULT_RADIUS_KM) -> list[dict]:
    """The closest places within radius_km, nearest first, each with its distance and a directions link."""
    lat_span = radius_km / KM_PER_DEGREE
    lon_span = radius_km / (KM_PER_DEGREE * max(math.cos(math.radians(lat)), 0.01))

    def candidates():
        for place in places():
            if kind and place["kind"] != kind:
                continue
            if abs(place["lat"] - lat) > lat_span or abs(place["lon"] - lon) > lon_span:
                continue
            distance = distance_km(lat, lon, place["lat"], place["lon"])
            if distance <= radius_km:
                yield distance, place

    closest = heapq.nsmallest(limit, candidates(), key=lambda pair: pair[0])
    return [{**place, "distance_km": round(distance, 2), "maps_url": maps_url(place)} for distance, place in closest]
