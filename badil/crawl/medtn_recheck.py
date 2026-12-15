import json
import shutil
import sys
from datetime import UTC, datetime

from badil.crawl.awake import keep_awake
from badil.crawl.medtn import fetch_detail, search
from badil.linking.medtn_check import cnam_rows, link_problems, pack_of, qualifiers, score, words
from badil.paths import MEDTN_FILE

RECHECK_FILE = MEDTN_FILE.parent / "recheck.jsonl"
BACKUP_FILE = MEDTN_FILE.parent / "enrichment_before_recheck.jsonl"
MAX_DETAILS = 6


def read_jsonl(path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def flagged() -> list[dict]:
    cnam = cnam_rows()
    rows = []
    for record in read_jsonl(MEDTN_FILE):
        row = cnam.get(record["pct_code"])
        if row is not None and link_problems(row["brand_name"], row.get("active_ingredient"), record):
            rows.append(row)
    return rows


def search_terms(brand_name: str) -> list[str]:
    name = words(brand_name)
    return [name[0]] + ([f"{name[0]} {name[1]}"] if len(name) > 1 and len(name[1]) >= 4 else [])


def candidates(brand_name: str) -> list[dict]:
    brand, wanted = words(brand_name)[0], qualifiers(brand_name)
    seen, found = set(), []
    for term in search_terms(brand_name):
        for result in search(term):
            name_words = words(result["name"])
            if result["url"] in seen or not name_words or name_words[0] != brand:
                continue
            if qualifiers(result["name"]) - wanted:
                continue
            seen.add(result["url"])
            found.append(result)
    return sorted(found, key=lambda r: -len(qualifiers(r["name"]) & wanted))


def best_record(row: dict) -> tuple[dict | None, int]:
    brand_name = row["brand_name"]
    perfect = 2 * len(qualifiers(brand_name)) + int(pack_of(brand_name) is not None)
    chosen, examined = None, 0
    for candidate in candidates(brand_name)[:MAX_DETAILS]:
        detail = fetch_detail(candidate["url"])
        examined += 1
        if not detail:
            continue
        record = {"pct_code": row["pct_code"], "source_url": candidate["url"], **detail}
        if link_problems(brand_name, row.get("active_ingredient"), record):
            continue
        if chosen is None or score(brand_name, record) > score(brand_name, chosen):
            chosen = record
        if score(brand_name, chosen) >= perfect:
            break
    return chosen, examined


def run() -> None:
    done = {r["pct_code"] for r in read_jsonl(RECHECK_FILE)}
    todo = [row for row in flagged() if row["pct_code"] not in done]
    print(f"{len(todo)} liens à revérifier ({len(done)} déjà faits)", flush=True)
    with keep_awake(), RECHECK_FILE.open("a", encoding="utf-8") as out:
        for i, row in enumerate(todo, 1):
            try:
                record, examined = best_record(row)
            except Exception as error:
                print(f"{i}/{len(todo)} {row['brand_name']} -> erreur {error!r}", flush=True)
                continue
            if record is not None:
                record["crawled_at"] = datetime.now(UTC).isoformat()
            out.write(json.dumps({"pct_code": row["pct_code"], "record": record, "examined": examined},
                                 ensure_ascii=False) + "\n")
            out.flush()
            target = record["source_url"].rsplit("/", 1)[-1] if record else "aucun lien correct"
            print(f"{i}/{len(todo)} {row['brand_name']} -> {target}", flush=True)


def merge() -> None:
    checked = {r["pct_code"]: r["record"] for r in read_jsonl(RECHECK_FILE)}
    if not BACKUP_FILE.exists():
        shutil.copyfile(MEDTN_FILE, BACKUP_FILE)
    kept, replaced, dropped = [], 0, 0
    for record in read_jsonl(BACKUP_FILE):
        if record["pct_code"] not in checked:
            kept.append(record)
        elif checked[record["pct_code"]] is not None:
            kept.append(checked[record["pct_code"]])
            replaced += 1
        else:
            dropped += 1
    with MEDTN_FILE.open("w", encoding="utf-8") as out:
        for record in kept:
            out.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"remplacés : {replaced}, retirés (aucune fiche correcte) : {dropped}, total : {len(kept)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"run": run, "merge": merge}[sys.argv[1] if len(sys.argv) > 1 else "run"]()
