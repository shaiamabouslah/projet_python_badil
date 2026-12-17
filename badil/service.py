import math
import re
from functools import lru_cache
from typing import Literal

from badil import locations, schedule
from badil.embedding.model import embed
from badil.graph.query import get_driver, get_medicine, get_medicines, get_substitutes
from badil.jsonl import read_jsonl
from badil.labels import dose_in, dose_key, form_of, short_name
from badil.paths import PARAPHARMACY_FILE
from badil.retrieval.names import brand_word, other_presentations, resolve
from badil.retrieval.names import get_index as get_name_index
from badil.retrieval.passages import (
    digestive,
    get_indication_index,
    get_parapharmacy_index,
    search_indications,
    search_leaflet,
    search_parapharmacy,
    stem,
    stems,
    tokenize,
)
from badil.safety.allergies import families_in
from badil.safety.patient import PatientProfile
from badil.text import normalize
from badil.tribunal.graph import build_citations, price_change, short_date, stock_label
from badil.tribunal.graph import run as run_tribunal

Section = Literal["posology", "contraindications", "warnings", "interactions", "pregnancy", "side_effects", "overdose"]

SECTION_LABELS = {
    "posology": "Posologie et mode d'administration",
    "contraindications": "Contre-indications",
    "warnings": "Mises en garde et précautions d'emploi",
    "interactions": "Interactions avec d'autres médicaments",
    "pregnancy": "Fertilité, grossesse et allaitement",
    "side_effects": "Effets indésirables",
    "overdose": "Surdosage",
}
LEAFLET_SCOPE = (
    "Notice officielle française (BDPM) pour le même principe actif et le même dosage ; "
    "vérifiez la notice de la boîte vendue en Tunisie."
)
QUESTION_STEMS = stems(
    "peut peux puis peuvent pourrais faut dois doit devrais quoi comment combien quand pendant avant apres avec sans "
    "cela ceci etre avoir prise prises pris donner utiliser normal risque risques probleme dangereux grave "
    "dose doses meme temps trop personne personnes precaution precautions adapter maladie compatible "
    "interaction interactions associer association melanger"
)
NOT_MENTIONED_NOTE = (
    "La notice ne parle pas directement de votre question ({words}). Les passages ci-dessous sont les plus proches ; "
    "demandez conseil à votre pharmacien."
)
DISCLAIMER = "Information issue de sources officielles, ne remplace pas l'avis d'un médecin ou d'un pharmacien."
REFERENCE_NOTE = (
    "Tarif de référence CNAM : base sur laquelle la CNAM calcule son remboursement. L'écart au-dessus de ce tarif "
    "reste en principe à la charge du patient ; le montant exact dépend de votre filière de soins, à confirmer "
    "auprès de la CNAM."
)
SYMPTOM_POOL = 15
HARD_ON_STOMACH = {"nsaids", "aspirin"}
CONTROLLED_RE = re.compile(r"azepam|[^t]azolam|chlordiazepox|clorazep|clobazam|zolpidem|zopiclon|tramadol|morphin|"
                           r"oxycodon|fentanyl|buprenorph|methadon|tapentadol|nefopam")
HORMONE_RE = re.compile(r"progesteron|dydrogesteron|estradiol|promegeston|nomegestrol|chlormadinon|medroxyprogest|"
                        r"testosteron|cyproteron|levothyrox|liothyron")
