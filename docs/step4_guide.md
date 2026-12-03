# Step 4 guide: the React frontend

**Goal:** a real website a help desk agent would use, on top of the API from Step 3.

**The idea in one picture:** the backend is the kitchen, the frontend is the dining room. The agent never talks to the kitchen directly. They click buttons on the website, and the website sends orders (HTTP requests) to the API and shows the answers nicely.

## Words you need
- **React:** a JavaScript library for building user interfaces out of small reusable pieces called **components**.
- **Component:** a function that returns what to show on screen. `AnalyzePage`, `ClassificationCard` and `BarList` are components.
- **JSX:** HTML-like code inside JavaScript (`<button onClick={...}>Classify</button>`). React turns it into real HTML.
- **State (`useState`):** data that can change, like the ticket text or the result. When state changes, React redraws that part of the screen automatically.
- **Effect (`useEffect`):** code that runs after the page is drawn, for example "load the history when the page opens" or "reload when the filter changes".
- **Props:** inputs passed into a component, like function arguments: `<BarList items={...} total={...} />`.
- **fetch:** the browser's built-in way to call an API. All our calls are in one file, `src/api.js`.
- **Vite:** the tool that runs the site while developing (`npm run dev`, with instant reload) and builds plain HTML/CSS/JS files for production (`npm run build`).
- **npm:** Node's package manager, like pip for Python. `package.json` lists the libraries, like `requirements.txt`.
- **CORS:** a browser safety rule. A page on one address (port 5173) may only call an API on another address (port 8000) if the API allows it. Our FastAPI app allows the website's address with `CORSMiddleware`.

## The files
```
frontend/
  index.html            the one HTML page; React draws everything inside <div id="root">
  package.json          libraries (react, vite) and commands (dev, build)
  src/main.jsx          starts React
  src/App.jsx           header + tabs; shows the page for the selected tab
  src/api.js            every call to the backend, in one place
  src/constants.js      shared labels (routing names) and a percent() helper
  src/styles.css        all the styling (colors defined once at the top)
  src/pages/AnalyzePage.jsx    type a ticket -> category, similar tickets, AI answer
  src/pages/UploadPage.jsx     upload a CSV -> summary; download history as CSV
  src/pages/HistoryPage.jsx    all saved tickets, filters, paging, click a row to see the AI answer
  src/pages/DashboardPage.jsx  headline numbers, tickets per category, routing split, model quality
```

## The four pages

| Page | Calls | What to notice |
|---|---|---|
| Analyze a ticket | `/classify` + `/similar` (at the same time), then `/assist` | Fast results show in under a second; the AI card fills in later with a live timer |
| Upload CSV | `/upload-csv`, `/export-csv` | Reads the CSV's first line in the browser to offer a column dropdown; auto-detect otherwise |
| History | `/history`, `/model-info` | Filters by category and routing ("Needs a human" = a review queue); 20 per page |
| Dashboard | `/stats`, `/model-info` | All counting happens in the database (GROUP BY); the page only draws |

## Things to notice in the code
- **One place for API calls (`api.js`).** If the API address changes (e.g. in Docker), only one line changes: `API_URL`, which can also come from `VITE_API_URL`.
- **Showing fast results first.** In `AnalyzePage.jsx`, `Promise.all` sends `/classify` and `/similar` at the same time. They show immediately, then `/assist` asks the LLM. The total wait is the same, but the page never looks frozen. That's *perceived performance*.
- **Errors are readable.** `api.js` turns "server not running" and FastAPI's `detail` messages into plain sentences shown in red.
- **No chart library.** The bar charts are plain `div`s whose width is a percentage. Fewer dependencies, and easy to explain.
- **Tabs without a router.** The selected tab is just a piece of state. For 5 pages that's enough; a bigger app would use React Router so each page has its own URL.

## Run it
Run `run_server.py` and open http://127.0.0.1:8000. It builds the website when needed and FastAPI serves it, so one server runs everything. While editing the website, `npm run dev` inside `frontend/` (with `run_server.py` still running) shows changes instantly at http://localhost:5173. VS Code may open links in its own browser; paste the address into Chrome instead.

## Honest limitations
- **No login.** Anyone who can open the page can see all tickets. A real deployment needs authentication.
- **No URL per page.** Refreshing always shows the first tab (no router).
- **Plain JavaScript, not TypeScript.** Simpler to learn; TypeScript would catch more mistakes in a bigger team.

## Interview questions

1. **Why separate frontend and backend?**
   They do different jobs and can change independently. The API can also be used by other tools (a help desk system, scripts), not only by my website.

2. **What is state in React?**
   Data that can change, like the ticket text or the results. When I call `setResult(...)`, React redraws the parts of the page that use it. I never update the HTML by hand.

3. **What is CORS and why did you need it?**
   A browser rule: a page on one origin (localhost:5173) can't call another origin (localhost:8000) unless the server allows it. I added FastAPI's CORSMiddleware with an allow-list of the website's addresses, not `*`.

4. **The LLM takes 10+ seconds. How did you handle that in the UI?**
   I split the request. The ML results (category, similar tickets) come back in milliseconds and show at once; the LLM answer loads in the background with a spinner and timer. I also kept the model loaded in Ollama (`keep_alive`) to avoid slow first requests.

5. **How does the history page avoid loading 10,000 rows?**
   Paging: the API takes `limit` and `offset`, and returns only 20 tickets plus the total count, so the page can show "Page 1 of 479".

6. **How would you improve the frontend?**
   Add login, React Router for proper URLs, TypeScript, an agent "correct this category" button (feeding a retraining loop), and automated UI tests with Playwright.
