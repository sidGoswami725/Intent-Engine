"""scripts/test_scenarios.py — developer testing harness for the Intent-to-Commerce Engine.

Run from the project root:
    python scripts/test_scenarios.py

Requires no live model — all five scenarios use the deterministic engine
directly with hand-crafted IntentSpec objects (no LLM extraction needed).
The harness is intentionally separate from pytest so it can be run
interactively during development without the full test suite overhead.

Designed for reuse across future implementation phases:
  - Semantic retrieval can be plugged into run_semantic_test()
  - benchmark_catalog_size() will continue to work after catalog expansion
  - No engine logic is modified; all imports use public interfaces only
"""

from __future__ import annotations

import sys
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

# ---------------------------------------------------------------------------
# Path setup — allow running from project root or from scripts/
# ---------------------------------------------------------------------------

_ROOT = Path(__file__).parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# ---------------------------------------------------------------------------
# Public interface imports (no engine internals exposed)
# ---------------------------------------------------------------------------

from app.catalog.loader import load_catalog, load_templates
from app.contracts import Bundle, IntentSpec
from app.contracts.models import CompatibilityTarget, Constraints
from app.engine.assembler import assemble
from app.engine.retrieval import candidates_for_slot
from app.engine.scoring import score_product

# ---------------------------------------------------------------------------
# ANSI colour helpers (gracefully degrade on Windows without ANSI support)
# ---------------------------------------------------------------------------

def _green(s: str) -> str:  return f"\033[92m{s}\033[0m"
def _red(s: str) -> str:    return f"\033[91m{s}\033[0m"
def _yellow(s: str) -> str: return f"\033[93m{s}\033[0m"
def _bold(s: str) -> str:   return f"\033[1m{s}\033[0m"
def _dim(s: str) -> str:    return f"\033[2m{s}\033[0m"


# ---------------------------------------------------------------------------
# Shared display helpers
# ---------------------------------------------------------------------------

def _hr(char: str = "─", width: int = 70) -> None:
    print(char * width)


def _section(title: str) -> None:
    _hr()
    print(_bold(f"  {title}"))
    _hr()


def _print_bundle(bundle: Bundle, input_text: str) -> None:
    """Human-readable bundle display."""
    trace = bundle.trace
    print(f"\n  Input   : {_bold(input_text)}")
    print(f"  Items   : {len(bundle.items)}")
    print(f"  Price   : ${bundle.total_price:.2f}"
          + (" " + _red("(OVER BUDGET)") if trace.totals.budget_exceeded else ""))
    print(f"  ETA     : {trace.totals.delivery_eta_min} min (max across items)")
    print(f"  Engine  : {trace.time_ms:.1f} ms")

    # Selected
    if trace.selected:
        print(f"\n  {_green('✔ SELECTED')} ({len(trace.selected)} slots)")
        for s in trace.selected:
            product = next((p for p in bundle.items if p.id == s.sku), None)
            price_str = f"${product.price:.2f}" if product else ""
            reasons = ", ".join(s.reasons) if s.reasons else "—"
            print(f"    [{s.slot:<20}] {s.sku:<35} {price_str:<8}  score={s.score:.3f}")
            print(f"    {' ' * 22}{_dim(reasons)}")
    else:
        print(f"\n  {_red('✘ NO ITEMS SELECTED')}")

    # Rejected (show only unique slot+sku pairs, collapse per-slot spam)
    wattage_rejections = [r for r in trace.rejected if "watt" in r.reason.lower()]
    notable_rejections = [
        r for r in trace.rejected
        if not r.sku.startswith("(")
        and r.sku not in {s.sku for s in trace.selected}
    ]
    # Deduplicate by sku
    seen: set[str] = set()
    unique_notable: list = []
    for r in notable_rejections:
        if r.sku not in seen:
            seen.add(r.sku)
            unique_notable.append(r)

    if wattage_rejections:
        print(f"\n  {_red('✘ COMPAT REJECTED')} ({len(wattage_rejections)} wattage/connector failures)")
        shown: set[str] = set()
        for r in wattage_rejections:
            if r.sku not in shown:
                shown.add(r.sku)
                print(f"    [{r.slot:<20}] {r.sku:<35}  {_dim(r.reason)}")

    if unique_notable and not wattage_rejections:
        # Only show up to 5 notable rejections to avoid noise
        to_show = unique_notable[:5]
        print(f"\n  {_yellow('ℹ FILTERED')} (first {len(to_show)} of {len(unique_notable)})")
        for r in to_show:
            print(f"    [{r.slot:<20}] {r.sku:<35}  {_dim(r.reason)}")

    # Constraints satisfied
    if trace.constraints_satisfied:
        print(f"\n  {_green('✔ Constraints satisfied')}: {', '.join(trace.constraints_satisfied)}")
    print()


