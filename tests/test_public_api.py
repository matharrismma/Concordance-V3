"""The public contract, pinned — the semver tripwire (docs/VERSIONING.md).

Concordance versions three surfaces together: the Python library (concordance_core.__version__), the
MCP tool set, and the receipt format (concordance-receipt/<version>). This test states each one so
a change cannot land silently: renaming, removing, or adding a tool, changing the receipt spec id,
or bumping the library version forces an edit here — which is the moment to choose the version bump
and write the CHANGELOG entry. It is a cheap, deterministic gate, not a behaviour test.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import concordance_core  # noqa: E402
from concordance_core import transparency  # noqa: E402
from concordance_core.mcp.server import list_tools  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# The agent surface. Order is not contractual; the SET is. Changing it is a breaking change.
PUBLIC_TOOLS = frozenset({
    "verify", "discern", "find_verifier", "seal_fetch",
    "audit", "scribe", "capabilities", "ledger_verify",
})


def test_mcp_tool_set_is_exactly_the_published_set():
    names = {t["name"] for t in list_tools()}
    assert names == PUBLIC_TOOLS, (
        "the MCP tool set changed — a breaking change to the agent surface. Bump the version "
        "(docs/VERSIONING.md), add a CHANGELOG entry, then update PUBLIC_TOOLS here.")


def test_every_tool_declares_an_input_schema():
    for t in list_tools():
        assert t.get("name") and isinstance(t.get("inputSchema"), dict), t.get("name")


def test_receipt_spec_version_is_pinned():
    # The receipt format is its own versioned contract; verify_receipt.py and the golden pin its shape.
    assert transparency.SPEC_VERSION == "concordance-receipt/3.1"


def test_library_version_is_semver_and_has_a_changelog_entry():
    v = concordance_core.__version__
    assert re.match(r"^\d+\.\d+\.\d+([ab]\d+)?$", v), f"not a semver: {v!r}"
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert v in changelog, f"version {v} has no CHANGELOG.md entry — changelog discipline"


def test_public_library_exports_are_stable():
    assert set(concordance_core.__all__) >= {"EngineConfig", "SURFACES", "__version__"}


def test_the_core_runs_in_a_process_that_holds_another_package_called_concordance(tmp_path):
    """concordance-2 imports its own engine as `concordance`, and calls this one beside it. Nothing here may reach for
    that name: the stand-in raises when anything in it is asked for."""
    other = tmp_path / "concordance"
    other.mkdir()
    (other / "__init__.py").write_text("def __getattr__(name):\n    raise RuntimeError('reached for concordance.' + name)\n",
                                       encoding="utf-8")
    code = ("import sys, importlib, pkgutil; sys.path[:0] = sys.argv[1:3]\n"
            "import concordance\n"
            "import concordance_core as core\n"
            "for m in pkgutil.walk_packages(core.__path__, 'concordance_core.'):\n"
            "    if not m.name.endswith('__main__'): importlib.import_module(m.name)\n"
            "from concordance_core.config import EngineConfig\n"
            "from concordance_core.mcp.server import _call_tool\n"
            "r = _call_tool('verify', {'claim': '1234 + 4321 = 5555', 'seal': False}, EngineConfig())\n"
            "assert r['verdict'] == 'HOLDS', r\n"
            "print(sorted(m for m in sys.modules if m.partition('.')[0] == 'concordance'))")
    done = subprocess.run([sys.executable, "-c", code, str(ROOT / "src"), str(tmp_path)], capture_output=True, text=True,
                          encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "['concordance']", done.stdout
