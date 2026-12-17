import json
import re
from functools import lru_cache

from badil.labels import short_name
from badil.llm import ask
from badil.paths import MEDICINES_FILE
from badil.retrieval.names import brand_word
from badil.text import normalize

MAX_FACTS_CHARS = 7000
MAX_TEXT_CHARS = 400
MAX_PASSAGE_CHARS = 1100
MAX_ITEMS = 6
MAX_REPLY_CHARS = 900
PRICE_TOLERANCE = 0.05
DROPPED_KEYS = {"disclaimer", "note", "url", "medtn_url", "cis_code", "pct_code", "crawled_at", "leaflet_key",
                "suggestions", "route", "ics", "google_url", "map_url"}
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
    "- Écris toute la réponse dans la langue donnée par « langue_reponse », même si le brouillon est en français. "
    "Garde les noms de médicaments, les dosages et les prix exactement comme dans les faits.\n"
    "- Ne recommande jamais toi-même un médicament, une molécule, une dose ou un geste de soin qui n'est pas dans les "
    "faits, même s'il te semble évident : tu n'es pas médecin. Si rien ne convient, dis-le et oriente vers le "
    "pharmacien ou le médecin. N'affirme jamais qu'un produit se prend avec ou sans ordonnance si les faits ne le "
    "disent pas.\n"
    "- Si les faits contiennent « allergy_alerts », commence par cette mise en garde. S'ils contiennent "
    "« allergy_question », termine par cette question sur l'allergie, posée simplement. S'ils contiennent "
    "« prescription_question », termine en demandant directement au patient, en le vouvoyant, s'il a une "
    "ordonnance pour ces médicaments (par exemple « Avez-vous une ordonnance pour … ? ») ; sans ordonnance, tu lui "
    "montreras seulement ceux en vente libre. Ne pose jamais une question qui n'est pas dans les faits.\n"
    "- N'écris jamais « disponible » pour un médicament que les faits signalent en rupture.\n"
    "- Le champ « prescription » dit si un médicament demande une ordonnance en Tunisie : « none » = vente libre, "
    "« list_1 », « list_2 » ou « narcotic » = sur ordonnance. Ne dis « vente libre » que pour « none ».\n"
    "- Si les faits ne permettent pas de répondre, dis-le simplement et propose ce que le pharmacien peut faire.\n"
    "Le brouillon fourni est une réponse correcte mais rigide : réécris-la, ne la recopie pas."
)
LANGUAGE_INSTRUCTIONS = {
    "fr": "français",
    "ar": "arabe, simple et proche du dialecte tunisien si le patient l'utilise, en lettres arabes",
    "darija": "dialecte tunisien (darija) en lettres latines, comme le patient l'écrit (3 pour ع, 7 pour ح, 9 pour ق), "
              "avec les mots français courants que les Tunisiens utilisent",
    "en": "anglais",
}
TRANSLATE_SYSTEM = (
    "Traduis ce message d'un assistant de pharmacie dans la langue demandée. Garde exactement les noms de "
    "médicaments, les dosages, les prix et toutes les mises en garde. N'ajoute rien. Réponds uniquement par la "
    "traduction."
)
AVAILABLE_RE = re.compile(r"(?<!in)(?<!non )(?<!pas )(?<!plus )disponible")
SENTENCE_RE = re.compile(r"[.!?\n]")
CLAUSE_RE = re.compile(r"[.!?;\n]")
PRESCRIBED = ("list_1", "list_2", "narcotic")
OTC_RE = re.compile(r"vente libre|(?<!pas )(?<!jamais )sans ordonnance|sans prescription|over the counter|بدون وصفة")
GROUP_RE = re.compile(r"\b(ces|tous|toutes|les deux|ils|elles|ceux-ci)\b")
ALLERGY_QUESTION_RE = re.compile(r"(allerg|حساس)[^.!?؟]*[?؟]")
PRESCRIPTION_QUESTION_RE = re.compile(r"(ordonnance|prescription|وصفة)[^.!?؟]*[?؟]")
ALLERGY_WORDS = "allerg|حساس|7assas|hassas"
ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06ff]")
LETTER_RE = re.compile(r"[^\W\d_]")
MIN_ARABIC_SHARE = 0.3
MAX_ARABIC_SHARE = 0.1
MIN_INGREDIENT_WORD = 6
GENERIC_INGREDIENT_WORDS = {"chlorhydrate", "sodique", "sodium", "potassium", "calcium", "magnesium", "sulfate",
                            "phosphate", "citrate", "acetate", "maleate", "hydrate", "monohydrate", "dihydrate",
                            "vitamine", "chlorure", "carbonate", "acide", "association", "lysine", "base"}