BACKGROUND_RE = re.compile(r"traitement de fond|prophyla|preventi|prevenir", re.I)
PREVENTION_RE = re.compile(r"\bfond\b|preven|eviter les crises|prophyla", re.I)
DOCTOR_CLASSES = ("INFECTIOLOGIE", "ANTIINFECTIEUX GENERAUX A USAGE SYSTEMIQUE")
PARAPHARMACY_LIMIT = 3
PRODUCT_LIMIT = 6
PRODUCT_STOP_WORDS = set(["pour", "les", "des", "une", "avec", "sans", "peau", "peaux", "visage", "corps", "produit", "produits", "creme", "cremes", "et", "de", "la", "le", "du", "au", "aux", "en", "sur", "tres", "plus"])
CHILD_FORMS = {"sirop", "sachet", "suppositoire", "suspension buvable", "solution buvable", "gouttes", "poudre"}
CHILD_RE = re.compile(r"\b(enf|nour|ped|pédia|bb|bébé)", re.I)
RANGE_LIMIT = 12
PARAPHARMACY_NOTE = (
    "Produits de parapharmacie et compléments alimentaires : description fournie par le vendeur (tunisiepara.com), "
    "non vérifiée par une autorité de santé. Demandez conseil au pharmacien, surtout en cas de grossesse, "
    "d'allaitement, chez l'enfant ou avec un traitement en cours."
)


def warm_up() -> None:
    get_driver().verify_connectivity()
    get_name_index()
    get_indication_index()
    get_parapharmacy_index()
    embed(["warm up"])


@lru_cache(maxsize=1)
def parapharmacy_products() -> dict[str, dict]:
    return {p["url"]: p for p in read_jsonl(PARAPHARMACY_FILE)}


def parapharmacy_card(product: dict, matched: str) -> dict:
    sections = product.get("sections") or {}
    return {
        "name": product["name"],
        "price_dt": product.get("price"),
        "availability": f"{'en stock' if product.get('in_stock') else 'en rupture'} sur tunisiepara.com, "
                        f"vérifié le {short_date(product.get('crawled_at'))}",
        "in_stock": product.get("in_stock"),
        "matched_text": matched,
        "usage": sections.get("usage"),
        "precautions": sections.get("precautions"),
        "url": product["url"],
    }


def parapharmacy_for(question: str, limit: int = PARAPHARMACY_LIMIT, max_price: float | None = None) -> list[dict]:
    products = parapharmacy_products()
    cards, seen = [], set()
    for passage in search_parapharmacy(question)["results"]:
        for source in passage["sources"]:
            product = products.get(source["url"])
            if product and max_price is not None and (product.get("price") is None or product["price"] > max_price):
                continue
            if product and source["url"] not in seen:
                seen.add(source["url"])
                cards.append(parapharmacy_card(product, passage["text"]))
    cards.sort(key=lambda c: not c["in_stock"])
    return cards[:limit]


def search_terms(text: str | None) -> list[str]:
    words = re.findall(r"[a-z]+", normalize(text or ""))
    return sorted({stem(w) for w in words if len(w) >= 3 and w not in PRODUCT_STOP_WORDS})


def mentions(text: str, term: str) -> bool:
    return re.search(rf"(?:\b|anti-?){re.escape(term)}", text) is not None


def catalog_text(product: dict) -> str:
    return normalize(" ".join([product["name"], *(product.get("categories") or []), *(product.get("breadcrumb") or [])]))


def find_products(product_type: str, condition: str | None = None, max_price: float | None = None,
                  limit: int = PRODUCT_LIMIT) -> dict:
    wanted, need = search_terms(product_type), search_terms(condition)
    catalog = [(p, catalog_text(p), normalize((p.get("sections") or {}).get("description") or "")) for p in
               parapharmacy_products().values()]
    typed = [(p, text, about) for p, text, about in catalog if wanted and all(mentions(text, t) for t in wanted)]
    fit = {p["url"]: sum(mentions(text, t) or mentions(about, t) for t in need) for p, text, about in typed}
    matching = [p for p, _, _ in typed if fit[p["url"]] or not need]
    ranked = sorted(matching, key=lambda p: (-fit[p["url"]], not p.get("in_stock"),
                                             p.get("price") if p.get("price") is not None else math.inf))
    affordable = [p for p in ranked if max_price is None or (p.get("price") is not None and p["price"] <= max_price)]
    in_stock = [p for p in affordable if p.get("in_stock")]
    chosen = (in_stock + [p for p in affordable if not p.get("in_stock")])[:limit]
    dates = sorted(p.get("crawled_at") or "" for p in chosen or matching)
    context = {"product": product_type, "condition": condition, "max_price": max_price, "total": len(affordable),
               "type_found": bool(typed), "note": PARAPHARMACY_NOTE,
               "citations": [{"source": "tunisiepara.com", "date": short_date(dates[-1]) if dates else None,
                              "note": "prix et disponibilité des produits", "url": "https://tunisiepara.com"}]}
    if chosen:
        return {"status": "found", **context, "products": [parapharmacy_card(p, "") for p in chosen]}
    if matching:
        cheapest = min((p for p in matching if p.get("price") is not None), key=lambda p: p["price"], default=None)
        return {"status": "over_budget", **context, "cheapest": parapharmacy_card(cheapest, "") if cheapest else None}
    return {"status": "not_found", **context}


