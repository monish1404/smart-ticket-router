# Step 5 guide: Docker, PostgreSQL and tests

**Goal:** anyone can start the whole app with one command, the data lives in a real database, and automated tests check that it works.

## Part 5a. Docker

### The idea in one picture
"It works on my machine" is a classic problem: another computer has a different Python version, missing libraries, no database. **Docker** packs an app together with everything it needs into a **container**, like a shipping container: whatever is inside, every ship (computer) handles it the same way.

### Words you need
- **Image:** a recipe result: a frozen snapshot of a small Linux system with our code and libraries installed.
- **Dockerfile:** the recipe for building an image, step by step.
- **Container:** a running image. You can start many containers from one image.
- **docker-compose.yml:** describes several containers that work together and starts them all with one command.
- **Volume:** storage that survives when a container is deleted (our database files, the downloaded embedding model).
- **Port mapping:** `"3000:80"` means "port 3000 on my computer goes to port 80 inside the container".

### Our three containers

| Service | Image | Port | Job |
|---|---|---|---|
| `db` | `postgres:16-alpine` (ready-made) | inside only | PostgreSQL database |
| `backend` | built from `backend/Dockerfile` | 8000 | FastAPI app |
| `frontend` | built from `frontend/Dockerfile` | 3000 | nginx serving the built React files |

Ollama is **not** in Docker. It keeps running on your computer (it's big and uses your hardware directly). The backend reaches it at `host.docker.internal:11434`, which is Docker's name for "my own computer".

### Things to notice
- **One setting switches the database.** The backend gets `DATABASE_URL=postgresql+psycopg://...` from docker-compose. The code didn't change at all; that's the payoff of using SQLAlchemy in Step 3.
- **Settings come from environment variables:** `DATABASE_URL`, `OLLAMA_URL`, `LLM_MODEL`, `CORS_ORIGINS`. The same code runs locally and in Docker. This is the "config in the environment" rule from the Twelve-Factor App.
- **Models are mounted, not copied.** `./models` is shared into the container read-only. The image stays small, and retraining doesn't need a rebuild.
- **CPU-only PyTorch.** The backend Dockerfile installs the CPU version of PyTorch first, saving several GB.
- **Layer caching.** The Dockerfile copies `requirements.txt` and installs libraries *before* copying our code, so code changes rebuild in seconds.
- **Two-stage frontend build.** Stage 1 uses Node to build the site; stage 2 is a tiny nginx image with only the finished files.
- **Pinned scikit-learn.** `backend/requirements.txt` pins `scikit-learn==1.9.1`, the version that trained the model. A saved model should be loaded with the same version.
- **Healthcheck.** The backend waits until PostgreSQL answers `pg_isready` before starting.

### Run it
1. Install **Docker Desktop** (free for personal use) and start it.
2. Make sure `models/` has the files from notebooks 01 and 03, and Ollama is running.
3. In the IncidentIQ folder: `docker compose up --build` (the first build takes several minutes).
4. Open http://localhost:3000 (website) and http://localhost:8000/docs (API).
5. Stop with Ctrl+C. `docker compose down` removes the containers; add `-v` to also delete the database.

## Part 5b. Automated tests

`tests/test_api.py` has 32 tests. Run them from the IncidentIQ folder:
```
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pytest
```

What they check:
- **Routing thresholds** (0.90 / 0.60) and the **priority matrix** (pure functions, no server).
- The assistant computes the priority from impact × urgency, using a **fake LLM response**.
- `/classify` returns a valid category, a routing that matches the confidence, and saves to history.
- Empty text is rejected (422).
- `/assist` saves the AI answer onto the history row, and returns **503 when Ollama is down**.
- The **review queue**: a ticket waits until a human picks its category, then leaves the queue; unknown categories are rejected.
- CSV upload auto-detects the text column, skips empty rows, updates `/stats` and `/history`, and `/export-csv` returns a CSV. Files over the size limit get 413.
- Invalid filters (e.g. an unknown routing) are rejected with 422, a missing Ollama model gives a clear error, and search treats `%` as plain text.

**Two tricks used:**
- **A separate test database.** `tests/conftest.py` sets `DATABASE_URL` to a temporary file before the app loads, so tests never touch your real history. Set `TEST_DATABASE_URL` to run the same tests on an empty PostgreSQL database.
- **Mocking the LLM** with pytest's `monkeypatch`: the tests replace the Ollama call with a fake answer, so they're fast, free and don't need Ollama running.

## Interview questions

1. **Why Docker?**
   So the app runs the same everywhere with one command. It also brings a real PostgreSQL database without installing it on my computer.

2. **What's the difference between an image and a container?**
   An image is the packaged recipe result (read-only); a container is a running instance of it. Like a class and an object.

3. **How does the same code use SQLite locally and PostgreSQL in Docker?**
   SQLAlchemy plus an environment variable. The code reads `DATABASE_URL`; docker-compose sets it to PostgreSQL. No code changes.

4. **Why isn't Ollama inside Docker?**
   The model is several GB and runs best directly on the machine's hardware. The container reaches it over `host.docker.internal`. In production, it would be its own service, possibly on a GPU server.

5. **How do you test code that calls an LLM?**
   I mock it. The tests replace the Ollama call with a fixed fake answer, then check my own logic: parsing, the priority matrix, saving to the database, and the 503 error when the LLM is down. Testing the LLM's *quality* is a separate evaluation, which I did in notebook 02.

6. **What would you do to put this in production?**
   Deploy the containers to a cloud service, use a managed PostgreSQL, store secrets properly (not in docker-compose), add login, run the tests automatically on every change (CI), and put the LLM on a GPU server or use a hosted model if the budget allows.
