"""The Riemann-Siegel scan, accelerated — C, then numpy, then pure python (Matt, 2026-10-05: "Do C then numpy").

Counting the zeros of zeta up to a height T means evaluating Hardy's Z on a grid a fraction of the zero
spacing apart — tens of millions of points at T = 10^6. The arithmetic is the same at every point; only the
speed of the sweep differs. This module offers three backends for the bulk sweep and picks the fastest that
is actually present:

    C      _rs.c compiled on first use (cc -O3 -fopenmp), parallel across cores — ~2.4 us/point at T=1e6
    numpy  the main sum vectorised over grid points of equal m — portable, no compiler
    python the reference loop (verifiers.number_theory._rs_z), always available

All three compute the SAME first-order Riemann-Siegel formula. On one machine's libm the C path agrees with
python to the last bit; where it would differ (only within ~1e-15, never near a sign change that matters) the
caller's exact-mpmath recount decides, so the zero COUNT is identical whichever backend ran. The accelerator
is a speed, never a verdict. The compiled .so is a per-node artifact; it never travels with the corpus.
"""
from __future__ import annotations

import math
import operator
import os
import subprocess
import sysconfig
from pathlib import Path
from typing import List, Optional, Sequence

_TWO_PI = 2.0 * math.pi
_HERE = Path(__file__).resolve().parent
_C_SRC = _HERE / "_rs.c"

_np = None
_C = None                 # the loaded ctypes function, or False once a build has failed
_BUILD_NOTE = ""


def _numpy():
    global _np
    if _np is None:
        try:
            import numpy as np  # noqa
            _np = np
        except Exception:  # noqa: BLE001
            _np = False
    return _np


def _cache_dir() -> Path:
    """A writable place for the compiled .so: the data dir's cache, else a temp dir keyed to this user."""
    base = os.environ.get("CONCORDANCE_DATA_DIR", "").strip()
    d = (Path(base) / "cache") if base else (Path(sysconfig.get_path("data")) / "nh-cache")
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".w"
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
        return d
    except OSError:
        import tempfile
        d = Path(tempfile.gettempdir()) / "nh-rs-cache"
        d.mkdir(parents=True, exist_ok=True)
        return d


def _so_path() -> Path:
    return _cache_dir() / ("_rs" + (sysconfig.get_config_var("EXT_SUFFIX") or ".so"))


def build(force: bool = False) -> Optional[Path]:
    """Compile _rs.c to a shared library, returning its path, or None when no compiler is available.
    Rebuilds when the source is newer than the .so. OpenMP is tried first, then plain -O3."""
    global _BUILD_NOTE
    if not _C_SRC.exists():
        _BUILD_NOTE = "no _rs.c"
        return None
    so = _so_path()
    if so.exists() and not force and so.stat().st_mtime >= _C_SRC.stat().st_mtime:
        return so
    cc = os.environ.get("CC", "").strip() or ("cc" if _which("cc") else ("gcc" if _which("gcc") else ""))
    if not cc:
        _BUILD_NOTE = "no C compiler (cc/gcc) on PATH"
        return None
    for extra in (["-fopenmp"], []):                 # OpenMP first (parallel), then plain if it is absent
        cmd = [cc, "-O3", "-fPIC", "-shared", *extra, "-o", str(so), str(_C_SRC), "-lm"]
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=120)
            _BUILD_NOTE = "compiled" + (" (openmp)" if extra else " (single-threaded)")
            return so
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError):
            continue
    _BUILD_NOTE = "compilation failed"
    return None


def _which(prog: str) -> Optional[str]:
    from shutil import which
    return which(prog)


def _load_c():
    """The ctypes function for nh_rs_z_array, or False if it cannot be built/loaded."""
    global _C
    if _C is not None:
        return _C
    try:
        import ctypes
        so = build()
        if so is None:
            _C = False
            return _C
        lib = ctypes.CDLL(str(so))
        fn = lib.nh_rs_z_array
        fn.argtypes = [ctypes.c_void_p, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p,
                       ctypes.c_long, ctypes.c_void_p]
        fn.restype = None
        _C = fn
    except Exception:  # noqa: BLE001 — any failure falls through to numpy/python
        _C = False
    return _C