def unresolved(query: str, resolution: dict) -> dict:
    if resolution["status"] == "uncertain":
        return {"status": "did_you_mean", "query": query, "suggestions": resolution["suggestions"]}
    return {"status": "not_found", "query": query}


def resolve_medicine(query: str, with_leaflet: bool = False) -> tuple[dict | None, dict | None]:
    resolution = resolve(query)
    if resolution["match"] is None:
        return None, unresolved(query, resolution)
    medicine = get_medicine(resolution["match"]["pct_code"])
    if medicine is None:
        return None, {"status": "not_found", "query": query}
    if not with_leaflet and medicine.get("leaflet"):
        leaflet = medicine["leaflet"]
        medicine["leaflet"] = {k: leaflet.get(k) for k in ("key", "official_updated_at", "crawled_at")}
    return medicine, None


def medtn_citation(medicine: dict) -> dict:
    return {"source": "med.tn", "date": short_date(medicine.get("medtn_checked_at")),
            "note": f"indication de {medicine['brand_name']}", "label": short_name(medicine["brand_name"]),
            "url": medicine.get("medtn_url")}


def above_reference(record: dict) -> float | None:
    price, tariff = record.get("public_price"), record.get("reference_tariff")
    if price is None or tariff is None:
        return None
    return round(max(price - tariff, 0.0), 3)


def medicine_card(medicine: dict) -> dict:
    return {
        "cnam_reference_tariff_dt": medicine.get("reference_tariff"),
        "above_reference_dt": above_reference(medicine),
        "pct_code": medicine["pct_code"],
        "brand_name": medicine["brand_name"],
        "prescription": medicine.get("prescription"),
        "active_ingredient": medicine["active_ingredient"],
        "dose": medicine.get("dose"),
        "form": medicine.get("form"),
        "laboratory": medicine.get("laboratory"),
        "therapeutic_class": medicine.get("therapeutic_class"),
        "public_price_dt": medicine.get("public_price"),
        "availability": stock_label(medicine),
        "out_of_stock": medicine.get("out_of_stock"),
        "cnam_prior_authorization": bool(medicine.get("prior_authorization")),
        "indication": medicine.get("indication"),
        "has_official_leaflet": medicine.get("leaflet") is not None,
    }


def lookup_medicine(query: str) -> dict:
    medicine, failure = resolve_medicine(query)
    if failure:
        return failure
    citations = build_citations(medicine)
    if medicine.get("indication"):
        citations.append(medtn_citation(medicine))
    return {
        "status": "found",
        "medicine": medicine_card(medicine),
        "other_presentations": other_presentations(medicine["pct_code"]),
        "citations": citations,
    }


def find_substitute(query: str, profile: PatientProfile | None = None) -> dict:
    return {"disclaimer": DISCLAIMER, **run_tribunal(query, profile)}


