from badil import service

CATALOG = {
    "a": {"name": "Cytol clean gel nettoyant purifiant", "url": "a", "price": 25.0, "in_stock": True,
          "categories": ["Visage", "Peaux mixtes, Grasses, Acné et imperfections"], "crawled_at": "2026-11-21T00:00"},
    "b": {"name": "BIOBALANCE Acnevit serum anti-acne", "url": "b", "price": 30.0, "in_stock": True,
          "categories": ["Visage", "Acné"], "crawled_at": "2026-11-21T00:00"},
    "c": {"name": "Gel nettoyant peaux sèches", "url": "c", "price": 12.0, "in_stock": True,
          "categories": ["Visage", "Peaux sèches"], "crawled_at": "2026-11-21T00:00"},
    "d": {"name": "Eucerin gel nettoyant anti-imperfections", "url": "d", "price": 60.0, "in_stock": True,
          "categories": ["Visage"], "crawled_at": "2026-11-21T00:00"},
}


def test_find_products_filters_type_condition_and_budget(monkeypatch):
    monkeypatch.setattr(service, "parapharmacy_products", lambda: CATALOG)
    result = service.find_products("gel nettoyant", "acné, peau grasse, imperfections", 45)
    assert result["status"] == "found"
    assert [p["url"] for p in result["products"]] == ["a"]


def test_find_products_over_budget_returns_cheapest(monkeypatch):
    monkeypatch.setattr(service, "parapharmacy_products", lambda: CATALOG)
    result = service.find_products("gel nettoyant", "acné", 10)
    assert result["status"] == "over_budget" and result["cheapest"]["url"] == "a"
