"""The heavy libraries are loaded before the first test (tests/conftest.py, its docstring, part 5).

Used as a library, a read runs on a thread the engine waits on for 8 seconds; the first read that needed sympy, numpy
or scipy paid their import inside that window. conftest.py now loads them once, before any test, as the server does
at boot. By the time this file runs other tests have imported them anyway, so what is pinned is what conftest.py
recorded as loaded when it was done: every heavy library this machine can import.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from concordance_core import derivation

ROOT = Path(__file__).resolve().parent.parent


def _conftest():
    """tests/conftest.py as pytest loaded it (importing it again would install a second hook)."""
    want = (ROOT / "tests" / "conftest.py").resolve()
    for m in list(sys.modules.values()):
        f = getattr(m, "__file__", None)
        if f and Path(f).resolve() == want:
            return m
    pytest.fail("tests/conftest.py is not loaded in this process")


def _importable(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def test_every_heavy_library_this_machine_has_was_loaded_before_any_test():
    have = tuple(lib for lib in derivation._HEAVY_LIBS if _importable(lib))
    assert have, "no heavy library is installed here, so there is nothing to load first"
    assert _conftest().HEAVY_BEFORE_ANY_TEST == have


def test_sympy_is_among_them():
    """The read that met the window was a mathematics read, which needs sympy."""
    assert "sympy" in derivation._HEAVY_LIBS and "sympy" in _conftest().HEAVY_BEFORE_ANY_TEST