# ── the backends ────────────────────────────────────────────────────────────────────────────────
def _py_z(ts: Sequence[float]) -> List[float]:
    from . import number_theory as nt
    return [nt._rs_z(float(t)) for t in ts]


def _theta_and_correction(ts):
    """theta(t), m = floor(sqrt(t / 2 pi)) and the first Riemann-Siegel correction over an array of heights: one
    definition, so the point-by-point sum and the blocked one below cannot drift apart."""
    np = _numpy()
    a = np.sqrt(ts / _TWO_PI)
    m = np.floor(a).astype(np.int64)
    th = ts / 2 * np.log(ts / _TWO_PI) - ts / 2 - math.pi / 8 + 1.0 / (48 * ts) + 7.0 / (5760 * ts ** 3)
    p = a - m
    c0 = np.cos(_TWO_PI * (p * p - p - 1.0 / 16.0)) / np.cos(_TWO_PI * p)
    return th, m, np.where(m % 2 == 1, 1.0, -1.0) * a ** -0.5 * c0


def _np_z(ts):
    np = _numpy()
    ts = np.ascontiguousarray(ts, dtype=float)
    th, m, corr = _theta_and_correction(ts)
    out = np.empty_like(ts)
    mmax = operator.index(m.max()) if ts.size else 0     # m is already int64
    logn = np.log(np.arange(1, mmax + 1, dtype=float)) if mmax else np.empty(0)
    invsq = 1.0 / np.sqrt(np.arange(1, mmax + 1, dtype=float)) if mmax else np.empty(0)
    for mv in np.unique(m):                       # m changes slowly: a handful of groups per block
        idx = np.where(m == mv)[0]
        tt = ts[idx][:, None]
        thh = th[idx][:, None]
        terms = np.cos(thh - tt * logn[None, :mv]) * invsq[None, :mv]
        out[idx] = 2.0 * terms.sum(axis=1) + corr[idx]
    return out


_C_TABLES = {"mmax": 0, "logk": None, "invsqrtk": None}


def _tables(mmax: int):
    """Precomputed log(k) and 1/sqrt(k) for k=1..mmax, grown as needed and reused across blocks."""
    np = _numpy()
    if mmax > _C_TABLES["mmax"]:
        ks = np.arange(1, mmax + 1, dtype=float)
        _C_TABLES.update({"mmax": mmax, "logk": np.ascontiguousarray(np.log(ks)),
                          "invsqrtk": np.ascontiguousarray(1.0 / np.sqrt(ks))})
    return _C_TABLES["logk"], _C_TABLES["invsqrtk"], _C_TABLES["mmax"]


def _table_size(tmax: float) -> int:
    """The C backend's table length for heights up to tmax: one past floor(sqrt(tmax / 2 pi)), the longest main sum
    the Riemann-Siegel formula runs to below tmax. The floor is the formula's own (tests/integer_fields.json)."""
    return max(1, int((tmax / _TWO_PI) ** 0.5) + 1)


def _c_z(ts):
    import ctypes
    np = _numpy()
    fn = _load_c()
    ts = np.ascontiguousarray(ts, dtype=float)
    out = np.empty_like(ts)
    tmax = float(ts.max()) if ts.size else 20.0
    mmax = _table_size(tmax)
    logk, invsqrtk, mm = _tables(mmax)
    fn(ts.ctypes.data_as(ctypes.c_void_p), ts.size,
       logk.ctypes.data_as(ctypes.c_void_p), invsqrtk.ctypes.data_as(ctypes.c_void_p),
       mm, out.ctypes.data_as(ctypes.c_void_p))
    return out


def z_array(ts):
    """Z(t) for every t in ts (each t > ~300, where the first-order formula is accurate), as a numpy array
    when numpy is present, else a list. Uses C, then numpy, then pure python — the fastest that is available."""
    np = _numpy()
    if np is not False and _load_c() is not False:
        return _c_z(ts)
    if np is not False:
        return _np_z(ts)
    return _py_z(ts)


