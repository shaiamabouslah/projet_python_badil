# Badil

Badil is a Tunisian medicine safety and retrieval project 
. It helps users identify safer medicine alternatives, look up product details, compare prices, and query official leaflet information while keeping safety constraints and citations in the response.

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
  - `paths.py`, `text.py`, `llm.py`, `jsonl.py` — shared foundations: data file locations, text normalization, the Groq client, JSON lines I/O
  - `crawl/`, `ingestion/` — collect raw data (CNAM, med.tn, dawi.tn, BDPM, parapharmacy)
  - `linking/` — join the sources into `medicines.jsonl` and `substitutes.jsonl`
  - `scorer/` — equivalence model and the dose/form features it uses
  - `safety/` — substitution rules, patient profile checks, data checks run before each load
  - `embedding/`, `graph/` — build the Qdrant index and the Neo4j graph
  - `retrieval/` — name resolution and passage search
  - `tribunal/` — LangGraph substitution decision
  - `service.py`, `mcp_server.py`, `api/` — what users call: service functions, MCP tools, chat API
  - `evaluation/` — benchmarks and their report files
  - `sync/` — nightly refresh
- `data/` — prepared data, models, raw sources, and indexes
- `tests/` — focused regression and safety checks
- `requirements.txt` — Python dependencies

Dependencies point downward: `api` and `service` use `retrieval`, `tribunal` and `graph`; those use `linking` outputs; everything uses the shared foundations. Lower layers never import from `api`.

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

The app in `mobile/` (Expo, React Native) talks to a Django backend (`badil/web/`, Django REST Framework) that handles accounts, conversation history and the chat; the views call the same chat pipeline in `badil/api/`. Start the server first. With the Qdrant server (`QDRANT_URL` set), Django, the Streamlit app and the benchmarks can run at the same time; in local mode only one process can open the index, which is also why `--noreload` matters: Django's auto-reloader would start a second process.

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 0.0.0.0:8010 --noreload
cd mobile
npm install
npx expo start --web
```

`createsuperuser` is only needed once, for the admin panel at `http://localhost:8010/admin/` (accounts, conversations, messages, and which replies were written by the LLM or by the template). `python manage.py import_legacy` copies accounts and conversations from the earlier FastAPI database (`data/app/badil.db`); old passwords keep working and are re-hashed by Django at the next login.

The browser version uses `http://<page host>:8010`. In Expo Go (`npx expo start`, then scan the QR code), the app uses the IP of the computer running Expo, so the phone must be on the same Wi-Fi and Windows must allow port 8010 on the private network. `EXPO_PUBLIC_API_URL` overrides the address.

Accounts are stored in `data/app/badil_web.sqlite3` (Django users, passwords hashed with PBKDF2, app session tokens stored as hashes). Password reset is in demo mode: the 6-digit code is printed in the server console instead of being emailed. The patient profile stays on the device and is sent with each question.

## Voice input

The mic button in the chat has a language chip: FR, تونسي, EN. French and English are transcribed by Groq (`whisper-large-v3-turbo`). Tunisian Darija is transcribed on the server, offline, by the Vosk model `vosk-model-small-ar-tn-0.1-linto` (Linagora, Apache 2.0), so it uses no Groq quota and the recording never leaves the server. PyAV decodes what the app sends (webm/opus on the web, m4a/aac on phones) to 16 kHz mono PCM, so no ffmpeg install is needed.

```powershell
pip install vosk==0.3.45 av
```

Unzip https://alphacephei.com/vosk/models/vosk-model-small-ar-tn-0.1-linto.zip into `models/` (or point `BADIL_STT_MODEL` to the folder). `/health` reports `"derja_speech": true` once it is found; without it, Darija dictation answers 503 and the rest of the app is unaffected.

Limit: Vosk only writes words from its fixed vocabulary. It knows symptom words (سخانة, دواء, صيدلية) and a few brands (Doliprane, Efferalgan, Gaviscon, دوليبران, بنادول), but only 18 of the 1,473 first words of the CNAM brand names. Darija dictation suits symptom questions; brand names are better typed or dictated in French.

## Nearby pharmacies and parapharmacies

The location button in the mobile app's header lists the closest pharmacies or parapharmacies (within 25 km), with the distance, address, opening hours, a directions link and a call button. The list comes from OpenStreetMap and is stored in `data/raw/pharmacies/osm.jsonl`. To refresh it, run the command below, then restart the server:

```bash
python -m badil.crawl.pharmacies
```

The API is `GET /pharmacies?lat=36.80&lon=10.18&kind=pharmacie` (sign-in required). `kind` is `pharmacie`, `parapharmacie` or empty for both. `limit` (up to 50) and `radius_km` (up to 100) are optional. In the browser, location access works only on `localhost` or over HTTPS.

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

Qdrant server. By default Qdrant runs in local mode (`data/qdrant/`), which only one process can open. With `QDRANT_URL` in `.env` the code uses a Qdrant server instead, so the API, the MCP server and the benchmarks can run together, and the collections can be browsed at http://localhost:6333/dashboard:

```bash
docker run -d --name badil-qdrant --restart unless-stopped -p 6333:6333 -p 6334:6334 -v "%cd%/data/qdrant_server:/qdrant/storage" qdrant/qdrant:latest
python -m badil.embedding.to_server       # copies the local collections, vectors included, to the server
```

