import json
import re
from collections import defaultdict

import pandas as pd

from badil.crawl.bdpm import medicine_leaflet_key
from badil.crawl.dawi import latest_stock
from badil.crawl.dose import extract_dose
from badil.jsonl import read_jsonl
from badil.labels import dose_in, dose_key, form_of, tidy_dose
from badil.linking.dawi_match import MATCHES_FILE as DAWI_MATCHES_FILE
from badil.paths import CNAM_FILE, LEAFLETS_FILE, MEDICINES_FILE, MEDTN_FILE, SUBSTITUTES_FILE
from badil.safety.rules import allows_direct_swap, safety_flags
from badil.scorer.apply import route_of, score_pairs
from badil.scorer.features import (
    DOSE_TOLERANCE,
    STRENGTH_RE,
    clean_numbers,
    form_profile,
    pack_quantity,
    parse_doses,
    same_strength,
    strength_numbers,
)

TIER_GREEN = "green"
TIER_YELLOW = "yellow"
TIER_ORANGE = "orange"
TIER_RANK = {TIER_GREEN: 0, TIER_YELLOW: 1, TIER_ORANGE: 2}
ORANGE_CAP = 10
STRENGTH_UNITS = {"gr": "g", "mcg": "ug", "microgramme": "ug", "microgrammes": "ug", "ui": "UI", "pour cent": "%"}
ORAL_FLUIDS = {"oral_liquid", "oral_powder"}


def by_pct_code(path) -> dict[str, dict]:
    return {record["pct_code"]: record for record in read_jsonl(path)}


def to_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def load_leaflets() -> tuple[dict[str, dict], dict[tuple, list[dict]]]:
    by_key, by_group = {}, defaultdict(list)
    for record in read_jsonl(LEAFLETS_FILE):
        by_key[record["key"]] = record
        by_group[(record["active_ingredient"], record.get("route"))].append(record)
    return by_key, by_group


def strength_key(dose: str | None) -> str | None:
    return dose_key(tidy_dose(dose.split("/")[0])) if dose else None


def name_strength(name: str) -> str | None:
    for match in STRENGTH_RE.finditer(clean_numbers(name)):
        if float(match.group(1)) > 0:
            strength = match.group(1) + STRENGTH_UNITS.get(match.group(2), match.group(2))
            return strength if strength_key(strength) == strength_key(dose_in(name)) else None
    return None


def close(a: float, b: float) -> bool:
    return abs(a - b) <= DOSE_TOLERANCE * max(a, b)


SCHEDULES = {"a": "list_1", "c": "list_2", "b": "narcotic"}


def strengths_conflict(name: str, dosage: str | None) -> bool:
    medtn, named = parse_doses(dosage), parse_doses(name)
    if not medtn or not named:
        return False
    values = [medtn[0][1], *strength_numbers(dosage)[:1]]
    candidates = [v for _, v in named] + strength_numbers(name)
    return not any(close(v, c) for v in values for c in candidates)


def form_family(category: str) -> str:
    return "oral_fluid" if category in ORAL_FLUIDS else category


def forms_conflict(name: str, medtn_form: str | None) -> bool:
    labels = form_of(name), form_of(medtn_form or "")
    if None in labels or labels[0] == labels[1]:
        return False
    a, b = form_profile(name, name), form_profile(medtn_form, name)
    category = "other" not in (a["category"], b["category"]) and form_family(a["category"]) != form_family(b["category"])
    subtype = "none" not in (a["subtype"], b["subtype"]) and a["subtype"] != b["subtype"]
    return category or subtype


def prescription_of(schedule: str | None) -> str | None:
    key = " ".join((schedule or "").lower().split())
    if key in ("non tableau", "aucun tableau"):
        return "none"
    return SCHEDULES.get(key)


def same_presentation(name: str, medtn_record: dict) -> bool:
    return bool(medtn_record) and not strengths_conflict(name, medtn_record.get("dosage")) \
        and not forms_conflict(name, medtn_record.get("form"))


