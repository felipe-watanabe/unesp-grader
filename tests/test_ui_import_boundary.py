"""UI-09: the Streamlit layer must not import any backend package.

The checks are static: every module under ``src/ui/`` is parsed with ``ast``
and never imported, so ``app.py`` is not executed by the test suite.
"""

from __future__ import annotations

import ast
from pathlib import Path

UI_DIR = Path(__file__).resolve().parents[1] / "src" / "ui"

EXPECTED_MODULES = {"__init__.py", "app.py", "api_client.py", "models.py"}
BACKEND_PACKAGES = {"core", "gateway", "vision", "pipeline", "db", "export"}
SERVICE_PACKAGES = {"api", "cli"}


def _ui_files() -> list[Path]:
    return sorted(UI_DIR.rglob("*.py"))


def _imported_modules(path: Path) -> set[str]:
    """Collect every module named by an ``import`` or ``from ... import``."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.module is None:
                continue
            modules.add(node.module)
            modules.update(f"{node.module}.{alias.name}" for alias in node.names)
    return modules


def _violations(packages: set[str]) -> list[str]:
    """Return every ``src/<package>`` import found under ``src/ui/``."""
    violations: list[str] = []
    for path in _ui_files():
        for module in _imported_modules(path):
            parts = module.split(".")
            if len(parts) >= 2 and parts[0] == "src" and parts[1] in packages:
                violations.append(f"{path.relative_to(UI_DIR)} -> {module}")
    return violations


def test_expected_ui_modules_exist() -> None:
    """UI-09: the four expected modules are present under ``src/ui/``."""
    present = {path.name for path in _ui_files()}

    assert EXPECTED_MODULES <= present


def test_ui_never_imports_backend_packages() -> None:
    """UI-09: no module imports core, gateway, vision, pipeline, db, or export."""
    assert _violations(BACKEND_PACKAGES) == []


def test_ui_never_imports_api_or_cli_packages() -> None:
    """UI-09: no module imports ``src.api`` or ``src.cli`` either."""
    assert _violations(SERVICE_PACKAGES) == []
