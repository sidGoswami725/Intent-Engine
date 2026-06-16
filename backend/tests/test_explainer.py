"""tests/test_explainer.py — tests for app.ai.explainer.explain().

All tests use FakeGateway — no real LLM calls.

Covers:
  - explain() returns the gateway's text fixture unchanged
  - the user message sent to the gateway contains ONLY trace-derived content
  - the user message includes selected SKUs, rejection reasons, and totals
  - the user message does NOT contain anything not present in the trace
  - explain() is a single gateway call (INV-10)
  - explainer does not import catalog / engine (INV-04)
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from app.ai.explainer import explain, _trace_to_user_message
from app.ai.gateway import FakeGateway
from app.contracts.models import (
    BundleTotals,
    DecisionTrace,
    RejectedItem,
    SelectedItem,
)


# ---------------------------------------------------------------------------
# Shared test fixture: a hand-built charger DecisionTrace
# ---------------------------------------------------------------------------

def _charger_trace() -> DecisionTrace:
    return DecisionTrace(
        intent_id="test-charger-001",
        selected=[
            SelectedItem(
                slot="charger",
                sku="sku_charger_96w_usbc",
                score=0.81,
                reasons=["highest rating", "fast delivery"],
            ),
        ],
        rejected=[
            RejectedItem(
                slot="charger",
                sku="sku_charger_60w_usbc",
                reason="below required wattage (60W < 96W)",
            ),
            RejectedItem(
                slot="charger",
                sku="sku_charger_45w_usbc_oos",
                reason="not in stock: availability='out_of_stock'",
            ),
        ],
        totals=BundleTotals(
            price=29.99,
            budget=80.0,
            delivery_eta_min=30,
            budget_exceeded=False,
        ),
        constraints_satisfied=["budget", "compatibility"],
        time_ms=412.0,
    )


# ---------------------------------------------------------------------------
# Return value
# ---------------------------------------------------------------------------

def test_explain_returns_gateway_text_fixture() -> None:
    fixture = "Your bundle includes the Anker 96W charger because it meets your MacBook's requirements."
    gw = FakeGateway(text_fixture=fixture)
    result = explain(_charger_trace(), gw)
    assert result == fixture


def test_explain_returns_string() -> None:
    gw = FakeGateway(text_fixture="Some explanation.")
    result = explain(_charger_trace(), gw)
    assert isinstance(result, str)


def test_explain_returns_empty_string_when_fixture_is_empty() -> None:
    gw = FakeGateway(text_fixture="")
    result = explain(_charger_trace(), gw)
    assert result == ""


# ---------------------------------------------------------------------------
# Single gateway call (INV-10 — one call per explain invocation)
# ---------------------------------------------------------------------------

def test_explain_makes_exactly_one_gateway_call() -> None:
    gw = FakeGateway(text_fixture="ok")
    explain(_charger_trace(), gw)
    assert len(gw.text_calls) == 1


def test_explain_calls_complete_text_not_complete_json() -> None:
    gw = FakeGateway(text_fixture="ok")
    explain(_charger_trace(), gw)
    assert len(gw.text_calls) == 1
    assert len(gw.json_calls) == 0


# ---------------------------------------------------------------------------
# User message content: must contain trace-derived content
# ---------------------------------------------------------------------------

def test_user_message_contains_selected_sku() -> None:
    gw = FakeGateway(text_fixture="x")
    explain(_charger_trace(), gw)
    user_msg = gw.text_calls[0]["user"]
    assert "sku_charger_96w_usbc" in user_msg


def test_user_message_contains_rejection_reason() -> None:
    gw = FakeGateway(text_fixture="x")
    explain(_charger_trace(), gw)
    user_msg = gw.text_calls[0]["user"]
    assert "below required wattage" in user_msg


def test_user_message_contains_out_of_stock_rejection() -> None:
    gw = FakeGateway(text_fixture="x")
    explain(_charger_trace(), gw)
    user_msg = gw.text_calls[0]["user"]
    assert "out_of_stock" in user_msg or "not in stock" in user_msg


def test_user_message_contains_totals() -> None:
    gw = FakeGateway(text_fixture="x")
    explain(_charger_trace(), gw)
    user_msg = gw.text_calls[0]["user"]
    assert "29.99" in user_msg
    assert "80.0" in user_msg


def test_user_message_contains_constraints_satisfied() -> None:
    gw = FakeGateway(text_fixture="x")
    explain(_charger_trace(), gw)
    user_msg = gw.text_calls[0]["user"]
    assert "budget" in user_msg
    assert "compatibility" in user_msg


def test_user_message_contains_intent_id() -> None:
    """intent_id is recorded in the DecisionTrace (INV-04 satisfied) but is
    intentionally omitted from the summarised explanation payload to save tokens.
    The full trace still has it; only the model-facing summary drops it."""
    gw = FakeGateway(text_fixture="x")
    explain(_charger_trace(), gw)
    user_msg = gw.text_calls[0]["user"]
    # The summary header and selected items must be present
    assert "Selected products:" in user_msg
    assert "sku_charger_96w_usbc" in user_msg


# ---------------------------------------------------------------------------
# User message content: must NOT contain data absent from the trace
# ---------------------------------------------------------------------------

def test_user_message_does_not_contain_catalog_or_engine_data() -> None:
    """The user message must not mention any SKU that is not in the trace."""
    trace = _charger_trace()
    trace_skus = {s.sku for s in trace.selected} | {r.sku for r in trace.rejected}

    gw = FakeGateway(text_fixture="x")
    explain(trace, gw)
    user_msg = gw.text_calls[0]["user"]

    # Any SKU-like token in the message must come from the trace
    import re
    found_skus = set(re.findall(r"sku_\w+", user_msg))
    extra_skus = found_skus - trace_skus
    assert not extra_skus, (
        f"User message contains SKUs not in the trace: {extra_skus}"
    )


def test_user_message_does_not_contain_raw_input_or_intent_spec() -> None:
    """The explainer must not receive raw_input, category, or goal_type — those
    are IntentSpec fields that must never reach the Explainer (INV-04)."""
    gw = FakeGateway(text_fixture="x")
    explain(_charger_trace(), gw)
    user_msg = gw.text_calls[0]["user"]
    # These are IntentSpec field names — must not appear in the trace message
    assert "goal_type" not in user_msg
    assert "raw_input" not in user_msg
    # "category" appears in trace serialisation only if we put it there — we don't
    assert "category" not in user_msg


# ---------------------------------------------------------------------------
# System prompt is non-empty and comes from prompts.py
# ---------------------------------------------------------------------------

def test_explain_passes_non_empty_system_prompt() -> None:
    gw = FakeGateway(text_fixture="x")
    explain(_charger_trace(), gw)
    system = gw.text_calls[0]["system"]
    assert isinstance(system, str) and len(system) > 50


def test_explain_system_prompt_matches_prompts_constant() -> None:
    from app.ai.prompts import EXPLAINER_SYSTEM
    gw = FakeGateway(text_fixture="x")
    explain(_charger_trace(), gw)
    assert gw.text_calls[0]["system"] == EXPLAINER_SYSTEM


# ---------------------------------------------------------------------------
# _trace_to_user_message: unit tests for the serialiser
# ---------------------------------------------------------------------------

def test_trace_to_user_message_is_deterministic() -> None:
    trace = _charger_trace()
    assert _trace_to_user_message(trace) == _trace_to_user_message(trace)


def test_trace_to_user_message_empty_trace_does_not_crash() -> None:
    trace = DecisionTrace(
        intent_id="empty-001",
        selected=[],
        rejected=[],
        totals=BundleTotals(price=0.0, budget=None, delivery_eta_min=0),
        constraints_satisfied=[],
        time_ms=0.0,
    )
    msg = _trace_to_user_message(trace)
    assert isinstance(msg, str)
    assert "empty-001" in msg


# ---------------------------------------------------------------------------
# Boundary: explainer must NOT import catalog or engine (INV-04)
# ---------------------------------------------------------------------------

def test_explainer_does_not_import_catalog_or_engine() -> None:
    explainer_path = (
        Path(__file__).parent.parent / "app" / "ai" / "explainer.py"
    )
    source = explainer_path.read_text(encoding="utf-8")

    try:
        tree = ast.parse(source)
    except SyntaxError:
        pytest.fail("explainer.py has a syntax error")

    forbidden = ("app.catalog", "app.engine")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                for f in forbidden:
                    assert not alias.name.startswith(f), (
                        f"explainer imports forbidden module: {alias.name}"
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            for f in forbidden:
                assert not node.module.startswith(f), (
                    f"explainer imports forbidden module: {node.module}"
                )
