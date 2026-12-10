"""What every test in V3's suite runs under.

1. Caller code runs. The computer_science verifier executes submitted code; production refuses unless
   CONCORDANCE_ALLOW_CODE_EXEC=1 (verifiers/computer_science.py:141-155). The suite runs only its own
   fixtures, so it opts in; tests/test_review_fixes.py::test_computer_science_refuses_code_exec_by_default
   clears the variable and proves the refusal still holds.

2. The memo is off (CONCORDANCE_MEMO=0). Tests measure verifiers; a verdict served from the bucket
   (bucket.py) would hide a regression. tests/test_bucket.py turns it on for itself.

3. No test writes the checkout's stores. With no variable naming a store, the CAS (cas.py:27-34, which
   also holds the memo bucket, the attest and spec sidecars), the ledger (ledger.py:33-40) and the activity
   log (telemetry.py:20-22) fall back to a path relative to the working directory, data/..., which is the
   checkout's own store, and on the box the live one. A subset run that sealed wrote there; a full run
   was spared only because tests/test_claim_grammar.py:8 sets CONCORDANCE_DATA_DIR at import. So:
     * that bare fallback, and only it, is redirected to a temporary directory for the session;
     * a store that still resolves inside the checkout's data/ (a test that points CONCORDANCE_DATA_DIR
       at the real data to read reference files, as tests/test_benchmark.py and test_domain_goldens.py do)
       is a hard test failure;
     * any write into the checkout's data/ by any route is a hard test failure (an audit hook): an
       explicit base_dir or ledger_dir, verifiers/spec.py:364-377 (verifier_specs.jsonl), and
       verifiers/riemann_accel.py:49-55 (its compiled cache, under CONCORDANCE_DATA_DIR/cache when set).
       A path given with a dir_fd is judged against that descriptor's directory, never the cwd (see
       _judged_path, and its limit where the directory cannot be named).
   The failure is pytest's Failed, a BaseException, so no `except Exception` or `except OSError` in the
   code under test can swallow it. No variable is set: CONCORDANCE_CAS_DIR and CONCORDANCE_LEDGER_DIR
   outrank CONCORDANCE_DATA_DIR, so setting them here would override every test's own isolation, and an
   empty CONCORDANCE_DATA_DIR would hide the tracked reference data verifiers read through it
   (number_theory, statistics, pressure_fighting, spec, thesaurus). tests/test_no_test_writes_the_stores.py
   pins all of this.

4. The clock ticks. Every read of the one clock (src/concordance_core/clock.py) is one second after the last, from a
   fixed start, and never the host's. A reply that gives a judgement says when it was given (`judged_at`), so
   two replies to one call differ there. Under the host's clock a test that compared two such replies whole
   passed when both fell inside one second and failed when a second ticked between them:
   tests/test_parse_route.py did, in one test of a full run on 2026-12-04. Under this clock such a test fails
   every time. A test that needs a set instant puts its own reading in clock._read (monkeypatch).
   tests/test_the_time_is_stated.py pins that the reading replaced here is the host's own, and that this rule
   is in force.

5. The heavy libraries are loaded before the first test. Used as a library, a read runs on a thread the engine
   waits on for its window (derivation._VERIFY_TIMEOUT_S, 8 seconds) and then reads SYSTEM_ERROR, and the first
   read that needs sympy, numpy or scipy paid their import inside that window. On 2026-12-05 the first
   mathematics read of tests/test_stated_window.py read red once, right after a long run, and passed in ten
   runs after (the timeout is inferred: the run's output was not kept). The server pays these imports at boot,
   outside any window (cells preload them, derivation.warm()); the suite now does the same, once, here.
"""
from __future__ import annotations

import itertools
import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

os.environ["CONCORDANCE_ALLOW_CODE_EXEC"] = "1"
os.environ["CONCORDANCE_MEMO"] = "0"


# ── 3. no test writes the checkout's stores ──────────────────────────────────────────────────────────
STORE_TMP = Path(tempfile.mkdtemp(prefix="v3-test-stores-"))   # where the bare fallback goes this session
_DATA_PREFIXES = tuple(sorted({os.path.normcase(os.path.abspath(str(DATA))),
                               os.path.normcase(os.path.realpath(str(DATA)))}))


def in_checkout_data(path) -> bool:
    """True when `path` is the checkout's data/ or lies inside it (symlinks resolved)."""
    for p in (os.path.abspath(path), os.path.realpath(path)):
        q = os.path.normcase(p)
        if any(q == d or q.startswith(d + os.sep) for d in _DATA_PREFIXES):
            return True
    return False


def _refuse(what: str, path) -> None:
    pytest.fail(f"{what} inside the checkout's data/ ({path}): a test must keep its stores in a temporary "
                "directory (CONCORDANCE_DATA_DIR, CONCORDANCE_CAS_DIR or CONCORDANCE_LEDGER_DIR, or tmp_path)")


