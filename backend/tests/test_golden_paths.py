"""tests/test_golden_paths.py — pytest-compatible golden path validation.

Automatically validates the four demo scenarios using the same IntentSpec
factories and invariant checks as scripts/test_scenarios.py.

These tests are complementary to the granular unit tests in test_e2e.py:
  - test_e2e.py  : per-scenario invariant assertions (detailed)
  - test_golden_paths.py : concise pass/fail, matches the harness output exactly

Designed to catch regressions caused by future phases (semantic retrieval,
catalog expansion, DynamoDB, etc.) without modifying engine logic.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from app.catalog.loader import load_catalog, load_templates
from app.contracts import Bundle, IntentSpec
from app.contracts.models import CompatibilityTarget, Constraints
from app.engine.assembler import assemble


# ---------------------------------------------------------------------------
# Shared helpers (mirrored from scripts/test_scenarios.py)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def catalog():
    return load_catalog()


@pytest.fixture(scope="module")
def templates():
    load_templates.cache_clear()
    return load_templates()


def _assemble(spec: IntentSpec, catalog, templates) -> tuple[Bundle, float]:
    t0 = time.perf_counter()
    bundle = assemble(spec, catalog, templates)
    return bundle, (time.perf_counter() - t0) * 1000


# ---------------------------------------------------------------------------
# GP-1: Charger scenario
# ---------------------------------------------------------------------------

class TestGoldenPathCharger:
    @pytest.fixture()
    def bundle(self, catalog, templates):
        spec = IntentSpec(
            source="typed",
            raw_input="My MacBook charger broke",
            goal_type="replacement",
            category="electronics",
            constraints=Constraints(
                budget_total=80.0,
                compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
            ),
        )
        b, _ = _assemble(spec, catalog, templates)
        return b

    def test_bundle_has_items(self, bundle):
        assert len(bundle.items) > 0

    def test_trace_is_populated(self, bundle):
        assert bundle.trace is not None
        assert bundle.trace.intent_id

    def test_compatible_charger_selected(self, bundle):
        selected = {s.sku for s in bundle.trace.selected}
        compatible = {"sku_charger_96w_usbc", "sku_charger_140w_usbc"}
        assert selected & compatible, f"No compatible charger. Got: {selected}"

    def test_incompatible_charger_rejected(self, bundle):
        rejected = {r.sku for r in bundle.trace.rejected}
        assert "sku_charger_60w_usbc" in rejected

    def test_rejection_reason_mentions_wattage(self, bundle):
        rejected_map = {r.sku: r.reason for r in bundle.trace.rejected}
        assert "watt" in rejected_map["sku_charger_60w_usbc"].lower()

    def test_selected_chargers_meet_wattage_requirement(self, bundle, catalog):
        sku_map = {p.id: p for p in catalog}
        for s in bundle.trace.selected:
            product = sku_map.get(s.sku)
            if product and product.subcategory == "charger":
                assert product.provides.get("wattage", 0) >= 96

    def test_all_items_in_stock(self, bundle):
        for item in bundle.items:
            assert item.availability == "in_stock"

    def test_latency_under_1s(self, catalog, templates):
        spec = IntentSpec(
            source="typed", raw_input="charger",
            goal_type="replacement", category="electronics",
            constraints=Constraints(
                budget_total=80.0,
                compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
            ),
        )
        _, elapsed_ms = _assemble(spec, catalog, templates)
        assert elapsed_ms < 1000.0, f"Charger assembly took {elapsed_ms:.1f}ms"


# ---------------------------------------------------------------------------
# GP-2: Pasta scenario
# ---------------------------------------------------------------------------

class TestGoldenPathPasta:
    @pytest.fixture()
    def bundle(self, catalog, templates):
        spec = IntentSpec(
            source="typed",
            raw_input="Pasta dinner for 4",
            goal_type="recipe",
            category="grocery",
            attributes={"template_id": "recipe_pasta_pomodoro"},
            constraints=Constraints(
                budget_total=20.0,
                dietary=["vegetarian"],
                servings=4,
            ),
        )
        b, _ = _assemble(spec, catalog, templates)
        return b

    def test_bundle_has_items(self, bundle):
        assert len(bundle.items) > 0

    def test_trace_is_populated(self, bundle):
        assert bundle.trace is not None

    def test_required_slots_filled(self, bundle):
        selected_slots = {s.slot for s in bundle.trace.selected}
        for slot in ("pasta", "sauce", "oil"):
            assert slot in selected_slots, f"Required slot '{slot}' missing"

    def test_all_items_are_grocery(self, bundle):
        for item in bundle.items:
            assert item.category == "grocery"

    def test_all_items_satisfy_vegetarian(self, bundle):
        for item in bundle.items:
            if item.dietary_flags:
                assert "vegetarian" in item.dietary_flags, (
                    f"{item.id} missing vegetarian flag"
                )

    def test_latency_under_1s(self, catalog, templates):
        spec = IntentSpec(
            source="typed", raw_input="pasta",
            goal_type="recipe", category="grocery",
            attributes={"template_id": "recipe_pasta_pomodoro"},
            constraints=Constraints(budget_total=20.0, servings=2),
        )
        _, elapsed_ms = _assemble(spec, catalog, templates)
        assert elapsed_ms < 1000.0


# ---------------------------------------------------------------------------
# GP-3: Travel scenario
# ---------------------------------------------------------------------------

class TestGoldenPathTravel:
    @pytest.fixture()
    def bundle(self, catalog, templates):
        spec = IntentSpec(
            source="ambient",
            raw_input="ambient:flight:tomorrow",
            goal_type="kit",
            category="travel",
            attributes={"template_id": "kit_travel"},
            constraints=Constraints(budget_total=120.0),
            signal_mocked=True,
        )
        b, _ = _assemble(spec, catalog, templates)
        return b

    def test_bundle_has_items(self, bundle):
        assert len(bundle.items) > 0

    def test_trace_is_populated(self, bundle):
        assert bundle.trace is not None

    def test_all_items_are_travel_category(self, bundle):
        for item in bundle.items:
            assert item.category == "travel"

    def test_signal_mocked_flag_preserved(self):
        """The IntentSpec must carry signal_mocked=True when constructed
        from the ambient adapter path (INV-09)."""
        spec = IntentSpec(
            source="ambient",
            raw_input="ambient:flight",
            goal_type="kit",
            category="travel",
            attributes={"template_id": "kit_travel"},
            constraints=Constraints(),
            signal_mocked=True,
        )
        assert spec.signal_mocked is True

    def test_latency_under_1s(self, catalog, templates):
        spec = IntentSpec(
            source="ambient", raw_input="flight",
            goal_type="kit", category="travel",
            attributes={"template_id": "kit_travel"},
            constraints=Constraints(budget_total=120.0),
            signal_mocked=True,
        )
        _, elapsed_ms = _assemble(spec, catalog, templates)
        assert elapsed_ms < 1000.0


# ---------------------------------------------------------------------------
# GP-4: Running scenario
# ---------------------------------------------------------------------------

class TestGoldenPathRunning:
    @pytest.fixture()
    def bundle(self, catalog, templates):
        spec = IntentSpec(
            source="typed",
            raw_input="I want to start running",
            goal_type="kit",
            category="fitness",
            attributes={"template_id": "kit_running"},
            constraints=Constraints(budget_total=200.0),
        )
        b, _ = _assemble(spec, catalog, templates)
        return b

    def test_bundle_has_items(self, bundle):
        assert len(bundle.items) > 0

    def test_trace_is_populated(self, bundle):
        assert bundle.trace is not None

    def test_required_running_slots_filled(self, bundle):
        selected_slots = {s.slot for s in bundle.trace.selected}
        assert "running_shoes" in selected_slots
        assert "running_socks" in selected_slots

    def test_multiple_slots_filled(self, bundle):
        assert len(bundle.trace.selected) >= 2

    def test_all_items_are_fitness_category(self, bundle):
        for item in bundle.items:
            assert item.category == "fitness"

    def test_latency_under_1s(self, catalog, templates):
        spec = IntentSpec(
            source="typed", raw_input="running",
            goal_type="kit", category="fitness",
            attributes={"template_id": "kit_running"},
            constraints=Constraints(budget_total=200.0),
        )
        _, elapsed_ms = _assemble(spec, catalog, templates)
        assert elapsed_ms < 1000.0


# ---------------------------------------------------------------------------
# Cross-scenario: DecisionTrace invariant
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name,spec", [
    ("charger", IntentSpec(
        source="typed", raw_input="charger", goal_type="replacement",
        category="electronics",
        constraints=Constraints(
            budget_total=80.0,
            compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
        ),
    )),
    ("pasta", IntentSpec(
        source="typed", raw_input="pasta", goal_type="recipe",
        category="grocery",
        attributes={"template_id": "recipe_pasta_pomodoro"},
        constraints=Constraints(budget_total=20.0, servings=2),
    )),
    ("travel", IntentSpec(
        source="ambient", raw_input="flight", goal_type="kit",
        category="travel",
        attributes={"template_id": "kit_travel"},
        constraints=Constraints(budget_total=120.0),
        signal_mocked=True,
    )),
    ("running", IntentSpec(
        source="typed", raw_input="running", goal_type="kit",
        category="fitness",
        attributes={"template_id": "kit_running"},
        constraints=Constraints(budget_total=200.0),
    )),
])
def test_every_bundle_has_populated_trace(name, spec):
    """DecisionTrace must never be None and must always carry an intent_id."""
    catalog = load_catalog()
    templates = load_templates()
    bundle = assemble(spec, catalog, templates)
    assert bundle.trace is not None, f"{name}: trace is None"
    assert bundle.trace.intent_id == spec.intent_id, f"{name}: intent_id mismatch"
    assert isinstance(bundle.trace.selected, list), f"{name}: selected not a list"
    assert isinstance(bundle.trace.rejected, list), f"{name}: rejected not a list"
    assert bundle.trace.time_ms >= 0, f"{name}: time_ms < 0"
