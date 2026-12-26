"""The core domain stays free of frameworks, storage and platform code."""

import ast
import sys
from pathlib import Path

import habitboard.core

ALLOWED_STDLIB = sys.stdlib_module_names - {"sqlite3", "subprocess", "socket"}


def imported_modules(source: str) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module)
    return modules


def is_allowed(module: str) -> bool:
    return module.startswith("habitboard.core") or module.split(".")[0] in ALLOWED_STDLIB


def test_core_imports_only_core_and_stdlib() -> None:
    files = list(Path(habitboard.core.__file__).parent.rglob("*.py"))
    assert files

    for file in files:
        bad = {m for m in imported_modules(file.read_text("utf-8")) if not is_allowed(m)}
        assert not bad, f"{file.name} imports {sorted(bad)}"


def test_disallowed_imports_are_detected() -> None:
    found = imported_modules("import fastapi\nfrom habitboard.storage import db\nimport datetime")

    assert {m for m in found if not is_allowed(m)} == {"fastapi", "habitboard.storage"}
