import json
import os
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from badil.crawl.awake import keep_awake
from badil.crawl.http import get
from badil.jsonl import append_jsonl, read_jsonl
from badil.paths import DATA_RAW
from badil.scorer.features import normalize

SITE = "https://tunisiepara.com/categorie-produit/"
OUTPUT_DIR = DATA_RAW / "parapharmacy" / "tunisiepara"
PRODUCTS_FILE = OUTPUT_DIR / "products.jsonl"
CATEGORIES = [
    "complements-alimentaires",
    "hygiene/hygiene-oreilles-nez",
    "hygiene/hygiene-bucco-dentaire",
    "hygiene/intime",
    "bebe-maman/maman-grossesse-et-allaitement",
    "capillaire/anti-poux-capillaire",
    "visage/cicatrices",
    "visage/soins-des-cicatrices",
    "visage/peaux-mixtes-grasses-acne-et-imperfections",
    "visage/peaux-sensibles-et-rougeurs",
    "visage/soins-apaisants",
    "corps/soin-des-pieds",
    "corps/soins-specifiques",
]
MAX_PAGES = 120
WORKERS = 4
SECTION_PATTERNS = {
    "indications": r"indications?|proprietes|bienfaits|actions?|pour qui|benefices|vertus",
    "composition": r"compositions?|ingredients?|principes? actifs?|formule",
    "usage": r"posologie|conseils? d.utilisation|mode d.emploi|utilisation|comment (l.)?utiliser|dosage",
    "precautions": r"precautions?|contre[- ]indications?|mises? en garde|avertissements?|effets? indesirables?",
}
HEADER_RE = re.compile(r"^\s*(" + "|".join(f"(?P<{k}>{v})" for k, v in SECTION_PATTERNS.items()) + r")\b")
SKIP_RE = re.compile(r"^(decouvrez|vous pouvez|retrouvez|achetez|commandez)")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def parse_price(price_tag) -> float | None:
    if price_tag is None:
        return None
    amounts = price_tag.select("span.woocommerce-Price-amount bdi")
    if not amounts:
        return None
    digits = amounts[-1].get_text().split("D.T")[0].strip()
    try:
        return float(digits.replace(",", ""))
    except ValueError:
        return None


def listing_page(category: str, page: int) -> list[dict]:
    url = f"{SITE}{category}/" + (f"page/{page}/" if page > 1 else "")
    try:
        response = get(url)
    except Exception:
        return []
    soup = BeautifulSoup(response.text, "html.parser")
    products = []
    for card in soup.select("div.product-small"):
        if card.select_one("div.product-small") is not None:
            continue
        link = card.select_one("p.product-title a")
        if link is None:
            continue
        products.append({
            "name": link.get_text(strip=True),
            "url": link.get("href"),
            "price": parse_price(card.select_one("span.price")),
            "in_stock": card.select_one("div.out-of-stock-label") is None,
        })
    return products


def list_category(category: str) -> list[dict]:
    seen, products = set(), []
    for page in range(1, MAX_PAGES + 1):
        new = [p for p in listing_page(category, page) if p["url"] not in seen]
        if not new:
            break
        seen.update(p["url"] for p in new)
        products += new
    print(f"listed {category}: {len(products)} products", flush=True)
    return products


def list_products() -> dict[str, dict]:
    found = {}
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for products in pool.map(list_category, CATEGORIES):
            for product in products:
                found.setdefault(product["url"], product)
    return found


def split_sections(lines: list[str], name: str) -> dict[str, str]:
    sections, current = {}, "description"
    title = normalize(name)
    for line in lines:
        plain = normalize(line)
        if not plain or plain == title or SKIP_RE.match(plain):
            continue
        match = HEADER_RE.match(plain)
        colon = line.find(":")
        if match and (len(line) <= 60 or 0 <= colon <= 45):
            current = next(key for key, value in match.groupdict().items() if value)
            line = line[colon + 1:].strip() if 0 <= colon <= 45 else ""
            if not line:
                continue
        sections.setdefault(current, []).append(line)
    return {key: " ".join(parts) for key, parts in sections.items()}


def product_page(url: str) -> dict | None:
    soup = BeautifulSoup(get(url).text, "html.parser")
    panel = soup.select_one("div.woocommerce-Tabs-panel--description")
    crumbs = soup.select_one("nav.woocommerce-breadcrumb")
    categories = soup.select_one("span.posted_in")
    return {
        "lines": [line.strip() for line in panel.get_text("\n").splitlines() if line.strip()] if panel else [],
        "breadcrumb": [a.strip() for a in crumbs.get_text("/").split("/") if a.strip()][2:] if crumbs else [],
        "categories": [a.get_text(strip=True) for a in categories.select("a")] if categories else [],
    }


def cached_listing() -> dict[str, dict]:
    day = f"{datetime.now(timezone.utc):%Y-%m-%d}"
    path = OUTPUT_DIR / f"listing_{day}.jsonl"
    cached = read_jsonl(path)
    if cached:
        return {p["url"]: p for p in cached}
    listed = list_products()
    partial = path.with_suffix(".partial")
    partial.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in listed.values()), encoding="utf-8")
    os.replace(partial, path)
    return listed


def crawl() -> None:
    done = {r["url"] for r in read_jsonl(PRODUCTS_FILE)}
    listed = cached_listing()
    todo = [p for url, p in listed.items() if url not in done]
    print(f"{len(listed)} products listed, {len(todo)} to fetch", flush=True)
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(product_page, p["url"]): p for p in todo}
        for position, future in enumerate(as_completed(futures), start=1):
            product = futures[future]
            try:
                page = future.result()
            except Exception as error:
                print(f"{product['url']}: failed ({error})", flush=True)
                continue
            append_jsonl(PRODUCTS_FILE, {
                **product,
                "categories": page["categories"],
                "breadcrumb": page["breadcrumb"],
                "sections": split_sections(page["lines"], product["name"]),
                "crawled_at": now(),
            })
            if position % 100 == 0:
                print(f"products: {position}/{len(todo)}", flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    with keep_awake():
        crawl()