def cheaper_alternatives(query: str, max_price_dt: float | None = None, limit: int = 5) -> dict:
    medicine, failure = resolve_medicine(query)
    if failure:
        return failure
    options = []
    for candidate in get_substitutes(medicine["pct_code"]):
        if candidate["tier"] != "green" or candidate.get("out_of_stock") is not False:
            continue
        if candidate.get("price_ratio") is None or candidate["price_ratio"] >= 1:
            continue
        if max_price_dt is not None and (candidate.get("public_price") or 0) > max_price_dt:
            continue
        options.append({
            "brand_name": candidate["brand_name"],
            "public_price_dt": candidate["public_price"],
            "above_reference_dt": above_reference(candidate),
            "saving": price_change(candidate),
            "availability": stock_label(candidate),
            "equivalence_score": candidate.get("score"),
        })
    options.sort(key=lambda o: o["public_price_dt"])
    return {
        "status": "found",
        "medicine": medicine["brand_name"],
        "public_price_dt": medicine.get("public_price"),
        "cnam_reference_tariff_dt": medicine.get("reference_tariff"),
        "above_reference_dt": above_reference(medicine),
        "reference_note": REFERENCE_NOTE,
        "alternatives": options[:limit],
        "note": "Équivalents stricts (même principe actif, dosage et forme), non signalés en rupture sur dawi.tn, moins chers par unité.",
        "citations": build_citations(medicine),
    }


def doctor_reason(medicine: dict) -> str | None:
    if medicine.get("therapeutic_class") in DOCTOR_CLASSES:
        return "anti-infectieux"
    if CONTROLLED_RE.search(normalize(medicine.get("active_ingredient"))):
        return "sédatif ou antidouleur fort"
    if HORMONE_RE.search(normalize(medicine.get("active_ingredient"))):
        return "hormone"
    return None


def needs_doctor(medicine: dict) -> bool:
    return doctor_reason(medicine) is not None


def self_administered(medicine: dict) -> bool:
    return form_of(medicine["brand_name"]) != "injectable"


def tried_ingredient(tried: str | None) -> tuple[str | None, str | None]:
    if not tried:
        return None, None
    record, failure = resolve_record(tried)
    if failure:
        return tried, None
    return record["brand_name"], record["active_ingredient"]


def child_friendly(medicine: dict) -> bool:
    return form_of(medicine["brand_name"]) in CHILD_FORMS or bool(CHILD_RE.search(medicine["brand_name"]))


def medicines_for_symptom(question: str, limit: int = 5, search_text: str | None = None,
                          max_price: float | None = None, tried: str | None = None, for_child: bool = False) -> dict:
    found = search_indications(search_text or question, top_k=SYMPTOM_POOL, only_relevant=True)
    ordered_codes, passages_by_code = [], {}
    for passage in found["results"]:
        for source in passage["sources"]:
            code = source.get("pct_code")
            if code and code not in passages_by_code:
                ordered_codes.append(code)
                passages_by_code[code] = passage["text"]
    medicines = get_medicines(ordered_codes)
    tried_name, tried_molecule = tried_ingredient(tried)
    stomach = digestive(found["search_text"])
    relevant = [c for c in ordered_codes if c in medicines and self_administered(medicines[c])
                and not (tried_molecule and same_text(medicines[c]["active_ingredient"], tried_molecule))
                and not (stomach and families_in(medicines[c]["active_ingredient"]) & HARD_ON_STOMACH)]
    affordable = [c for c in relevant if max_price is None
                  or (medicines[c].get("public_price") is not None and medicines[c]["public_price"] <= max_price)]
    pool = affordable[:limit * 2]
    in_stock = [c for c in pool if medicines[c].get("out_of_stock") is False]
    ranked = in_stock + [c for c in pool if c not in in_stock]
    if for_child:
        ranked = [c for c in ranked if child_friendly(medicines[c])] + [c for c in ranked if not child_friendly(medicines[c])]
    acute_only = not PREVENTION_RE.search(normalize(f"{question} {search_text or ''}"))
    ranked = sorted(ranked, key=lambda c: (
        needs_doctor(medicines[c]),
        bool(BACKGROUND_RE.search(normalize(passages_by_code[c]))) == acute_only,
        PRESCRIPTION_RANK.get(medicines[c].get("prescription"), 1),
        not for_child and bool(CHILD_RE.search(medicines[c]["brand_name"]))))
    chosen = ranked[:limit]
    parapharmacy = parapharmacy_for(search_text, max_price=max_price) if search_text and (chosen or not relevant) else []
    extra = {"parapharmacy": parapharmacy, "parapharmacy_note": PARAPHARMACY_NOTE} if parapharmacy else {}
    context = {"question": question, "understood_as": search_text or found["search_text"], "max_price": max_price,
               "for_child": for_child,
               "tried": tried_name, "tried_ingredient": tried_molecule}
    if not chosen:
        cheapest = min((medicines[c] for c in relevant if medicines[c].get("public_price") is not None),
                       key=lambda m: m["public_price"], default=None)
        return {
            "status": "over_budget" if relevant else "not_covered",
            **context,
            "cheapest": medicine_card(cheapest) if cheapest else None,
            "message": "Aucun médicament remboursé par la CNAM ne correspond à cette demande dans notre base. "
                       "Demandez conseil à votre pharmacien.",
            **extra,
        }
    return {
        "status": "found",
        **context,
        "medicines": [{**medicine_card(medicines[c]), "matched_indication": passages_by_code[c],
                       "needs_doctor": needs_doctor(medicines[c]), "doctor_reason": doctor_reason(medicines[c])}
                      for c in chosen],
        "disclaimer": DISCLAIMER + " Ne prenez pas un médicament sur prescription sans ordonnance.",
        "citations": [medtn_citation(medicines[c]) for c in chosen],
        **extra,
    }


