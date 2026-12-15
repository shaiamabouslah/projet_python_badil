"""Download every pharmacy and parapharmacy in Tunisia from OpenStreetMap.

    python -m badil.crawl.pharmacies

Rewrites data/raw/pharmacies/osm.jsonl in one go; restart the server afterwards to load the new list.
"""
import json

import requests

from badil.crawl.http import USER_AGENT
from badil.paths import PHARMACIES_FILE
from badil.text import normalize

MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
QUERY = """
[out:json][timeout:180];
area["ISO3166-1"="TN"][admin_level=2]->.tn;
(
  nwr["amenity"="pharmacy"](area.tn);
  nwr["healthcare"="pharmacy"](area.tn);
  nwr["shop"="chemist"](area.tn);
  nwr["shop"]["name"~"para[- ]?pharm",i](area.tn);
);
out center tags;
"""
DEFAULT_NAMES = {"pharmacie": "Pharmacie", "parapharmacie": "Parapharmacie"}


def kind_of(tags: dict) -> str:
    names = normalize(" ".join(tags.get(key, "") for key in ("name", "name:fr", "name:en")))
    if "parapharm" in names or tags.get("shop") == "chemist":
        return "parapharmacie"
    return "pharmacie"


def address_of(tags: dict) -> str | None:
    street = " ".join(filter(None, [tags.get("addr:housenumber"), tags.get("addr:street")]))
    parts = [street, tags.get("addr:city")]
    return ", ".join(p for p in parts if p) or None


def parse(element: dict) -> dict | None:
    """Turn one Overpass element into a place record, or None when it has no position."""
    point = element if "lat" in element else element.get("center")
    if not point:
        return None
    tags = element.get("tags", {})
    kind = kind_of(tags)
    return {
        "id": f"osm:{element['type']}/{element['id']}",
        "kind": kind,
        "name": tags.get("name:fr") or tags.get("name") or DEFAULT_NAMES[kind],
        "name_ar": tags.get("name:ar"),
        "lat": round(point["lat"], 6),
        "lon": round(point["lon"], 6),
        "address": address_of(tags),
        "city": tags.get("addr:city"),
        "phone": tags.get("phone") or tags.get("contact:phone"),
        "opening_hours": tags.get("opening_hours"),
    }


def download() -> list[dict]:
    last_error = None
    for url in MIRRORS:
        try:
            response = requests.post(url, data={"data": QUERY}, headers={"User-Agent": USER_AGENT}, timeout=240)
            response.raise_for_status()
            return response.json()["elements"]
        except (requests.RequestException, ValueError, KeyError) as error:
            print(f"{url} failed: {error!r}, trying the next mirror")
            last_error = error
    raise RuntimeError("every Overpass mirror failed") from last_error


def save(places: list[dict]) -> None:
    PHARMACIES_FILE.parent.mkdir(parents=True, exist_ok=True)
    partial = PHARMACIES_FILE.with_suffix(".tmp")
    with partial.open("w", encoding="utf-8") as f:
        for place in places:
            f.write(json.dumps(place, ensure_ascii=False) + "\n")
    partial.replace(PHARMACIES_FILE)


def main() -> None:
    unique = {p["id"]: p for p in map(parse, download()) if p}
    places = sorted(unique.values(), key=lambda p: p["id"])
    save(places)
    counts = {kind: sum(p["kind"] == kind for p in places) for kind in DEFAULT_NAMES}
    print(f"saved {len(places)} places to {PHARMACIES_FILE}: {counts}")


if __name__ == "__main__":
    main()
