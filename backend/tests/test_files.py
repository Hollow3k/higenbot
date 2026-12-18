"""Parsing and sanitizing of the model's file reply."""

from agents.files import TSCONFIG, finalize_project, parse_file_blocks, sanitize_files

TWO_BLOCKS = """--- index.html ---
<!doctype html><html><body><canvas id="game"></canvas></body></html>
--- end ---
--- src/main.ts ---
const canvas = document.getElementById('game');
--- end ---
"""


def test_parses_two_blocks():
    files = parse_file_blocks(TWO_BLOCKS)
    assert set(files) == {"index.html", "src/main.ts"}
    assert files["index.html"].startswith("<!doctype html>")
    assert "getElementById" in files["src/main.ts"]


def test_parses_blocks_without_end_marker():
    text = "--- index.html ---\n<html></html>\n--- src/main.ts ---\nconst a = 1;\n"
    files = parse_file_blocks(text)
    assert set(files) == {"index.html", "src/main.ts"}
    assert files["src/main.ts"].strip() == "const a = 1;"


def test_strips_markdown_fence_inside_a_block():
    text = "--- src/main.ts ---\n```ts\nconst a = 1;\n```\n--- end ---\n"
    assert parse_file_blocks(text)["src/main.ts"] == "const a = 1;"


def test_strips_reasoning_blocks():
    text = "<" + "think>planning the game</" + "think>\n" + TWO_BLOCKS
    files = parse_file_blocks(text)
    assert set(files) == {"index.html", "src/main.ts"}
    assert "planning" not in files["index.html"]


def test_normalises_windows_line_endings():
    assert set(parse_file_blocks(TWO_BLOCKS.replace("\n", "\r\n"))) == {
        "index.html",
        "src/main.ts",
    }


def test_falls_back_to_commented_fences():
    text = "```html\n// index.html\n<html><canvas id='game'></canvas></html>\n```\n"
    assert "index.html" in parse_file_blocks(text)


def test_falls_back_to_unlabelled_fences():
    text = (
        "```html\n<html><canvas id='game'></canvas></html>\n```\n"
        "```typescript\nconst a = 1;\n```\n"
    )
    files = parse_file_blocks(text)
    assert set(files) == {"index.html", "src/main.ts"}


def test_returns_nothing_for_a_reply_without_files():
    assert parse_file_blocks("Sure! Here is your game. Enjoy.") == {}


# -- sanitize_files ---------------------------------------------------------

def test_rejects_paths_that_escape_the_project():
    clean, problems = sanitize_files({"../../etc/passwd.ts": "x"})
    assert clean == {}
    assert problems


def test_rejects_files_outside_the_project_layout():
    clean, problems = sanitize_files({"backend/main.py": "import os"})
    assert clean == {}
    assert any("backend/main.py" in p for p in problems)


def test_renames_a_single_ts_file_to_the_entry_point():
    clean, _ = sanitize_files({"src/game.ts": "const a = 1;"})
    assert set(clean) == {"src/main.ts"}


def test_keeps_main_ts_when_several_ts_files_exist():
    clean, _ = sanitize_files({"src/main.ts": "a", "src/player.ts": "b"})
    assert set(clean) == {"src/main.ts", "src/player.ts"}


def test_drops_empty_files():
    clean, problems = sanitize_files({"index.html": "   "})
    assert clean == {}
    assert problems


def test_drops_oversized_files():
    clean, problems = sanitize_files({"index.html": "x" * 80_001})
    assert clean == {}
    assert any("limit" in p for p in problems)


def test_keeps_valid_files():
    clean, problems = sanitize_files({"index.html": "<html></html>"})
    assert set(clean) == {"index.html"}
    assert problems == []


# -- finalize_project -------------------------------------------------------

def test_finalize_always_writes_our_tsconfig():
    out = finalize_project({"index.html": "<html></html>"})
    assert out["tsconfig.json"] == TSCONFIG
    assert '"strict": true' in out["tsconfig.json"]


def test_finalize_adds_the_script_tag_before_body_end():
    out = finalize_project({"index.html": "<html><body><canvas></canvas></body></html>"})
    assert '<script src="dist/main.js"></script>' in out["index.html"]
    assert out["index.html"].index("<script") < out["index.html"].index("</body>")


def test_finalize_does_not_duplicate_an_existing_script_tag():
    html = '<html><body><canvas></canvas><script src="dist/main.js"></script></body></html>'
    out = finalize_project({"index.html": html})
    assert out["index.html"].count("<script") == 1


def test_finalize_appends_the_script_when_there_is_no_body():
    out = finalize_project({"index.html": "<html><canvas></canvas></html>"})
    assert out["index.html"].rstrip().endswith('<script src="dist/main.js"></script>')
