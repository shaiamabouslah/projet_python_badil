import json
import re
from functools import lru_cache

from badil.llm import ask
from badil.paths import MEDICINES_FILE
from badil.retrieval.names import brand_word
from badil.text import normalize

MAX_FACTS_CHARS = 7000
MAX_TEXT_CHARS = 400
MAX_ITEMS = 6
MAX_REPLY_CHARS = 900
PRICE_TOLERANCE = 0.05
DROPPED_KEYS = {"disclaimer", "note", "url", "medtn_url", "cis_code", "pct_code", "crawled_at", "leaflet_key",
                "suggestions", "route"}
WRITER_SYSTEM = (
    "Tu es Badil, un assistant tunisien qui aide les patients à s'y retrouver dans les médicaments et les produits "
    "de pharmacie. Tu écris la réponse au dernier message du patient, à partir uniquement des faits fournis "
    "(« faits ») trouvés dans les sources officielles et les catalogues.\n"
    "Règles :\n"
    "- Réponds d'abord directement à ce que le patient demande, avec ses mots à lui, puis donne l'essentiel. "
    "2 à 5 phrases, ton chaleureux et simple, comme un pharmacien qui parle à un client. Pas de liste, pas de "
    "titres, pas de markdown.\n"
    "- Une fiche détaillée s'affiche sous ta réponse avec tous les produits, prix et liens : ne recopie pas toute "
    "la liste, cite au plus 2 ou 3 éléments utiles et renvoie à la fiche.\n"
    "- N'utilise aucun nom de médicament ou de produit, aucun prix, aucune dose qui ne figure pas dans les faits ; "
    "recopie les prix tels qu'ils sont écrits. N'invente rien sur l'efficacité : si le patient demande le meilleur "
    "ou le plus efficace, commence par dire honnêtement que tu ne peux pas le juger, puis explique comment la liste "
    "est classée.\n"
    "- Garde toutes les mises en garde de sécurité du brouillon (ne pas prendre ensemble, avis du médecin, "
    "ordonnance, enfant, grossesse), sans les répéter si elles ont déjà été dites dans l'historique.\n"
    "- Tiens compte de l'historique : ne répète pas ce que tu viens de dire, réponds à la suite comme dans une "
    "vraie conversation.\n"
    "- Réponds dans la langue du patient (français, anglais ou arabe).\n"
    "- Si les faits ne permettent pas de répondre, dis-le simplement et propose ce que le pharmacien peut faire.\n"
    "Le brouillon fourni est une réponse correcte mais rigide : réécris-la, ne la recopie pas."
)
PRICE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:dt|dinars?|tnd|د)", re.IGNORECASE)
CAPITALIZED_RE = re.compile(r"\b[A-ZÀ-Ý][\wÀ-ÿ-]*")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def compact(value, depth: int = 0):
    if isinstance(value, dict):
        return {k: compact(v, depth + 1) for k, v in value.items() if k not in DROPPED_KEYS and v not in (None, "", [], {})}
    if isinstance(value, list):
        return [compact(v, depth + 1) for v in value[:MAX_ITEMS]]
    if isinstance(value, str):
        return value if len(value) <= MAX_TEXT_CHARS else value[:MAX_TEXT_CHARS] + "…"
    return value


def facts_of(result: dict) -> str:
    facts = json.dumps(compact(result), ensure_ascii=False)
    return facts[:MAX_FACTS_CHARS]


@lru_cache(maxsize=1)
def known_brands() -> frozenset[str]:
    brands = set()
    with open(MEDICINES_FILE, encoding="utf-8") as handle:
        for line in handle:
            word = brand_word(json.loads(line)["brand_name"])
            if word and len(word) >= 4:
                brands.add(normalize(word))
    return frozenset(brands)


def plain_numbers(text: str) -> set[str]:
    return {n.replace(",", ".").rstrip("0").rstrip(".") for n in NUMBER_RE.findall(text)}


def required_words(route: dict, result: dict) -> list[str]:
    words = []
    if route.get("intent") == "compare" and not result.get("same_medicine") and \
            (result.get("same_ingredient") or result.get("shared_ingredients")):
        words.append("ensemble|together|معا")
    if result.get("tier") in ("orange", "red") or result.get("decision") in ("orange", "red"):
        words.append("médecin|medecin|doctor|طبيب")
    if any(m.get("needs_doctor") for m in result.get("medicines") or []):
        words.append("ordonnance|médecin|medecin|doctor|prescription|طبيب|وصفة")
    return words


def grounding_issues(text: str, facts: str, question: str, route: dict, result: dict) -> list[str]:
    if not text:
        return ["empty"]
    if len(text) > MAX_REPLY_CHARS:
        return ["too_long"]
    source_words = set(re.findall(r"[a-z0-9]+", normalize(facts + " " + question)))
    named = {w for token in CAPITALIZED_RE.findall(text) for w in re.findall(r"[a-z0-9]+", normalize(token))}
    issues = [f"unknown_brand:{word}" for word in sorted(named & known_brands()) if word not in source_words]
    allowed = [float(n) for n in plain_numbers(facts + " " + question) if n]
    for price in PRICE_RE.findall(text):
        value = float(price.replace(",", "."))
        if not any(abs(value - known) <= PRICE_TOLERANCE for known in allowed):
            issues.append(f"unknown_price:{price}")
    lowered = normalize(text)
    issues += [f"missing_warning:{group.split('|')[0]}" for group in required_words(route, result)
               if not any(normalize(w) in lowered for w in group.split("|"))]
    return issues


def grounded(text: str, facts: str, question: str, route: dict, result: dict) -> bool:
    return not grounding_issues(text, facts, question, route, result)


def clean(text: str) -> str:
    text = re.sub(r"[*_#`]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def generate(question: str, result: dict, draft: str, history: list[dict] | None = None) -> tuple[str, str]:
    facts = facts_of(result)
    prompt = json.dumps({"historique": history or [], "message": question, "brouillon": draft, "faits": facts},
                        ensure_ascii=False)
    return clean(ask(WRITER_SYSTEM, prompt, temperature=0.5)), facts


def write(question: str, route: dict, result: dict, draft: str, history: list[dict] | None = None) -> tuple[str, bool]:
    try:
        text, facts = generate(question, result, draft, history)
    except Exception:
        return draft, False
    return (text, True) if grounded(text, facts, question, route, result) else (draft, False)
