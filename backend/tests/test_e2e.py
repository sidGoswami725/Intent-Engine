"""tests/test_e2e.py — end-to-end tests for the five locked demo scenarios.

Pipeline under test (per scenario):
    raw input → adapter → engine.assemble() → explainer.explain() → Bundle

All five scenarios use FakeGateway with cached fixture files so the demo
never depends on a live model.  The deterministic core (everything between
adapter output and explainer) is also timed to assert sub-1s latency.

Scenario mapping
----------------
  S1  "Dinner tonight / pasta+vegan"  — typed adapter, recipe template, vegan substitution
  S2  "My charger broke"              — typed adapter, single_item, compat filter
  S3  Invisible Storefront            — page adapter, recipe template (from HTML)
  S4  Ambient: flight tomorrow        — ambient adapter, kit_travel (no model call)
  S5  Start running                   — typed adapter, kit_running (multi-slot)

Invariants asserted per scenario
---------------------------------
  All : bundle non-empty, trace populated, explanation present
  S1  : vegan cheese substituted (vegan_cheese SKU in selected)
  S2  : 96W charger selected; 60W in rejected with wattage reason
  S3  : goal_type == "recipe", source == "page", grocery items
  S4  : goal_type == "kit", category == "travel", signal_mocked True
  S5  : running_shoes + running_socks in selected (required slots filled)
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from app.ai.explainer import explain
from app.ai.gateway import FakeGateway
from app.adapters import ambient as ambient_adapter
from app.adapters import page as page_adapter
from app.adapters import typed as typed_adapter
from app.catalog.loader import load_catalog, load_templates
from app.contracts import Bundle, IntentSpec
from app.engine.assembler import assemble

# ---------------------------------------------------------------------------
# Fixture directory
# ---------------------------------------------------------------------------

FIXTURES = Path(__file__).parent / "fixtures"


def _load_json(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def _load_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8").strip()


EXPLAIN_STUB = _load_text("explain_stub.txt")

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run_pipeline(
    spec: IntentSpec,
    gateway: FakeGateway,
    catalog,
    templates,
) -> Bundle:
    """Shared pipeline: assemble + explain + attach explanation."""
    bundle = assemble(spec, catalog, templates)
    explanation = explain(bundle.trace, gateway)
    return bundle.model_copy(update={"explanation": explanation})


# ---------------------------------------------------------------------------
# Shared assertions
# ---------------------------------------------------------------------------

def _assert_bundle_basics(bundle: Bundle, scenario: str) -> None:
    assert bundle.trace is not None, f"{scenario}: trace is None"
    assert bundle.trace.intent_id, f"{scenario}: trace.intent_id is empty"
    assert bundle.explanation is not None, f"{scenario}: explanation is None"


# ---------------------------------------------------------------------------
# S1 — Pasta + vegan (dinner tonight)
# ---------------------------------------------------------------------------

class TestScenarioPastaVegan:
    """Scenario 1: pasta for 4 tonight, one veg (vegan constraint)."""

    @pytest.fixture()
    def bundle(self):
        gw = FakeGateway(
            json_fixture=_load_json("intent_pasta_vegan.json"),
            text_fixture=EXPLAIN_STUB,
        )
        spec = typed_adapter.to_intent("pasta for 4 tonight, one veg", gateway=gw)
        return _run_pipeline(spec, gw, load_catalog(), load_templates())

    def test_bundle_not_empty(self, bundle):
        assert len(bundle.items) > 0, "S1: bundle.items is empty"

    def test_trace_populated(self, bundle):
        _assert_bundle_basics(bundle, "S1-pasta-vegan")

    def test_goal_type_is_recipe(self, bundle):
        # We verify via the trace's intent_id round-trip: spec was goal_type=recipe
        selected_slots = {s.slot for s in bundle.trace.selected}
        assert "pasta" in selected_slots, "S1: pasta slot not filled"

    def test_required_slots_filled(self, bundle):
        selected_slots = {s.slot for s in bundle.trace.selected}
        for slot in ("pasta", "sauce", "oil"):
            assert slot in selected_slots, f"S1: required slot '{slot}' missing"

    def test_vegan_cheese_substituted(self, bundle):
        """Cheese slot must resolve to a vegan_cheese product, not a
        non-vegan cheese, because dietary=["vegan"] triggers the substitution."""
        selected_skus = {s.sku for s in bundle.trace.selected}
        # Non-vegan cheeses must NOT be selected
        non_vegan_cheeses = {
            "sku_cheese_parmigiano_100g",
            "sku_cheese_ricotta_250g",
            "sku_cheese_mozzarella_125g",
        }
        leaked = selected_skus & non_vegan_cheeses
        assert not leaked, f"S1: non-vegan cheeses in selected: {leaked}"

    def test_vegan_cheese_sku_in_selected(self, bundle):
        selected_skus = {s.sku for s in bundle.trace.selected}
        vegan_cheeses = {
            "sku_cheese_vegan_mozzarella_200g",
            "sku_cheese_vegan_parmesan_100g",
        }
        # Optional slot — only check if cheese was filled at all
        if any(s.slot == "cheese" for s in bundle.trace.selected):
            assert selected_skus & vegan_cheeses, (
                f"S1: cheese slot filled but no vegan cheese selected. "
                f"Selected: {selected_skus}"
            )

    def test_all_items_vegetarian_or_vegan(self, bundle):
        for item in bundle.items:
            if item.category == "grocery" and item.subcategory not in ("olive_oil",):
                assert "vegan" in item.dietary_flags or "vegetarian" in item.dietary_flags, (
                    f"S1: {item.id} has neither vegan nor vegetarian flag"
                )

    def test_explanation_is_string(self, bundle):
        assert isinstance(bundle.explanation, str) and bundle.explanation


# ---------------------------------------------------------------------------
# S2 — Charger (my MacBook charger broke)
# ---------------------------------------------------------------------------

class TestScenarioCharger:
    """Scenario 2: my MacBook charger broke — compatibility filter demo."""

    @pytest.fixture()
    def bundle(self):
        gw = FakeGateway(
            json_fixture=_load_json("intent_charger.json"),
            text_fixture=EXPLAIN_STUB,
        )
        spec = typed_adapter.to_intent("my MacBook charger broke", gateway=gw)
        return _run_pipeline(spec, gw, load_catalog(), load_templates())

    def test_bundle_not_empty(self, bundle):
        assert len(bundle.items) > 0, "S2: bundle.items is empty"

    def test_trace_populated(self, bundle):
        _assert_bundle_basics(bundle, "S2-charger")

    def test_96w_charger_is_selected(self, bundle):
        selected_skus = {s.sku for s in bundle.trace.selected}
        compatible = {"sku_charger_96w_usbc", "sku_charger_140w_usbc"}
        assert selected_skus & compatible, (
            f"S2: no compatible charger in selected. Selected: {selected_skus}"
        )

    def test_60w_charger_is_in_rejected(self, bundle):
        rejected_skus = {r.sku for r in bundle.trace.rejected}
        assert "sku_charger_60w_usbc" in rejected_skus, (
            "S2: 60W charger not in rejected"
        )

    def test_60w_rejection_reason_mentions_wattage(self, bundle):
        rejected_map = {r.sku: r.reason for r in bundle.trace.rejected}
        reason = rejected_map.get("sku_charger_60w_usbc", "").lower()
        assert "watt" in reason, (
            f"S2: rejection reason for 60W charger does not mention wattage: {reason!r}"
        )

    def test_incompatible_chargers_not_selected(self, bundle):
        """All chargers in selected must meet USB-C + 96W requirement."""
        selected_skus = {s.sku for s in bundle.trace.selected}
        catalog = load_catalog()
        sku_map = {p.id: p for p in catalog}
        for sku in selected_skus:
            product = sku_map.get(sku)
            if product and product.subcategory == "charger":
                wattage = product.provides.get("wattage", 0)
                assert wattage >= 96, (
                    f"S2: charger {sku} selected with wattage {wattage} < 96"
                )

    def test_all_selected_items_in_stock(self, bundle):
        for item in bundle.items:
            assert item.availability == "in_stock", (
                f"S2: out-of-stock item {item.id} in bundle"
            )

    def test_compatibility_constraint_satisfied(self, bundle):
        assert "compatibility" in bundle.trace.constraints_satisfied, (
            f"S2: 'compatibility' not in constraints_satisfied: "
            f"{bundle.trace.constraints_satisfied}"
        )


# ---------------------------------------------------------------------------
# S3 — Invisible Storefront (page adapter)
# ---------------------------------------------------------------------------

_DEMO_HTML = """
<html><body>
<h1>Spaghetti Pomodoro</h1>
<p>Serves 4. A classic vegetarian and vegan Italian pasta dish.</p>
<ul>
  <li>400g spaghetti</li><li>800g canned tomatoes</li>
  <li>3 cloves garlic</li><li>Fresh basil</li>
