"""Start IncidentIQ (API + website) with one click.

In VS Code: open this file and click the Run button (the triangle at the top right).
Then open  http://127.0.0.1:8000  in your browser. Stop with Ctrl + C in the terminal.

How it works:
  1. The React website is "built" (npm run build) into plain files in frontend/dist.
     This happens only the first time, or when you changed something in frontend/.
  2. The FastAPI server hands out those files AND answers the API calls. One server, one link.

(While you are CHANGING the website's code, "npm run dev" in a 2nd terminal is still handy:
 it shows every change instantly at http://localhost:5173.)
"""
import shutil
import subprocess
from pathlib import Path

import uvicorn

PROJECT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = PROJECT_DIR / "frontend"
BUILT_PAGE = FRONTEND_DIR / "dist" / "index.html"


def website_needs_building() -> bool:
    """True if the website was never built, or a frontend file changed after the last build."""
    if not BUILT_PAGE.exists():
        return True
    built_at = BUILT_PAGE.stat().st_mtime
    sources = list((FRONTEND_DIR / "src").rglob("*")) + [FRONTEND_DIR / "index.html", FRONTEND_DIR / "vite.config.js"]
    return any(f.is_file() and f.stat().st_mtime > built_at for f in sources)


def build_website() -> None:
    npm = shutil.which("npm")   # finds npm (on Windows: npm.cmd)
    if npm is None:
        print("npm not found, so the website can't be built. Install Node.js. The API still works.")
        return
    if not (FRONTEND_DIR / "node_modules").exists():
        print("First time: downloading the website's libraries (npm install)...")
        subprocess.run([npm, "install"], cwd=FRONTEND_DIR, check=True)
    print("Building the website (npm run build)...")
    subprocess.run([npm, "run", "build"], cwd=FRONTEND_DIR, check=True)


if __name__ == "__main__":
    if website_needs_building():
        build_website()

    print()
    print("IncidentIQ starting.  Open this link in your browser:   http://127.0.0.1:8000")
    print("API test page:                                          http://127.0.0.1:8000/docs")
    print()
    uvicorn.run(
        "backend.app.main:app",
        app_dir=str(PROJECT_DIR),                          # so "backend" can be found from any folder
        reload=True,                                       # restart automatically when code changes
        reload_dirs=[str(PROJECT_DIR / "backend")],
        host="127.0.0.1",
        port=8000,
    )
