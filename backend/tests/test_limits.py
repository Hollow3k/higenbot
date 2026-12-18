"""Token budgets, input guards and safe paths."""

import pytest

from agents.limits import (
    MAX_PROJECT_FILES,
    BudgetExceeded,
    estimate_tokens,
    normalize_path,
    render_files,
    trim_history,
)


def test_estimate_tokens_rounds_up():
    assert estimate_tokens("") == 0
    assert estimate_tokens("abc") == 1
    assert estimate_tokens("abcd") == 2


def test_normalize_path_accepts_project_paths():
    assert normalize_path("src/main.ts") == "src/main.ts"
    assert normalize_path("./src/main.ts") == "src/main.ts"
    assert normalize_path("  src\\main.ts  ") == "src/main.ts"


@pytest.mark.parametrize(
    "raw",
    ["", "..", "../secret.ts", "src/../../secret.ts", "src/main.ts;rm -rf /"],
)
def test_normalize_path_rejects_unsafe_paths(raw):
    assert normalize_path(raw) is None


def test_an_absolute_path_is_made_relative_not_kept_absolute():
    # normalize_path only guarantees a safe *relative* path; what may be written
    # is decided by the allow-list in agents.files.
    assert normalize_path("/etc/passwd") == "etc/passwd"


def test_normalize_path_rejects_long_paths():
    assert normalize_path("src/" + "a" * 130 + ".ts") is None


def test_render_files_uses_the_reply_format():
    text = render_files({"index.html": "<html></html>"}, 1000)
    assert text.startswith("--- index.html ---")
    assert text.rstrip().endswith("--- end ---")


def test_render_files_refuses_to_truncate():
    with pytest.raises(BudgetExceeded):
        render_files({"src/main.ts": "x" * 3000}, 10)


def test_render_files_refuses_too_many_files():
    files = {f"src/f{i}.ts": "a" for i in range(MAX_PROJECT_FILES + 1)}
    with pytest.raises(BudgetExceeded):
        render_files(files, 10_000)


class _Msg:
    def __init__(self, content: str):
        self.content = content
        self.tool_calls = None


def test_trim_history_drops_the_oldest_messages_first():
    history = [_Msg("x" * 300), _Msg("y" * 300), _Msg("z" * 30)]
    trimmed = trim_history(history, 60)
    assert len(trimmed) == 1
    assert trimmed[0].content.startswith("z")


def test_trim_history_returns_a_copy():
    history = [_Msg("short")]
    assert trim_history(history, 1000) is not history
