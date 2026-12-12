import re

FORM_WORDS = {
    "comp", "cp", "cpr", "comprime", "comprimé", "comprimés", "gél", "gel", "gélule", "gélules", "gelule", "gelules",
    "caps", "sirop", "sir", "sol", "solution", "pdre", "poudre", "susp", "inj", "injectable", "crème", "creme",
    "pommade", "pom", "gouttes", "gtte", "collyre", "sachet", "sach", "sachets", "suppo", "suppositoire", "ovule",
    "spray", "fl", "bt", "amp", "ampoule", "tube", "lp", "sec", "pell", "enr", "eff", "effervescent", "lyoc", "gran",
    "granulés", "lotion", "patch", "aérosol", "aerosol", "buv", "or", "p", "pdr", "film",
}
UNIT_RE = re.compile(r"^(mgr|mg|gr|g|ml|µg|µcg|ug|mcg|ui|mui|%|unités?)(?=$|/|[^a-zé])", re.IGNORECASE)
SMALL_WORDS = {"DE", "DU", "LA", "LE", "ET", "EN"}


def without_brackets(name: str) -> str:
    previous = None
    while previous != name:
        previous, name = name, re.sub(r"\([^()]*\)", " ", name)
    return re.sub(r"[()]", " ", name)


def tidy_dose(text: str) -> str:
    text = re.sub(r"(\d)\s*([a-zA-Zµ%])", r"\1 \2", text)
    text = re.sub(r"\s*/\s*", "/", text).lower()
    text = re.sub(r"\bgr\b", "g", text)
    text = re.sub(r"\bmgr\b", "mg", text)
    text = re.sub(r"\b(ug|mcg)\b|µcg", "µg", text)
    return re.sub(r"\b(m?ui)\b", lambda m: m.group(1).upper(), text)


def dose_of(tokens: list[str]) -> str | None:
    for i, token in enumerate(tokens):
        digit = re.search(r"\d", token)
        if not digit:
            continue
        parts = [token[digit.start():]]
        for following in tokens[i + 1:]:
            unit = UNIT_RE.match(following)
            if re.fullmatch(r"\d{3}", following) and parts[-1].isdigit() and following != parts[-1]:
                parts[-1] += following
            elif following.startswith("/") or (unit and "/" in following):
                parts.append(following)
            elif unit:
                parts.append(unit.group(1))
            else:
                break
        dose = tidy_dose(" ".join(parts))
        if re.search(r"[a-zµ%]", dose, re.IGNORECASE):
            return dose
    return None


def nice_word(word: str) -> str:
    if not word.isupper():
        return word
    if word in SMALL_WORDS:
        return word.lower()
    return "-".join(part.capitalize() if len(part) > 2 else part for part in word.split("-"))


def split_name(name: str) -> tuple[str, list[str]]:
    tokens = without_brackets(name).split()
    brand = []
    for token in tokens:
        first = re.split(r"[./]", token.lower().strip(".,"))[0]
        if first in FORM_WORDS or re.search(r"\d", token):
            break
        brand.append(token)
    brand = brand or tokens[:1]
    return " ".join(nice_word(w) for w in brand), tokens[len(brand):]


def brand_of(name: str) -> str:
    return split_name(name)[0]


def short_name(name: str | None) -> str:
    if not name:
        return "ce médicament"
    words, rest = split_name(name)
    dose = dose_of(rest)
    return f"{words} {dose}" if dose else words


FORMS = [
    ("efferv", "comprimé effervescent"),
    ("orodisp", "comprimé orodispersible"),
    ("suppo", "suppositoire"),
    ("sirop", "sirop"),
    ("sirorp", "sirop"),
    ("collyre", "collyre"),
    ("spray", "spray"),
    ("inhal", "inhalation"),
    ("inj", "injectable"),
    ("pommade", "pommade"),
    ("crème", "crème"),
    ("creme", "crème"),
    ("gtt", "gouttes"),
    ("gouttes", "gouttes"),
    ("sach", "sachet"),
    ("susp", "suspension buvable"),
    ("pdre", "poudre"),
    ("poudre", "poudre"),
    ("buv", "solution buvable"),
    ("sol", "solution"),
    ("gél", "gélule"),
    ("gel", "gélule"),
    ("caps", "capsule"),
    ("comp", "comprimé"),
    ("cp", "comprimé"),
]


TOPICAL_GEL_RE = re.compile(r"\bgel\b\.?\s*(?:der|oph|bucc|ging|nas|vag|cut)")


def form_of(name: str) -> str | None:
    lowered = name.lower()
    words = re.findall(r"[a-zéèàçû]+", lowered)
    for key, label in FORMS:
        if any(word.startswith(key) for word in words):
            return "gel" if label == "gélule" and TOPICAL_GEL_RE.search(lowered) else label
    return None


def dose_in(name: str) -> str | None:
    dose = dose_of(without_brackets(name).split())
    return None if dose and re.fullmatch(r"[\d.,]+ ml", dose) else dose


def dose_key(dose: str | None) -> str | None:
    if not dose:
        return None
    match = re.match(r"([\d.,]+) (mg|g|µg)$", dose)
    if not match:
        return dose.replace(",", ".")
    value = float(match.group(1).replace(",", "."))
    return f"{value * {'g': 1000, 'mg': 1, 'µg': 0.001}[match.group(2)]:g} mg"
