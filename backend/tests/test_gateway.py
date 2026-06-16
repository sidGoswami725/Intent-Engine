"""tests/test_gateway.py — tests for app.ai.gateway using FakeGateway only.

No real provider is called.  All tests are deterministic and offline.

Covers:
  - FakeGateway returns injected JSON fixture
  - FakeGateway returns injected text fixture
  - FakeGateway records call logs for assertion
  - build_gateway("fake") returns a FakeGateway instance
  - build_gateway raises on unknown provider
  - No provider SDK (anthropic / openai) is imported at module level outside app.ai
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.ai.gateway import FakeGateway, LLMGateway, build_gateway


# ---------------------------------------------------------------------------
# FakeGateway: fixture return values
# ---------------------------------------------------------------------------

def test_fake_gateway_returns_json_fixture() -> None:
    fixture = {"goal_type": "replacement", "category": "electronics"}
    gw = FakeGateway(json_fixture=fixture)
    result = gw.complete_json(system="sys", user="user", schema={})
    assert result == fixture


def test_fake_gateway_returns_text_fixture() -> None:
    gw = FakeGateway(text_fixture="The 96W charger was selected.")
    result = gw.complete_text(system="sys", user="user")
    assert result == "The 96W charger was selected."


def test_fake_gateway_default_json_fixture_is_empty_dict() -> None:
    gw = FakeGateway()
    assert gw.complete_json(system="s", user="u", schema={}) == {}


def test_fake_gateway_default_text_fixture_is_empty_string() -> None:
    gw = FakeGateway()
    assert gw.complete_text(system="s", user="u") == ""


# ---------------------------------------------------------------------------
# FakeGateway: call log recording
# ---------------------------------------------------------------------------

def test_fake_gateway_records_json_call() -> None:
    gw = FakeGateway(json_fixture={"key": "val"})
    gw.complete_json(system="my system", user="my user", schema={"type": "object"})
    assert len(gw.json_calls) == 1
    assert gw.json_calls[0]["system"] == "my system"
    assert gw.json_calls[0]["user"] == "my user"
    assert gw.json_calls[0]["schema"] == {"type": "object"}


def test_fake_gateway_records_text_call() -> None:
    gw = FakeGateway(text_fixture="hello")
    gw.complete_text(system="s1", user="u1")
    gw.complete_text(system="s2", user="u2")
    assert len(gw.text_calls) == 2
    assert gw.text_calls[0] == {"system": "s1", "user": "u1"}
    assert gw.text_calls[1] == {"system": "s2", "user": "u2"}


def test_fake_gateway_call_logs_are_independent() -> None:
    """JSON and text call logs are separate lists."""
    gw = FakeGateway(json_fixture={"a": 1}, text_fixture="t")
    gw.complete_json(system="s", user="u", schema={})
    gw.complete_text(system="s", user="u")
    assert len(gw.json_calls) == 1
    assert len(gw.text_calls) == 1


# ---------------------------------------------------------------------------
# FakeGateway: implements LLMGateway interface
# ---------------------------------------------------------------------------

def test_fake_gateway_is_llm_gateway_subclass() -> None:
    assert issubclass(FakeGateway, LLMGateway)


def test_fake_gateway_instance_passes_isinstance_check() -> None:
    gw = FakeGateway()
    assert isinstance(gw, LLMGateway)


# ---------------------------------------------------------------------------
# build_gateway factory
# ---------------------------------------------------------------------------

def test_build_gateway_fake_returns_fake_gateway() -> None:
    gw = build_gateway(provider="fake")
    assert isinstance(gw, FakeGateway)


def test_build_gateway_fake_via_uppercase_is_normalised() -> None:
    """Provider string should be case-insensitive."""
    gw = build_gateway(provider="FAKE")
    assert isinstance(gw, FakeGateway)


def test_build_gateway_unknown_provider_raises() -> None:
    with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
        build_gateway(provider="cohere", api_key="x")


def test_build_gateway_anthropic_without_api_key_falls_back_to_fake() -> None:
    """Without an API key, build_gateway falls back to FakeGateway with a warning."""
    import warnings
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        gw = build_gateway(provider="anthropic", api_key="")
    assert isinstance(gw, FakeGateway)
    assert any("LLM_API_KEY" in str(warning.message) for warning in w)


def test_build_gateway_openai_without_api_key_falls_back_to_fake() -> None:
    """Without an API key, build_gateway falls back to FakeGateway with a warning."""
    import warnings
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        gw = build_gateway(provider="openai", api_key="")
    assert isinstance(gw, FakeGateway)


# ---------------------------------------------------------------------------
# Boundary: no provider SDK imported outside app/ai (INV-01)
# ---------------------------------------------------------------------------

_WORKSPACE_ROOT = Path(__file__).parent.parent
_APP_AI_DIR = _WORKSPACE_ROOT / "app" / "ai"
_FORBIDDEN_IN_NON_AI = ("anthropic", "openai", "google.generativeai")


def _get_top_level_imports(source: str) -> list[str]:
    """Return all module names referenced in import statements."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.append(alias.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
    return modules


def test_provider_sdks_not_imported_outside_app_ai() -> None:
    """anthropic / openai / google.generativeai must never be imported outside app/ai."""
    violations: list[str] = []

    for py_file in (_WORKSPACE_ROOT / "app").rglob("*.py"):
        # Skip app/ai itself — it is allowed to import provider SDKs
        if py_file.is_relative_to(_APP_AI_DIR):
            continue
        source = py_file.read_text(encoding="utf-8")
        for mod in _get_top_level_imports(source):
            for forbidden in _FORBIDDEN_IN_NON_AI:
                if mod == forbidden or mod.startswith(forbidden + "."):
                    violations.append(
                        f"{py_file.relative_to(_WORKSPACE_ROOT)}: imports '{mod}'"
                    )

    assert not violations, (
        "Provider SDKs must only be imported inside app/ai/.\n"
        "Violations:\n" + "\n".join(f"  • {v}" for v in violations)
    )
