"""
Test bootstrap.

The app builds its settings and LLM clients at import time, so the environment
has to be set before anything imports `main`. Nothing in this suite calls a
model, a database or the network: the point is to test the pipeline's own logic
and its contracts, not the provider.
"""

import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Import-time settings. Dummy values only. Assigned, not defaulted: a variable
# that exists but is empty in the runner's environment must not reach a client.
os.environ["OPENROUTER_API_KEY"] = "test-key-not-used"
os.environ["OPENROUTER_MODEL"] = "test/model"
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = ""
os.environ["SUPABASE_URL"] = ""
os.environ["SUPABASE_ANON_KEY"] = ""
os.environ["SUPABASE_JWT_SECRET"] = ""

import pytest  # noqa: E402


@pytest.fixture
def good_files() -> dict[str, str]:
    """The smallest file set that passes the structural checks."""
    return {
        "index.html": (
            '<!doctype html><html><body>'
            '<canvas id="game" width="800" height="600"></canvas>'
            '<script src="dist/main.js"></script>'
            '</body></html>'
        ),
        "src/main.ts": (
            "(() => {\n"
            "const canvas = document.getElementById('game') as HTMLCanvasElement;\n"
            "const ctx = canvas.getContext('2d') as CanvasRenderingContext2D;\n"
            "window.addEventListener('keydown', (e: KeyboardEvent) => { void e; });\n"
            "function loop(): void { requestAnimationFrame(loop); }\n"
            "loop();\n"
            "})();\n"
        ),
    }