def leaflet_section(query: str, section: Section) -> dict:
    medicine, failure = resolve_medicine(query, with_leaflet=True)
    if failure:
        return failure
    leaflet = medicine.get("leaflet")
    if not leaflet or not leaflet.get(section):
        return {"status": "no_leaflet", "medicine": medicine["brand_name"],
                "message": "Aucune notice officielle disponible pour ce médicament. Demandez à votre pharmacien."}
    return {
        "status": "found",
        "medicine": medicine["brand_name"],
        "section": SECTION_LABELS[section],
        "text": leaflet[section],
        "scope": LEAFLET_SCOPE,
        "citations": build_citations(medicine),
    }


def passage_section(passage: dict, leaflet_key: str) -> str | None:
    for source in passage["sources"]:
        if source.get("leaflet_key") == leaflet_key:
            return SECTION_LABELS.get(source["section"])
    return None


def ask_leaflet(query: str, question: str) -> dict:
    medicine, failure = resolve_medicine(query)
    if failure:
        return failure
    leaflet = medicine.get("leaflet")
    if not leaflet:
        return {"status": "no_leaflet", "medicine": medicine["brand_name"],
                "message": "Aucune notice officielle disponible pour ce médicament. Demandez à votre pharmacien."}
    found = search_leaflet(leaflet["key"], question, ignore=QUESTION_STEMS | stems(query) | stems(medicine["brand_name"]))
    keywords = found["keywords"]
    mentioned = not keywords or any(keywords & stems(p["text"]) for p in found["results"])
    missing = [] if mentioned else list(dict.fromkeys(t for t in tokenize(found["search_text"]) if stem(t) in keywords))
    return {
        "status": "found",
        "medicine": medicine["brand_name"],
        "question": question,
        "mentioned": mentioned,
        "missing_words": missing,
        "note": None if mentioned else NOT_MENTIONED_NOTE.format(words=", ".join(missing)),
        "passages": [{"section": passage_section(p, leaflet["key"]), "text": p["text"]} for p in found["results"]],
        "scope": LEAFLET_SCOPE,
        "citations": build_citations(medicine),
    }


def presentation_card(record: dict) -> dict:
    return {
        "pct_code": record["pct_code"],
        "brand_name": record["brand_name"],
        "active_ingredient": record["active_ingredient"],
        "dose": dose_in(record["brand_name"]),
        "form": form_of(record["brand_name"]),
        "pack_amount": record.get("pack_amount"),
        "pack_unit": record.get("pack_unit"),
        "laboratory": record.get("laboratory"),
        "public_price_dt": record.get("public_price"),
        "out_of_stock": record.get("out_of_stock"),
        "availability": stock_label(record),
    }


