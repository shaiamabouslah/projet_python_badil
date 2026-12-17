import json
import re
from datetime import date
from functools import lru_cache

from badil import pharmacies
from badil.paths import PHARMACIES_FILE, PLACES_FILE
from badil.text import normalize

NEAR_KM = 15.0
LIMIT = 5
STORED_DECIMALS = 3
PLACE_RANK = {"city": 0, "town": 1, "suburb": 2, "village": 3}
COVERAGE_NOTE = ("Liste issue d'OpenStreetMap : environ {count} {kind}s en Tunisie y sont enregistrées, pas toutes. "
                 "Une adresse plus proche peut exister, et les pharmacies de garde n'y figurent pas.")
OSM_URL = "https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=18/{lat}/{lon}"
PARAPHARMACY_WORDS = ("parapharm", "بارافارم", "para pharm")


def stores(kind: pharmacies.Kind) -> list[dict]:
    return [p for p in pharmacies.places() if p["kind"] == kind]


def data_date() -> str:
    return date.fromtimestamp(PHARMACIES_FILE.stat().st_mtime).isoformat()


@lru_cache(maxsize=1)
def places() -> list[dict]:
    rows = json.loads(PLACES_FILE.read_text(encoding="utf-8"))["items"]
    return [{**row, "keys": {normalize(n) for n in row["names"]}} for row in rows]


def kind_asked(text: str | None) -> pharmacies.Kind:
    plain = normalize(text or "")
    return "parapharmacie" if any(word in plain for word in PARAPHARMACY_WORDS) else "pharmacie"


def find_place(text: str | None) -> dict | None:
    wanted = normalize(text or "")
    if not wanted:
        return None
    matches = [p for p in places() if any(re.search(rf"(?<!\w){re.escape(k)}(?!\w)", wanted) for k in p["keys"] if k)]
    if not matches:
        return None
    return min(matches, key=lambda p: (-max(len(k) for k in p["keys"] if k in wanted), PLACE_RANK.get(p["kind"], 9)))


def card(store: dict, lat: float, lon: float) -> dict:
    return {"name": store["name"], "name_ar": store.get("name_ar"), "address": store.get("address"),
            "phone": store.get("phone"), "opening_hours": store.get("opening_hours"),
            "distance_km": round(pharmacies.distance_km(lat, lon, store["lat"], store["lon"]), 1),
            "url": pharmacies.maps_url(store), "map_url": OSM_URL.format(lat=store["lat"], lon=store["lon"])}


def nearest_pharmacies(lat: float | None = None, lon: float | None = None, place: str | None = None,
                       limit: int = LIMIT, kind: pharmacies.Kind = "pharmacie") -> dict:
    items = stores(kind)
    context = {"kind": kind, "note": COVERAGE_NOTE.format(count=round(len(items), -1), kind=kind), "citations": [{
        "source": "OpenStreetMap", "date": data_date(), "label": f"{kind}s",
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
    if not items:
        return {"status": "none_near", "origin": origin, "closest": None, "near_km": NEAR_KM, **context}
    ranked = sorted((card(p, origin["lat"], origin["lon"]) for p in items), key=lambda c: c["distance_km"])
    near = [c for c in ranked if c["distance_km"] <= NEAR_KM][:limit]
    if not near:
        return {"status": "none_near", "origin": origin, "closest": ranked[0], "near_km": NEAR_KM, **context}
    return {"status": "found", "origin": origin, "pharmacies": near, **context}
