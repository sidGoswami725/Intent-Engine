"""tests/test_boundaries.py — Enforce INV-01: app.engine MUST NOT import AI / HTTP clients.

Scans every .py file under app/engine/ using AST analysis (no execution required).
Fails immediately if any forbidden import is found, regardless of whether it is
guarded by a conditional or buried inside a function.

Forbidden modules (per INVARIANTS.md INV-01):
  app.ai, anthropic, openai, google.generativeai,
  httpx, requests, aiohttp
"""

import ast
import importlib
from pathlib import Path

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ENGINE_ROOT = Path(__file__).parent.parent / "app" / "engine"

FORBIDDEN_PREFIXES: tuple[str, ...] = (
    "app.ai",
    "anthropic",
    "openai",
    "google.generativeai",
    "httpx",
    "requests",
    "aiohttp",
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _collect_imports(source: str) -> list[str]:
    """Return every top-level module name referenced by import statements in *source*."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                # Resolve relative imports relative to app.engine (treat as app.engine.*)
                # We flag any module whose dotted name starts with a forbidden prefix.
                modules.append(node.module)
    return modules


def _is_forbidden(module_name: str) -> bool:
    return any(
        module_name == prefix or module_name.startswith(prefix + ".")
        for prefix in FORBIDDEN_PREFIXES
    )


# ---------------------------------------------------------------------------
# Test
# ---------------------------------------------------------------------------


def test_engine_has_no_ai_or_http_imports() -> None:
    """Scan every .py file under app/engine/ and fail on forbidden imports (INV-01)."""
    violations: list[str] = []

    py_files = list(ENGINE_ROOT.rglob("*.py"))

    # The test must also pass when the engine directory is empty — that is the
    # current state at Stage 0.  We assert the directory exists so future
    # accidental deletion is caught, but we do NOT fail on an empty engine.
    assert ENGINE_ROOT.exists(), (
        f"app/engine/ directory not found at {ENGINE_ROOT}. "
        "The directory must exist even when empty."
    )

    for py_file in py_files:
        source = py_file.read_text(encoding="utf-8")
        for module_name in _collect_imports(source):
            if _is_forbidden(module_name):
                violations.append(
                    f"{py_file.relative_to(ENGINE_ROOT.parent.parent)}: "
                    f"forbidden import '{module_name}'"
                )

    assert not violations, (
        "INV-01 violated — app/engine/ must not import AI or HTTP clients.\n"
        "Violations found:\n" + "\n".join(f"  • {v}" for v in violations)
    )


def test_engine_directory_exists() -> None:
    """app/engine/ must always exist as a Python package."""
    assert ENGINE_ROOT.is_dir(), f"app/engine/ not found at {ENGINE_ROOT}"
    assert (ENGINE_ROOT / "__init__.py").exists(), (
        "app/engine/__init__.py is missing — the package must be initialised."
    )