def dose_and_form(name: str, medtn_record: dict, same: bool) -> tuple[str | None, str | None]:
    dose = None
    if same or not medtn_record:
        dosage = (medtn_record.get("dosage") if same else None) or extract_dose(name)
        dose = extract_dose(dosage) if dosage else None
    strength = name_strength(name)
    if strength and strength_key(dose) != strength_key(strength):
        dose = strength
    medtn_form = medtn_record.get("form")
    if same and medtn_form:
        return dose, medtn_form
    return dose, form_of(name) or (None if forms_conflict(name, medtn_form) else medtn_form)


def leaflet_fits(name: str, denomination: str) -> bool:
    strength = name_strength(name)
    if strength is None:
        return True
    target = parse_doses(strength)
    if not target or float(re.match(r"[\d.]+", strength).group()) in strength_numbers(denomination):
        return True
    kind, value = target[0]
    return any(k == kind and close(v, value) for k, v in parse_doses(denomination))


def link_leaflet(medicine: dict, by_key: dict[str, dict], by_group: dict[tuple, list[dict]]) -> str | None:
    key = medicine_leaflet_key(medicine)
    candidates = [by_key[key]] if key in by_key else []
    if name_strength(medicine["brand_name"]):
        candidates += by_group.get((medicine["active_ingredient"], route_of(medicine)), [])
    fitting = (c for c in candidates if leaflet_fits(medicine["brand_name"], c.get("denomination") or ""))
    return next((c["key"] for c in fitting), None)


def build_medicines() -> list[dict]:
    cnam = pd.read_csv(CNAM_FILE, dtype={"pct_code": str})
    medtn = by_pct_code(MEDTN_FILE)
    dawi_matches = by_pct_code(DAWI_MATCHES_FILE)
    stock = latest_stock()
    leaflets_by_key, leaflets_by_group = load_leaflets()

    medicines = []
    for row in cnam.to_dict("records"):
        pct_code = row["pct_code"]
        medtn_record = medtn.get(pct_code, {})
        match = dawi_matches.get(pct_code, {})
        stock_match = match.get("status") if match.get("status") in ("verified", "other_pack") else None
        dawi_record = stock.get(match.get("dawi_id"), {}) if stock_match else {}
        same = same_presentation(row["brand_name"], medtn_record)
        presentation = medtn_record if same else {}
        dose, form = dose_and_form(row["brand_name"], medtn_record, same)
        pack_unit, pack_amount = pack_quantity(row["brand_name"]) or (None, None)
        medicines.append({
            "pct_code": pct_code,
            "brand_name": row["brand_name"],
            "active_ingredient": row["active_ingredient"],
            "category": row["category"],
            "prior_authorization": row["prior_authorization"],
            "public_price": to_float(row["public_price"]),
            "reference_tariff": to_float(row["reference_tariff"]),
            "pack_unit": pack_unit,
            "pack_amount": pack_amount,
            "dose": dose,
            "form": form,
            "laboratory": presentation.get("laboratory"),
            "therapeutic_class": medtn_record.get("therapeutic_class"),
            "sub_class": medtn_record.get("sub_class"),
            "indication": presentation.get("indication"),
            "medtn_url": medtn_record.get("source_url"),
            "medtn_checked_at": medtn_record.get("crawled_at"),
            "medtn_same_presentation": same if medtn_record else None,
            "prescription": prescription_of(medtn_record.get("schedule")),
            "dawi_price": to_float(dawi_record.get("price")),
            "dawi_checked_at": dawi_record.get("checked_at"),
            "dawi_designation": match.get("designation") if stock_match else None,
            "stock_match": stock_match,
            "out_of_stock": dawi_record.get("out_of_stock"),
        })
    for medicine in medicines:
        medicine["leaflet_key"] = link_leaflet(medicine, leaflets_by_key, leaflets_by_group)
        medicine["has_safety_data"] = medicine["leaflet_key"] is not None
        medicine["safety_flags"] = safety_flags(medicine["active_ingredient"], route_of(medicine))
    return medicines


def price_comparison(source: dict, candidate: dict) -> tuple[float | None, str | None]:
    old, new = source["public_price"], candidate["public_price"]
    if not old or not new:
        return None, None
    same_unit = source["pack_unit"] is not None and source["pack_unit"] == candidate["pack_unit"]
    if same_unit and source["pack_amount"] and candidate["pack_amount"]:
        return round((new / candidate["pack_amount"]) / (old / source["pack_amount"]), 4), "unit"
    return round(new / old, 4), "box"


