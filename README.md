# IncidentIQ AI

**An AI triage layer for IT help desks.** IncidentIQ reads a support ticket, predicts its category, and uses the model's confidence to decide whether the ticket can be routed automatically or needs a person. It also finds similar past tickets and can ask a local LLM for a summary, possible causes, troubleshooting steps and a suggested priority. Uncertain tickets go to a review page where a person picks the right category with one click.

Everything runs on your own computer for free: scikit-learn, sentence embeddings and a local Ollama LLM (llama3.2:3b). There are no paid APIs, and no ticket text leaves the machine.

![Dashboard](docs/screenshots/dashboard.png)

---

## 1. The problem

In many IT help desks, a person reads every new ticket, decides what kind of problem it is and picks the team that should handle it. That first step is repetitive, slow when volume spikes, and inconsistent between agents. Tickets that go to the wrong team bounce around and take longer to resolve.

## 2. Objectives

- Classify tickets into the help desk's categories **fast and accurately** enough to be useful.
- **Know when the model is unsure** and send those tickets to a person instead of guessing.
- Measure, on held-out data, how accurate each routing level really is.
- Help agents with **similar past tickets** and **AI suggestions** for a single ticket.
- Process **thousands of tickets** from a CSV in seconds.
- Keep it **free and local**, and easy to start (one command, or Docker).

## 3. What it is, and what it is not

IncidentIQ is **not** a help desk replacement. It is a triage layer that sits **in front of** an existing help desk:

```
Employee -> Help desk (e.g. ServiceNow / Jira / Zendesk) --new ticket--> IncidentIQ  POST /triage
                                                          <-- category, team, routing --
            The help desk assigns the ticket:  auto_route -> team,  agent_confirm -> team agent checks,
                                               needs_human -> Service Desk triage queue
```

This project has **no real ServiceNow or Jira connector**. The `/triage` endpoint is the integration point. `helpdesk_demo.py` plays the help desk: it sends five example tickets to `/triage` and prints where each one would go.

## 4. Features

| Feature | How | Speed |
|---|---|---|
| **Classify** a ticket into 8 categories | TF-IDF + Logistic Regression, tuned with GridSearchCV | about 1 ms |
| **Route** by confidence | 90% or more: auto-route. 60–90%: an agent confirms. Below 60%: a human decides | instant |
| **Suggest a team** | A fixed category → team table (`backend/app/ml.py`); uncertain tickets go to the triage queue | instant |
| **Similar past tickets** | Sentence embeddings (all-MiniLM-L6-v2) + cosine similarity over 47,837 tickets | about 50 ms |
| **AI assistant** (RAG) | Ollama llama3.2:3b gets the ticket, its category and similar tickets, and returns structured JSON | about 10–15 s on a laptop CPU |
| **Priority suggestion** | The LLM judges *impact* and *urgency*; a fixed ITIL-style matrix in code turns them into Low / Medium / High / Critical | – |
| **Bulk CSV upload** (up to 200,000 rows, 50 MB) | Classifier only, no LLM. Works in chunks of 10,000 rows: one model call and one bulk INSERT per chunk | 47,837 tickets in about 4 s (measured on a cloud CPU) |
| **Human review** | Uncertain tickets wait on a Review page, where a person clicks the right category | one click |
| **History, search, export, dashboard** | Search by id or words, filters, ticket details, CSV export, live stats | – |

## 5. Architecture

```
React (Vite) website  ──HTTP/JSON──▶  FastAPI backend  ──▶  classifier.joblib      (scikit-learn pipeline)
 Analyze a ticket                      /classify /triage      ticket_embeddings.npy  (sentence-transformers)
 Upload CSV                            /similar               Ollama llama3.2:3b     (local LLM, port 11434)
 Review                                /assist /analyze       SQLite or PostgreSQL   (SQLAlchemy)
 History                               /upload-csv /history /review-queue /stats /export-csv
 Dashboard
```

Locally, `run_server.py` builds the website once, and FastAPI serves both the website and the API on one address. In Docker, nginx serves the website and the backend uses PostgreSQL.

| Backend file | Responsibility |
|---|---|
| `backend/app/main.py` | API endpoints, CSV upload, serving the website |
| `backend/app/ml.py` | Classifier, routing thresholds, team mapping, routing quality on the test set |
| `backend/app/search.py` | Semantic search over the embeddings |
| `backend/app/assistant.py` | Prompt, Ollama call, priority matrix |
| `backend/app/db.py` | Database table and queries |
| `backend/app/schemas.py` | Request and response models (validation and the `/docs` page) |
| `backend/app/config.py` | Paths and settings from environment variables |

