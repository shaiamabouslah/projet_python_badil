import json
import sys
from datetime import UTC, datetime

import requests

from badil.paths import DATA

OSM_DIR = DATA / "raw" / "osm"
PHARMACIES_FILE = OSM_DIR / "pharmacies.json"
PLACES_FILE = OSM_DIR / "places.json"
OVERPASS_URLS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
                 "https://maps.mail.ru/osm/tools/overpass/api/interpreter")
AREA = "area(id:3600192757)->.tn;"
PHARMACY_QUERY = f'[out:json][timeout:180];{AREA}(nwr["amenity"="pharmacy"](area.tn););out center tags;'
PLACE_QUERY = f'[out:json][timeout:180];{AREA}(node["place"~"^(city|town|suburb|village)$"](area.tn););out;'
USER_AGENT = "badil-course-project/1.0"


def overpass(query: str) -> list[dict]:
    error = None
    for url in OVERPASS_URLS:
        try:
            response = requests.post(url, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=240)
            response.raise_for_status()
            return response.json()["elements"]
        except requests.exceptions.RequestException as failure:
            error = failure
            print(f"{url} indisponible ({failure.__class__.__name__}), essai suivant", flush=True)
    raise error


def position(element: dict) -> tuple[float, float] | None:
    if "lat" in element:
        return element["lat"], element["lon"]
    center = element.get("center")
    return (center["lat"], center["lon"]) if center else None


def address(tags: dict) -> str | None:
    street = " ".join(filter(None, [tags.get("addr:housenumber"), tags.get("addr:street")]))
    parts = [street, tags.get("addr:city") or tags.get("addr:suburb")]
    return ", ".join(p for p in parts if p) or None


def pharmacy(element: dict) -> dict | None:
    where = position(element)
    if where is None:
        return None
    tags = element.get("tags", {})
    return {"id": f"{element['type']}/{element['id']}", "name": tags.get("name:fr") or tags.get("name") or "Pharmacie",
            "name_ar": tags.get("name:ar"), "lat": where[0], "lon": where[1], "address": address(tags),
            "phone": tags.get("phone") or tags.get("contact:phone"), "opening_hours": tags.get("opening_hours")}


def place(element: dict) -> dict:
    tags = element.get("tags", {})
    names = {tags.get(key) for key in ("name", "name:fr", "name:ar", "name:en") if tags.get(key)}
    return {"name": tags.get("name:fr") or tags.get("name"), "names": sorted(names), "kind": tags.get("place"),
            "lat": element["lat"], "lon": element["lon"], "population": tags.get("population")}


def save(path, rows: list[dict]) -> None:
    OSM_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"source": "OpenStreetMap (© contributeurs OpenStreetMap, licence ODbL)",
               "fetched_at": datetime.now(UTC).isoformat(), "items": rows}
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def run() -> None:
    pharmacies = [p for p in map(pharmacy, overpass(PHARMACY_QUERY)) if p]
    save(PHARMACIES_FILE, pharmacies)
    places = [place(e) for e in overpass(PLACE_QUERY) if e.get("tags", {}).get("name")]
    save(PLACES_FILE, places)
    print(f"pharmacies : {len(pharmacies)}, lieux : {len(places)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run()
