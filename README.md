# Badil

Badil is a Tunisian medicine safety and retrieval project built around an MCP server. It helps users identify safer medicine alternatives, look up product details, compare prices, and query official leaflet information while keeping safety constraints and citations in the response.

## What the project does

The project focuses on three main use cases:

- Medicine lookup: product card, active ingredient, indication, price, availability, and CNAM prior-authorization status.
- Safe substitution: find safer alternatives with risk tiers and pharmacist/doctor validation requirements.
- Official leaflet retrieval: answer questions using official BDPM leaflet sections and cited passages.

Key capabilities exposed by the MCP server include:

- `find_substitute(...)`
- `lookup_medicine(...)`
- `cheaper_alternatives(...)`
- `medicines_for_symptom(...)`
- `leaflet_section(...)`
- `ask_leaflet(...)`

## Project structure

- `badil/` — application code
  - `crawl/` — crawlers for medicine data sources
  - `embedding/` — vector embedding and index creation
  - `graph/` — Neo4j access and graph queries
  - `ingestion/` — ingestion and data import logic
  - `linking/` — matching and linking rules
  - `retrieval/` — name resolution, indexing, and search
  - `safety/` — patient safety checks and rules
  - `scorer/` — equivalence scoring and model logic
  - `sync/` — scheduled sync tasks
  - `tribunal/` — safety tribunal, citation generation, and reasoning
- `data/` — prepared data, models, raw sources, and indexes
- `tests/` — focused regression and safety checks
- `requirements.txt` — Python dependencies

## Requirements

- Python 3.10+
- Access to a Neo4j instance
- GROQ API key for the LLM-based translation and tribunal logic
- Local or network access to the project data directories

## Setup

1. Create a virtual environment:

   ```bash
   python -m venv .venv
   source .venv/bin/activate  # Linux/macOS
   .\.venv\Scripts\activate  # Windows
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. Configure environment variables. The app expects a `.env` file with values such as:

   ```env
   NEO4J_URI=your_neo4j_uri
   NEO4J_USERNAME=your_neo4j_username
   NEO4J_PASSWORD=your_neo4j_password
   GROQ_API_KEY=your_groq_api_key
   ```

   The project uses `python-dotenv` to load these values at runtime.

## Running the MCP server

From the project root:

```bash
python badil\mcp_server.py
```

or:

```bash
python -m badil.mcp_server
```

This starts the MCP server using stdio, so it can be used by an MCP client such as Claude Desktop, VS Code, or another compatible tool.

## Running the web app

```bash
python -m streamlit run app.py
```

Four tabs: substitute (with an optional patient profile in the sidebar), cheaper alternatives, symptom search (CNAM medicines plus clearly labeled parapharmacy products), and leaflet questions. Qdrant runs in local mode, so stop the app (or the MCP server) before re-indexing.

## Running the mobile app

The app in `mobile/` (Expo) talks to a FastAPI server that handles accounts, conversation history and the chat. Start the server first; it holds the local Qdrant index, so the Streamlit app and the benchmarks cannot run at the same time.

```bash
python -m uvicorn badil.api.server:app --host 0.0.0.0 --port 8010
cd mobile
npm install
npx expo start --web
```

The browser version uses `http://<page host>:8010`. In Expo Go (`npx expo start`, then scan the QR code), the app uses the IP of the computer running Expo, so the phone must be on the same Wi-Fi and Windows must allow port 8010 on the private network. `EXPO_PUBLIC_API_URL` overrides the address.

Accounts are stored in `data/app/badil.db` (passwords hashed with PBKDF2, session tokens stored as hashes). Password reset is in demo mode: the 6-digit code is printed in the server console instead of being emailed. The patient profile stays on the device and is sent with each question.

## Data and indexing

Collection (resumable, each keeps the computer awake while it runs):

```bash
python -m badil.crawl.dawi all
python -m badil.crawl.bdpm
python -m badil.crawl.tunisiepara
```

Rebuild, in order (stop if the safety checks report violations):

```bash
python -m badil.linking.dawi_match
python -m badil.linking.build
python -m badil.safety.checks
python -m badil.embedding.index
python -m badil.graph.load_neo4j
```

Evaluation:

```bash
python -m badil.evaluation.retrieval
python -m badil.evaluation.leaflets
python -m badil.evaluation.tribunal
python -m badil.evaluation.labeling
```

Embedding on a GPU instead of the CPU (minutes instead of hours): export the passages still missing from the index, run `notebooks/embed_on_gpu.ipynb` on Kaggle or Colab with a T4 GPU, put the downloaded `vectors.npy` in `data/offload/`, then load it. The load step re-embeds a sample locally and refuses vectors that do not match the local model.

```bash
python -m badil.embedding.offload export
python -m badil.embedding.offload load
```

The leaflet benchmark saves its vectors as it goes (`data/offload/leaflet_eval/cache/`), so it can be stopped at any time and resumes where it stopped.

Results on 2026-12-06:

| Benchmark | Result |
|---|---|
| Tribunal, 82 cases | 100 % pass, 0 unsafe; refusals stay rare (pregnancy 9/10 and penicillin allergy 8/10 still get a substitute) |
| Tribunal latency | median 0.6 to 1.3 s, p95 1.8 to 7.6 s, dominated by round trips to Neo4j AuraDB |
| Name resolution, 519 queries | 98.5 % top-1 (Arabic script 93.3 %, typos 95.9 %) |
| Symptoms, 20 intents x FR/AR | precision@5 0.78 FR, 0.77 AR; precision of filtered answers 0.87 FR, 0.88 AR |
| Leaflet passages, 150 questions | dense search beats hybrid at every chunk size; 500 characters is ahead of 1000 (hit@1 0.65 vs 0.61) but not significantly (McNemar p = 0.34), so 1000 is kept |
| "Notice does not mention it" warning | shown for 91 to 94 % of questions the notice does not cover, 14 to 17 % false warnings |

Tribunal latency after merging the medicine and substitute reads into one Neo4j query with a 5-minute cache (2026-12-07): median 0.75 s, p95 2.0 s.

Stock caveat: between 2026-11-16 and 2026-12-07, dawi.tn changed neither the shortage flag nor the price of any of the 2,252 products checked twice. The flag behaves like a catalog field that is rarely updated, not live pharmacy stock, so the app words it as "signalé / non signalé en rupture sur dawi.tn, à confirmer en pharmacie".

Human check of the equivalence model, blind to the model's decision (saves after each answer, resumes where it stopped):

```bash
python -m streamlit run badil/evaluation/label_app.py --server.port 8502
python -m badil.evaluation.labeling score
```

Fine-tuning bge-m3 for medicine names: `python -m badil.embedding.finetune_data` builds training queries (brand, typos, dose, Arabic spelling) for 85 % of brands and keeps the rest, plus every brand used by the benchmarks, for testing. `notebooks/finetune_names.ipynb` trains on a Kaggle T4 and compares base and fine-tuned embedding-only retrieval on the held-out brands.

Parapharmacy products come from a retailer's own descriptions. They are indexed in a separate collection, shown only for symptom questions, always labeled as unverified, and never used for substitution decisions.

## Testing

Run the project tests with:

```bash
pytest
```

## Notes

- The project is not a substitute for professional medical advice.
- Safety checks and substitute recommendations are designed to be conservative and to require pharmacist or doctor validation for higher-risk cases.
- The service includes citations and explicit validation requirements in its structured output.
