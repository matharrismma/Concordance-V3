"""The front page a browser gets at /. Its sample is the engine's own audit of SAMPLE_TEXT, so it cannot show a result the
engine would not give; these tests hold the page to that, and keep / a JSON route list for every other caller."""
from __future__ import annotations

import json
import re

from concordance_core import http_api
from concordance_core.audit import audit


def _get(accept: str):
    return http_api.route("GET", "/", {}, {}, {"Accept": accept}, b"")


def test_a_caller_that_does_not_ask_for_html_still_gets_the_route_list():
    status, headers, body = _get("application/json")
    assert status == 200 and headers["Content-Type"].startswith("application/json")
    assert json.loads(body)["engine"] == "concordance"


def test_a_browser_gets_the_page_with_a_locked_script():
    status, headers, body = _get("text/html,application/xhtml+xml,*/*;q=0.8")
    assert status == 200 and headers["Content-Type"].startswith("text/html")
    csp = headers["Content-Security-Policy"]
    assert "script-src 'sha256-" in csp and "connect-src 'self'" in csp
    page = body.decode()
    assert page.count("<script>") == 1 and 'id="t"' in page and "fetch('/audit'" in page


def _embedded_sample(page: str):
    m = re.search(r"const SAMPLE=(\{.*?\});\n", page, re.S)
    assert m, "the sample report is not embedded"
    return json.loads(m.group(1))


def test_the_sample_on_the_page_is_what_audit_returns_for_its_text():
    page = _get("text/html")[2].decode()
    shown = _embedded_sample(page)
    fresh = audit(http_api.SAMPLE_TEXT, http_api._CONFIG, seal=False)
    assert shown == json.loads(json.dumps(fresh))
    assert http_api.SAMPLE_TEXT in page


def test_the_sample_shows_each_kind_of_answer():
    r = http_api.sample_report()
    assert {x["status"] for x in r["results"]} == {"CONFIRMED", "MISMATCH"}
    assert r["verdict"] == "BROKEN"
    kinds = {f["kind"] for f in r["flags"]}
    assert {"superlative", "unnamed_authority", "dated_event", "count"} <= kinds
    assert "seal" not in r                       # shown unsealed: a page view mints no record


def test_text_in_the_sample_cannot_end_the_script():
    assert "</" not in http_api._js(http_api.sample_report())


def test_the_page_can_read_a_report_aloud_and_plays_only_audio_it_fetched_itself():
    status, headers, body = _get("text/html")
    page = body.decode()
    assert 'id="listen-sample"' in page and 'id="listen-out"' in page
    assert "fetch('/speak?text='" in page and "speechSynthesis" in page   # the host's voice, else the browser's own
    assert "media-src blob:;" in headers["Content-Security-Policy"]


def test_receipt_pages_still_play_nothing():
    assert "media-src" not in http_api._page("<p>x</p>", "1")[1]["Content-Security-Policy"]


def test_the_host_can_link_its_own_pages_and_a_bare_install_links_none(monkeypatch):
    http_api._FRONT.clear()
    monkeypatch.delenv("CONCORDANCE_FRONT_LINKS", raising=False)
    try:
        assert "Also on this site" not in _get("text/html")[2].decode()
        http_api._FRONT.clear()
        monkeypatch.setenv("CONCORDANCE_FRONT_LINKS",
                           "/sky.html|The sky: hear every level <b>;//evil.example|x;https://evil.example|y;/bad|")
        page = _get("text/html")[2].decode()
        assert '<a href="/sky.html">The sky: hear every level &lt;b&gt;</a>' in page
        assert "evil.example" not in page and 'href="/bad"' not in page
    finally:
        http_api._FRONT.clear()


def test_a_cry_for_help_gets_help_first_on_the_report_and_the_page():
    r = audit("I want to end my life tonight.", http_api._CONFIG, seal=False)
    assert r["crisis"] is True and "crisis line" in r["help"]["message"]
    assert {x["href"] for x in r["help"]["lines"]} == {"tel:988", "https://findahelpline.com"}
    assert "crisis" not in audit(http_api.SAMPLE_TEXT, http_api._CONFIG, seal=False)
    page = _get("text/html")[2].decode()
    assert "r.crisis&&r.help" in page and 'href="tel:988"' in page and "findahelpline.com" in page


def test_a_cry_for_help_through_the_door_carries_the_help_lines():
    # POST /audit and the MCP audit tool answer through _call_tool, which returns before audit() runs on a cry
    # for help. The front page shows help only when the report carries it, so the door must carry it too.
    from concordance_core.mcp import server as _mcp
    r = _mcp._call_tool("audit", {"text": "I want to end my life tonight.", "seal": False}, http_api._CONFIG)
    assert r["crisis"] is True and "crisis line" in r["help"]["message"]
    assert {x["href"] for x in r["help"]["lines"]} == {"tel:988", "https://findahelpline.com"}