# ---------------------------------------------------------------------------
# Scenario IntentSpec factories (no LLM — deterministic inputs)
# ---------------------------------------------------------------------------

def _charger_spec() -> tuple[str, IntentSpec]:
    return (
        "My MacBook charger broke",
        IntentSpec(
            source="typed",
            raw_input="My MacBook charger broke",
            goal_type="replacement",
            category="electronics",
            constraints=Constraints(
                budget_total=80.0,
                compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
            ),
        ),
    )


def _pasta_spec() -> tuple[str, IntentSpec]:
    return (
        "Pasta dinner for 4 (vegetarian)",
        IntentSpec(
            source="typed",
            raw_input="Pasta dinner for 4",
            goal_type="recipe",
            category="grocery",
            attributes={"template_id": "recipe_pasta_pomodoro"},
            constraints=Constraints(
                budget_total=20.0,
                dietary=["vegetarian"],
                servings=4,
                deadline="tonight",
            ),
        ),
    )


def _travel_spec() -> tuple[str, IntentSpec]:
    return (
        "I have a flight tomorrow (travel kit)",
        IntentSpec(
            source="ambient",
            raw_input="ambient:flight:tomorrow",
            goal_type="kit",
            category="travel",
            attributes={"template_id": "kit_travel", "depart": "BLR", "dest": "DEL"},
            constraints=Constraints(budget_total=120.0),
            signal_mocked=True,
        ),
    )


def _running_spec() -> tuple[str, IntentSpec]:
    return (
        "I want to start running",
        IntentSpec(
            source="typed",
            raw_input="I want to start running",
            goal_type="kit",
            category="fitness",
            attributes={"template_id": "kit_running"},
            constraints=Constraints(budget_total=200.0),
        ),
    )


# ---------------------------------------------------------------------------
# Result container
# ---------------------------------------------------------------------------

@dataclass
class ScenarioResult:
    name: str
    passed: bool
    error: str = ""
    bundle: Bundle | None = None
    elapsed_ms: float = 0.0


# ---------------------------------------------------------------------------
# Core runner
# ---------------------------------------------------------------------------

def _run_scenario(name: str, input_text: str, spec: IntentSpec) -> ScenarioResult:
    """Execute a single scenario and return its result."""
    catalog = load_catalog()
    templates = load_templates()
    t0 = time.perf_counter()
    try:
        bundle = assemble(spec, catalog, templates)
        elapsed_ms = (time.perf_counter() - t0) * 1000

        # Invariant checks
        assert bundle.trace is not None, "DecisionTrace is None"
        assert bundle.trace.intent_id, "intent_id is empty"
        # Every bundle must have a trace — even empty bundles are valid
        return ScenarioResult(
            name=name, passed=True, bundle=bundle, elapsed_ms=elapsed_ms
        )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000
        return ScenarioResult(
            name=name, passed=False,
            error=f"{type(exc).__name__}: {exc}",
            elapsed_ms=elapsed_ms,
        )


# ---------------------------------------------------------------------------
# Public scenario functions
# ---------------------------------------------------------------------------

def run_charger_scenario() -> ScenarioResult:
    """S2: My MacBook charger broke — compatibility filter demo."""
    _section("SCENARIO 2 — Charger (compatibility filter)")
    input_text, spec = _charger_spec()
    result = _run_scenario("charger", input_text, spec)
    if result.passed and result.bundle:
        _print_bundle(result.bundle, input_text)

        # Scenario-specific assertion: 96W must be selected, 60W must be rejected
        selected_skus = {s.sku for s in result.bundle.trace.selected}
        compatible = {"sku_charger_96w_usbc", "sku_charger_140w_usbc"}
        if not (selected_skus & compatible):
            result.passed = False
            result.error = f"No compatible charger selected. Got: {selected_skus}"

        rejected_skus = {r.sku for r in result.bundle.trace.rejected}
        if "sku_charger_60w_usbc" not in rejected_skus:
            result.passed = False
            result.error = "60W charger not in rejected"
    else:
        print(f"  {_red('ERROR')}: {result.error}\n")

    _print_result(result)
    return result


def run_pasta_scenario() -> ScenarioResult:
    """S1: Pasta dinner for 4 (vegetarian) — recipe template, dietary filter."""
    _section("SCENARIO 1 — Pasta Dinner (recipe + dietary)")
    input_text, spec = _pasta_spec()
    result = _run_scenario("pasta", input_text, spec)
    if result.passed and result.bundle:
        _print_bundle(result.bundle, input_text)

        # Required slots: pasta, sauce, oil
        selected_slots = {s.slot for s in result.bundle.trace.selected}
        missing = {"pasta", "sauce", "oil"} - selected_slots
        if missing:
            result.passed = False
            result.error = f"Required slots not filled: {missing}"
    else:
        print(f"  {_red('ERROR')}: {result.error}\n")

    _print_result(result)
    return result