## 6. Tech stack

- **ML:** Python, pandas, scikit-learn (TF-IDF, Logistic Regression, Linear SVM, GridSearchCV), Jupyter notebooks
- **Embeddings:** sentence-transformers (all-MiniLM-L6-v2), NumPy
- **LLM:** Ollama with llama3.2:3b (local, structured JSON output)
- **Backend:** FastAPI, Pydantic, Uvicorn, SQLAlchemy 2, SQLite and PostgreSQL (psycopg)
- **Frontend:** React 19 and Vite, plain CSS (no UI library)
- **DevOps:** Docker, Docker Compose, nginx, pytest

## 7. Classification and confidence-based routing

1. **Cleaning:** lowercase the text and keep only letters and digits (`clean_text` in `backend/app/ml.py`, identical to notebook 01).
2. **Features:** TF-IDF turns each ticket into weights for words and word pairs. It sits *inside* the scikit-learn Pipeline, so it is fitted on the training data only.
3. **Model:** Logistic Regression, tuned with 3-fold GridSearchCV on the training set (scoring: macro F1). The app uses Logistic Regression because it gives probabilities (`predict_proba`). The tuned Linear SVM scored the same accuracy but doesn't give probabilities.
4. **Routing:** the highest probability is the model's **confidence**.

| Confidence | Routing | What happens |
|---|---|---|
| 90% or more | `auto_route` | Sent straight to the category's team |
| 60–90% | `agent_confirm` | Sent to the team; an agent checks the category |
| Below 60% | `needs_human` | Goes to the Service Desk triage queue and the Review page |

**Confidence is not accuracy.** Confidence is the model's own probability for one ticket. Accuracy is measured: how often the predicted category was correct on labeled tickets. Section 10 shows the measured accuracy for each confidence level.

## 8. Human-in-the-loop review

- The **Review** page lists tickets that were not auto-routed and not reviewed yet. You can switch between "Needs a human" and "Agent should confirm".
- Each ticket shows the model's top 3 guesses as buttons, plus "Other...". One click saves the human's category with a timestamp, and the ticket leaves the queue.
- The human's category wins everywhere: in History, in the CSV export and in the suggested team.
- The dashboard shows how often reviewers kept the model's category. The saved reviews are labeled data for retraining later; retraining is not automated yet.

## 9. AI assistant, embeddings and RAG

- **Embeddings:** notebook 03 turned every ticket in the dataset into a vector of 384 numbers with all-MiniLM-L6-v2. A new ticket gets a vector the same way, and cosine similarity finds the closest past tickets by meaning, not just by shared words.
- **RAG:** for "Analyze with AI", the backend sends the LLM the ticket, the predicted category and the 3 most similar past tickets. It asks for JSON with a fixed schema: summary, symptoms, possible causes, troubleshooting steps, impact and urgency.
- **Priority:** the LLM only judges impact and urgency. The priority itself comes from a fixed matrix in code, so it is consistent and explainable.
- **Honest limits:** the answers are **suggestions from a small local model, not verified facts**, and the website labels them "Verify before acting". The dataset has no resolution notes, so similar tickets show what a problem looked like, not how it was fixed.
- If Ollama is not running, everything except the AI assistant keeps working, and the API returns a clear 503 message.

## 10. Evaluation and actual metrics

**Dataset:** 47,837 IT tickets in 8 categories (see section 19). Duplicates and texts with conflicting labels are removed first. An **80/20 stratified split** (random_state 42) then gives a held-out **test set of 9,568 tickets** that the model never saw during training or tuning.

**Classifiers on the test set** (`models/model_comparison.csv`, from notebook 01):

| Model | Accuracy | Macro precision | Macro recall | Macro F1 |
|---|---|---|---|---|
| Logistic Regression | 0.855 | 0.844 | 0.875 | 0.858 |
| Linear SVM | 0.858 | 0.859 | 0.864 | 0.861 |
| **Logistic Regression (tuned), used in the app** | **0.866** | **0.864** | **0.873** | **0.868** |
| Linear SVM (tuned) | 0.866 | 0.861 | 0.871 | 0.865 |

For comparison, always guessing the biggest category ("Hardware") gives 0.285 accuracy.

**Accuracy per routing level**, on the same test set. `routing_quality()` computes this live and the dashboard shows it:

| Routing level | Share of test tickets | Accuracy |
|---|---|---|
| Auto-route (90% or more) | 50.5% | **98.6%** |
| Agent confirms (60–90%) | 29.6% | 85.5% |
| Needs a human (below 60%) | 19.9% | 57.9% |
| All tickets | 100% | 86.6% |

