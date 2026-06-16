"""tests/test_compat_rules.py — PIN the charger demo outcome FIRST, then verify
that compatibility is decided by data (compat_rules.json), not prompt text.

These tests must pass both BEFORE and AFTER the refactor.  They are the
regression guard that proves the refactor is safe.

Tests cover:
  1. compat_rules.json loads and contains MacBook Pro 14 2023
  2. resolve_compatibility_target() returns correct USB-C / 96W target
  3. Device string matching is case-insensitive and partial-match tolerant
  4. Unknown device returns None (no target — engine falls back to no-compat filter)
  5. End-to-end: charger scenario with device in IntentSpec.attributes selects 96W
     and rejects 60W with a wattage reason — all from data, not from prompt
  6. Prompt text does NOT contain "96W" or "USB-C" or wattage numbers (post-refactor)
"""

from __future__ import annotations

import pytest


# ---------------------------------------------------------------------------
# 1 + 2. compat_rules.json loads and MacBook Pro 14 is present
# ---------------------------------------------------------------------------

def test_compat_rules_file_loads() -> None:
    from app.catalog.compat_rules import load_compat_rules
    load_compat_rules.cache_clear()
    rules = load_compat_rules()
    assert isinstance(rules, dict)
    assert len(rules) >= 1


def test_macbook_pro_14_rule_present() -> None:
    from app.catalog.compat_rules import load_compat_rules
    load_compat_rules.cache_clear()
    rules = load_compat_rules()
    # At least one key should match "macbook pro 14"
    matched = {k: v for k, v in rules.items() if "macbook" in k.lower() and "14" in k}
    assert matched, f"No MacBook Pro 14 rule found. Keys: {list(rules.keys())}"


def test_macbook_pro_14_requires_usbc_96w() -> None:
    from app.catalog.compat_rules import load_compat_rules
    load_compat_rules.cache_clear()
    rules = load_compat_rules()
    matched = {k: v for k, v in rules.items() if "macbook" in k.lower() and "14" in k}
    for rule in matched.values():
        assert rule.get("connector") == "USB-C"
        assert rule.get("min_wattage") == 96


# ---------------------------------------------------------------------------
# 3. resolve_compatibility_target — partial / case-insensitive match
# ---------------------------------------------------------------------------

def test_resolve_macbook_pro_14_exact() -> None:
    from app.engine.retrieval import resolve_compatibility_target
    from app.catalog.compat_rules import load_compat_rules
    load_compat_rules.cache_clear()
    rules = load_compat_rules()
    ct = resolve_compatibility_target("MacBook Pro 14 2023", rules)
    assert ct is not None
    assert ct["connector"] == "USB-C"
    assert ct["min_wattage"] == 96


def test_resolve_case_insensitive() -> None:
    from app.engine.retrieval import resolve_compatibility_target
    from app.catalog.compat_rules import load_compat_rules
    load_compat_rules.cache_clear()
    rules = load_compat_rules()
    ct = resolve_compatibility_target("macbook pro 14", rules)
    assert ct is not None


def test_resolve_partial_match() -> None:
    from app.engine.retrieval import resolve_compatibility_target
    from app.catalog.compat_rules import load_compat_rules
    load_compat_rules.cache_clear()
    rules = load_compat_rules()
    # "MacBook 14" is a shortened version — should still match
    ct = resolve_compatibility_target("MacBook 14", rules)
    assert ct is not None


def test_resolve_unknown_device_returns_none() -> None:
    from app.engine.retrieval import resolve_compatibility_target
    ct = resolve_compatibility_target("Commodore 64", {"macbook pro 14 2023": {"connector": "USB-C", "min_wattage": 96}})
    assert ct is None


def test_resolve_empty_device_returns_none() -> None:
    from app.engine.retrieval import resolve_compatibility_target
    ct = resolve_compatibility_target("", {"macbook pro 14 2023": {"connector": "USB-C", "min_wattage": 96}})
    assert ct is None


# ---------------------------------------------------------------------------
# 4. End-to-end: charger scenario resolved via compat_rules, NOT prompt text
# ---------------------------------------------------------------------------

