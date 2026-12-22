"""Contract tests for the schemas sent with strict Structured Outputs, and for openai_structured itself.

The schema rules checked here are the ones OpenAI documents for strict mode (December 2026): every
object lists all of its properties as required and sets additionalProperties to false; only supported
keywords are used; at most 10 levels of nesting. Passing these checks does not prove the live API
accepts the schemas; that is part of the Phase 3.6 live evaluation.
"""
import asyncio

import pytest

import conversation_studio as cs
import openai_structured
import transcript_cleanup
from openai_fakes import FakeStructuredOpenAI, Obj, json_response, response

SCHEMAS = {
    "conversation_initial": cs.INITIAL_SCHEMA,
    "conversation_refinement": cs.REFINEMENT_SCHEMA,
    "transcript_cleanup": transcript_cleanup.SCHEMA,
}
ALLOWED_KEYWORDS = {"type", "properties", "required", "additionalProperties", "items", "enum", "description"}


def walk(schema, depth=1):
    """Yields (node, depth) for every subschema."""
    yield schema, depth
    for child in (schema.get("properties") or {}).values():
        yield from walk(child, depth + 1)
    if isinstance(schema.get("items"), dict):
        yield from walk(schema["items"], depth + 1)


@pytest.mark.parametrize("name", list(SCHEMAS))
def test_schema_meets_strict_structured_output_rules(name):
    schema = SCHEMAS[name]
    assert schema["type"] == "object"  # the root must be an object
    for node, depth in walk(schema):
        assert set(node) <= ALLOWED_KEYWORDS, (name, set(node) - ALLOWED_KEYWORDS)
        assert depth <= 10
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert set(node["required"]) == set(node["properties"])
        if node.get("type") == "array":
            assert isinstance(node.get("items"), dict)
        if "enum" in node:
            assert node["type"] == "string" and all(isinstance(v, str) for v in node["enum"])


def test_schema_names_are_valid_for_the_api():
    import re
    for name in SCHEMAS:
        assert re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name)


def run(coro):
    return asyncio.run(coro)


def call(fake, monkeypatch, **overrides):
    monkeypatch.setattr(openai_structured, "_client", fake)
    args = dict(feature="test", model="gpt-6-luna", instructions="x", user_content="y",
                schema=transcript_cleanup.SCHEMA, schema_name="transcript_cleanup",
                max_output_tokens=100, timeout=5, max_retries=0)
    args.update(overrides)
    return run(openai_structured.generate_json(**args))


def test_text_split_across_output_parts_is_joined(monkeypatch):
    parts = [Obj(type="output_text", text='{"a": '), Obj(type="output_text", text='1}')]
    assert call(FakeStructuredOpenAI(response(parts=parts)), monkeypatch) == {"a": 1}


def test_reasoning_effort_is_omitted_when_not_given(monkeypatch):
    fake = FakeStructuredOpenAI(json_response({"a": 1}))
    call(fake, monkeypatch)
    assert "reasoning" not in fake.calls[0]


@pytest.mark.parametrize("model", ["gpt-6-luna", "gpt-6.1-terra", "gpt-6.2-sol", "gpt-5.6-terra"])
def test_documented_model_ids_are_accepted(model):
    assert openai_structured.valid_model_id(model)


@pytest.mark.parametrize("model", ["", "claude-fable-5-2", "GPT-6", "gpt 6", "a", "gpt-6/../x"])
def test_invalid_or_stale_model_ids_are_rejected(model):
    assert not openai_structured.valid_model_id(model)


def test_no_obsolete_settings_are_reported_when_none_are_set(monkeypatch):
    for name in openai_structured.OBSOLETE_SETTINGS:
        monkeypatch.delenv(name, raising=False)
    assert openai_structured.obsolete_settings_present() == []