So about half of the tickets can be routed without a person at 98.6% accuracy. The uncertain ones, where the model is right only 58% of the time, go to a human.

**ML vs LLM for classification** (`models/ml_vs_llm_comparison.csv`, from notebook 02, on a stratified sample of 200 test tickets):

| Approach | Accuracy | Macro F1 | Time per ticket |
|---|---|---|---|
| Logistic Regression | 0.880 | 0.884 | 0.06 ms |
| Linear SVM | 0.880 | 0.883 | 0.07 ms |
| LLM zero-shot (llama3.2:3b) | 0.365 | 0.358 | about 3.6 s |
| LLM few-shot, 3 examples per category | 0.435 | 0.475 | about 3.5 s |

The ML models score higher on this 200-ticket sample (0.88) than on the full test set (0.866) because a small sample varies more. **Takeaway:** for a fixed set of categories with lots of labeled data, a classic ML model is far more accurate and tens of thousands of times faster than a small general LLM. So the app uses ML for classification, and the LLM only where language helps: explaining one ticket at a time.

**Semantic search:** the nearest past ticket has the same category 82.6% of the time (notebook 03, self-matches excluded). Note that the search index contains all 47,837 tickets, including the test set.

## 11. Screenshots

| Analyze a ticket | Upload CSV |
|---|---|
| ![Analyze](docs/screenshots/analyze.png) | ![Upload results](docs/screenshots/upload.png) |

| Review | History with ticket details |
|---|---|
| ![Review](docs/screenshots/review.png) | ![History](docs/screenshots/history.png) |

The screenshots show the 9,568-ticket test set uploaded into an empty database. The Analyze screenshot shows the classifier only, because the AI assistant needs Ollama running.

## 12. Project structure

```
IncidentIQ/
├── backend/
│   ├── app/                 FastAPI app: main, ml, search, assistant, db, schemas, config
│   ├── Dockerfile
│   └── requirements.txt     backend-only libraries (used by Docker)
├── frontend/
│   ├── src/                 React app: App.jsx, api.js, components.jsx, constants.js, styles.css
│   │   └── pages/           AnalyzePage, UploadPage, ReviewPage, HistoryPage, DashboardPage
│   ├── Dockerfile           builds with Node, serves with nginx
│   └── package.json
├── notebooks/
│   ├── 01_train_classifier.ipynb    cleaning, split, TF-IDF + LR/SVM, tuning, saves the model
│   ├── 02_llm_classification.ipynb  LLM zero-shot and few-shot vs ML
│   ├── 03_semantic_search.ipynb     builds the embedding search index
│   └── 04_more_data.ipynb           optional: does a second dataset help? (measures only)
├── tests/                   pytest API tests (no Ollama needed)
├── docs/                    step-by-step guides (step1–step5) and screenshots
├── data/                    dataset, test set and local database (not in Git, see data/README.md)
├── models/                  trained models and search index (not in Git, see models/README.md)
├── run_server.py            one command to start the website and the API locally
├── helpdesk_demo.py         simulates a help desk calling /triage
├── prepare_external_test.py optional: prepares a second public dataset for testing
├── docker-compose.yml       PostgreSQL + backend + frontend
├── .env.example             all settings, with safe defaults
├── requirements.txt         what the app needs to run (also what Vercel installs)
├── requirements-dev.txt     + notebooks, similar-ticket search, PostgreSQL and tests
├── index.py, vercel.json    entry point and settings for the Vercel demo
└── .python-version          Python version for Vercel
```

## 13. Prerequisites

- **Python 3.12 or 3.13**
- **Node.js 22 LTS** (or 20.19+), to build the website
- **Ollama** with the model: `ollama pull llama3.2:3b` (only needed for the AI assistant)
- **The dataset** from Kaggle (section 19)
- **Docker Desktop** (only for the Docker setup)

## 14. Local installation

The data and the trained models are not in this repository, so the first run has a few one-time steps.

```bash
# 1. Python environment
python -m venv .venv
# Windows:  .venv\Scripts\activate        macOS/Linux:  source .venv/bin/activate
pip install -r requirements-dev.txt

# 2. Dataset: download the CSV from Kaggle (section 19) into data/

# 3. Train the model and build the search index: run these notebooks top to bottom
#    notebooks/01_train_classifier.ipynb   -> models/classifier.joblib, data/test_set.csv
#    notebooks/03_semantic_search.ipynb    -> models/ticket_embeddings.npy, models/search_tickets.csv
#    (notebook 02, the LLM comparison, is optional)

# 4. Start everything
python run_server.py
```