def dose_value(dose: str | None) -> float:
    digits = "".join(c if c.isdigit() or c == "." else " " for c in (dose or "").replace(",", ".")).split()
    try:
        return float(digits[0]) if digits else 0.0
    except ValueError:
        return 0.0


def resolve_record(query: str) -> tuple[dict | None, dict | None]:
    resolution = resolve(query)
    if resolution["match"] is None:
        return None, unresolved(query, resolution)
    return get_name_index().by_code[resolution["match"]["pct_code"]], None


def range_citations(record: dict) -> list[dict]:
    citations = build_citations(record)
    for citation in citations:
        if citation["source"] == "dawi.tn":
            citation["note"] = "ruptures signalées par les pharmacies pour chaque présentation"
    return citations


def medicine_range(query: str) -> dict:
    record, failure = resolve_record(query)
    if failure:
        return failure
    index = get_name_index()
    codes = index.by_brand_word.get(brand_word(record["brand_name"])) or [record["pct_code"]]
    items = sorted((presentation_card(index.by_code[c]) for c in codes),
                   key=lambda p: (p["form"] or "", dose_value(p["dose"]), p["public_price_dt"] or 0))
    return {
        "status": "found",
        "medicine": record["brand_name"],
        "ingredients": sorted({p["active_ingredient"] for p in items}),
        "presentations": items[:RANGE_LIMIT],
        "total": len(items),
        "citations": range_citations(record),
    }


def molecules(ingredient: str | None) -> set[str]:
    return {part.strip().lower() for part in re.split(r"\s*[+/]\s*", ingredient or "") if part.strip()}


def same_text(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and " ".join(a.lower().split()) == " ".join(b.lower().split())


def unit_price(card: dict) -> float | None:
    if card["public_price_dt"] is None or not card["pack_amount"]:
        return None
    return card["public_price_dt"] / card["pack_amount"]


def compare_medicines(first: str, second: str) -> dict:
    a_record, failure = resolve_record(first)
    if failure:
        return failure
    b_record, failure = resolve_record(second)
    if failure:
        return failure
    a, b = presentation_card(a_record), presentation_card(b_record)
    tier = next((c["tier"] for c in get_substitutes(a["pct_code"]) if c["pct_code"] == b["pct_code"]), None)
    same_ingredient = same_text(a["active_ingredient"], b["active_ingredient"])
    a_parts, b_parts = molecules(a["active_ingredient"]), molecules(b["active_ingredient"])
    comparable = same_ingredient and a["pack_unit"] == b["pack_unit"]
    a_unit, b_unit = unit_price(a), unit_price(b)
    return {
        "status": "found",
        "medicines": [a, b],
        "same_medicine": a["pct_code"] == b["pct_code"],
        "same_ingredient": same_ingredient,
        "shared_ingredients": sorted(a_parts & b_parts),
        "only_first": sorted(a_parts - b_parts),
        "only_second": sorted(b_parts - a_parts),
        "same_dose": bool(a["dose"]) and dose_key(a["dose"]) == dose_key(b["dose"]),
        "same_form": same_text(a["form"], b["form"]),
        "tier": tier,
        "cheaper": None if not (comparable and a_unit and b_unit) or a_unit == b_unit
        else (a["brand_name"] if a_unit < b_unit else b["brand_name"]),
        "citations": build_citations(a_record, b_record),
        "disclaimer": DISCLAIMER,
    }


PRESCRIPTION_RANK = {"none": 0, "list_2": 2, "list_1": 2, "narcotic": 3}
PLAN_FIELDS = ("times_per_day", "every_hours", "times", "duration_days", "days_per_month", "start")


def nearest_pharmacies(lat: float | None = None, lon: float | None = None, place: str | None = None,
                       kind: str = "pharmacie") -> dict:
    return locations.nearest_pharmacies(lat, lon, place, kind=kind)


def treatment_plan(medicine: str | None, **rhythm) -> dict:
    return {"disclaimer": "Badil note le rythme que vous indiquez ; suivez toujours votre ordonnance.",
            **schedule.plan(medicine, **{k: rhythm.get(k) for k in PLAN_FIELDS})}