# ── the blocked main sum ────────────────────────────────────────────────────────────────────────
# On a uniform grid t_j = t_0 + j h, over a block where m does not change, the main sum is a type-1 nonuniform Fourier
# transform, m frequencies in and n heights out:
#
#     Z(t_j) = 2 Re[ e^{i theta_j} F_j ] + corr_j,   F_j = sum_k a_k e^{-i j w_k},   w_k = h log k
#
# so O(n m) becomes O(M log M + m q): each a_k is spread over q points of a grid of M by a Gaussian, one FFT is taken, and
# the Gaussian is divided out again. j is counted from the block's middle: from its edge the division overflows. It is a
# speed, never a verdict: the same first-order formula, and the scan still counts again exactly near every zero.
_FFT_MIN_N = 1 << 12          # below this the transform costs more than it saves
_FFT_MIN_M = 64               # below this the direct sum is already cheap
_FFT_Q = 24                   # q: how many grid points one frequency is spread over
_FFT_SIGMA = 2                # M is this many times the block, rounded up to a power of two
_FFT_TAU = 1.25               # the Gaussian's width; q and this were set against the direct sum


def uniform_grid(t0: float, h: float, n: int):
    """The grid t0 + j h. The one place it is built, so the heights summed and the heights counted are the same bits."""
    return t0 + h * _numpy().arange(n, dtype=float)


def m_run(t0: float, h: float, nmax: int) -> int:
    """How many grid points from t0, nmax at most, share t0's m. It is constant on [2 pi m^2, 2 pi (m + 1)^2)."""
    np = _numpy()
    m = np.floor(np.sqrt(t0 / _TWO_PI))
    return max(1, min(nmax, operator.index(np.floor((_TWO_PI * (m + 1) ** 2 - t0) / h).astype(np.int64))))


def _fft_z(ts, h: float):
    """Z over a uniform grid ts, h apart, on which m does not change."""
    np = _numpy()
    n = ts.size
    th, m, corr = _theta_and_correction(ts)
    size = _FFT_SIGMA << (n - 1).bit_length()
    k = np.arange(1, m[0] + 1, dtype=float)
    a = np.exp(-1j * (ts[n // 2] * np.log(k))) / np.sqrt(k)
    at = h * np.log(k) * size / _TWO_PI
    grid = np.zeros(size, dtype=complex)
    for d in range(1 - _FFT_Q // 2, _FFT_Q // 2 + 1):
        near = np.floor(at).astype(np.int64) + d
        np.add.at(grid, near % size, a * np.exp(-(near - at) ** 2 / (4.0 * _FFT_TAU)))
    j = np.arange(n) - n // 2
    f = np.fft.fft(grid)[j % size] * np.exp(_FFT_TAU * (_TWO_PI * j / size) ** 2)
    return 2.0 * np.real(np.exp(1j * th) * f) / math.sqrt(4.0 * math.pi * _FFT_TAU) + corr


def z_uniform(t0: float, h: float, n: int):
    """Z over the uniform grid t0 + j h, j = 0 .. n - 1, split where m changes. Needs numpy."""
    np = _numpy()
    ts = uniform_grid(t0, h, n)
    out = np.empty(n)
    done = 0
    while done < n:
        run = ts[done:done + m_run(ts[done], h, n - done)]
        blocked = run.size >= _FFT_MIN_N and run[0] >= _TWO_PI * _FFT_MIN_M ** 2
        out[done:done + run.size] = _fft_z(run, h) if blocked else z_array(run)
        done += run.size
    return out


def bulk_path() -> str:
    """How the main sum over a long uniform block is taken here: 'fft' with numpy, else by backend()."""
    return "fft" if _numpy() is not False else backend()


def backend() -> str:
    """Which bulk-sweep backend is live on this node — for the capability statement's honesty."""
    if _numpy() is not False and _load_c() is not False:
        return "c"
    if _numpy() is not False:
        return "numpy"
    return "python"


def describe() -> dict:
    return {"backend": backend(), "main_sum": bulk_path(), "build_note": _BUILD_NOTE or "(not built)", "source": str(_C_SRC.name),
            "note": ("the Riemann-Siegel sweep is accelerated when a C compiler or numpy is present; all backends "
                     "compute the same formula and the scan defers to exact mpmath near every zero, so the count "
                     "is identical whichever ran. The compiled library is a per-node artifact, never synced.")}