Open **http://127.0.0.1:8000** for the website, or **http://127.0.0.1:8000/docs** for the interactive API docs. The first start runs `npm install` and builds the website; later starts reuse the build unless something in `frontend/` changed. Start the Ollama app if you want the AI assistant.

While changing the website's code, `npm run dev` inside `frontend/` shows changes instantly at http://localhost:5173.

## 15. Docker

You need Docker Desktop, the `models/` and `data/` folders from the steps above, and Ollama running on your computer. The backend container reaches Ollama through `host.docker.internal`.

```bash
cp .env.example .env      # optional: change POSTGRES_PASSWORD and other settings
docker compose up --build
```

- Website: http://localhost:3000 (nginx)
- API: http://localhost:8000/docs
- Data is stored in PostgreSQL (a Docker volume), not in SQLite.

`models/` and `data/` are mounted read-only, so the images contain neither the models nor the data.

### Live demo on Vercel

The public demo runs the same code on Vercel. `backend/app/config.py` sees the `VERCEL` environment variable and switches to demo mode:

| Part | Local version | Vercel demo |
|---|---|---|
| Classifier, routing, triage, review, history, dashboard | yes | yes, same model |
| AI assistant | Ollama llama3.2:3b on your computer | Groq-hosted model (`openai/gpt-oss-20b`), same prompt, schema and priority matrix |
| Similar past tickets (RAG context) | yes | no: the embedding model needs PyTorch, too big for Vercel's 500 MB function limit, so the AI answers from the ticket alone |
| Database | SQLite file or PostgreSQL | SQLite in `/tmp`: shared by visitors, reset when Vercel restarts the function |
| "Clear all data" | yes | turned off (no login in the demo) |
| CSV upload | up to 50 MB | up to 4 MB (Vercel's request limit) and 20,000 rows |

The demo needs the trained `models/classifier.joblib` and `models/routing_quality.json` (the dashboard's accuracy table, saved from the test set, no ticket text) in the repository.

To deploy your own copy: import the repository at [vercel.com/new](https://vercel.com/new), add the environment variable `GROQ_API_KEY` (a free key from [console.groq.com](https://console.groq.com)), and deploy. `vercel.json` builds the website and keeps the notebooks, data and tests out of the function.

## 16. API endpoints

Full interactive documentation: http://127.0.0.1:8000/docs

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Is the server running, and is search loaded? |
| POST | `/triage` | **For a help desk:** category, team, routing and whether a human must check |
| POST | `/classify` | Category, confidence, routing and top 3. Saved to history |
| POST | `/similar` | Most similar past tickets |
| POST | `/assist` | LLM analysis for one ticket (optionally saved on a history row) |
| POST | `/analyze` | classify + similar + LLM in one call |
| POST | `/upload-csv` | Classify and save every row of a CSV (the text column is detected automatically) |
| GET | `/history` | Saved tickets with search, filters (category, routing, reviewed, id range) and paging |
| GET | `/history/{id}` | One ticket with its top 3 guesses and suggested team |
| GET | `/review-queue` | Unreviewed tickets for `needs_human` (the default) or `agent_confirm` |
| POST | `/history/{id}/review` | Save the category a human picked |
| GET | `/export-csv` | Download history as CSV (same filters as `/history`) |
| GET | `/stats` | Dashboard numbers |
| GET | `/model-info` | Categories, model metrics and accuracy per routing level |
| DELETE | `/history` | Delete all saved tickets (to start a demo clean) |

**Examples**

```bash
# A help desk sends a new ticket
curl -X POST http://127.0.0.1:8000/triage -H "Content-Type: application/json" \
  -d '{"external_id": "INC0012345", "subject": "Locked out", "description": "I cannot sign in to my email, it says my account is locked"}'
# Response shape (values depend on the ticket):
# {"external_id":"INC0012345","incidentiq_id":42,"category":"Access","confidence":0.97,"routing":"auto_route",
#  "suggested_team":"Identity & Access","assign_to":"Identity & Access","needs_human":false,"top_predictions":[...]}

# Classify one ticket
curl -X POST http://127.0.0.1:8000/classify -H "Content-Type: application/json" \
  -d '{"text": "My laptop screen keeps flickering"}'

# Upload a CSV
curl -X POST http://127.0.0.1:8000/upload-csv -F "file=@tickets.csv"

# Tickets waiting for a human, then save a review
curl "http://127.0.0.1:8000/review-queue?routing=needs_human&limit=5"
curl -X POST http://127.0.0.1:8000/history/42/review -H "Content-Type: application/json" -d '{"category": "Access"}'
```

Run `python helpdesk_demo.py` while the server is running to see real `/triage` results.

## 17. Environment variables

Every setting has a working default; see `.env.example`. Docker Compose reads a `.env` file automatically. Without Docker, set them in your terminal, because the backend does not load `.env` by itself.

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | SQLite file `data/incidentiq.db` | Database (SQLite file or PostgreSQL URL) |
| `OLLAMA_URL` | `http://localhost:11434` | Where Ollama runs |
| `LLM_MODEL` | `llama3.2:3b` | Ollama model for the assistant |
| `LLM_PROVIDER` | `ollama` (`groq` on Vercel) | Where the assistant's LLM runs |
| `GROQ_API_KEY` | none | Secret key for Groq. Set it in Vercel's settings, never in the code |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | Groq model for the assistant |
| `DEMO_MODE` | `0` (`1` on Vercel) | Public-demo limits: no "Clear all data", smaller uploads |
| `CORS_ORIGINS` | localhost:5173 and :3000 | Websites allowed to call the API |
| `MAX_UPLOAD_MB` | `50` | Largest CSV accepted |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `incidentiq` | PostgreSQL container (Docker only). Change the password for anything beyond a local demo |
| `VITE_API_URL` | `http://localhost:8000` | API address baked into the Docker website build |

## 18. Testing

```bash
python -m pytest              # 32 tests
```

- The tests use a temporary SQLite database, so they never touch your data.
- The LLM call is replaced with a fake answer (`monkeypatch`), so Ollama is not needed and the tests are fast.
- They need `models/classifier.joblib`. The routing-quality test is skipped if `data/test_set.csv` is missing.
- To run the same tests against PostgreSQL, set `TEST_DATABASE_URL`, e.g. `postgresql+psycopg://user:password@localhost:5432/incidentiq_test`. Use an empty database, because the tests delete its data.

What they check: routing thresholds and the priority matrix, `/classify`, `/triage`, and `/assist`, including the 503 when Ollama is down and a clear message when the model is missing. They also cover CSV upload (text column detection, empty rows, the size limit), history search and filters (invalid values give 422), ticket details, the review queue, stats, export and clearing the data.

## 19. Dataset, source and license

- **Training data:** "IT Service Ticket Classification Dataset" by *adisongoh* on Kaggle (`all_tickets_processed_improved_v3.csv`, 47,837 tickets, 8 categories). Download it from Kaggle into `data/`; `docs/step1_guide.md`, Part B, has the steps.
- **The dataset is not included in this repository.** Please check its license and terms on the Kaggle page before using or redistributing it. The trained models and the search index are not included either, because they are derived from the dataset; the notebooks recreate them.
- **Optional second dataset:** `prepare_external_test.py` prepares a sample of "customer-support-tickets" by *Tobi-Bueck* on Hugging Face (CC BY-NC 4.0: non-commercial use only, attribution required) to test the model on tickets from a different source. `notebooks/04_more_data.ipynb` uses the same dataset (file `aa_dataset-tickets-multi-lang-5-2-50-version.csv`) to measure whether adding mapped tickets to training helps. It does not change the saved model.

## 20. Limitations and future work

**Limitations**
- **Noisy labels:** many "can't log into my laptop" tickets are labeled Hardware rather than Access. About 87% accuracy looks close to the ceiling for this data.
- **Other help desks need retraining:** the model learned this dataset's 8 categories and writing style. Tickets from another company land much more often in "needs a human".
- **No resolution notes** in the data, so similar tickets can't show how a problem was fixed, and the AI's troubleshooting steps are general suggestions.
- **Priority can't be measured,** because the data has no priority labels.
- **A 3B LLM on a CPU** is slow (10–15 s) and sometimes generic.
- **No login or roles:** anyone who can reach the server can review tickets or delete all data (`DELETE /history`). It is meant to run locally.
- **No real help desk connector:** `/triage` is the integration point, and `helpdesk_demo.py` only simulates a help desk.
- **The search index includes the test-set tickets,** so similar-ticket results for a test ticket can include the ticket itself.
- The database migration for the review columns is a small hand-written step; a larger project would use Alembic.

**Future work**
- Retrain on the human-reviewed categories (they are already saved).
- Add authentication and roles, and protect `DELETE /history`.
- A real ServiceNow or Jira connector (webhook in, assignment update out).
- Calibrate the thresholds per category, and monitor drift on new tickets.
- Run the tests in CI on every push; deploy with a managed PostgreSQL and a GPU-backed LLM.

---

### About this project

Built as a learning and portfolio project. I used an AI coding assistant (Claude) to help write and review code and documentation. The notebooks and `docs/` document the design decisions, experiments and results, and every metric above comes from the saved evaluation files or from the code that computes it.