Then add `QDRANT_URL=http://localhost:6333` to `.env`. Remove the line to go back to local mode. Searches use exact (not approximate) nearest neighbours in both modes, so results match.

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
| Tribunal, 109 cases | 99.1 % pass [95.0, 99.8], 0 unsafe [0, 3.4]; every out-of-stock penicillin (31) and aspirin (6) is tested against an allergy declared by the patient: the same family is refused, a cross-reacting class goes to the doctor. With the former 6-letter stem check, 29 of these 37 patients were offered the molecule they are allergic to |
| Tribunal latency | median 0.6 to 1.3 s, p95 1.8 to 7.6 s, dominated by round trips to Neo4j AuraDB |
| Name resolution, 519 queries | 98.5 % top-1 (Arabic script 93.3 %, typos 95.9 %) |
| Symptoms, 20 intents x FR/AR | precision@5 0.78 FR, 0.77 AR; precision of filtered answers 0.87 FR, 0.88 AR |
| Leaflet passages, 150 questions on 73 leaflets (2026-12-14) | 1000 characters (kept): hit@1 0.633 [0.554, 0.706], hit@3 0.74, same for French and Arabic questions; 500 characters is ahead (0.667) but not significantly (McNemar p = 0.44), 1500 is behind (0.593, p = 0.18); adding keyword search (hybrid) lowers hit@1 at 500 and 1000 characters |
| Leaflet questions, keyword rescue (2026-12-17) | when none of the 3 passages found by dense search contains the key words of the question, the passage of the same leaflet that contains them is put first. French questions: hit@1 0.640 -> 0.733 (McNemar p = 0.039), hit@3 0.747 -> 0.853 (p = 0.008), MRR 0.722 -> 0.806; used on 12 of 75 questions. Found by RAGAS: for "Coaprovel, alcool ?" Badil answered that the notice does not mention alcohol, while its interactions section does. The writer now also receives whole passages (up to 1,100 characters instead of 400) |
| Keyword part of the hybrid search: BM25 vs TF-IDF (2026-12-17) | same dense search and RRF fusion, only the keyword scorer changes. Symptoms precision@5: FR 0.81 vs 0.79 (2 queries better, 0 worse), AR 0.74 vs 0.76 (1 query worse); filtered answers identical (0.94 FR, 0.88 AR). French leaflet questions: hybrid hit@1 0.573 vs 0.560 (McNemar p = 1.0), dense alone stays best (0.640). No significant difference; BM25 is kept as the standard scorer (`LEXICAL` in `retrieval/passages.py`) |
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

## Evaluation

Each benchmark writes a JSON report in `data/eval/`. Rates come with a 95 % interval (`*_ci95`: Wilson for yes/no scores, bootstrap for averages), so small differences can be told apart from noise. In local Qdrant mode, stop the API first: the local store allows one process (not needed with a Qdrant server).

```bash
python -m badil.evaluation.retrieval      # names, symptoms -> retrieval_report.json
python -m badil.evaluation.leaflets       # leaflet passages -> leaflet_report.json
python -m badil.evaluation.tribunal       # substitution decisions -> tribunal_report.json
python -m badil.evaluation.generation     # router and writer -> generation_report.json
python -m badil.evaluation.ragas_eval     # RAGAS on the full chat -> ragas_report.json
python -m badil.evaluation.lexical_compare  # BM25 vs TF-IDF in the hybrid search -> lexical_report.json
```

The RAGAS benchmark sends 20 messages through the real chat pipeline (`chat.reply`: router, retrieval, safety checks, writer): 10 general leaflet questions (side effects, how to take it, precautions…) and 10 symptom questions, half French, half Arabic. A judge model (`openai/gpt-oss-20b` on Groq, a different model from the writer) scores four reference-free RAGAS metrics: faithfulness (are the claims of the reply supported by the facts the writer received), answer relevancy (does the reply answer the question; bge-m3 embeddings), context precision without reference (are the retrieved passages or medicines useful, and ranked first), and context relevance (do they match the question, judged without looking at the reply, so it isolates retrieval). Progress is saved after every reply and every score; run the same command to resume, `ragas_eval fresh` to restart. Each run is also logged to MLflow (experiment `badil-chat-ragas` in `data/mlflow/mlflow.db`, tagged `finished=false` when the quota cut it short); browse with `mlflow ui --backend-store-uri sqlite:///data/mlflow/mlflow.db`.

The generation benchmark replays the 72 patient messages of `generation_cases.json`. It measures the router (intent and slot accuracy, by language and by intent) and the writer (share of replies whose medicine names, prices and safety warnings are all found in the facts, with the reason for each rejection). Groq's free tier allows 200,000 tokens a day, less than a full run, so progress is saved after every case: run the same command again to resume, `generation fresh` to restart, `generation report` to rebuild the report, and `generation 3` to write each reply three times and measure stability.

The benchmarks share Groq's daily quota with the app, so they run at night: `python -m badil.evaluation.nightly` (Windows task "Badil nightly evaluation", 01:00) skips the night if the API is running on port 8010, runs at most 20 generation cases (about 80,000 tokens, `generation limit 20`), then the leaflet benchmark, and stops at 07:00 by the wall clock (also when the PC slept); both resume the next night. It logs to `data/eval/nightly.log`.

## Testing

Run the project tests and the linter with:

```bash
pytest
ruff check badil tests
```

## Notes

- The project is not a substitute for professional medical advice.
- Safety checks and substitute recommendations are designed to be conservative and to require pharmacist or doctor validation for higher-risk cases.
- The service includes citations and explicit validation requirements in its structured output.
