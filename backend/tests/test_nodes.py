"""Reply handling in the agent nodes: JSON extraction, content, retry prompts."""

import pytest

import agents.nodes as nodes


class _Response:
    def __init__(self, content, additional_kwargs=None, metadata=None):
        self.content = content
        self.additional_kwargs = additional_kwargs or {}
        self.response_metadata = metadata or {}
        self.usage_metadata = {}


# -- _extract_json ----------------------------------------------------------

def test_extract_json_reads_a_plain_object():
    assert nodes._extract_json('{"a": 1}') == {"a": 1}


def test_extract_json_reads_a_fenced_object():
    assert nodes._extract_json('```json\n{"a": 1}\n```') == {"a": 1}


def test_extract_json_ignores_reasoning_and_surrounding_prose():
    text = "<" + "think>let me think</" + "think>\nHere you go:\n{\"a\": 1}\nHope that helps."
    assert nodes._extract_json(text) == {"a": 1}


def test_extract_json_repairs_a_trailing_comma():
    assert nodes._extract_json('{"a": 1, "b": [1, 2,],}') == {"a": 1, "b": [1, 2]}


def test_extract_json_raises_on_an_empty_reply():
    with pytest.raises(ValueError):
        nodes._extract_json("   ")


def test_extract_json_raises_on_prose_without_json():
    with pytest.raises(ValueError):
        nodes._extract_json("I could not build that game.")


# -- _get_content -----------------------------------------------------------

def test_get_content_reads_a_plain_string():
    assert nodes._get_content(_Response("  hello  ")) == "hello"


def test_get_content_reads_content_parts():
    response = _Response([{"type": "text", "text": "a"}, {"type": "text", "text": "b"}])
    assert nodes._get_content(response) == "ab"


def test_get_content_falls_back_to_additional_kwargs():
    assert nodes._get_content(_Response("", {"content": "fallback"})) == "fallback"


# -- _finish_reason ---------------------------------------------------------

def test_finish_reason_is_read_from_the_metadata():
    assert nodes._finish_reason(_Response("x", metadata={"finish_reason": "length"})) == "length"
    assert nodes._finish_reason(_Response("x")) == ""


# -- _error_lines -----------------------------------------------------------

def test_error_lines_are_deduplicated_and_capped():
    errors = [f"error {i}" for i in range(20)] + ["error 0"]
    rendered = nodes._error_lines(errors)
    assert rendered.count("error 0") == 1
    assert len(rendered.splitlines()) == 15


def test_error_lines_drop_blank_entries():
    assert nodes._error_lines(["", "  ", "boom"]) == "- boom"


# -- _programmer_user_message ----------------------------------------------

@pytest.fixture
def briefed_state(monkeypatch):
    monkeypatch.setattr(nodes, "vision_brief", lambda v: "VISION")
    monkeypatch.setattr(nodes, "design_brief", lambda d: "DESIGN")
    return {
        "user_prompt": "snake",
        "creative_vision": object(),
        "design_doc": object(),
        "files": {},
        "qa_report": None,
        "retry_count": 0,
        "errors": [],
    }


def test_first_programmer_pass_sends_only_the_brief(briefed_state):
    message = nodes._programmer_user_message(briefed_state)
    assert "VISION" in message and "DESIGN" in message
    assert "CURRENT CODE" not in message


def test_retry_pass_sends_the_code_and_the_errors(briefed_state):
    briefed_state["files"] = {"index.html": "<html></html>", "src/main.ts": "const a = 1;"}
    briefed_state["errors"] = ["src/main.ts(1,1): error TS1005"]
    message = nodes._programmer_user_message(briefed_state)
    assert "CURRENT CODE" in message
    assert "error TS1005" in message
    assert "const a = 1;" in message


def test_retry_pass_never_resends_the_managed_tsconfig(briefed_state):
    briefed_state["files"] = {"src/main.ts": "const a = 1;", "tsconfig.json": '{"strict": true}'}
    briefed_state["errors"] = ["boom"]
    assert "tsconfig.json" not in nodes._programmer_user_message(briefed_state)


# -- prompt caps ------------------------------------------------------------

def test_the_creative_director_truncates_an_overlong_prompt(monkeypatch):
    captured = {}

    def fake_structured_call(model, messages, model_class):
        captured["prompt"] = messages[-1].content
        return model_class

    monkeypatch.setattr(nodes, "_structured_call", fake_structured_call)
    state = {"user_prompt": "x" * (nodes.MAX_PROMPT_CHARS + 500)}
    nodes.creative_director_node(state)
    assert len(captured["prompt"]) < nodes.MAX_PROMPT_CHARS + 100


# -- import-time behaviour -------------------------------------------------

def test_the_llm_clients_are_built_lazily(monkeypatch):
    """Importing the module must not need an API key (CI has none)."""
    built = []

    def fake_make_llm(*args, **kwargs):
        built.append(args)
        return object()

    monkeypatch.setattr(nodes, "_make_llm", fake_make_llm)
    llm = nodes._LazyLLM(1, 0.0, "low")
    assert built == []
    llm._get()
    assert len(built) == 1


def test_the_module_clients_are_lazy_proxies():
    for client in (nodes.creative_llm, nodes.designer_llm, nodes.programmer_llm):
        assert isinstance(client, nodes._LazyLLM)
