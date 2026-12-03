# Step 3 guide: the backend

Until now, your model only lived inside a notebook. Only you could use it, by running cells.
In Step 3 we turn it into a **backend**: a small server that any app (our React website in Step 4) can ask
"what category is this ticket?" and get an answer back.

We build it in 4 small parts:
- **3a. Classify a ticket** ✅
- **3b. Find similar past tickets (embeddings)** ✅
- **3c. AI assistant: summary and suggested fixes (Ollama + RAG)** ← see Part 3c below
- 3d. Database: history, bulk CSV upload, dashboard stats

---

## Part 3a. Your first API

### The idea in one picture
```
 Website (Step 4)                         Backend (your Python code)
 ────────────────                         ──────────────────────────
 Agent types a ticket  ── request ──►     POST /classify
                                          {"text": "laptop screen flickering"}
                                                    │
                                          model.predict_proba(...)
                                                    │
 Shows "Hardware 96%"  ◄── response ──    {"category": "Hardware", "confidence": 0.96, ...}
```

### Words you need
- **API (Application Programming Interface):** a set of URLs that programs can call to get things done. Like a restaurant menu: you don't go into the kitchen, you order from the menu and get food back.
- **Endpoint:** one item on that menu, for example `/classify`.
- **GET vs POST:** GET means "give me information" (`/health`, `/model-info`). POST means "here's some data, do something with it" (`/classify` receives a ticket).
- **JSON:** the text format data travels in. It looks like a Python dictionary: `{"text": "printer jammed"}`.
- **FastAPI:** the Python library we use to build the API. It's fast, simple, and builds a test page for you automatically.
- **Uvicorn:** the program that actually runs the server and listens for requests.
- **Pydantic models** (`TicketIn`, `ClassifyOut` in `main.py`): describe exactly what JSON must come in and what goes out. If someone sends bad input (like an empty ticket), FastAPI rejects it automatically with error **422**. You don't write any checking code yourself.

### The files
```
IncidentIQ/
  backend/
    app/
      ml.py     ← loads the model, cleans text, makes predictions
      main.py   ← the API: endpoints, input/output shapes
```
Why two files? `ml.py` is about the **model**, and `main.py` is about the **web**. Keeping them separate makes each one easy to read and test. It's called **separation of concerns**.

### The three endpoints
| Endpoint | Method | What it does |
|---|---|---|
| `/health` | GET | Returns `{"status": "ok"}`, a quick "are you alive?" check |
| `/classify` | POST | Takes a ticket, returns category, confidence, routing and top 3 |
| `/model-info` | GET | Returns the 8 categories and your accuracy metrics from notebook 01 |

### The routing field (your idea from earlier)
`/classify` also returns **routing**, based on confidence:
- **90% or more → `auto_route`:** safe to send straight to the team
- **60 to 90% → `agent_confirm`:** suggest it, and an agent clicks to confirm
- **below 60% → `needs_human`:** an agent decides, using the top 3 as hints

You can change the two numbers at the top of `ml.py`.

### Why we load the model once at startup
Loading the 13 MB model file takes a moment. If we loaded it on every request, each prediction would be slow.
The `lifespan` function in `main.py` loads it **once** when the server starts and keeps it in memory.
Every request after that takes only milliseconds.

---

## Run it (10 minutes)

1. Open the IncidentIQ folder in VS Code and open a terminal (**Terminal > New Terminal**).
2. Install the two new libraries:
   ```
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. Start the server:
   ```
   .venv\Scripts\python.exe -m uvicorn backend.app.main:app --reload
   ```
   You should see `Model loaded. Categories: [...]` and `Uvicorn running on http://127.0.0.1:8000`.
   Leave this terminal running. The server lives as long as it's open. Press **Ctrl + C** to stop it.
   (`--reload` restarts the server automatically when you edit the code.)
4. Open your browser and go to **http://127.0.0.1:8000/docs**
5. You'll see your API's interactive test page (called **Swagger UI**, generated automatically by FastAPI). Try:
   - Click **POST /classify**, then **Try it out**
   - Replace the example text with your own ticket, then click **Execute**
   - Scroll down to see the response: category, confidence, routing and top 3
   - Also try **GET /model-info** and **GET /health**
   - Try sending text `"hi"`, which is too short. You'll get error **422**: FastAPI checked the input for you.

**Words in the address:** `127.0.0.1` (also called `localhost`) means "this computer". `8000` is the **port**, like a door number, so several servers can run on one computer.

---

## Interview questions

1. **Why put the model behind an API instead of using it in the notebook?**
   So any application can use it, like a website, another service, or a script, without knowing anything about Python or scikit-learn. The frontend just sends JSON and gets JSON back.