def _guard_resolver(module, attr: str, bare: Path, what: str) -> None:
    resolve = getattr(module, attr)

    def guarded() -> Path:
        p = resolve()
        if p == bare:                         # no variable named it: the cwd-relative fallback
            p = STORE_TMP / bare.relative_to("data")
        if in_checkout_data(p):
            _refuse(f"a test resolved {what}", p)
        return p

    guarded.__wrapped__ = resolve
    guarded.__doc__ = f"{resolve.__doc__ or ''} (guarded by tests/conftest.py)"
    setattr(module, attr, guarded)


_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC


def _paths_written(event: str, args) -> tuple:
    """(path, dir_fd) for each path an audited operation would create, change or remove; () for anything
    else. dir_fd is the descriptor a relative path is resolved against (the event's -1 or None: the cwd).
    Event arguments, as CPython raises them: os.mkdir (path, mode, dir_fd); os.remove and os.rmdir (path,
    dir_fd); os.rename, which os.replace raises too (src, dst, src_dir_fd, dst_dir_fd); shutil.rmtree (path,
    dir_fd); open (path, mode, flags), which carries no dir_fd even when os.open was given one."""
    a = tuple(args) + (None,) * 4
    if event == "open":
        path, mode, flags = a[0], a[1], a[2]
        writes = (any(c in mode for c in "wax+") if isinstance(mode, str)
                  else bool(isinstance(flags, int) and flags & _WRITE_FLAGS))
        return ((path, None),) if writes else ()
    if event == "os.mkdir":
        return ((a[0], a[2]),)
    if event in ("os.remove", "os.rmdir", "shutil.rmtree"):
        return ((a[0], a[1]),)
    if event == "os.truncate":
        return ((a[0], None),)
    if event == "os.rename":
        return ((a[0], a[2]), (a[1], a[3]))
    if event in ("shutil.copyfile", "shutil.copytree", "shutil.move"):
        return ((a[1], None),)
    return ()


def _fd_dir(fd: int):
    """The directory an open descriptor refers to, or None where this platform cannot say. Linux names it
    in /proc/self/fd; Windows supports no dir_fd, so it never gets here."""
    try:
        return os.readlink(f"/proc/self/fd/{fd}")
    except (OSError, ValueError):
        return None


def _judged_path(path, dir_fd):
    """The path an operation names, as the OS resolves it: against dir_fd when one was given (shutil.rmtree
    on Linux removes `data` as os.rmdir('data', dir_fd=<its parent>), which the cwd must not decide), else
    against the cwd. None when it cannot be known: a relative path through a descriptor whose directory
    this platform cannot name. Such a write is not judged (it would otherwise refuse every fd-based
    rmtree), so on a platform without /proc a write through a dir_fd into data/ escapes this hook."""
    if not isinstance(path, (str, bytes, os.PathLike)):
        return None                                   # a descriptor (os.truncate(fd)): no path to judge
    p = os.fsdecode(path)
    if not isinstance(dir_fd, int) or dir_fd < 0 or os.path.isabs(p):
        return p
    base = _fd_dir(dir_fd)
    return None if base is None else os.path.join(base, p)


def _refuse_writes_into_checkout_data(event: str, args) -> None:
    for path, dir_fd in _paths_written(event, args):
        p = _judged_path(path, dir_fd)
        if p is not None and ("data" in p or not os.path.isabs(p)):   # cheap first: names data/, or relative
            if in_checkout_data(p):
                _refuse(f"a test tried to write ({event})", p)


def _install_store_guards() -> None:
    src = str(ROOT / "src")
    if src not in sys.path:
        sys.path.insert(0, src)
    from concordance_core import cas, ledger, telemetry
    _guard_resolver(cas, "_cas_dir", Path("data") / "cas", "the CAS store")
    _guard_resolver(ledger, "_default_ledger_dir", Path("data") / "ledger", "the ledger")
    _guard_resolver(telemetry, "_path", Path("data") / "activity.jsonl", "the activity log")
    sys.addaudithook(_refuse_writes_into_checkout_data)


_install_store_guards()


# ── 4. the clock ticks ────────────────────────────────────────────────────────────────
TICKS_FROM = 1796411251                # 2026-12-04T19:07:31Z
HOST_CLOCK = None                      # what clock.py reads outside the suite, kept so a test can say what it is


def _install_ticking_clock() -> None:
    global HOST_CLOCK
    from concordance_core import clock
    HOST_CLOCK = clock._read
    ticks = itertools.count(TICKS_FROM)
    clock._read = lambda: float(next(ticks))


_install_ticking_clock()


# ── 5. the heavy libraries are loaded before the first test ─────────────────────────────────────────────
HEAVY_BEFORE_ANY_TEST: tuple = ()     # the heavy libraries loaded when this file was done, before any test


def _warm_heavy_libraries() -> None:
    global HEAVY_BEFORE_ANY_TEST
    from concordance_core import derivation
    derivation.warm()
    HEAVY_BEFORE_ANY_TEST = tuple(lib for lib in derivation._HEAVY_LIBS if lib in sys.modules)


_warm_heavy_libraries()


def pytest_unconfigure(config):
    shutil.rmtree(STORE_TMP, ignore_errors=True)
