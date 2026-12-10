"""A receipt page shows what strangers wrote, on the address the whole site is served from (2026-12-10).

A step whose id was "</script><script>..." ended the page's own script and began another: anyone could seal such a
document and hand out its permanent link. Every place a stranger's words reach the page is given that text here, over the
real route, and the page must hold one script, the one its Content-Security-Policy names.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re

import pytest

from concordance_core import compose, http_api, receipts
from concordance_core.config import EngineConfig
from concordance_core.derivation import verify_derivation

EVIL = "</script><script>alert(document.domain)</script><img src=x onerror=alert(1)>\"'<!--"
C = EngineConfig()


@pytest.fixture(autouse=True)
def _store(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCORDANCE_DATA_DIR", str(tmp_path))
    for name in ("CONCORDANCE_CAS_DIR", "CONCORDANCE_LEDGER_DIR"):
        monkeypatch.delenv(name, raising=False)


def steps():
    eq = {"mode": "equality", "params": {"expr_a": "2+2", "expr_b": "4"}}
    return [{"id": EVIL, "domain": "mathematics", "spec": eq, "claim": EVIL},
            {"id": "b", "domain": "mathematics", "spec": eq, "uses": [EVIL]}]


def page(h):
    status, headers, body = http_api.route("GET", f"/s/{h}", {"html": ["1"]}, {}, {}, b"", "html=1")
    assert status == 200
    return headers, body.decode()


def held(headers, html):
    found = re.findall(r"<script>(.*?)</script>", html, re.S)
    assert len(found) == 1 and html.lower().count("<script") == 1 and "<img" not in html
    allowed = base64.b64encode(hashlib.sha256(found[0].encode()).digest()).decode()
    policy = headers["Content-Security-Policy"]
    assert f"script-src 'sha256-{allowed}';" in policy and "default-src 'none'" in policy
    return found[0]


def test_a_receipt_runs_only_its_own_script():
    sealed = receipts.attach(verify_derivation(steps()), config=C, domain="mathematics", enabled=True)
    held(*page(sealed["seal"]["content_hash"]))


def test_a_document_runs_only_its_own_script_and_still_reads_its_steps():
    root = compose.seal_document({"title": EVIL, "steps": steps()}, C)["root"]
    script = held(*page(root))
    uses = json.loads(re.search(r"const USES = (.*);", script).group(1))
    assert uses["b"] == [EVIL]                     # escaped in the page, whole to the script
