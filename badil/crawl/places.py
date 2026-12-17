"""Download the names and positions of Tunisian cities, towns and neighbourhoods from OpenStreetMap.

    python -m badil.crawl.places

They let the chat find the pharmacies near a place the user names ("une pharmacie à la Marsa").
"""
import json
import sys
from datetime import UTC, datetime

import requests

from badil.paths import PLACES_FILE

OVERPASS_URLS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
                 "https://maps.mail.ru/osm/tools/overpass/api/interpreter")
AREA = "area(id:3600192757)->.tn;"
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


def place(element: dict) -> dict:
    tags = element.get("tags", {})
    names = {tags.get(key) for key in ("name", "name:fr", "name:ar", "name:en") if tags.get(key)}
    return {"name": tags.get("name:fr") or tags.get("name"), "names": sorted(names), "kind": tags.get("place"),
            "lat": element["lat"], "lon": element["lon"], "population": tags.get("population")}


def save(path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"source": "OpenStreetMap (© contributeurs OpenStreetMap, licence ODbL)",
               "fetched_at": datetime.now(UTC).isoformat(), "items": rows}
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def run() -> None:
    places = [place(e) for e in overpass(PLACE_QUERY) if e.get("tags", {}).get("name")]
    save(PLACES_FILE, places)
    print(f"lieux : {len(places)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    run()