PRICE_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:dt|dinars?|tnd|د)", re.IGNORECASE)
CAPITALIZED_RE = re.compile(r"\b[A-ZÀ-Ý][\wÀ-ÿ-]*")
NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")


def compact(value, depth: int = 0, key: str | None = None):
    if isinstance(value, dict):
        return {k: compact(v, depth + 1, k) for k, v in value.items() if k not in DROPPED_KEYS and v not in (None, "", [], {})}
    if isinstance(value, list):
        return [compact(v, depth + 1, key) for v in value[:MAX_ITEMS]]
    if isinstance(value, str):
        limit = MAX_PASSAGE_CHARS if key == "text" else MAX_TEXT_CHARS
        return value if len(value) <= limit else value[:limit] + "…"
    return value


def facts_of(result: dict) -> str:
    first = {k: result[k] for k in ("allergy_alerts", "allergy_question", "prescription_question")
             if result.get(k)}
    facts = json.dumps(compact({**first, **result}), ensure_ascii=False)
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


@lru_cache(maxsize=1)
def known_ingredients() -> frozenset[str]:
    words = set()
    with open(MEDICINES_FILE, encoding="utf-8") as handle:
        for line in handle:
            ingredient = normalize(json.loads(line).get("active_ingredient"))
            words |= {w for w in re.findall(r"[a-z]+", ingredient) if len(w) >= MIN_INGREDIENT_WORD}
    return frozenset(words - GENERIC_INGREDIENT_WORDS)


def arabic_share(text: str) -> float:
    letters = LETTER_RE.findall(text)
    return sum(1 for letter in letters if ARABIC_CHAR_RE.match(letter)) / len(letters) if letters else 0.0


def plain_numbers(text: str) -> set[str]:
    numbers = (n.replace(",", ".") for n in NUMBER_RE.findall(text))
    return {n.rstrip("0").rstrip(".") if "." in n else n for n in numbers}


def required_words(route: dict, result: dict) -> list[str]:
    words = []
    if route.get("intent") == "compare" and not result.get("same_medicine") and \
            (result.get("same_ingredient") or result.get("shared_ingredients")):
        words.append("ensemble|en même temps|simultan|together|at the same time|معا|في نفس الوقت|nafs el wa9t|m3a ba3dhom")
    if result.get("allergy_alerts") or result.get("allergy_question"):
        words.append(ALLERGY_WORDS)
    if result.get("prescription_question"):
        words.append("ordonnance|prescription|وصفة")
    if result.get("tier") in ("orange", "red") or result.get("decision") in ("orange", "red"):
        words.append("médecin|medecin|doctor|طبيب")
    if any(m.get("needs_doctor") for m in result.get("medicines") or []):
        words.append("ordonnance|médecin|medecin|doctor|prescription|طبيب|وصفة")
    return words


def out_of_stock_names(result: dict) -> list[str]:
    items = [*(result.get("medicines") or []), *(result.get("candidates") or []), *(result.get("substitutes") or [])]
    return sorted({normalize(short_name(m["brand_name"])) for m in items
                   if isinstance(m, dict) and m.get("brand_name") and "rupture" in str(m.get("availability") or "")})


def prescribed_names(result: dict) -> tuple[set[str], set[str]]:
    medicines = [m for m in result.get("medicines") or [] if isinstance(m, dict) and m.get("brand_name")]
    names = {m["brand_name"]: normalize(short_name(m["brand_name"])).split()[0] for m in medicines}
    prescribed = {names[m["brand_name"]] for m in medicines if m.get("prescription") in PRESCRIBED or m.get("needs_doctor")}
    return prescribed, set(names.values()) - prescribed


