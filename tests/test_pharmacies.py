import pytest
from django.test import Client

from badil import pharmacies
from badil.crawl.pharmacies import parse

TUNIS = (36.8065, 10.1815)
PLACES = (
    {"id": "osm:node/1", "kind": "pharmacie", "name": "Pharmacie du Centre", "lat": 36.8070, "lon": 10.1820},
    {"id": "osm:node/2", "kind": "parapharmacie", "name": "Para Lac", "lat": 36.8100, "lon": 10.1900},
    {"id": "osm:node/3", "kind": "pharmacie", "name": "Pharmacie Bab Saadoun", "lat": 36.8180, "lon": 10.1650},
    {"id": "osm:node/4", "kind": "pharmacie", "name": "Pharmacie de Sfax", "lat": 34.7400, "lon": 10.7600},
)


@pytest.fixture
def known_places(monkeypatch):
    monkeypatch.setattr(pharmacies, "places", lambda: PLACES)


def test_parse_reads_nodes_ways_and_parapharmacy_names():
    node = parse({"type": "node", "id": 7, "lat": 36.8, "lon": 10.18,
                  "tags": {"amenity": "pharmacy", "name": "Pharmacie Ennasr", "phone": "+216 71 000 000",
                           "addr:street": "Rue de Marseille", "addr:housenumber": "12", "addr:city": "Tunis"}})
    assert node["kind"] == "pharmacie" and node["phone"] == "+216 71 000 000"
    assert node["address"] == "12 Rue de Marseille, Tunis"
    way = parse({"type": "way", "id": 8, "center": {"lat": 35.82, "lon": 10.63},
                 "tags": {"amenity": "pharmacy", "name": "Parapharmacie Sahloul"}})
    assert way["kind"] == "parapharmacie" and way["id"] == "osm:way/8"
    assert parse({"type": "node", "id": 9, "tags": {"shop": "chemist"}}) is None
    assert parse({"type": "node", "id": 10, "lat": 36, "lon": 10, "tags": {"shop": "chemist"}})["name"] == "Parapharmacie"


def test_distance_is_close_to_the_real_tunis_sfax_distance():
    assert 230 < pharmacies.distance_km(*TUNIS, 34.74, 10.76) < 245


def test_nearest_sorts_by_distance_filters_kind_and_radius(known_places):
    found = pharmacies.nearest(*TUNIS)
    assert [p["name"] for p in found] == ["Pharmacie du Centre", "Para Lac", "Pharmacie Bab Saadoun"]
    assert found[0]["distance_km"] < found[1]["distance_km"] < found[2]["distance_km"]
    assert found[0]["maps_url"].endswith("destination=36.807,10.182")
    assert [p["name"] for p in pharmacies.nearest(*TUNIS, kind="parapharmacie")] == ["Para Lac"]
    assert len(pharmacies.nearest(*TUNIS, limit=1)) == 1
    assert len(pharmacies.nearest(*TUNIS, radius_km=300)) == 4


@pytest.fixture
def signed_in(db):
    client = Client()
    response = client.post("/auth/register", {"email": "amel@example.com", "name": "Amel", "password": "motdepasse1"},
                           content_type="application/json")
    return client, {"Authorization": f"Bearer {response.json()['token']}"}


def test_endpoint_returns_nearest_places(signed_in, known_places):
    client, headers = signed_in
    response = client.get("/pharmacies", {"lat": TUNIS[0], "lon": TUNIS[1], "kind": "pharmacie"}, headers=headers)
    assert response.status_code == 200
    assert [p["name"] for p in response.json()] == ["Pharmacie du Centre", "Pharmacie Bab Saadoun"]


def test_endpoint_checks_login_input_and_data(signed_in, monkeypatch):
    client, headers = signed_in
    assert client.get("/pharmacies", {"lat": 36.8, "lon": 10.1}).status_code == 401
    assert client.get("/pharmacies", {"lat": 120, "lon": 10.1}, headers=headers).status_code == 422
    assert client.get("/pharmacies", {"lat": 36.8, "lon": 10.1, "kind": "hopital"}, headers=headers).status_code == 422
    monkeypatch.setattr(pharmacies, "places", lambda: ())
    assert client.get("/pharmacies", {"lat": 36.8, "lon": 10.1}, headers=headers).status_code == 503