2. **Why FastAPI?**
   It's fast, Python-native (so it works directly with scikit-learn), checks input automatically with Pydantic, and generates interactive documentation at `/docs` for free.

3. **How do you avoid slow predictions?**
   The model is loaded once at server startup (the lifespan function) and kept in memory, so each request only runs the prediction, which takes milliseconds.

4. **What happens if someone sends bad input?**
   Pydantic validates the request. An empty or too-short ticket is rejected with HTTP 422 before my code even runs.

5. **What does the routing field do?**
   It turns the confidence score into an action: auto-route at 90% or more, ask an agent to confirm between 60% and 90%, and send to a human below 60%. That gives automation without blindly trusting uncertain predictions.

6. **Why is the text cleaned in `ml.py` too?**
   The model learned from cleaned text, so new tickets must be cleaned exactly the same way. Otherwise the model sees different input than it was trained on, which is called training/serving skew.

---

## Part 3b. Find similar past tickets (semantic search)

### The idea in one sentence
Turn every ticket into a list of numbers that represents its **meaning**, then find the past tickets whose numbers are closest to the new one.

### Why not just search for matching words?
| New ticket | Past ticket | Shared words | Same problem? |
|---|---|---|---|
| "I can't log in to my account" | "unable to sign in, access denied" | almost none | **yes** |

A word search (or TF-IDF) would miss this. Embeddings catch it, because "log in" and "sign in" mean the same thing.

### Words you need
- **Embedding:** a list of numbers (384 for our model) that represents the meaning of a sentence. Similar meaning gives similar numbers.
- **Sentence Transformer** (`all-MiniLM-L6-v2`): a pretrained AI model that creates embeddings. It already learned English from millions of sentences, and we don't train it at all.
- **Cosine similarity:** a score for how close two embeddings are. 1 means same meaning, around 0 means unrelated.
- **Search index:** all past tickets' embeddings, computed once and saved, so each search only has to embed the new ticket.

### Everyday analogy
Imagine putting every ticket as a dot on a giant map, where tickets about the same problem sit close together.
Login problems cluster in one area, printer problems in another. A new ticket gets placed on the map,
and we return the 5 nearest dots. The embedding is the dot's coordinates (just 384 of them instead of 2).

### What's new in the project
| File | What it does |
|---|---|
| `notebooks/03_semantic_search.ipynb` | Shows embeddings vs TF-IDF on small examples, embeds all 47,837 tickets once, tests the search, and saves the index |
| `backend/app/search.py` | Loads the saved index and searches it |
| `backend/app/main.py` | New endpoint **POST /similar** |