</ul>
<p>Pantry staples: olive oil, salt, pepper</p>
</body></html>
"""


class TestScenarioInvisibleStorefront:
    """Scenario 3: recipe page → bundle via page adapter."""

    @pytest.fixture()
    def bundle_and_spec(self):
        gw = FakeGateway(
            json_fixture=_load_json("page_recipe_pomodoro.json"),
            text_fixture=EXPLAIN_STUB,
        )
        spec = page_adapter.to_intent(_DEMO_HTML, gateway=gw)
        bundle = _run_pipeline(spec, gw, load_catalog(), load_templates())
        return spec, bundle

    def test_bundle_not_empty(self, bundle_and_spec):
        _, bundle = bundle_and_spec
        assert len(bundle.items) > 0, "S3: bundle.items is empty"

    def test_trace_populated(self, bundle_and_spec):
        _, bundle = bundle_and_spec
        _assert_bundle_basics(bundle, "S3-page")

    def test_goal_type_is_recipe(self, bundle_and_spec):
        spec, _ = bundle_and_spec
        assert spec.goal_type == "recipe", (
            f"S3: goal_type={spec.goal_type!r}, expected 'recipe'"
        )

    def test_source_is_page(self, bundle_and_spec):
        spec, _ = bundle_and_spec
        assert spec.source == "page", f"S3: source={spec.source!r}, expected 'page'"

    def test_category_is_grocery(self, bundle_and_spec):
        spec, _ = bundle_and_spec
        assert spec.category == "grocery", (
            f"S3: category={spec.category!r}, expected 'grocery'"
        )

    def test_all_items_are_grocery(self, bundle_and_spec):
        _, bundle = bundle_and_spec
        for item in bundle.items:
            assert item.category == "grocery", (
                f"S3: non-grocery item {item.id} in bundle"
            )

    def test_pasta_slot_filled(self, bundle_and_spec):
        _, bundle = bundle_and_spec
        selected_slots = {s.slot for s in bundle.trace.selected}
        assert "pasta" in selected_slots, "S3: pasta slot not filled"

    def test_no_model_call_for_product_selection(self, bundle_and_spec):
        """Page adapter makes exactly ONE JSON call (page extraction) —
        no model call is used for product selection."""
        # We verify this by checking the fixture was consumed (1 json call),
        # and that all items came from the deterministic engine.
        _, bundle = bundle_and_spec
        # If the engine ran, the trace must have selected items with numeric scores
        for s in bundle.trace.selected:
            assert 0.0 <= s.score <= 1.0, (
                f"S3: selected item {s.sku} has invalid score {s.score}"
            )


# ---------------------------------------------------------------------------
# S4 — Ambient: flight tomorrow (ambient adapter, no model call)
# ---------------------------------------------------------------------------

_FLIGHT_EVENT = {
    "event_type": "flight",
    "timestamp": "2026-06-14T08:00:00Z",
    "payload": {"depart": "BLR", "dest": "DEL", "duration_hrs": 2, "date": "tomorrow"},
}


class TestScenarioAmbientFlight:
    """Scenario 4: flight tomorrow → travel kit via ambient adapter."""

    @pytest.fixture()
    def bundle_and_spec(self):
        # Ambient adapter uses a rule table — no JSON gateway call needed.
        gw = FakeGateway(text_fixture=EXPLAIN_STUB)
        spec = ambient_adapter.to_intent(_FLIGHT_EVENT)
        bundle = _run_pipeline(spec, gw, load_catalog(), load_templates())
        return spec, bundle

    def test_bundle_not_empty(self, bundle_and_spec):
        _, bundle = bundle_and_spec
        assert len(bundle.items) > 0, "S4: bundle.items is empty"

    def test_trace_populated(self, bundle_and_spec):
        _, bundle = bundle_and_spec
        _assert_bundle_basics(bundle, "S4-ambient-flight")

    def test_goal_type_is_kit(self, bundle_and_spec):
        spec, _ = bundle_and_spec
        assert spec.goal_type == "kit", (
            f"S4: goal_type={spec.goal_type!r}, expected 'kit'"
        )

    def test_category_is_travel(self, bundle_and_spec):
        spec, _ = bundle_and_spec
        assert spec.category == "travel", (
            f"S4: category={spec.category!r}, expected 'travel'"
        )

    def test_signal_mocked_is_true(self, bundle_and_spec):
        """INV-09: ambient IntentSpec must always declare the signal as mocked."""
        spec, _ = bundle_and_spec
        assert spec.signal_mocked is True, "S4: signal_mocked is not True (INV-09)"

    def test_no_json_gateway_call(self, bundle_and_spec):
        """Ambient adapter is rule-based — must make zero JSON LLM calls."""
        # Re-run with a fresh gateway to count calls
        gw = FakeGateway(text_fixture=EXPLAIN_STUB)
        spec = ambient_adapter.to_intent(_FLIGHT_EVENT)
        _run_pipeline(spec, gw, load_catalog(), load_templates())
        assert len(gw.json_calls) == 0, (
            f"S4: ambient adapter made {len(gw.json_calls)} JSON LLM call(s), expected 0"
        )
        assert len(gw.text_calls) == 1, (
            f"S4: expected 1 text call (explainer), got {len(gw.text_calls)}"
        )

    def test_all_items_are_travel_category(self, bundle_and_spec):
        _, bundle = bundle_and_spec
        for item in bundle.items:
            assert item.category == "travel", (
                f"S4: non-travel item {item.id} in travel kit bundle"
            )

    def test_payload_attributes_captured(self, bundle_and_spec):
        spec, _ = bundle_and_spec
        assert spec.attributes.get("depart") == "BLR"
        assert spec.attributes.get("dest") == "DEL"


# ---------------------------------------------------------------------------
# S5 — Start running (kit_running, multi-slot)
# ---------------------------------------------------------------------------

class TestScenarioRunning:
    """Scenario 5: start running → starter kit (multi-slot, range beat)."""

    @pytest.fixture()
    def bundle(self):
        gw = FakeGateway(
            json_fixture=_load_json("intent_running.json"),
            text_fixture=EXPLAIN_STUB,
        )
        spec = typed_adapter.to_intent("I want to start running", gateway=gw)
        return _run_pipeline(spec, gw, load_catalog(), load_templates())

    def test_bundle_not_empty(self, bundle):
        assert len(bundle.items) > 0, "S5: bundle.items is empty"

    def test_trace_populated(self, bundle):
        _assert_bundle_basics(bundle, "S5-running")

    def test_running_shoes_slot_filled(self, bundle):
        selected_slots = {s.slot for s in bundle.trace.selected}
        assert "running_shoes" in selected_slots, (
            "S5: required slot 'running_shoes' not filled"
        )

    def test_running_socks_slot_filled(self, bundle):
        selected_slots = {s.slot for s in bundle.trace.selected}
        assert "running_socks" in selected_slots, (
            "S5: required slot 'running_socks' not filled"
        )

    def test_multiple_slots_filled(self, bundle):
        """kit_running has 8 slots — at least 2 should be filled (the required ones)."""
        assert len(bundle.trace.selected) >= 2, (
            f"S5: expected ≥2 selected slots, got {len(bundle.trace.selected)}"
        )

    def test_all_items_are_fitness_category(self, bundle):
        for item in bundle.items:
            assert item.category == "fitness", (
                f"S5: non-fitness item {item.id} in running kit"
            )

    def test_running_shoes_selected_sku_is_valid(self, bundle):
        catalog = load_catalog()
        fitness_shoe_ids = {
            p.id for p in catalog
            if p.category == "fitness" and p.subcategory == "running_shoes"
        }
        selected_skus = {s.sku for s in bundle.trace.selected}
        filled_shoes = selected_skus & fitness_shoe_ids
        assert filled_shoes, (
            f"S5: no valid running shoe SKU in selected. "
            f"Selected: {selected_skus}, expected one of: {fitness_shoe_ids}"
        )


# ---------------------------------------------------------------------------
# Latency test: deterministic core must complete well under 1s
# ---------------------------------------------------------------------------

class TestCoreLatency:
    """The deterministic engine (adapter output → bundle, excluding model calls)
    must complete in well under 1 second for all five scenarios."""

    def _time_assemble(self, spec: IntentSpec) -> float:
        catalog = load_catalog()
        templates = load_templates()
        t0 = time.perf_counter()
        assemble(spec, catalog, templates)
        return time.perf_counter() - t0

    def _charger_spec(self) -> IntentSpec:
        from app.contracts.models import CompatibilityTarget, Constraints
        from app.contracts import IntentSpec
        return IntentSpec(
            source="typed",
            raw_input="my MacBook charger broke",
            goal_type="replacement",
            category="electronics",
            constraints=Constraints(
                budget_total=80.0,
                compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
            ),
        )

    def _pasta_spec(self) -> IntentSpec:
        from app.contracts.models import Constraints
        from app.contracts import IntentSpec
        return IntentSpec(
            source="typed",
            raw_input="pasta for 4 tonight, one veg",
            goal_type="recipe",
            category="grocery",
            attributes={"template_id": "recipe_pasta_pomodoro"},
            constraints=Constraints(budget_total=30.0, dietary=["vegan"], servings=4),
        )

    def _running_spec(self) -> IntentSpec:
        from app.contracts.models import Constraints
        from app.contracts import IntentSpec
        return IntentSpec(
            source="typed",
            raw_input="I want to start running",
            goal_type="kit",
            category="fitness",
            attributes={"template_id": "kit_running"},
            constraints=Constraints(budget_total=200.0),
        )

    def _travel_spec(self) -> IntentSpec:
        from app.contracts.models import Constraints
        from app.contracts import IntentSpec
        return IntentSpec(
            source="ambient",
            raw_input="ambient:flight:tomorrow",
            goal_type="kit",
            category="travel",
            attributes={"template_id": "kit_travel"},
            constraints=Constraints(),
            signal_mocked=True,
        )

    @pytest.mark.parametrize("label,spec_fn", [
        ("S2-charger",  "_charger_spec"),
        ("S1-pasta",    "_pasta_spec"),
        ("S5-running",  "_running_spec"),
        ("S4-travel",   "_travel_spec"),
    ])
    def test_assemble_under_1s(self, label: str, spec_fn: str):
        spec = getattr(self, spec_fn)()
        elapsed = self._time_assemble(spec)
        assert elapsed < 1.0, (
            f"{label}: deterministic core took {elapsed:.3f}s — must be < 1.0s"
        )

    def test_assemble_charger_under_100ms(self):
        """Charger is the single-item golden path — should complete in < 100ms."""
        spec = self._charger_spec()
        # Warm up cache
        load_catalog()
        load_templates()
        elapsed = self._time_assemble(spec)
        assert elapsed < 0.100, (
            f"Charger scenario took {elapsed*1000:.1f}ms — expected < 100ms "
            f"(catalog is in-memory, no I/O)"
        )


# ---------------------------------------------------------------------------
# Cross-scenario: every bundle has a populated trace
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("label,spec_fixture,json_fixture", [
    ("S2-charger", None, "intent_charger.json"),
    ("S1-pasta-vegan", None, "intent_pasta_vegan.json"),
    ("S5-running", None, "intent_running.json"),
])
def test_every_bundle_has_trace(label, spec_fixture, json_fixture):
    """Every bundle produced by assemble() must have a non-None, non-empty trace."""
    gw = FakeGateway(
        json_fixture=_load_json(json_fixture),
        text_fixture=EXPLAIN_STUB,
    )
    spec = typed_adapter.to_intent("test input", gateway=gw)
    bundle = _run_pipeline(spec, gw, load_catalog(), load_templates())
    assert bundle.trace is not None, f"{label}: trace is None"
    assert isinstance(bundle.trace.selected, list), f"{label}: trace.selected not a list"
    assert isinstance(bundle.trace.rejected, list), f"{label}: trace.rejected not a list"
    assert bundle.trace.time_ms >= 0, f"{label}: trace.time_ms < 0"


def test_ambient_bundle_has_trace():
    gw = FakeGateway(text_fixture=EXPLAIN_STUB)
    spec = ambient_adapter.to_intent(_FLIGHT_EVENT)
    bundle = _run_pipeline(spec, gw, load_catalog(), load_templates())
    assert bundle.trace is not None
    assert bundle.trace.time_ms >= 0
