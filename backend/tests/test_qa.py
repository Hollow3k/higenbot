"""
QA is the gate that decides whether a run is reported as passing.

These tests exist because the pipeline once reported "QA passed" no matter what:
main.py assumed the pass, and the compiler call was written in a form that never
actually ran tsc. Each test here pins one of those guarantees down.
"""

import subprocess

import pytest

from agents.nodes import (
    qa_router,
    qa_tester_node,
    run_qa_check,
    structural_errors,
)
from agents.schemas import QAReport


def _completed(returncode: int, stdout: str = "", stderr: str = ""):
    return subprocess.CompletedProcess(
        args=["npx", "tsc", "--noEmit"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


@pytest.fixture
def fake_tsc(monkeypatch):
    """Replace the compiler call; returns a list the test can inspect."""
    calls: list[dict] = []

    def install(result):
        def fake_run(args, **kwargs):
            calls.append({"args": args, "kwargs": kwargs})
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr("agents.nodes.subprocess.run", fake_run)
        return calls

    return install


# -- structural checks ------------------------------------------------------

def test_structural_checks_pass_a_playable_game(good_files):
    assert structural_errors(good_files) == []


@pytest.mark.parametrize(
    "mutate, expected",
    [
        (lambda f: f.pop("index.html"), "index.html is missing"),
        (lambda f: f.update({"index.html": "<html></html>"}), "no <canvas>"),
        (lambda f: f.pop("src/main.ts"), "src/main.ts is missing"),
        (
            lambda f: f.update({"src/main.ts": "import x from 'y';\n" + f["src/main.ts"]}),
            "import or export",
        ),
        (
            lambda f: f.update({"src/main.ts": "const a = 1;\n"}),
            "getContext",
        ),
    ],
)
def test_structural_checks_catch_broken_games(good_files, mutate, expected):
    mutate(good_files)
    errors = structural_errors(good_files)
    assert any(expected in e for e in errors), errors


def test_structural_checks_flag_a_missing_game_loop(good_files):
    good_files["src/main.ts"] = good_files["src/main.ts"].replace("requestAnimationFrame", "setTimeout")
    assert any("requestAnimationFrame" in e for e in structural_errors(good_files))


def test_structural_checks_flag_a_missing_input_handler(good_files):
    good_files["src/main.ts"] = good_files["src/main.ts"].replace("addEventListener", "noop")
    assert any("input handler" in e for e in structural_errors(good_files))


def test_structural_checks_flag_an_oversized_file(good_files):
    good_files["src/main.ts"] += "\n// pad\n" * 1300
    assert any("1200 lines" in e for e in structural_errors(good_files))


# -- the compiler call itself ----------------------------------------------

def test_tsc_is_run_as_an_argument_list_not_through_a_shell(good_files, fake_tsc):
    calls = fake_tsc(_completed(0))
    run_qa_check(good_files)

    assert len(calls) == 1
    args = calls[0]["args"]
    kwargs = calls[0]["kwargs"]
    # shell=True with an argument list drops every argument after the first on
    # Linux, which meant the type check never ran at all.
    assert isinstance(args, list)
    assert args[:2] == ["npx", "tsc"]
    assert kwargs.get("shell") is not True


def test_a_clean_compile_passes(good_files, fake_tsc):
    fake_tsc(_completed(0))
    report = run_qa_check(good_files)
    assert report.passed is True
    assert report.available is True
    assert report.errors == []


def test_a_type_error_fails_the_run(good_files, fake_tsc):
    fake_tsc(_completed(1, stdout="src/main.ts(3,7): error TS2322: Type 'string' is not assignable to 'number'.\n"))
    report = run_qa_check(good_files)
    assert report.passed is False
    assert report.available is True
    assert any("TS2322" in e for e in report.errors)


def test_a_missing_compiler_is_never_a_pass(good_files, fake_tsc):
    fake_tsc(FileNotFoundError("npx"))
    report = run_qa_check(good_files)
    assert report.passed is False
    assert report.available is False
    assert any("unavailable" in e for e in report.errors)


def test_a_compiler_timeout_is_never_a_pass(good_files, fake_tsc):
    fake_tsc(subprocess.TimeoutExpired(cmd="npx tsc", timeout=120))
    report = run_qa_check(good_files)
    assert report.passed is False
    assert report.available is False


def test_a_silent_compiler_failure_is_never_a_pass(good_files, fake_tsc):
    fake_tsc(_completed(2, stderr="Cannot find module 'typescript'\n"))
    report = run_qa_check(good_files)
    assert report.passed is False
    assert report.available is False
    assert any("exited with code 2" in e for e in report.errors)


def test_structural_problems_fail_even_when_the_code_compiles(good_files, fake_tsc):
    fake_tsc(_completed(0))
    good_files["src/main.ts"] = good_files["src/main.ts"].replace("addEventListener", "noop")
    report = run_qa_check(good_files)
    assert report.passed is False
    assert report.available is True


def test_no_files_is_a_failure():
    report = run_qa_check({})
    assert report.passed is False
    assert report.available is True


# -- the QA node and router -------------------------------------------------

def test_qa_node_fails_a_run_with_no_files():
    result = qa_tester_node(
        {
            "user_prompt": "snake",
            "creative_vision": None,
            "design_doc": None,
            "files": {},
            "qa_report": None,
            "retry_count": 0,
            "errors": [],
        }
    )
    assert result["qa_report"].passed is False
    assert result["retry_count"] == 1
    assert result["errors"]


def test_qa_node_surfaces_an_unavailable_type_check(good_files, fake_tsc):
    fake_tsc(FileNotFoundError("npx"))
    result = qa_tester_node(
        {
            "user_prompt": "snake",
            "creative_vision": None,
            "design_doc": None,
            "files": good_files,
            "qa_report": None,
            "retry_count": 0,
            "errors": [],
        }
    )
    report = result["qa_report"]
    assert report.passed is False
    assert report.available is False
    assert any("not verified" in e for e in result["errors"])


@pytest.mark.parametrize(
    "report, retry_count, expected",
    [
        (QAReport(passed=True), 1, "end"),
        (QAReport(passed=False), 1, "retry"),
        (QAReport(passed=False), 3, "retry"),
        (QAReport(passed=False), 4, "end"),
        (QAReport(passed=False, available=False), 1, "end"),
        (None, 0, "retry"),
    ],
)
def test_qa_router_decisions(report, retry_count, expected):
    assert qa_router({"qa_report": report, "retry_count": retry_count}) == expected
