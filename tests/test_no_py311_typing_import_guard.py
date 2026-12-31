"""Guard: do not import a Python 3.11+ name from ``typing``.

``requires-python`` is ``>=3.10``, and CI runs the suite on 3.10. Names like
``Self`` were added to ``typing`` only in 3.11 (``override`` in 3.12), so
``from typing import Self`` raises ``ImportError`` on 3.10 and takes the whole
import chain down with it. The fix is always to import the name from
``typing_extensions`` instead.

One such import turns every test red at collection on 3.10. This guard reads
source as text. A flagged line is fixed, not suppressed.
"""

import re
from pathlib import Path

import pytest

from cheshire_source_text import CodeLine, code_lines, code_lines_of, python_files

REPO_ROOT = Path(__file__).parent.parent
_SELF = Path(__file__).name

# Names that `typing` gained after 3.10, so importing them from `typing` breaks
# on the 3.10 floor. Import each from `typing_extensions` instead.
_PY311_PLUS_TYPING_NAMES = frozenset({
    "Self", "Never", "Required", "NotRequired", "LiteralString", "Unpack",
    "TypeVarTuple", "assert_never", "assert_type", "reveal_type",
    "dataclass_transform", "get_overloads", "clear_overloads",
    "override", "TypeAliasType",
})

_FROM_TYPING = re.compile(r"^from\s+typing\s+import\s+(.+)$")


def _imported_typing_names(names_part: str) -> list[str]:
    """The bare names in a ``from typing import ...`` clause, aliases stripped.

    `code_lines` has already joined any parenthesized continuation onto one
    logical line, so a multi-line import arrives here as a single string.
    """
    stripped = names_part.strip().lstrip("(").rstrip(")")
    names = []
    for piece in stripped.split(","):
        token = piece.strip().split(" as ")[0].strip()
        if token:
            names.append(token)
    return names


def _violations_in_lines(lines: list[CodeLine], label: str) -> list[str]:
    found: list[str] = []
    for line in lines:
        match = _FROM_TYPING.match(line.text)
        if not match:
            continue
        banned = sorted(set(_imported_typing_names(match.group(1))) & _PY311_PLUS_TYPING_NAMES)
        if banned:
            found.append(
                f"{label}:{line.lineno}: `from typing import {', '.join(banned)}` "
                f"breaks on Python 3.10; import from typing_extensions instead"
            )
    return found


def _violations_in_source(source: str) -> list[str]:
    return _violations_in_lines(code_lines(source), "<snippet>")


def _violations(path: Path) -> list[str]:
    return _violations_in_lines(code_lines_of(path), str(path.relative_to(REPO_ROOT)))


def _scanned_files() -> list[Path]:
    """Every Python file in the repo: src and tests both import on the 3.10 runner."""
    return [path for path in python_files(REPO_ROOT) if path.name != _SELF]


@pytest.mark.parametrize(
    "snippet",
    [
        "from typing import Self",
        "from typing import Literal, Self",
        "from typing import (\n    Literal,\n    Self,\n)\n",
        "from typing import Self as _Self",
        "from typing import Never",
        "from typing import override",
    ],
    ids=["self", "self-with-literal", "self-multiline", "self-aliased", "never", "override"],
)
def test_guard_flags_a_py311_typing_import(snippet: str) -> None:
    """Positive control: the real scan passes vacuously once the tree is clean,
    so a silently broken scanner would never be caught by it."""
    assert _violations_in_source(snippet), f"guard failed to flag: {snippet!r}"


@pytest.mark.parametrize(
    "snippet",
    [
        "from typing_extensions import Self",
        "from typing import Literal",
        "from typing import TypeAlias, ParamSpec, Concatenate",
        'def f():\n    """from typing import Self"""\n',
        "from mypkg.typing import Self",
    ],
    ids=["from-extensions", "plain-literal", "py310-names", "docstring", "other-module"],
)
def test_guard_ignores_legitimate_typing_imports(snippet: str) -> None:
    """Negative control: an over-eager scan would fail the whole suite, so the
    shapes the guard must allow are pinned here."""
    assert not _violations_in_source(snippet), f"guard false-positived on: {snippet!r}"


def test_no_py311_typing_imports_in_the_repo() -> None:
    violations: list[str] = []
    for path in _scanned_files():
        violations.extend(_violations(path))
    assert not violations, (
        "Python 3.11+ typing names imported from typing (import from typing_extensions instead):\n"
        + "\n".join(violations)
    )
