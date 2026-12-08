import copy
import os
import time

import certifi

os.environ.setdefault("SSL_CERT_FILE", certifi.where())

from dotenv import load_dotenv
from neo4j import GraphDatabase

_driver = None


def get_driver():
    global _driver
    if _driver is None:
        load_dotenv()
        _driver = GraphDatabase.driver(
            os.environ["NEO4J_URI"],
            auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
        )
    return _driver


CACHE_SECONDS = 300
CANDIDATE_FIELDS = """.pct_code, .brand_name, .active_ingredient, .sub_class, .public_price, .reference_tariff,
                      .pack_amount, .prior_authorization, .dawi_checked_at, .stock_match"""
_bundles: dict[str, tuple[float, dict | None]] = {}


def load_bundle(pct_code: str) -> dict | None:
    query = f"""
    MATCH (m:Medicine {{pct_code: $pct_code}})
    OPTIONAL MATCH (m)-[:HAS_LEAFLET]->(l:Leaflet)
    OPTIONAL MATCH (m)-[s:SUBSTITUTE]->(c:Medicine)
    OPTIONAL MATCH (c)-[:HAS_LEAFLET]->(cl:Leaflet)
    WITH m, l, s, c, cl ORDER BY s.rank ASC
    RETURN m, l, [x IN collect({{
        candidate: c {{{CANDIDATE_FIELDS}, tier: s.tier, out_of_stock: s.out_of_stock, score: s.score,
                      equivalence: s.equivalence, price_ratio: s.price_ratio, price_basis: s.price_basis,
                      safety_flags: s.safety_flags}},
        leaflet: cl {{.key, .official_updated_at, .crawled_at}}
    }}) WHERE x.candidate IS NOT NULL] AS candidates
    """
    with get_driver().session() as session:
        record = session.run(query, pct_code=pct_code).single()
    if record is None:
        return None
    medicine = dict(record["m"])
    medicine["leaflet"] = dict(record["l"]) if record["l"] else None
    candidates = [{**x["candidate"], "leaflet": x["leaflet"]} for x in record["candidates"]]
    return {"medicine": medicine, "candidates": candidates}


def get_bundle(pct_code: str) -> dict | None:
    cached = _bundles.get(pct_code)
    if cached is None or time.monotonic() - cached[0] > CACHE_SECONDS:
        cached = (time.monotonic(), load_bundle(pct_code))
        _bundles[pct_code] = cached
    return cached[1]


def clear_cache() -> None:
    _bundles.clear()


def get_medicine(pct_code: str) -> dict | None:
    bundle = get_bundle(pct_code)
    return copy.deepcopy(bundle["medicine"]) if bundle else None


def get_substitutes(pct_code: str) -> list[dict]:
    bundle = get_bundle(pct_code)
    return copy.deepcopy(bundle["candidates"]) if bundle else []


def get_medicines(pct_codes: list[str]) -> dict[str, dict]:
    query = """
    MATCH (m:Medicine) WHERE m.pct_code IN $codes
    OPTIONAL MATCH (m)-[:HAS_LEAFLET]->(l:Leaflet)
    RETURN m, l {.key, .official_updated_at, .crawled_at} AS leaflet
    """
    with get_driver().session() as session:
        medicines = {}
        for record in session.run(query, codes=pct_codes):
            medicine = dict(record["m"])
            medicine["leaflet"] = record["leaflet"]
            medicines[medicine["pct_code"]] = medicine
        return medicines


def get_leaflets(keys: list[str]) -> dict[str, dict]:
    query = "MATCH (l:Leaflet) WHERE l.key IN $keys RETURN l"
    with get_driver().session() as session:
        return {record["l"]["key"]: dict(record["l"]) for record in session.run(query, keys=keys)}
