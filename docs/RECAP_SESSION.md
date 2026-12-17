# Badil : récapitulatif pour reprendre le projet

État au 17/12/2026. Dossier du projet : `C:\Users\HP\Desktop\naj_projet` (Windows, PowerShell, Python 3.11).

## 1. Le projet en bref

Badil (بديل) est un assistant tunisien pour les médicaments. Projet de groupe : TEK-UP, Python for Data Science, groupe 3. Il permet de :

- trouver un remplaçant sûr à un médicament en rupture ou trop cher ;
- proposer des équivalents moins chers ;
- conseiller selon un symptôme ;
- répondre aux questions sur la notice ;
- trouver des produits de parapharmacie ;
- localiser la pharmacie ou la parapharmacie la plus proche ;
- créer des rappels de traitement dans un agenda.

Le chat marche en français, en arabe et en darija.

**Principe central : les décisions ne viennent jamais du LLM.** Le LLM fait au plus deux appels par message :
- un **routeur**, qui extrait l'intention, le médicament, la langue, les allergies, etc. ;
- un **rédacteur**, qui rédige à partir des faits.

Chaque réponse rédigée est contrôlée : noms, prix, stock, avertissements, questions obligatoires, « vente libre ». Si un contrôle échoue, Badil affiche une réponse modèle fixe.

## 2. Architecture et outils

| Partie | Dossier / fichier | Outils |
|---|---|---|
| Collecte | `badil/crawl/`, `badil/ingestion/` | requests, BeautifulSoup, pandas, API Overpass |
| Nettoyage et liaison, calcul des remplaçants | `badil/linking/` (`build.py`, `medtn_check.py`, `dawi_match.py`), `badil/safety/` | règles Python |
| Modèle d'équivalence | `badil/scorer/` | scikit-learn HistGradientBoosting + prédiction conforme (α = 0,05) |
| Graphe | `badil/graph/` (`load_neo4j.py`, `query.py`) | Neo4j AuraDB (gratuit) |
| Embeddings et index | `badil/embedding/` (`chunks.py`, `model.py`, `index.py`, `to_server.py`) | BAAI/bge-m3 (1024 dim, cosinus), Qdrant |
| Recherche | `badil/retrieval/` (`names.py`, `passages.py`, `lexical.py`, `translate.py`) | dense + BM25 fusionnés par RRF (k = 60) |
| Décision de substitution | `badil/tribunal/` (« Tribunal »), `badil/service.py` | LangGraph, sans LLM |
| Chat | `badil/api/` (`chat.py`, `writer.py`, `replies.py`, `allergy_check.py`, `prescription_check.py`, `speech.py`), `badil/llm.py` | Groq `openai/gpt-oss-120b`, secours `gpt-oss-20b`, `whisper-large-v3-turbo` |
| Pharmacies et rappels | `badil/locations.py` (chat), `badil/pharmacies.py` (panneau, ajouté par une coéquipière), `badil/schedule.py` | OpenStreetMap, liens Google Maps et Google Agenda, fichier .ics |
| API | `badil/web/` | Django 5.2 + DRF, port 8010, à lancer avec `--noreload` |
| Application | `mobile/` | Expo / React Native, port 8081 en web |
| Serveur MCP | `badil/mcp_server.py` | FastMCP (stdio), 8 outils |
| Évaluation | `badil/evaluation/`, `data/eval/`, `tests/` | pytest (224 tests qui passent) |

**Sources de données**

| Source | Contenu | Volume |
|---|---|---|
| CNAM | Liste des médicaments remboursés, du 17/06/2026 | 3 345 médicaments |
| med.tn | Dosage, forme, indication, statut « Tableau » d'ordonnance | 3 137 liens vérifiés |
| dawi.tn | Stock et prix | — |
| BDPM (France) | Notices officielles, et groupes de génériques pour entraîner le modèle d'équivalence | — |
| tunisiepara.com | Produits de parapharmacie | 2 615 produits |
| OpenStreetMap | Pharmacies (chat) | 798 |
| OpenStreetMap | Pharmacies et parapharmacies (panneau) | 877 |

**Graphe Neo4j**

| Élément | Nombre | Contenu |
|---|---|---|
| Nœud `Medicine` | 3 345 | Le médicament et ses propriétés |
| Nœud `Leaflet` | 799 | Une notice, de clé `molécule\|dose\|voie`, partagée par plusieurs médicaments |
| Lien `HAS_LEAFLET` | 2 664 | Ce médicament utilise cette notice |
| Lien `SUBSTITUTE` | 86 262 | Un remplacement possible, avec `tier`, `score`, `equivalence`, `price_ratio`, `out_of_stock`, `rank`, `safety_flags` |

Répartition des liens `SUBSTITUTE` par niveau de risque :
- **vert (20 184)** : même molécule, jugé équivalent, même dosage ; le pharmacien peut le délivrer ;
- **jaune (40 874)** : même molécule à vérifier, par le pharmacien ;
- **orange (25 204)** : autre molécule de la même classe ; seul le médecin décide.