def false_otc_claims(text: str, result: dict) -> list[str]:
    prescribed, free = prescribed_names(result)
    if not prescribed:
        return []
    claims = []
    for sentence in CLAUSE_RE.split(text):
        if not OTC_RE.search(sentence):
            continue
        named = {name for name in prescribed | free if re.search(rf"\b{re.escape(name)}\b", sentence)}
        if named & prescribed or (not named and GROUP_RE.search(sentence)):
            claims.append(sorted(named & prescribed)[0] if named & prescribed else "groupe")
    return claims


def grounding_issues(text: str, facts: str, question: str, route: dict, result: dict) -> list[str]:
    if not text:
        return ["empty"]
    if len(text) > MAX_REPLY_CHARS:
        return ["too_long"]
    fact_words = set(re.findall(r"\w+", facts.lower()))
    own_words = " ".join(w for w in re.findall(r"\w+", text) if w.lower() not in fact_words)
    language, share = route.get("language", "fr"), arabic_share(own_words)
    if (language == "ar" and share < MIN_ARABIC_SHARE) or (language != "ar" and share > MAX_ARABIC_SHARE):
        return ["wrong_language"]
    source_words = set(re.findall(r"[a-z0-9]+", normalize(facts + " " + question)))
    named = {w for token in CAPITALIZED_RE.findall(text) for w in re.findall(r"[a-z0-9]+", normalize(token))}
    issues = [f"unknown_brand:{word}" for word in sorted(named & known_brands()) if word not in source_words]
    written_words = set(re.findall(r"[a-z]+", normalize(text)))
    issues += [f"unknown_ingredient:{word}" for word in sorted(written_words & known_ingredients())
               if word not in source_words]
    allowed = [float(n) for n in plain_numbers(facts + " " + question) if n]
    for price in PRICE_RE.findall(text):
        value = float(price.replace(",", "."))
        if not any(abs(value - known) <= PRICE_TOLERANCE for known in allowed):
            issues.append(f"unknown_price:{price}")
    lowered = normalize(text)
    issues += [f"missing_warning:{group.split('|')[0]}" for group in required_words(route, result)
               if not any(normalize(w) in lowered for w in group.split("|"))]
    issues += [f"stock_contradiction:{name}" for name in out_of_stock_names(result)
               if any(name in sentence and AVAILABLE_RE.search(sentence) for sentence in SENTENCE_RE.split(lowered))]
    issues += [f"false_otc:{name}" for name in false_otc_claims(lowered, result)]
    if not result.get("allergy_question") and ALLERGY_QUESTION_RE.search(lowered):
        issues.append("unasked_question:allergie")
    if result.get("prescription_question") and not PRESCRIPTION_QUESTION_RE.search(lowered):
        issues.append("missing_question:ordonnance")
    return issues


def grounded(text: str, facts: str, question: str, route: dict, result: dict) -> bool:
    return not grounding_issues(text, facts, question, route, result)


def clean(text: str) -> str:
    text = re.sub(r"[*_#`]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def generate(question: str, result: dict, draft: str, history: list[dict] | None = None,
             language: str = "fr") -> tuple[str, str]:
    facts = facts_of(result)
    prompt = json.dumps({"historique": history or [], "message": question, "langue_reponse":
                         LANGUAGE_INSTRUCTIONS.get(language, LANGUAGE_INSTRUCTIONS["fr"]), "brouillon": draft,
                         "faits": facts}, ensure_ascii=False)
    return clean(ask(WRITER_SYSTEM, prompt, temperature=0.5)), facts


def translate(draft: str, language: str) -> str:
    prompt = json.dumps({"langue": LANGUAGE_INSTRUCTIONS[language], "message": draft}, ensure_ascii=False)
    return clean(ask(TRANSLATE_SYSTEM, prompt, temperature=0))


def write(question: str, route: dict, result: dict, draft: str, history: list[dict] | None = None) -> tuple[str, bool]:
    language = route.get("language", "fr")
    try:
        text, facts = generate(question, result, draft, history, language)
        if grounded(text, facts, question, route, result):
            return text, True
        if language != "fr":
            text = translate(draft, language)
            if grounded(text, facts, question, route, result):
                return text, True
    except Exception:
        pass
    return draft, False
