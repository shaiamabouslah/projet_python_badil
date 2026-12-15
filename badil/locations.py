import json
import math
import re
from functools import lru_cache

from badil.crawl.osm import PHARMACIES_FILE, PLACES_FILE
from badil.text import normalize

EARTH_KM = 6371.0
NEAR_KM = 15.0
LIMIT = 5
STORED_DECIMALS = 3
PLACE_RANK = {"city": 0, "town": 1, "suburb": 2, "village": 3}
COVERAGE_NOTE = ("Liste issue d'OpenStreetMap : environ 800 pharmacies en Tunisie y sont enregistrées, pas toutes. "
                 "Une pharmacie plus proche peut exister, et les pharmacies de garde n'y figurent pas.")
DIRECTIONS_URL = "https://www.google.com/maps/dir/?api=1&destination={lat},{lon}"
OSM_URL = "https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=18/{lat}/{lon}"


@lru_cache(maxsize=1)
def pharmacies() -> dict:
    return json.loads(PHARMACIES_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def places() -> list[dict]:
    rows = json.loads(PLACES_FILE.read_text(encoding="utf-8"))["items"]
    return [{**row, "keys": {normalize(n) for n in row["names"]}} for row in rows]


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(h))


def find_place(text: str | None) -> dict | None:
    wanted = normalize(text or "")
    if not wanted:
        return None
    matches = [p for p in places() if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", wanted) for k in p["keys"] if k)]
    if not matches:
        return None
    return min(matches, key=lambda p: (-max(len(k) for k in p["keys"] if k in wanted), PLACE_RANK.get(p["kind"], 9)))


def card(pharmacy: dict, lat: float, lon: float) -> dict:
    return {"name": pharmacy["name"], "name_ar": pharmacy.get("name_ar"), "address": pharmacy.get("address"),
            "phone": pharmacy.get("phone"), "opening_hours": pharmacy.get("opening_hours"),
            "distance_km": round(distance_km(lat, lon, pharmacy["lat"], pharmacy["lon"]), 1),
            "url": DIRECTIONS_URL.format(lat=pharmacy["lat"], lon=pharmacy["lon"]),
            "map_url": OSM_URL.format(lat=pharmacy["lat"], lon=pharmacy["lon"])}


def nearest_pharmacies(lat: float | None = None, lon: float | None = None, place: str | None = None,
                       limit: int = LIMIT) -> dict:
    data = pharmacies()
    context = {"note": COVERAGE_NOTE, "citations": [{
        "source": "OpenStreetMap", "date": data["fetched_at"][:10], "label": "pharmacies",
        "note": "© contributeurs OpenStreetMap, licence ODbL", "url": "https://www.openstreetmap.org"}]}
    if lat is not None and lon is not None:
        origin = {"kind": "position", "lat": round(lat, STORED_DECIMALS), "lon": round(lon, STORED_DECIMALS)}
    elif place:
        found = find_place(place)
        if found is None:
            return {"status": "unknown_place", "place": place, **context}
        origin = {"kind": "place", "name": found["name"], "lat": found["lat"], "lon": found["lon"]}
    else:
        return {"status": "need_location", **context}
    ranked = sorted((card(p, origin["lat"], origin["lon"]) for p in data["items"]), key=lambda c: c["distance_km"])
    near = [c for c in ranked if c["distance_km"] <= NEAR_KM][:limit]
    if not near:
        return {"status": "none_near", "origin": origin, "closest": ranked[0], "near_km": NEAR_KM, **context}
    return {"status": "found", "origin": origin, "pharmacies": near, **context}