**Collections Qdrant**

| Collection | Points | Contenu | Métadonnées |
|---|---|---|---|
| `medicine_names` | 3 345 | Nom et molécule de chaque médicament | `pct_code`, `brand_name`, `active_ingredient` |
| `medicine_chunks` | 18 167 | Indications et sections de notices, en morceaux de 1 000 caractères avec 1 phrase de chevauchement | `sources` (liste de `leaflet_key`, `section`, `chunk_index`, médicament représentant) |
| `parapharmacy_chunks` | 3 306 | Descriptions des produits | `url`, `name`, `section` |

Le `pct_code` relie Qdrant à Neo4j. Ce qui change (prix, stock, dates) reste dans Neo4j, pas dans Qdrant.

## 3. Ce qui a été fait pendant cette discussion

1. **Liens med.tn corrigés.** Le vérificateur `medtn_check.py` contrôle désormais les doses des combinaisons, la voie, les variantes (Extra, LP) et les volumes. Résultat : 413 liens corrigés, 137 retirés, 0 lien faux sur 3 137. Données, index et Neo4j ont été reconstruits, avec en plus le champ `prescription` sur chaque médicament.
2. **Classement par symptôme.** Traitements de crise avant traitements de fond (sauf si le patient parle de prévention), vente libre d'abord, hormones classées « avis médical ».
3. **Question sur l'ordonnance** (`prescription_check.py`). Badil demande une fois si le patient a une ordonnance. Sans ordonnance, il ne garde que les médicaments en vente libre (statut « Tableau » de med.tn).
4. **Nouveaux contrôles du rédacteur** :
   - `stock_contradiction` (un produit en rupture présenté comme disponible) ;
   - `false_otc` (un produit sur ordonnance présenté comme en vente libre) ;
   - `missing_question` et `unasked_question` (question d'ordonnance oubliée, ou question non demandée).
   Un bug de lecture des nombres a aussi été corrigé (« 20 » était lu « 2 »).
5. **Pharmacie la plus proche** : par la position (expo-location) ou par un nom de lieu. Distance calculée localement, position arrondie et jamais envoyée à l'extérieur. Disponible aussi comme outil MCP.
6. **Rappels de traitement** (`schedule.py`). Liens Google Agenda préremplis et fichier .ics, sans API ni compte Google. Comprend « demain » et « ghodwa ».
7. **Quota Groq.** Quand le quota de `gpt-oss-120b` est atteint, l'application bascule sur `gpt-oss-20b`.
8. **Conflits de fusion Git** corrigés dans `serializers.py` et `mobile/app.json`, après la fusion du travail « pharmacies et parapharmacies » d'une coéquipière.
9. **Rapport technique PDF** de 18 pages en français : `docs/Badil-Rapport-Technique.pdf` (source modifiable : le `.html` du même nom, imprimé en PDF avec Edge).
10. **Serveur Qdrant dans Docker.** Conteneur `badil-qdrant`, tableau de bord sur http://localhost:6333/dashboard, données dans `data/qdrant_server/`.
    - Le code utilise ce serveur si `QDRANT_URL` est défini dans `.env` (c'est le cas), sinon le mode local `data/qdrant/`.
    - La recherche vectorielle est exacte, donc les résultats sont identiques au mode local.
    - Copie des collections : `python -m badil.embedding.to_server`.
    - Avantage : Django, le serveur MCP et les évaluations peuvent tourner en même temps.
11. **BM25 à la place de TF-IDF** dans la recherche hybride (`retrieval/lexical.py`, constante `LEXICAL` dans `passages.py`).
    - Comparaison avec `lexical_compare` : aucune différence significative. BM25 est gardé car c'est le standard.
    - Les noms de médicaments gardent TF-IDF sur des morceaux de 2 à 4 lettres, qui tolère les fautes.
    - Les notices restent en recherche dense.
12. **Évaluation RAGAS ajoutée** (`badil/evaluation/ragas_eval.py`).
    - 20 messages passent par le vrai `chat.reply` : 10 questions de notice et 10 de symptôme, en français et en arabe.
    - Juge : `gpt-oss-20b` via l'API Groq compatible OpenAI, avec `max_tokens` 4096 et raisonnement réduit. `qwen3.8-27b` a été écarté (limite de 1 000 jetons de sortie par minute).
    - Métriques : faithfulness, answer_relevancy (embeddings bge-m3) et context_precision sans référence.
    - La progression est enregistrée ; la commande reprend là où elle s'était arrêtée. Elle a été ajoutée à `nightly.py`.
13. **Bugs trouvés grâce à RAGAS** (faithfulness 0 sur « Coaprovel + alcool »), tous deux corrigés :
    - **La recherche ratait le passage sur l'alcool.** Correctif : `keyword_rescue` dans `passages.py`. Si aucun des 3 passages trouvés ne contient les mots-clés de la question, celui de la même notice qui les contient passe en premier. Sur les questions en français : hit@1 de 0,640 à 0,733 (p = 0,039), hit@3 de 0,747 à 0,853 (p = 0,008).
    - **Le rédacteur ne voyait que les 400 premiers caractères de chaque passage.** Il reçoit maintenant jusqu'à 1 100 caractères (`MAX_PASSAGE_CHARS` dans `writer.py`).

La majorité de ce travail est committée : dernier commit `5a6e0e8 replacing the hybrid search`. Seuls `data/eval/ragas_report.json` et `ragas_runs.jsonl` sont modifiés sans être committés.

## 4. Résultats chiffrés actuels

| Évaluation | Résultat |
|---|---|
| Noms de médicaments (519 requêtes) | top-1 0,983, hit@5 0,996, « sûr mais faux » 0,6 %, arabe 0,90, fautes 0,96 |
| Symptômes, précision@5 (BM25) | FR 0,81, AR 0,74 ; précision des médicaments affichés FR 0,94, AR 0,88 |
| Modèle d'équivalence | AUC 0,975 ; à α = 0,05 : 4,1 % de faux « équivalent », 98,1 % des équivalents trouvés |
| Tribunal (109 cas de sécurité) | 99,1 % de réussite, 0 % de décision dangereuse, médiane 0,48 s |
| Génération (52 cas sur 72) | intention du routeur 100 %, réponses vérifiées 94,2 %, faits inventés 1,9 %, retour au modèle fixe 5,8 % |
| Découpage des notices | 1 000 caractères retenu (500 / 1 000 / 1 500 testés, différence non significative) |
| RAGAS | **pas encore de chiffres** (voir §5) |

## 5. Ce qui reste à faire

1. **Terminer RAGAS.**
   - Il reste à regénérer les 10 réponses sur les notices (effacées après la correction des deux bugs) et à calculer environ 60 scores.
   - Le juge est limité à 100 requêtes par jour, donc il faut environ 2 jours.
   - Commande : `python -m badil.evaluation.ragas_eval` (la tâche de nuit le fait aussi).
   - Les 10 réponses sur les symptômes datent d'avant le passage à BM25 ; l'effet est négligeable, mais il faut le signaler.
2. **Terminer l'évaluation de génération** : 52 cas sur 72 faits, `python -m badil.evaluation.generation`.
3. **Relancer le benchmark des notices**, en français et en arabe, pour mesurer le rattrapage par mots-clés sur les questions en arabe : `python -m badil.evaluation.leaflets`, ou `python -m badil.evaluation.lexical_compare all`. Les questions en arabe demandent environ 75 appels Groq pour la traduction.
4. **Mesurer la recherche par symptôme passée par le routeur** (`evaluate_patient_symptoms`) ; il faut du quota Groq.
5. **Mettre à jour le rapport PDF et le README** avec les chiffres RAGAS et le rattrapage par mots-clés.
6. **Fusionner les deux listes de pharmacies** : `locations.py` (798) et `pharmacies.py` (877).
7. **Limites connues :**
   - Efferalgan 80 mg suppositoire proposé à des adultes ;
   - Estima indiqué « vente libre » sur med.tn ;
   - la couverture OpenStreetMap est incomplète ;
   - la darija est peu évaluée (3 cas).

## 6. Contraintes et préférences de l'utilisatrice

- Ne jamais commit ni push sans demande explicite. Pas de ligne « Co-Authored-By: Claude ».
- Style de code : peu de commentaires, pas d'emojis, structure propre. Valider chaque étape, chiffres à l'appui, avant de passer à la suivante.
- Les secrets sont dans `.env` (`NEO4J_*`, `GROQ_API_KEY`, `QDRANT_URL`) : ne jamais les afficher. Le compte de test est dans `data/app/test_account.json`, non versionné.
- Les décisions ne viennent jamais du LLM.
- Groq gratuit : 100 requêtes par jour et par modèle, 8 000 jetons par minute. Les évaluations et l'application se partagent ce quota.
- Ne pas arrêter les autres projets de l'utilisatrice (Khotwa sur le port 8000, skin-detector, etc.) : n'arrêter que ce qu'on a lancé soi-même.
- Une tâche Windows « Badil nightly evaluation » tourne à 01:00 (génération, notices, RAGAS).
- Répondre en français.

## 7. Lancer le projet

```powershell
cd C:\Users\HP\Desktop\naj_projet
python manage.py runserver 0.0.0.0:8010 --noreload     # attendre "Starting development server"
cd mobile; npx expo start --web --port 8081
python -m pytest -q                                    # 224 tests
```

Docker Desktop doit tourner pour le serveur Qdrant. Pour revenir au mode local, retirer `QDRANT_URL` de `.env`.

Pour ouvrir le graphe : console.neo4j.io, outil Query, puis par exemple :
`MATCH (m:Medicine)-[r:SUBSTITUTE]->(s) WHERE m.brand_name STARTS WITH 'DOLIPRANE' RETURN m,r,s LIMIT 25`
