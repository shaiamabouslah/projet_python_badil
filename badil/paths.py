from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATA_RAW = DATA / "raw"
DATA_PROCESSED = DATA / "processed"
EVAL_DIR = DATA / "eval"
MODELS_DIR = DATA / "models"
QDRANT_PATH = DATA / "qdrant"

CNAM_FILE = DATA_PROCESSED / "medicines_cnam.csv"
MEDICINES_FILE = DATA_PROCESSED / "medicines.jsonl"
SUBSTITUTES_FILE = DATA_PROCESSED / "substitutes.jsonl"
MEDTN_FILE = DATA_RAW / "medtn" / "enrichment.jsonl"
LEAFLETS_FILE = DATA_RAW / "bdpm" / "leaflets.jsonl"
COMPOSITION_FILE = DATA_RAW / "bdpm" / "CIS_COMPO_bdpm.txt"
PARAPHARMACY_FILE = DATA_RAW / "parapharmacy" / "tunisiepara" / "products.jsonl"
PHARMACIES_FILE = DATA_RAW / "pharmacies" / "osm.jsonl"
PLACES_FILE = DATA_RAW / "osm" / "places.json"