def rank_key(candidate: dict) -> tuple:
    out_of_stock = candidate["out_of_stock"]
    ratio = candidate["price_ratio"] if candidate["price_ratio"] is not None else float("inf")
    score = 0 if candidate["tier"] == TIER_GREEN else -(candidate["score"] or 0)
    return (TIER_RANK[candidate["tier"]], out_of_stock is True, out_of_stock is None, score, ratio)


def routes_conflict(a: str | None, b: str | None) -> bool:
    return a is not None and b is not None and a != b


def collect_candidates(medicines: list[dict]) -> dict[str, list[dict]]:
    by_ingredient = defaultdict(list)
    by_sub_class = defaultdict(list)
    routes = {m["pct_code"]: route_of(m) for m in medicines}
    flags = {m["pct_code"]: safety_flags(m["active_ingredient"], routes[m["pct_code"]]) for m in medicines}
    for medicine in medicines:
        by_ingredient[medicine["active_ingredient"]].append(medicine)
        if medicine["sub_class"]:
            by_sub_class[medicine["sub_class"]].append(medicine)

    collected = {}
    for source in medicines:
        pool = by_ingredient[source["active_ingredient"]] + by_sub_class.get(source["sub_class"], [])
        seen = set()
        candidates = []
        for candidate in pool:
            code = candidate["pct_code"]
            if code == source["pct_code"] or code in seen:
                continue
            seen.add(code)
            if routes_conflict(routes[source["pct_code"]], routes[code]):
                continue
            same_ingredient = candidate["active_ingredient"] == source["active_ingredient"]
            ratio, basis = price_comparison(source, candidate)
            candidates.append({
                "pct_code": code,
                "brand_name": candidate["brand_name"],
                "tier": None if same_ingredient else TIER_ORANGE,
                "score": None,
                "equivalence": None,
                "out_of_stock": candidate["out_of_stock"],
                "public_price": candidate["public_price"],
                "price_ratio": ratio,
                "price_basis": basis,
                "laboratory": candidate["laboratory"],
                "safety_flags": flags[code],
            })
        collected[source["pct_code"]] = candidates
    return collected


def assign_equivalence(medicines: list[dict], collected: dict[str, list[dict]]) -> None:
    by_code = {m["pct_code"]: m for m in medicines}
    slots = [(source, c) for source, candidates in collected.items() for c in candidates if c["tier"] is None]
    results = score_pairs(by_code, [(source, c["pct_code"]) for source, c in slots])
    for (source, candidate), (score, decision) in zip(slots, results):
        candidate["score"] = score
        candidate["equivalence"] = decision
        direct = (decision == "equivalent" and allows_direct_swap(candidate["safety_flags"])
                  and same_strength(by_code[source]["brand_name"], candidate["brand_name"]))
        candidate["tier"] = TIER_GREEN if direct else TIER_YELLOW


def build_substitutes(medicines: list[dict]) -> dict[str, list[dict]]:
    collected = collect_candidates(medicines)
    assign_equivalence(medicines, collected)
    substitutes = {}
    for source_code, candidates in collected.items():
        candidates.sort(key=rank_key)
        non_orange = [c for c in candidates if c["tier"] != TIER_ORANGE]
        orange = [c for c in candidates if c["tier"] == TIER_ORANGE][:ORANGE_CAP]
        ranked = non_orange + orange
        for rank, candidate in enumerate(ranked):
            candidate["rank"] = rank
        substitutes[source_code] = ranked
    return substitutes


def save_jsonl(path, records) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def run() -> None:
    medicines = build_medicines()
    substitutes = build_substitutes(medicines)
    save_jsonl(MEDICINES_FILE, medicines)
    save_jsonl(SUBSTITUTES_FILE, (
        {"pct_code": pct_code, "substitutes": candidates}
        for pct_code, candidates in substitutes.items()
    ))
    with_candidates = sum(1 for c in substitutes.values() if c)
    print(f"{len(medicines)} medicines, {with_candidates} with at least one substitute candidate")


if __name__ == "__main__":
    run()
