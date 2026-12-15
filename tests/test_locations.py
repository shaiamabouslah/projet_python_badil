from badil import locations
from badil.api import replies

PHARMACIES = {"fetched_at": "2026-12-14T22:00:00+00:00", "items": [
    {"id": "node/1", "name": "Pharmacie du Centre", "lat": 36.8790, "lon": 10.3270, "address": "rue X, La Marsa"},
    {"id": "node/2", "name": "Pharmacie Lointaine", "lat": 35.8256, "lon": 10.6084, "address": None},
]}
PLACES = [{"name": "La Marsa", "names": ["La Marsa", "المرسى"], "kind": "town", "lat": 36.8781, "lon": 10.3247,
           "keys": {"la marsa", "المرسى"}},
          {"name": "Sousse", "names": ["Sousse"], "kind": "city", "lat": 35.8256, "lon": 10.6084, "keys": {"sousse"}}]


def patch(monkeypatch):
    monkeypatch.setattr(locations, "pharmacies", lambda: PHARMACIES)
    monkeypatch.setattr(locations, "places", lambda: PLACES)


def test_nearest_by_place_and_position(monkeypatch):
    patch(monkeypatch)
    near_marsa = locations.nearest_pharmacies(place="une pharmacie à la marsa svp")
    assert near_marsa["status"] == "found" and near_marsa["origin"]["name"] == "La Marsa"
    assert [p["name"] for p in near_marsa["pharmacies"]] == ["Pharmacie du Centre"]
    assert near_marsa["pharmacies"][0]["url"].startswith("https://www.google.com/maps/dir/")
    by_position = locations.nearest_pharmacies(35.83, 10.61)
    assert by_position["pharmacies"][0]["name"] == "Pharmacie Lointaine"
    assert by_position["origin"] == {"kind": "position", "lat": 35.83, "lon": 10.61}


def test_position_is_rounded_and_missing_inputs_are_explained(monkeypatch):
    patch(monkeypatch)
    assert locations.nearest_pharmacies(36.123456, 10.654321)["origin"]["lat"] == 36.123
    assert locations.nearest_pharmacies()["status"] == "need_location"
    assert locations.nearest_pharmacies(place="Atlantis")["status"] == "unknown_place"
    assert locations.nearest_pharmacies(33.0, 8.0)["status"] == "none_near"


def test_pharmacy_reply_names_the_closest_and_the_coverage_limit(monkeypatch):
    patch(monkeypatch)
    text = replies.pharmacy_reply(locations.nearest_pharmacies(place="la marsa"))
    assert "Pharmacie du Centre" in text and "rue X, La Marsa" in text and "pharmacies de garde" in text
    assert "Partager ma position" in replies.pharmacy_reply(locations.nearest_pharmacies())
