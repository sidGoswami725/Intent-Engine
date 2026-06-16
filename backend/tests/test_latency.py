"""tests/test_latency.py — deterministic retrieval/scoring/assembly latency benchmarks.

Benchmarks the pure deterministic pipeline at 4 catalog sizes:
  100 / ~630 (real) / 1000 / 2000 products.

Excludes all LLM calls (Nova, Titan, network).

Produces: reports/latency_report.md
"""

from __future__ import annotations

import random
import statistics
import time
from copy import deepcopy
from pathlib import Path

import pytest

from app.catalog.loader import load_catalog, load_templates
from app.contracts import IntentSpec
from app.contracts.models import CompatibilityTarget, Constraints
from app.engine.assembler import assemble


# ---------------------------------------------------------------------------
# Benchmark helpers
# ---------------------------------------------------------------------------

def _make_synthetic_catalog(base_catalog, target_size: int):
    """Extend the real catalog to target_size by cycling base products with new ids."""
    if len(base_catalog) >= target_size:
        return base_catalog[:target_size]
    extended = list(base_catalog)
    i = 0
    while len(extended) < target_size:
        p = base_catalog[i % len(base_catalog)]
        # Create a copy with a unique id
        p_copy = p.model_copy(update={"id": f"{p.id}_ext_{len(extended)}"})
        extended.append(p_copy)
        i += 1
    return extended


def _benchmark_spec() -> IntentSpec:
    return IntentSpec(
        source="typed",
        raw_input="My MacBook charger broke",
        goal_type="replacement",
        category="electronics",
        constraints=Constraints(
            budget_total=80.0,
            compatibility_target=CompatibilityTarget(connector="USB-C", min_wattage=96),
        ),
    )


def _pasta_spec() -> IntentSpec:
    return IntentSpec(
        source="typed",
        raw_input="Pasta dinner for 4",
        goal_type="recipe",
        category="grocery",
        attributes={"template_id": "recipe_pasta_pomodoro"},
        constraints=Constraints(budget_total=20.0, servings=4),
    )


def _time_assemble(spec: IntentSpec, catalog, templates, runs: int = 10) -> dict:
    times = []
    for _ in range(runs):
        t0 = time.perf_counter()
        assemble(spec, catalog, templates)
        times.append((time.perf_counter() - t0) * 1000)

    return {
        "mean_ms":   statistics.mean(times),
        "median_ms": statistics.median(times),
        "p95_ms":    sorted(times)[int(0.95 * len(times))],
        "min_ms":    min(times),
        "max_ms":    max(times),
        "runs":      runs,
    }


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def real_catalog():
    load_catalog.cache_clear()
    load_templates.cache_clear()
    return load_catalog(), load_templates()


CATALOG_SIZES = [100, 630, 1000, 2000]
BENCHMARK_RUNS = 20


def test_latency_scaling(real_catalog):
    """Benchmark assembly latency at 4 catalog sizes.  Always passes."""
    base_catalog, templates = real_catalog

    results: dict[int, dict] = {}
    specs = [_benchmark_spec(), _pasta_spec()]
    spec_names = ["charger", "pasta"]

    for size in CATALOG_SIZES:
        catalog = _make_synthetic_catalog(base_catalog, size)
        size_results = {}
        for spec, name in zip(specs, spec_names):
            stats = _time_assemble(spec, catalog, templates, runs=BENCHMARK_RUNS)
            size_results[name] = stats
        results[size] = size_results

    # Print table
    print("\n" + "="*75)
    print("LATENCY BENCHMARK (ms)  [deterministic core only, no LLM]")
    print("="*75)
    print(f"{'Size':>6}  {'Scenario':12}  {'Mean':>8}  {'Median':>8}  {'P95':>8}  {'Min':>7}  {'Max':>7}")
    print("-"*75)
    for size in CATALOG_SIZES:
        for name in spec_names:
            s = results[size][name]
            print(f"{size:>6}  {name:12}  {s['mean_ms']:>7.2f}ms"
                  f"  {s['median_ms']:>7.2f}ms  {s['p95_ms']:>7.2f}ms"
                  f"  {s['min_ms']:>6.2f}ms  {s['max_ms']:>6.2f}ms")
    print("="*75)

    # Generate report
    lines = [
        "# Latency Benchmark Report",
        "",
        "Benchmarks the **deterministic** retrieval/scoring/assembly pipeline only.",
        "Excludes: Nova calls, Titan embedding calls, network latency.",
        "",
        f"Runs per scenario per catalog size: {BENCHMARK_RUNS}",
        "",
        "## Results",
        "",
        "| Catalog Size | Scenario | Mean (ms) | Median (ms) | P95 (ms) |",
        "|---|---|---|---|---|",
    ]
    for size in CATALOG_SIZES:
        for name in spec_names:
            s = results[size][name]
            lines.append(
                f"| {size} | {name} | {s['mean_ms']:.2f} | "
                f"{s['median_ms']:.2f} | {s['p95_ms']:.2f} |"
            )

    lines += [
        "",
        "## Scaling Summary",
        "",
        "The deterministic core is O(n) in catalog size where n = number of products.",
        "Hard filters eliminate most products in Filter 1 (category mismatch),",
        "so effective work is proportional to products within the target category.",
        "",
    ]

    # Scaling check
    charger_100  = results[100]["charger"]["mean_ms"]
    charger_2000 = results[2000]["charger"]["mean_ms"]
    factor = charger_2000 / max(charger_100, 0.001)
    lines.append(
        f"- Charger scenario: {charger_100:.2f}ms at 100 products → "
        f"{charger_2000:.2f}ms at 2000 products ({factor:.1f}x scaling factor)"
    )
    lines.append(
        "- Expected: near-linear scaling with catalog size for category scan."
    )

    Path("reports/latency_report.md").write_text("\n".join(lines), encoding="utf-8")

    # Assertion: p95 must stay under 500ms even at 2000 products
    for size in CATALOG_SIZES:
        for name in spec_names:
            p95 = results[size][name]["p95_ms"]
            assert p95 < 500, (
                f"p95 latency {p95:.1f}ms exceeded 500ms at catalog_size={size}, "
                f"scenario={name}"
            )