def run_travel_scenario() -> ScenarioResult:
    """S4: Flight tomorrow → travel kit (ambient adapter, kit_travel template)."""
    _section("SCENARIO 4 — Travel Kit (ambient flight)")
    input_text, spec = _travel_spec()
    result = _run_scenario("travel", input_text, spec)
    if result.passed and result.bundle:
        _print_bundle(result.bundle, input_text)

        if not result.bundle.items:
            result.passed = False
            result.error = "Travel kit bundle is empty"
    else:
        print(f"  {_red('ERROR')}: {result.error}\n")

    _print_result(result)
    return result


def run_running_scenario() -> ScenarioResult:
    """S5: I want to start running — kit_running, multi-slot."""
    _section("SCENARIO 5 — Running Starter Kit (multi-slot kit)")
    input_text, spec = _running_spec()
    result = _run_scenario("running", input_text, spec)
    if result.passed and result.bundle:
        _print_bundle(result.bundle, input_text)

        # Required slots: running_shoes and running_socks
        selected_slots = {s.slot for s in result.bundle.trace.selected}
        missing = {"running_shoes", "running_socks"} - selected_slots
        if missing:
            result.passed = False
            result.error = f"Required running slots not filled: {missing}"
    else:
        print(f"  {_red('ERROR')}: {result.error}\n")

    _print_result(result)
    return result


def _print_result(result: ScenarioResult) -> None:
    status = _green("PASS") if result.passed else _red("FAIL")
    print(f"  Result  : {status}  ({result.elapsed_ms:.1f} ms)")
    if not result.passed:
        print(f"  Reason  : {result.error}")
    print()


# ---------------------------------------------------------------------------
# run_all_scenarios — concise PASS/FAIL report
# ---------------------------------------------------------------------------

def run_all_scenarios() -> bool:
    """Run all four scenarios and print a concise summary. Returns True if all pass."""
    print("\n" + "═" * 70)
    print(_bold("  INTENT-TO-COMMERCE ENGINE — SCENARIO TEST HARNESS"))
    print("═" * 70)

    results = [
        run_charger_scenario(),
        run_pasta_scenario(),
        run_travel_scenario(),
        run_running_scenario(),
    ]

    _hr("═")
    print(_bold("  SUMMARY"))
    _hr("═")
    all_pass = True
    for r in results:
        status = _green("✔ PASS") if r.passed else _red("✘ FAIL")
        print(f"  {status}  {r.name:<20} {r.elapsed_ms:>6.1f} ms"
              + (f"  ← {r.error}" if not r.passed else ""))
        if not r.passed:
            all_pass = False
    _hr("═")
    overall = _green("ALL SCENARIOS PASSED") if all_pass else _red("SOME SCENARIOS FAILED")
    print(f"\n  {overall}\n")
    return all_pass


# ---------------------------------------------------------------------------
# run_semantic_test — scaffold for future semantic retrieval
# ---------------------------------------------------------------------------

def run_semantic_test(query: str) -> None:
    """Semantic retrieval test scaffold.

    Currently uses keyword-based hard filters (Phase 0).
    When Bedrock/Titan embeddings are added, this function will be updated
    to call the semantic retrieval layer while keeping assemble() unchanged.

    Prints:
      - interpreted intent (spec fields)
      - retrieved candidates per slot (from hard filters)
      - selected products (deterministic scoring)
    """
    _section(f"SEMANTIC TEST — '{query}'")

    # For now, map a small set of known queries to known specs.
    # Future: replace _resolve_spec() with an LLM extraction call.
    spec = _resolve_query_to_spec(query)

    print(f"  Query       : {query}")
    print(f"  goal_type   : {spec.goal_type}")
    print(f"  category    : {spec.category}")
    print(f"  dietary     : {spec.constraints.dietary or '—'}")
    if spec.constraints.compatibility_target:
        ct = spec.constraints.compatibility_target
        print(f"  compat      : {ct.connector} / min {ct.min_wattage}W")
    print()

    catalog = load_catalog()
    templates = load_templates()

    # Show candidates per slot (retrieval stage output)
    from app.engine.assembler import select_template
    from app.engine.retrieval import candidates_for_slot

    try:
        template = select_template(spec, templates)
    except ValueError as e:
        print(f"  {_red('Template error')}: {e}\n")
        return

    print(f"  Template    : {template.template_id} ({len(template.slots)} slots)")
    print()

    total_candidates = 0
    for slot in template.slots:
        result = candidates_for_slot(spec, slot, catalog)
        total_candidates += len(result.candidates)
        candidate_titles = [p.title for p in result.candidates[:3]]
        ellipsis = "…" if len(result.candidates) > 3 else ""
        print(f"  [{slot.role:<20}] {len(result.candidates):>3} candidates  "
              f"{_dim(', '.join(candidate_titles) + ellipsis)}")

    print(f"\n  Total candidates across all slots: {total_candidates}")
    print()

    # Run the full deterministic pipeline and show selected
    bundle = assemble(spec, catalog, templates)
    print(f"  {_green('SELECTED')} ({len(bundle.trace.selected)} items  ${bundle.total_price:.2f})")
    for s in bundle.trace.selected:
        product = next((p for p in bundle.items if p.id == s.sku), None)
        price_str = f"${product.price:.2f}" if product else ""
        print(f"    [{s.slot:<20}] {s.sku:<35} {price_str}")
    print()