def test_charger_scenario_96w_selected_via_data() -> None:
    """The compatibility_target must be resolved from compat_rules even if the
    IntentSpec has device in attributes but NO compatibility_target set."""
    from app.catalog.loader import load_catalog, load_templates
    from app.contracts import IntentSpec
    from app.contracts.models import Constraints
    from app.engine.assembler import assemble

    # Simulate what Nova returns when it identifies the device but does NOT
    # set wattage/connector (because we removed that knowledge from the prompt).
    spec = IntentSpec(
        source="typed",
        raw_input="My MacBook charger broke",
        goal_type="replacement",
        category="electronics",
        attributes={"device": "MacBook Pro 14 2023"},   # device identified by LLM
        constraints=Constraints(budget_total=80.0),     # NO compatibility_target
    )

    load_catalog.cache_clear()
    load_templates.cache_clear()
    catalog = load_catalog()
    templates = load_templates()

    # assemble() calls candidates_for_slot which calls resolve_compatibility_target
    bundle = assemble(spec, catalog, templates)
    assert bundle.trace is not None

    selected_skus = {s.sku for s in bundle.trace.selected}
    rejected_skus = {r.sku: r.reason for r in bundle.trace.rejected}

    # 96W charger (or 140W) must be selected
    compatible = {"sku_charger_96w_usbc", "sku_charger_140w_usbc"}
    assert selected_skus & compatible, (
        f"No compatible charger selected. Selected: {selected_skus}"
    )

    # 60W charger must be rejected with a wattage reason
    assert "sku_charger_60w_usbc" in rejected_skus, (
        "60W charger not found in rejected"
    )
    assert "watt" in rejected_skus["sku_charger_60w_usbc"].lower(), (
        f"Rejection reason for 60W does not mention wattage: "
        f"{rejected_skus['sku_charger_60w_usbc']}"
    )


def test_charger_scenario_with_explicit_target_still_works() -> None:
    """Backward-compat: if the IntentSpec already has compatibility_target set
    (e.g. from an old prompt or a test fixture), the engine must still use it."""
    from app.catalog.loader import load_catalog, load_templates
    from app.contracts import IntentSpec
    from app.contracts.models import CompatibilityTarget, Constraints
    from app.engine.assembler import assemble

    spec = IntentSpec(
        source="typed",
        raw_input="My MacBook charger broke",
        goal_type="replacement",
        category="electronics",
        attributes={"device": "MacBook Pro 14 2023"},
        constraints=Constraints(
            budget_total=80.0,
            compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
        ),
    )

    load_catalog.cache_clear()
    load_templates.cache_clear()
    catalog = load_catalog()
    templates = load_templates()
    bundle = assemble(spec, catalog, templates)

    selected_skus = {s.sku for s in bundle.trace.selected}
    compatible = {"sku_charger_96w_usbc", "sku_charger_140w_usbc"}
    assert selected_skus & compatible


# ---------------------------------------------------------------------------
# 5. Post-refactor: prompt text must NOT contain wattage / connector knowledge
# ---------------------------------------------------------------------------

def test_intent_extractor_prompt_does_not_contain_96w() -> None:
    from app.ai.prompts import INTENT_EXTRACTOR_SYSTEM
    assert "96W" not in INTENT_EXTRACTOR_SYSTEM
    assert "96w" not in INTENT_EXTRACTOR_SYSTEM.lower()


def test_intent_extractor_prompt_does_not_contain_usb_c_connector_rule() -> None:
    from app.ai.prompts import INTENT_EXTRACTOR_SYSTEM
    # The prompt should NOT contain "USB-C" as a hard rule for MacBook
    # It may still mention compatibility_target as a schema field, but not the values
    assert "USB-C at 96W" not in INTENT_EXTRACTOR_SYSTEM
    assert "requires USB-C" not in INTENT_EXTRACTOR_SYSTEM


def test_intent_extractor_prompt_still_asks_for_device_string() -> None:
    """The prompt must still ask the model to capture the device name."""
    from app.ai.prompts import INTENT_EXTRACTOR_SYSTEM
    assert "device" in INTENT_EXTRACTOR_SYSTEM.lower()