### Run it
1. Close any open tabs of files in the IncidentIQ folder, then install the new library (it's big, about 500 MB with its dependencies, so give it a few minutes):
   ```
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
2. Open `notebooks/03_semantic_search.ipynb` and **Run All**. The embedding step takes about 5 to 15 minutes, with a progress bar.
3. Restart the backend (Ctrl + C, then ▶ Run `run_server.py`). You should see **"Search index loaded: 47837 past tickets"**.
4. In `/docs`, try **POST /similar** with a ticket like `"I can't sign in to my account"`.

### A limitation to be honest about
Our dataset has the ticket text and category, but **no resolution** (how each ticket was fixed). In a real help desk you'd store
the resolution notes too, so "similar tickets" would also show "how we fixed it last time". The search works the same way. You'd just return one more column.

### Interview questions
1. **What's the difference between TF-IDF and embeddings?**
   TF-IDF counts words, so it only matches tickets that share words. Embeddings come from a pretrained neural network and capture meaning, so "can't log in" and "unable to sign in" are close even with different words.

2. **Why use TF-IDF for classification but embeddings for search?**
   For classification, category words are very distinctive, and TF-IDF with a linear model was fast and 86% accurate. For search, users describe the same problem in different words, so meaning matters more than exact words.

3. **How does the search work, step by step?**
   All past tickets are embedded once and saved (the index). For a new ticket, I embed it, compute cosine similarity with every past ticket in one matrix multiplication, and return the top 5.

4. **Why normalize the embeddings?**
   When every vector has length 1, cosine similarity is just a dot product, which is very fast to compute for all tickets at once.

5. **How did you check that the search works?**
   Nearest-neighbor agreement: for 1,000 random tickets, I checked how often the closest other ticket has the same category. It was 82.6%, far above the 28.5% baseline, even though the embedding model never saw our labels.

6. **Would this scale to millions of tickets?**
   Comparing with every ticket gets slow at millions. Then you'd use a vector database or an approximate nearest-neighbor library like FAISS, which finds close matches without checking every ticket.

---

## Part 3c. The AI assistant (RAG)

### The idea in one sentence
When an agent asks for help with **one** ticket, we find similar past tickets, hand them to the LLM together with the new ticket,
and the LLM writes a short briefing: summary, symptoms, possible causes, troubleshooting steps and a suggested priority.

### What is RAG?
**RAG = Retrieval-Augmented Generation.** Three steps:
1. **Retrieve:** find relevant information (our similar past tickets from 3b)
2. **Augment:** add it to the prompt
3. **Generate:** the LLM writes its answer using that extra information

**Everyday analogy:** a new help desk employee is about to answer a ticket. Before answering, a colleague hands them
5 old tickets about the same problem. The answer is much better informed. The LLM is the new employee, and semantic search is the helpful colleague.

**Why not just ask the LLM directly?** The LLM knows general IT, but nothing about **your** company. RAG gives it your company's
history without any training. It's the most common way companies use LLMs with their own data.

### How one /analyze request works
```
Ticket text
   │
   ├─► 1. Classifier (3a)         → "Access, 65%"            (milliseconds)
   ├─► 2. Semantic search (3b)    → 5 similar past tickets    (milliseconds)
   │
   └─► 3. LLM (Ollama) gets: ticket + category + 5 similar tickets
                         returns: summary, symptoms, causes, steps, priority   (several seconds)
```

### Things to notice in `backend/app/assistant.py`
- **The prompt (SYSTEM_PROMPT):** tells the LLM its role, the rules (be practical, admit when the ticket is too vague), and what each priority level means. Clear definitions give more consistent priorities.
- **Structured output (ANSWER_SCHEMA):** like notebook 02, the LLM must answer in a fixed JSON shape, so the website can show each part in its own box.
- **temperature = 0.2:** a little variety in wording, but mostly consistent answers.
- **Error handling:** if Ollama isn't running, the API returns a clear **503** message instead of crashing.

### Run it
1. Make sure **Ollama is running** (llama icon in the system tray).
2. Close open file tabs, then restart the server (Ctrl + C, then ▶ Run `run_server.py`).
3. In `/docs`, try **POST /analyze** with a realistic ticket, for example:
   `"laptop very slow since yesterday, outlook keeps freezing, restarted already, have a client meeting at 3pm"`
4. Expect it to take **5 to 30 seconds** on a laptop. Look at each part of the answer, and at `seconds` at the bottom.

### Honest limitations
- **The 3B model is small.** Suggestions are reasonable but generic sometimes. A bigger model gives better advice but is slower.
- **No resolutions in our data.** Similar tickets show what the problem looked like, not how it was fixed. With resolution notes, RAG would get much more useful.
- **The priority is a suggestion.** A human should confirm it, which is why the field is called a suggestion in the app.
- **LLMs can be confidently wrong.** That's why the assistant helps an agent and doesn't act on its own.

### Interview questions
1. **What is RAG and why did you use it?**
   Retrieval-augmented generation: I retrieve similar past tickets with semantic search and include them in the LLM prompt. It grounds the LLM's suggestions in our own ticket history without training or fine-tuning the model.

2. **Why not fine-tune the LLM instead?**
   Fine-tuning is expensive, slow and needs lots of good examples. RAG works immediately, and when new tickets arrive they're searchable straight away, with no retraining.

3. **How do you make the LLM's output usable by the app?**
   Structured output: a JSON schema with fixed fields (summary, symptoms, causes, steps, priority as one of 4 values). The frontend can show each field separately and never has to parse free text.

4. **What happens if the LLM is down?**
   The endpoint returns a clear 503 error. Classification and search still work, because they don't depend on the LLM.

5. **How long does /analyze take, and is that OK?**
   At first about 29 seconds on my laptop. I made it 12.5 seconds by adding strict length rules to the prompt and capping the output tokens (`num_predict`), because an LLM writes one token at a time, so a shorter answer is a faster answer. It only runs when an agent asks about one ticket, so that's acceptable. Bulk processing uses the classifier only.

6. **How do you prevent bad AI advice from causing harm?**
   The assistant only suggests: a human agent reviews everything, the priority is labeled a suggestion, and the prompt tells the LLM to say when a ticket is too vague instead of guessing.

7. **How did you improve the assistant's answers?**
   The first answers repeated the same symptom in different words and had long summaries. Small models follow exact limits better than vague ones, so I replaced "be concise" with rules like "summary at most 2 sentences", "1 to 4 different symptoms" and "3 to 5 steps, simplest first".

---

## Part 3d. The database: history, bulk CSV upload and dashboard stats

### The idea in one sentence
Until now the API forgot every ticket after answering. A database is a notebook it writes in: one row per ticket, so we get history, bulk uploads and dashboard numbers.

### Words you need
- **Database:** an organized store of data in tables (rows and columns), like a spreadsheet the program can search quickly.
- **SQLite:** a database that is just one file (`data/incidentiq.db`). No server to install. Great for local development.
- **PostgreSQL:** a "real" database server, used in production. We'll run it in Docker in Step 5.
- **SQLAlchemy:** a Python library that lets us describe a table as a Python class and work with rows as Python objects. It's an **ORM** (object-relational mapper).
- **Session / commit:** a session is one conversation with the database. Nothing is saved until you `commit()`.
- **GROUP BY:** "put rows in groups by a column and count (or average) each group". Used for the dashboard numbers.

### What's new in the project
- `backend/app/db.py`: the table (`TicketRecord`) and the functions that save and read tickets.
- `backend/app/ml.py`: `predict_many()` classifies a whole list of tickets at once.
- `backend/app/main.py`: `/classify` and `/analyze` now save each ticket and return its `id`. New endpoints:

| Endpoint | What it does |
|---|---|
| `GET /history` | Past tickets, newest first. Optional `category` filter, paging with `limit` and `offset`. |
| `GET /history/{id}` | One ticket by its id. |
| `POST /upload-csv` | Upload a CSV, classify every row, save them all. You choose the text column (or it auto-detects). |
| `GET /export-csv` | Download the history as a CSV file for Excel. |
| `GET /stats` | Totals, counts per category, routing and source, tickets per day. Feeds the dashboard. |

### Things to notice
- **One table, one class.** Each attribute of `TicketRecord` is a column. `init_db()` creates the table at startup if it doesn't exist.
- **`DATABASE_URL`.** Locally it's SQLite. Changing this one setting switches to PostgreSQL, with no other code changes. That's the main benefit of SQLAlchemy.
- **Batching makes bulk upload fast.** `predict_many()` calls the model once for all tickets, and `save_many()` saves all rows in one transaction. Like paying for the whole shopping cart at once instead of queuing again for each item.
- **No LLM in bulk upload.** At about 12 seconds per ticket, 10,000 tickets would take about 33 hours. The classifier does 9,568 tickets in about 10 seconds.
- **Safety limits.** Upload refuses files over 200,000 rows (it was 20,000 at first) and tells you the column names if it can't find the text column.
- **Chunks.** Big files are classified and saved 10,000 tickets at a time, each chunk with one model call and one bulk INSERT, so memory stays flat. The bulk INSERT made saving about 9x faster than creating one Python object per row (47,837 tickets: 8.3 s -> 0.9 s).

### My results
- Uploaded `test_set.csv`: **9,568 tickets in 10.3 seconds**.
- Routing: **51% auto_route** (90%+ sure), **30% agent_confirm**, **20% needs_human**.
- Interesting case: "i dont have access for the office mail" was predicted Storage with only 39% confidence, so it went to needs_human. The routing caught the uncertain prediction.

### Honest limitations
- **SQLite is for one user on one machine.** Many users writing at once need PostgreSQL (Step 5).
- **The routing is a label.** The API decides where a ticket *should* go; a help desk tool (ServiceNow, Jira) would actually move it.
- **No corrections yet.** An agent can't yet fix a wrong category. Saving those corrections would let us retrain the model on them later (a feedback loop).

### Interview questions
1. **Why did you add a database?**
   To keep a history of every prediction. It gives the app a history page, bulk uploads, dashboard numbers, and a record to check where the model was wrong.

2. **Why SQLite and not PostgreSQL?**
   SQLite needs zero setup for local development. I used SQLAlchemy, so moving to PostgreSQL only means changing `DATABASE_URL`. I'll do that in Docker.

3. **What is an ORM and why use one?**
   An ORM maps database tables to Python classes. I write `session.add(record)` instead of raw SQL, the same code works on SQLite and PostgreSQL, and the table definition lives next to the code that uses it.

4. **How did you make bulk upload fast?**
   Batching. One `predict_proba` call for all tickets instead of a loop, and one database transaction for all rows. About 9,600 tickets in 10 seconds on a laptop.

5. **Why doesn't bulk upload use the LLM?**
   It would take about 12 seconds per ticket, so tens of hours for a big file. The classifier is accurate enough for sorting. The LLM is on demand, for one ticket an agent wants help with.

6. **How are the dashboard numbers calculated?**
   With GROUP BY queries in the database ("count rows per category"). The database does the counting, so it stays fast as the data grows.

7. **What would you add next?**
   Let agents correct wrong categories, save the corrections, and retrain the model with them regularly (a feedback loop). Then a "Needs review" queue for low-confidence tickets in the frontend.