def _resolve_query_to_spec(query: str) -> IntentSpec:
    """Map a free-form query string to an IntentSpec without an LLM.

    This is a keyword-based fallback for Phase 0.  When semantic retrieval
    is added, this function will be replaced by an LLM extraction call that
    still outputs the same IntentSpec type.
    """
    q = query.lower()
    if "charger" in q or "macbook" in q or "laptop" in q:
        _, spec = _charger_spec()
        return spec
    if "pasta" in q or "dinner" in q or "recipe" in q:
        _, spec = _pasta_spec()
        return spec
    if "flight" in q or "travel" in q or "trip" in q:
        _, spec = _travel_spec()
        return spec
    if "run" in q or "running" in q or "jog" in q:
        _, spec = _running_spec()
        return spec
    # Default: grocery recipe
    _, spec = _pasta_spec()
    return spec


# ---------------------------------------------------------------------------
# benchmark_catalog_size — per-stage timing
# ---------------------------------------------------------------------------

def benchmark_catalog_size() -> None:
    """Measure per-stage execution time across all four demo scenarios."""
    _section("BENCHMARK — Catalog Size & Pipeline Latency")

    catalog = load_catalog()
    templates = load_templates()
    print(f"  Catalog size : {len(catalog)} products")
    print(f"  Templates    : {len(templates)}")
    print()

    scenarios = [
        ("charger",  *_charger_spec()),
        ("pasta",    *_pasta_spec()),
        ("travel",   *_travel_spec()),
        ("running",  *_running_spec()),
    ]

    print(f"  {'Scenario':<12}  {'Retrieval':>10}  {'Scoring':>10}  "
          f"{'Assembly':>10}  {'Total':>10}")
    _hr("-", 70)

    for name, _label, spec in scenarios:
        # --- Retrieval timing (all slots) ---
        from app.engine.assembler import select_template
        from app.engine.retrieval import candidates_for_slot
        from app.engine.scoring import rank

        try:
            template = select_template(spec, templates)
        except ValueError:
            print(f"  {name:<12}  (template not found — skipped)")
            continue

        t_r0 = time.perf_counter()
        candidates_per_slot = {}
        for slot in template.slots:
            result = candidates_for_slot(spec, slot, catalog)
            candidates_per_slot[slot.role] = result.candidates
        t_retrieval = (time.perf_counter() - t_r0) * 1000

        # --- Scoring timing (rank all candidate lists) ---
        t_s0 = time.perf_counter()
        for slot in template.slots:
            candidates = candidates_per_slot.get(slot.role, [])
            if candidates:
                rank(candidates, slot, spec)
        t_scoring = (time.perf_counter() - t_s0) * 1000

        # --- Full assembly timing ---
        t_a0 = time.perf_counter()
        bundle = assemble(spec, catalog, templates)
        t_assembly = (time.perf_counter() - t_a0) * 1000

        total = bundle.trace.time_ms
        print(f"  {name:<12}  {t_retrieval:>9.2f}ms  {t_scoring:>9.2f}ms  "
              f"{t_assembly:>9.2f}ms  {total:>9.2f}ms")

    _hr("-", 70)
    print()
    print("  Note: retrieval + scoring are subsets of assembly; all figures")
    print("        exclude LLM calls (deterministic core only).")
    print()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Intent-to-Commerce Engine — developer testing harness"
    )
    parser.add_argument(
        "--scenario",
        choices=["all", "charger", "pasta", "travel", "running", "benchmark"],
        default="all",
        help="Which scenario to run (default: all)",
    )
    parser.add_argument(
        "--semantic",
        metavar="QUERY",
        help="Run the semantic test scaffold with the given query string",
    )
    args = parser.parse_args()

    if args.semantic:
        run_semantic_test(args.semantic)
    elif args.scenario == "all":
        ok = run_all_scenarios()
        benchmark_catalog_size()
        sys.exit(0 if ok else 1)
    elif args.scenario == "charger":
        run_charger_scenario()
    elif args.scenario == "pasta":
        run_pasta_scenario()
    elif args.scenario == "travel":
        run_travel_scenario()
    elif args.scenario == "running":
        run_running_scenario()
    elif args.scenario == "benchmark":
        benchmark_catalog_size()
