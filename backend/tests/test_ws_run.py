"""
The WebSocket run contract, end to end through the app.

The screenshot that started this suite showed the app announcing
"Build complete - QA passed" for a build that failed. These tests pin the
event contract down: qa_passed comes from the QA report and nowhere else, a
run with no files is an error, and a database save that did not happen says so.
"""

import json
import uuid

import pytest
from fastapi.testclient import TestClient

import main as app_main
from agents.schemas import QAReport

HTML = '<!doctype html><html><body><canvas id="game"></canvas></body></html>'
TS = "const a = 1;\n"


class FakeGraph:
    """Stands in for the compiled LangGraph: yields the events the API consumes."""

    def __init__(self, events):
        self._events = events

    async def astream_events(self, state, version="v2"):
        for event in self._events:
            yield event


def programmer_events(files):
    return [
        {"event": "on_chain_start", "name": "gameplay_programmer"},
        {
            "event": "on_chain_end",
            "name": "gameplay_programmer",
            "data": {"output": {"files": files, "errors": []}},
        },
    ]


def qa_events(report):
    return [
        {"event": "on_chain_start", "name": "qa_tester"},
        {
            "event": "on_chain_end",
            "name": "qa_tester",
            "data": {"output": {"qa_report": report}},
        },
    ]


@pytest.fixture
def client():
    return TestClient(app_main.app)


def run(monkeypatch, client, events, run_id="local-run-1", prompt="make a snake game"):
    monkeypatch.setattr(app_main, "graph", FakeGraph(events))
    received = []
    with client.websocket_connect(f"/ws/run/{run_id}") as ws:
        ws.send_text(json.dumps({"prompt": prompt}))
        while True:
            event = ws.receive_json()
            received.append(event)
            if event["type"] in ("run_complete", "run_error"):
                return received


def final(events):
    return events[-1]


def test_a_failed_qa_run_is_reported_as_failed(monkeypatch, client):
    events = run(
        monkeypatch,
        client,
        programmer_events({"index.html": HTML, "src/main.ts": TS})
        + qa_events(QAReport(passed=False, errors=["error TS2322"])),
    )
    assert final(events)["type"] == "run_complete"
    assert final(events)["qa_passed"] is False


def test_a_passing_qa_run_is_reported_as_passing(monkeypatch, client):
    events = run(
        monkeypatch,
        client,
        programmer_events({"index.html": HTML, "src/main.ts": TS}) + qa_events(QAReport(passed=True)),
    )
    assert final(events)["qa_passed"] is True
    assert final(events)["qa_available"] is True


def test_a_run_without_a_qa_report_is_never_a_pass(monkeypatch, client):
    # Regression: main.py once hardcoded qa_passed = True, so a run that never
    # reached QA still told the user the build was clean.
    events = run(monkeypatch, client, programmer_events({"index.html": HTML, "src/main.ts": TS}))
    assert final(events)["qa_passed"] is False


def test_an_unavailable_type_check_is_reported(monkeypatch, client):
    events = run(
        monkeypatch,
        client,
        programmer_events({"index.html": HTML, "src/main.ts": TS})
        + qa_events(QAReport(passed=False, available=False, errors=["Type check unavailable"])),
    )
    assert final(events)["qa_available"] is False
    assert final(events)["qa_passed"] is False


def test_the_last_qa_report_wins_after_a_retry(monkeypatch, client):
    events = run(
        monkeypatch,
        client,
        programmer_events({"index.html": HTML, "src/main.ts": TS})
        + qa_events(QAReport(passed=False, errors=["error TS1005"]))
        + programmer_events({"index.html": HTML, "src/main.ts": "const b = 2;\n"})
        + qa_events(QAReport(passed=True)),
    )
    assert final(events)["qa_passed"] is True


def test_a_run_with_no_files_is_an_error(monkeypatch, client):
    events = run(monkeypatch, client, programmer_events({}))
    assert final(events)["type"] == "run_error"
    assert "no files" in final(events)["message"].lower()


def test_files_are_streamed_once_and_again_when_a_retry_changes_them(monkeypatch, client):
    events = run(
        monkeypatch,
        client,
        programmer_events({"index.html": HTML, "src/main.ts": TS})
        + qa_events(QAReport(passed=False, errors=["error TS1005"]))
        + programmer_events({"index.html": HTML, "src/main.ts": "const fixed = true;\n"})
        + qa_events(QAReport(passed=True)),
    )
    written = [e for e in events if e["type"] == "file_written"]
    ts_versions = [e["content"] for e in written if e["path"] == "src/main.ts"]
    assert ts_versions == [TS, "const fixed = true;\n"]


def test_an_empty_prompt_is_rejected(monkeypatch, client):
    monkeypatch.setattr(app_main, "graph", FakeGraph([]))
    with client.websocket_connect("/ws/run/local-run-1") as ws:
        ws.send_text(json.dumps({"prompt": ""}))
        event = ws.receive_json()
    assert event["type"] == "run_error"


def test_an_overlong_prompt_is_rejected(monkeypatch, client):
    monkeypatch.setattr(app_main, "graph", FakeGraph([]))
    with client.websocket_connect("/ws/run/local-run-1") as ws:
        ws.send_text(json.dumps({"prompt": "x" * (app_main.MAX_PROMPT_CHARS + 1)}))
        event = ws.receive_json()
    assert event["type"] == "run_error"
    assert "too long" in event["message"].lower()


def test_a_failed_database_save_is_reported_not_swallowed(monkeypatch, client):
    def broken_sessionmaker():
        raise RuntimeError("DATABASE_URL is not configured")

    monkeypatch.setattr(app_main, "get_sessionmaker", broken_sessionmaker)
    events = run(
        monkeypatch,
        client,
        programmer_events({"index.html": HTML, "src/main.ts": TS}) + qa_events(QAReport(passed=True)),
        run_id=str(uuid.uuid4()),
    )
    complete = final(events)
    assert complete["type"] == "run_complete"
    assert complete["persisted"] is False
    assert "DATABASE_URL" in complete["persist_error"]


def test_a_local_run_id_has_nothing_to_persist(monkeypatch, client):
    events = run(
        monkeypatch,
        client,
        programmer_events({"index.html": HTML, "src/main.ts": TS}) + qa_events(QAReport(passed=True)),
        run_id="local-run-1",
    )
    assert final(events)["persisted"] is False
    assert final(events)["persist_error"] is None
