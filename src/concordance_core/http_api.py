"""The HTTP API — stdlib only. Same calls as the MCP tools, as routes.

    POST /verify        {steps|mode,params|claim} [?seal=0]   -> verdict, trail, seal
    POST /discern       {text}                                 -> proposal
    POST /audit         {text} [?seal=0]                       -> coverage report
    POST /scribe        {drafts, packets, claim_ids}           -> pass report
    GET  /s/<hash>      the sealed record (JSON); GET /s/<hash>?html=1 a human page
    GET  /              this list as JSON; a browser (Accept: text/html) gets the front page: paste text, get the report
    GET  /schema/<domain>, GET /find?q=..., GET /capabilities, GET /ledger/verify, GET /health
    GET  /seal?hash=<hash>, GET /seals?limit=N        v2-compatible aliases used by the .org app
    POST|GET|DELETE /mcp   Streamable-HTTP MCP transport
    POST /notary        {store, seq, head, at, sig}             -> a receipt signed by the issuer key (docs/NOTARY.md)
    GET  /notary/key, GET /notary/stores/<store>, /notary/stores/<store>/<seq>, ?after=<n>&limit=<1..500>
"""
from __future__ import annotations

import base64
import hashlib
import http.client
import json
import os
import re
import socket
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional, Tuple
from urllib.parse import parse_qs, urlencode, urlsplit

from . import notary as _notary
from .config import EngineConfig
from .derivation import use_cells
from .validate import reply_json
from .mcp import server as _mcp
from .mcp.http import handle_http as _mcp_http

MAX_BODY = 256 * 1024
# How long the watchdog waits for its own /health. A process busy on many threads answers late, not never: measured at
# 18.8 s with 32 busy threads, so a slow read must not count as a frozen process. It stays under a beat (_beats_every).
SELF_READ_S = 30.0
_CONFIG = EngineConfig()


def _json(status: int, obj: Any) -> Tuple[int, Dict[str, str], bytes]:
    return status, {"Content-Type": "application/json; charset=utf-8"}, reply_json(obj).encode()


def _provenance_html(rec: Dict[str, Any]) -> str:
    """One line saying who signed and where it is logged — or that it is self-attested."""
    from html import escape as esc
    att = rec.get("attest") or {}
    env, log = att.get("envelope") or {}, att.get("log") or {}
    if not env:
        return '<p class="muted">Self-attested: content-addressed only; no issuer signature or public log entry.</p>'
    line = f'Signed by issuer <code>{esc(env.get("kid") or "")}</code> (COSE_Sign1, Ed25519).'
    if log and not log.get("pending") and log.get("uuid"):
        line += (f' Logged on Rekor at index <code>{esc(str(log.get("index")))}</code>'
                 f' — <a href="{esc(log.get("url") or "")}/api/v1/log/entries/{esc(log["uuid"])}">entry</a>'
                 f'{", inclusion proof held" if log.get("inclusion_proof") else ""}.')
    else:
        line += f' Log entry pending{(": " + esc(str(log.get("error")))) if log.get("error") else ""}.'
    return f'<p class="muted">{line} Check it yourself with <code>docs/verify_receipt.py</code>.</p>'


def _read_of(rec: Dict[str, Any]) -> str:
    for g in rec.get("gate_results") or []:
        r = (g.get("details") or {}).get("read")
        if r:
            return r
    return "Not a truth engine: a check computes what can be computed and narrows the rest; HOLDS means survived, never proven."


def _stratum_of(domain: Any) -> str:
    from .derivation import _stratum
    return _stratum({"domain": domain})


def _budget_html(rec: Dict[str, Any]) -> str:
    """The link budget line: the worst event on the chain, as a fiber tech would read an OTDR summary."""
    from html import escape as esc
    for g in rec.get("gate_results") or []:
        b = (g.get("details") or {}).get("budget")
        if b and b.get("read"):
            return f'<p class="muted">Link budget: {esc(b["read"])}.</p>'
    return ""


def _narrow_html(ref: Dict[str, Any]) -> str:
    """The narrow way for one step: the bands every true claim must lie in, the counterexample if there is
    one, and which refutations were attempted. Empty when the verifier has not yet adopted band()."""
    from html import escape as esc
    if not ref:
        return ""
    def num(x):
        try:
            return f"{float(x):,.6g}"
        except (TypeError, ValueError):
            return esc(str(x))
    def where(b):
        lo, hi = b.get("low"), b.get("high")
        if lo is None and hi is not None:
            return f"be at most <code>{num(hi)}</code>"
        if hi is None and lo is not None:
            return f"be at least <code>{num(lo)}</code>"
        return f"lie in <code>[{num(lo)}, {num(hi)}]</code>"
    rows = "".join(
        f'<li><code>{esc(str(b.get("what")))}</code> must {where(b)}'
        f' — claimed {num(b.get("claimed"))}: <span class="v {"CONFIRMED" if b.get("inside") else "MISMATCH"}">'
        f'{"inside" if b.get("inside") else "outside, off by " + num(b.get("off_by"))}</span></li>'
        for b in ref.get("bands") or [])
    att, sur, cx = len(ref.get("attempted") or []), len(ref.get("survived") or []), ref.get("counterexamples") or []
    line = f"{att} refutation{'s' if att != 1 else ''} attempted, {sur} survived"
    m = ref.get("margin") or {}
    if m.get("read"):
        line += f"; margin: {esc(m['read'])}"
    if cx:
        line += f", {len(cx)} counterexample{'s' if len(cx) != 1 else ''}"
    if ref.get("not_applicable"):
        line += f"; not attempted on this packet: {esc(', '.join(str(n).rsplit('.', 1)[-1] for n in ref['not_applicable']))}"
    return f'<p class="muted">{line}.</p>' + (f'<ul class="bands">{rows}</ul>' if rows else "")


def _js(value: Any) -> str:
    """A value written into a page's script. Inside <script> the browser looks for "</script" before it reads any JavaScript,
    strings included, so a step named with that text ended the script and began its own (2026-12-10)."""
    return (json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026"))


def _page(html: str, script: str, media: bool = False) -> Tuple[int, Dict[str, str], bytes]:
    """A receipt page carries text strangers wrote, on the address the whole site is served from. Escaping is what keeps it
    text; this is the second lock: the browser runs the one script whose hash is named here, and asks only this site.
    `media` lets the page play audio it fetched from this site (blob: URLs); only the front page asks for it."""
    allowed = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    return 200, {
        "Content-Type": "text/html; charset=utf-8", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": f"default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-{allowed}'; "
                                   "connect-src 'self'; " + ("media-src blob:; " if media else "")
                                   + "base-uri 'none'; form-action 'none'; frame-ancestors 'self'",
    }, f"{html}<script>{script}</script></html>".encode()


def _receipt_html(rec: Dict[str, Any], h: str) -> Tuple[int, Dict[str, str], bytes]:
    """The receipt as a page a person can read — and re-check. Each step's packet (filed beside the seal
    under its spec_hash) is shown as editable inputs; "Re-check" posts the edited packet to /verify with
    seal=0 and shows the fresh verdict. The sealed record itself is never changed by this page."""
    from . import cas as _cas
    from .derivation import _depth_and_floor

    def esc(x: Any) -> str:
        return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

    overall = esc(rec.get("overall", ""))
    steps = []
    for vr in rec.get("verifier_results") or []:
        d = vr.get("data") or {}
        spec = _cas.fetch_spec(str(d.get("spec_hash") or "")) or {}
        steps.append({"id": vr.get("name"), "status": vr.get("status"), "detail": vr.get("detail", ""),
                      "domain": d.get("domain"), "spec": spec, "refutations": d.get("refutations") or {},
                      "uses": list(d.get("uses") or []), "stratum": _stratum_of(d.get("domain")),
                      "bucket": d.get("bucket")})
    # the connections, transitively — what each step stands on down to the floor, read by id exactly as the
    # derivation's own trace reads it (the sealed record keeps ids and uses, not the trace's events)
    for st, floor in zip(steps, _depth_and_floor(steps)[1]):
        st["stands_on"] = floor
    blocks = []
    for n, st in enumerate(steps):
        art_key = next((k for k, v in st["spec"].items() if isinstance(v, dict)), None)
        art = st["spec"].get(art_key) if art_key else st["spec"]
        fields = "".join(
            f'<label>{esc(k)} <input name="{esc(k)}" value="{esc(json.dumps(v) if isinstance(v, (list, dict)) else v)}"></label>'
            for k, v in (art or {}).items())
        blocks.append(f"""
<section class="step" data-domain="{esc(st['domain'] or '')}" data-key="{esc(art_key or '')}" data-wrap="{esc(json.dumps({k: v for k, v in st['spec'].items() if k != art_key}))}">
  <h2>Step {esc(st['id'])} <span class="v {esc(st['status'])}">{esc(st['status'])}</span> <span class="muted">{esc(st['stratum'])}{(' · stands on ' + esc(', '.join(st['stands_on']))) if st['stands_on'] else ' · floor'}</span></h2>
  <p class="detail">{esc(st['detail'])}</p>
  {('<p class="muted">Served from the bucket: this exact packet was verified under engine ' + esc(st['bucket'].get('engine') or '') + ' and not recomputed.</p>') if st.get('bucket') else ''}
  {_narrow_html(st['refutations'])}
  {('<form class="recheck">' + fields + '<button type="submit">Re-check with these inputs</button><output></output></form>') if art else '<p class="muted">The packet for this step was not kept beside the seal.</p>'}
</section>""")
    return _page(f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Receipt {esc(h[:12])}</title>
<style>
:root{{--bg:#fff;--fg:#1a1a1a;--mut:#666;--ok:#1f7a3a;--bad:#a12626;--line:#ddd}}
@media(prefers-color-scheme:dark){{:root{{--bg:#111;--fg:#eee;--mut:#aaa;--line:#333}}}}
body{{font:15px/1.5 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 auto;max-width:52rem;padding:1.5rem 1rem}}
h1{{font-size:1.4rem;margin:.2rem 0}} h2{{font-size:1.05rem;margin:1.2rem 0 .3rem}}
code{{word-break:break-all;font-size:.9em}} .muted{{color:var(--mut)}} ul.bands{{margin:.2rem 0 .6rem;padding-left:1.2rem}}
.v{{font-weight:600;padding:.05rem .45rem;border-radius:.3rem;border:1px solid var(--line);font-size:.85rem;vertical-align:middle}}
.v.CONFIRMED,.v.PASS{{color:var(--ok)}} .v.MISMATCH,.v.BROKEN{{color:var(--bad)}}
.step{{border-top:1px solid var(--line);padding-top:.4rem}}
form{{display:grid;grid-template-columns:1fr 1fr;gap:.5rem .9rem;margin:.5rem 0}}
label{{display:flex;flex-direction:column;font-size:.85rem;color:var(--mut)}}
input{{font:inherit;color:var(--fg);background:transparent;border:1px solid var(--line);border-radius:.3rem;padding:.3rem .4rem}}
button{{grid-column:1/-1;justify-self:start;font:inherit;padding:.4rem .8rem;border-radius:.4rem;border:1px solid var(--line);background:transparent;color:var(--fg);cursor:pointer}}
output{{grid-column:1/-1;white-space:pre-wrap;font-size:.9rem}}
@media(max-width:520px){{form{{grid-template-columns:1fr}}}}
</style>
<h1>Sealed record <span class="v {overall}">{overall}</span></h1>
<p class="muted">{esc(_read_of(rec))}</p>
{_budget_html(rec)}
<p>Content hash <code>{esc(h)}</code>. The JSON at <a href="/s/{esc(h)}">/s/{esc(h)}</a>, hashed canonically with SHA-256, reproduces this hash — that is the whole claim of the seal. Changing inputs below recomputes a fresh verdict; it does not alter this record.</p>
{_provenance_html(rec)}
{''.join(blocks)}
<p class="muted">Checks arithmetic and formula application only — never whether a correct result is safe, lawful, or suitable.</p>
""", """
document.querySelectorAll('form.recheck').forEach(f=>{
  f.addEventListener('submit',async e=>{
    e.preventDefault(); const sec=f.closest('.step'); const out=f.querySelector('output'); out.textContent='checking…';
    const art={}; for(const inp of f.querySelectorAll('input')){ let v=inp.value.trim(); try{ v=JSON.parse(v);}catch(_e){} art[inp.name]=v; }
    const key=sec.dataset.key; let spec; try{ spec=JSON.parse(sec.dataset.wrap||'{}'); }catch(_e){ spec={}; }
    if(key) spec[key]=art; else spec=art;
    try{
      const r=await fetch('/verify?seal=0',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({steps:[{id:'r',domain:sec.dataset.domain,spec}]})});
      const j=await r.json(); const t=(j.trail&&j.trail[0])||{};
      out.textContent=(j.verdict||'?')+' — '+(t.detail||JSON.stringify(j.problems||j).slice(0,300));
    }catch(err){ out.textContent='could not reach /verify: '+err; }
  });
});
""")


def _document_html(rec: Dict[str, Any], h: str) -> Tuple[int, Dict[str, str], bytes]:
    """A document root as a tree: each step, what it rests on, its packet (from the spec sidecar), the
    parents it stands on. Re-check re-runs the WHOLE chain from the edited inputs (seal=0): a change
    upstream is felt downstream, exactly as in the sealed derivation."""
    from . import cas as _cas, compose as _compose

    def esc(x: Any) -> str:
        return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

    steps = rec.get("steps") or []
    labels = rec.get("labels") or {}
    blocks = []
    for st in steps:
        spec = _cas.fetch_spec(str(st.get("spec_hash") or "")) or {}
        art_key = next((k for k, v in spec.items() if isinstance(v, dict)), None)
        art = spec.get(art_key) if art_key else spec
        fields = "".join(
            f'<label>{esc(k)} <input name="{esc(k)}" value="{esc(json.dumps(v) if isinstance(v, (list, dict)) else v)}"></label>'
            for k, v in (art or {}).items())
        rests = ", ".join(esc(u) for u in st.get("uses") or []) or "—"
        blocks.append(f"""
<section class="step" data-id="{esc(st.get('id'))}" data-domain="{esc(st.get('domain') or '')}" data-key="{esc(art_key or '')}" data-wrap="{esc(json.dumps({k: v for k, v in spec.items() if k != art_key}))}">
  <h2>{esc(st.get('id'))} <span class="v {esc(st.get('status'))}">{esc(st.get('status'))}</span> <small>{esc(labels.get(str(st.get('id')), ''))}</small></h2>
  <p class="muted">rests on: {rests} · domain {esc(st.get('domain'))} · packet <code>{esc(str(st.get('spec_hash') or '')[:12])}</code></p>
  <p class="detail">{esc(st.get('detail', ''))}</p>
  <div class="fields">{fields}</div>
</section>""")
    parents = ""
    for p in rec.get("parents") or []:
        pr = _compose.fetch_document(p)
        parents += f'<li><a href="/s/{esc(p)}?html=1">{esc(pr.get("title") if pr else p[:16] + "…")}</a> <span class="v {esc(pr.get("verdict") if pr else "")}">{esc(pr.get("verdict") if pr else "seal")}</span></li>'
    verdict = esc(rec.get("verdict", ""))
    return _page(f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(rec.get('title') or 'Document')} — {esc(h[:12])}</title>
<style>
:root{{--bg:#fff;--fg:#1a1a1a;--mut:#666;--ok:#1f7a3a;--bad:#a12626;--line:#ddd}}
@media(prefers-color-scheme:dark){{:root{{--bg:#111;--fg:#eee;--mut:#aaa;--line:#333}}}}
body{{font:15px/1.5 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 auto;max-width:54rem;padding:1.5rem 1rem}}
h1{{font-size:1.4rem;margin:.2rem 0}} h2{{font-size:1.05rem;margin:1.1rem 0 .2rem}} h2 small{{font-weight:400;color:var(--mut)}}
code{{word-break:break-all;font-size:.9em}} .muted{{color:var(--mut);margin:.1rem 0}}
.v{{font-weight:600;padding:.05rem .45rem;border-radius:.3rem;border:1px solid var(--line);font-size:.85rem;vertical-align:middle}}
.v.CONFIRMED,.v.HOLDS,.v.PASS{{color:var(--ok)}} .v.MISMATCH,.v.BROKEN{{color:var(--bad)}}
.step{{border-left:3px solid var(--line);padding-left:.8rem;margin:.6rem 0}}
.fields{{display:grid;grid-template-columns:1fr 1fr;gap:.4rem .9rem;margin:.4rem 0}}
label{{display:flex;flex-direction:column;font-size:.85rem;color:var(--mut)}}
input{{font:inherit;color:var(--fg);background:transparent;border:1px solid var(--line);border-radius:.3rem;padding:.3rem .4rem}}
button{{font:inherit;padding:.45rem .9rem;border-radius:.4rem;border:1px solid var(--line);background:transparent;color:var(--fg);cursor:pointer;margin-top:.8rem}}
#out{{white-space:pre-wrap;font-size:.9rem;margin-top:.6rem}} ul{{padding-left:1.2rem}}
@media(max-width:520px){{.fields{{grid-template-columns:1fr}}}}
</style>
<h1>{esc(rec.get('title') or 'Document')} <span class="v {verdict}">{verdict}</span></h1>
<p>Root <code>{esc(h)}</code> — the SHA-256 of a record naming every step's packet hash, status and dependencies, the derivation seal <code>{esc(str(rec.get('derivation_seal') or '')[:12])}</code>, and the parents below. Re-fetch <a href="/s/{esc(h)}">the JSON</a>, re-hash it, walk the tree.</p>
{_provenance_html(rec)}
{('<p class="muted">Stands on:</p><ul>' + parents + '</ul>') if parents else ''}
{''.join(blocks)}
<button id="recheck">Re-check the whole chain with these inputs</button>
<div id="out"></div><button type="button" id="listen-out" class="listen" hidden>Listen</button>
<p class="muted">Checks arithmetic and formula application only — never whether a correct result is safe, lawful, or suitable. Re-checking never alters this record.</p>
""", f"""
const USES = {_js({str(st.get('id')): list(st.get('uses') or []) for st in steps})};
const BINDS = {_js(rec.get('binds') or {})};
document.getElementById('recheck').addEventListener('click', async () => {{
  const out = document.getElementById('out'); out.textContent = 'checking…';
  const steps = [];
  for (const sec of document.querySelectorAll('.step')) {{
    const art = {{}}; for (const inp of sec.querySelectorAll('input')) {{ let v = inp.value.trim(); try {{ v = JSON.parse(v); }} catch (_e) {{}} art[inp.name] = v; }}
    let spec; try {{ spec = JSON.parse(sec.dataset.wrap || '{{}}'); }} catch (_e) {{ spec = {{}}; }}
    if (sec.dataset.key) spec[sec.dataset.key] = art; else spec = art;
    const step = {{ id: sec.dataset.id, domain: sec.dataset.domain, spec }};
    if ((USES[sec.dataset.id] || []).length) step.uses = USES[sec.dataset.id];
    if (BINDS[sec.dataset.id]) step.bind = BINDS[sec.dataset.id];
    steps.push(step);
  }}
  try {{
    const r = await fetch('/verify?seal=0', {{ method: 'POST', headers: {{ 'content-type': 'application/json' }}, body: JSON.stringify({{ steps }}) }});
    const j = await r.json();
    out.textContent = [j.verdict || '?'].concat((j.trail || []).map(t => '  ' + t.id + ': ' + t.status + ' - ' + (t.detail || ''))).join(String.fromCharCode(10)) + (j.problems ? ' ' + JSON.stringify(j.problems).slice(0, 400) : '');
  }} catch (err) {{ out.textContent = 'could not reach /verify: ' + err; }}
}});
""")


# ── the front page ───────────────────────────────────────────────────────────────────────────────────
# What a browser gets at /. One job: paste text, get the audit report. The sample on it is not a picture of a report: it is
# this engine's own audit of SAMPLE_TEXT, run once per process, so the page can never show a result the engine would not give.
SAMPLE_TEXT = ("The Ridgeline Valley Rail Cooperative was founded in 1987 and serves six towns. Its first project was the "
               "Halverd Quay grain terminal, which opened in 2004 and employs 250 people. Studies show grain terminals "
               "create 4x more jobs than warehouses. The cooperative borrowed $200,000 at 6% for 30 years, a monthly "
               "payment of $1,199.10. Its four depots (Alder, Birch, Cedar) opened together.")
_FRONT: Dict[str, Tuple[int, Dict[str, str], bytes]] = {}


def _wants_html(headers: Any) -> bool:
    accept = str((headers.get("Accept") if headers is not None else "") or "")
    return "text/html" in accept


def sample_report() -> Dict[str, Any]:
    """The audit the front page shows, unsealed: the same call POST /audit?seal=0 makes."""
    from .audit import audit
    return audit(SAMPLE_TEXT, _CONFIG, seal=False)


def _esc_html(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _host_links() -> str:
    """Links the host that runs the engine puts on its front page, from CONCORDANCE_FRONT_LINKS: "path|label" pairs
    separated by ";", each path on the same site ("/sky.html"). Unset (the default, and any stand-alone install): no
    section. The engine names no page of its own here; the host says what else lives beside it."""
    items = []
    for pair in os.environ.get("CONCORDANCE_FRONT_LINKS", "").split(";"):
        path, _, label = pair.partition("|")
        path, label = path.strip(), label.strip()
        if path.startswith("/") and not path.startswith("//") and label:
            items.append(f'<li><a href="{_esc_html(path)}">{_esc_html(label)}</a></li>')
    return f"<h2>Also on this site</h2>\n<ul>{''.join(items)}</ul>\n" if items else ""


def _front_html() -> Tuple[int, Dict[str, str], bytes]:
    if "page" not in _FRONT:
        body = _FRONT_BODY.replace("__HOST_LINKS__", _host_links())
        _FRONT["page"] = _page(body.replace("__SAMPLE_TEXT__", SAMPLE_TEXT.replace("&", "&amp;").replace("<", "&lt;")),
                               "const SAMPLE=" + _js(sample_report()) + ";" + _FRONT_SCRIPT, media=True)
    return _FRONT["page"]


_FRONT_BODY = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Concordance: paste text, see what holds</title>
<meta name="description" content="Paste text. Every claim the engine can recompute gets a verdict; every claim it cannot check says why. Sealed, re-checkable, free.">
<style>
:root{--bg:#fff;--fg:#1a1a1a;--mut:#666;--ok:#1f7a3a;--bad:#a12626;--warn:#8a5a00;--line:#ddd;--card:#f7f7f5}
@media(prefers-color-scheme:dark){:root{--bg:#111;--fg:#eee;--mut:#aaa;--line:#333;--card:#1a1a1a;--ok:#5cc27a;--bad:#ef6b6b;--warn:#e0b050}}
body{font:16px/1.5 system-ui,sans-serif;background:var(--bg);color:var(--fg);margin:0 auto;max-width:48rem;padding:1.2rem 1rem 3rem}
h1{font-size:1.6rem;line-height:1.25;margin:.6rem 0 .4rem} h2{font-size:1.1rem;margin:2rem 0 .4rem} .muted{color:var(--mut)}
textarea{box-sizing:border-box;width:100%;min-height:9rem;font:inherit;color:var(--fg);background:transparent;border:1px solid var(--line);border-radius:.4rem;padding:.6rem}
button{font:inherit;font-weight:600;padding:.5rem 1.1rem;border-radius:.4rem;border:1px solid var(--fg);background:var(--fg);color:var(--bg);cursor:pointer;margin:.5rem 0}
.report{border:1px solid var(--line);border-radius:.5rem;padding:.4rem 1rem;margin:.8rem 0;background:var(--card)}
.v{font-weight:700} .HOLDS,.CONFIRMED,.checked{color:var(--ok)} .BROKEN,.MISMATCH{color:var(--bad)}
.PARTIAL,.INCOMPLETE,.cannot_check,.not_read{color:var(--warn)}
ul{padding-left:1.1rem;margin:.3rem 0} li{margin:.25rem 0} code{font-size:.9em;word-break:break-all}
#guess button{display:block;width:100%;text-align:left;font-weight:400;background:var(--card);color:var(--fg);border-color:var(--line)} #guess button.pick{border-color:var(--fg)}
.tiles{display:grid;grid-template-columns:repeat(3,1fr);gap:.7rem} .tiles div{border:1px solid var(--line);border-radius:.5rem;padding:.6rem}
@media(max-width:560px){.tiles{grid-template-columns:1fr}}
footer{margin-top:2.5rem;font-size:.9rem} .help{border:2px solid var(--bad);border-radius:.5rem;padding:.2rem 1rem;margin:.3rem 0 .8rem;font-weight:600} textarea.ans{min-height:3.2rem;margin-top:.4rem} button.listen{background:transparent;color:var(--fg);margin-top:0}
</style>
<h1>Paste anything. See what holds, what breaks, and what nobody checked.</h1>
<p class="muted">Every claim the engine can recompute gets a verdict. Every claim it cannot check says why. Checked claims are sealed so anyone can re-check them. Free, no account.</p>
<form id="f"><label for="t" class="muted">Text to check</label>
<textarea id="t" name="text" placeholder="Paste a paragraph, an AI answer, a memo..."></textarea>
<button type="submit">Check it</button> <span id="busy" class="muted"></span></form>
<p class="muted" style="font-size:.85rem">Your text is read once to make the report. When a claim is checked, its sealed record (the checked claims, not your whole text) is kept at a public address so it can be re-checked.</p>
<div id="out"></div><button type="button" id="listen-out" class="listen" hidden>Listen</button>
<h2>A sample, checked by this engine just now</h2>
<blockquote class="muted" id="sampletext">__SAMPLE_TEXT__</blockquote>
<div id="guess"></div>
<div id="sample"></div><button type="button" id="listen-sample" class="listen">Listen</button>
<h2>What you get</h2>
<div class="tiles"><div><b class="HOLDS">Holds</b><br>The number was recomputed from the stated inputs and falls inside the stated tolerance.</div>
<div><b class="BROKEN">Broken</b><br>The recomputation disagrees, and the report shows the counterexample you can re-run.</div>
<div><b class="INCOMPLETE">Can't check</b><br>A date, a count, an unnamed source: said plainly, with what would settle it. Not called wrong.</div></div>
__HOST_LINKS__<h2>For developers and agents</h2>
<p>MCP (Streamable HTTP), this engine's eight tools (verify, audit, discern, find_verifier, seal_fetch, scribe, capabilities, ledger_verify): <code data-here="/mcp">/mcp</code></p>
<p>HTTP: <code>curl -s -X POST <span data-here="/audit">/audit</span> -d '{"text":"A $200,000 loan at 6% for 30 years costs $1,199.10 a month."}'</code></p>
<footer class="muted"><p>In danger or thinking of harming yourself? Call or text <a href="tel:988">988</a> (US, 24/7), or <a href="https://findahelpline.com">find a line in your country</a>.</p>Checks arithmetic and formula application only, never whether a correct result is safe, lawful, or suitable. A verdict covers the checked claims, not the text around them.</footer>
"""

_FRONT_SCRIPT = r"""
const KIND={superlative:'Superlative: "first", "only", "largest" need an exhaustive source',unnamed_authority:'Source invoked, none named',
hedge:'Hedged: listed, not checkable',opinion:'Opinion: listed, not checkable',dated_event:'Date of an event: no source here dates it',count:'Count: no source here counts it',
attribution:'Named source: a reader can look it up; not held here',citation:'Citation: the document is not held here',
ambiguous:'Points at a time or name the text never fixes'};
const SENT={checked:'checked',declined:'declined (negated or reported)',cannot_check:"can't check",uncheckable:'opinion or hedge',not_read:'not read'};
function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;}
function fold(s){return (s||'').replace(/\s+/g,' ').trim();}
function render(r,box,src,before){box.textContent='';const d=el('div','report');box.appendChild(d);
 if(r.crisis&&r.help){const g=el('div','help');g.setAttribute('role','alert');g.appendChild(el('p',null,r.help.message));
  for(const x of r.help.lines||[]){const a=el('a',null,x.label);a.href=x.href;const p=el('p');p.appendChild(a);g.appendChild(p);}d.appendChild(g);}
 const h=el('p');h.appendChild(el('span','v '+(r.verdict||''),r.verdict||'?'));const c=(r.coverage||{}).sentence_counts||{};
 h.appendChild(document.createTextNode('  '+Object.keys(SENT).filter(k=>c[k]).map(k=>c[k]+' '+SENT[k]).join(' · ')));d.appendChild(h);
 if(before)d.appendChild(el('p','muted','Before your answer: '+before+'. Now: '+(r.verdict||'?')+'.'));
 if((r.questions||[]).length){d.appendChild(el('b',null,'Questions for you'));const u=el('ol');d.appendChild(u);
  for(const q of r.questions){const li=el('li',null,q.question);li.appendChild(el('div','muted','An answer gives: '+q.settles));
   if(src&&q.about&&fold(src).includes(q.about)){const a=el('textarea','ans');a.value=q.about;a.setAttribute('aria-label','Your answer: rewrite this');
    const b=el('button',null,'Check my answer');b.type='button';b.addEventListener('click',()=>{const v=a.value.trim();if(v)check(fold(src).replace(q.about,v),r.verdict);});
    li.appendChild(a);li.appendChild(b);}
   u.appendChild(li);}}
 if((r.results||[]).length){d.appendChild(el('b',null,'Checked claims'));const u=el('ul');d.appendChild(u);
  for(const x of r.results){const li=el('li');li.appendChild(el('span','v '+x.status,x.status));li.appendChild(document.createTextNode(' '+x.claim));
   if(x.status==='MISMATCH'){const w=el('details');w.appendChild(el('summary','muted','Try the question first, then show the working'));w.appendChild(el('div','muted',x.detail||''));li.appendChild(w);}
   else li.appendChild(el('div','muted',x.detail||''));u.appendChild(li);}}
 if((r.flags||[]).length){d.appendChild(el('b',null,'Flagged, not checked'));const u=el('ul');d.appendChild(u);
  for(const f of r.flags){const li=el('li');li.appendChild(el('span','v cannot_check','"'+f.phrase+'"'));li.appendChild(document.createTextNode(' '+(KIND[f.kind]||f.kind)));u.appendChild(li);}}
 const rows=(r.coverage||{}).sentences||[];if(rows.length){d.appendChild(el('b',null,'Sentence by sentence'));const u=el('ul');d.appendChild(u);
  for(const s of rows){const li=el('li');li.appendChild(el('span','v '+s.status,SENT[s.status]||s.status));li.appendChild(document.createTextNode(' '+s.text));u.appendChild(li);}}
 if(r.seal&&r.seal.content_hash){const p=el('p');const a=el('a',null,'Sealed record '+r.seal.content_hash.slice(0,12)+'... re-check it');a.href=(r.seal.cite_url||('/s/'+r.seal.content_hash))+'?html=1';p.appendChild(a);d.appendChild(p);}
 else d.appendChild(el('p','muted',r.seal===undefined&&box.id==='sample'?'The sample is shown unsealed; your own check is sealed when a claim is checked.':'Nothing was sealed: no claim was checked.'));}
// Read a report aloud. The words come from the report alone, the same way every time. The host may voice them at /speak
// (GET ?text=, audio back, or an error status when it has no voice); a page served without one uses the browser's own voice.
const SAY={HOLDS:'Holds',CONFIRMED:'Holds',BROKEN:'Broken',MISMATCH:'Broken',PARTIAL:'Partly holds',INCOMPLETE:'Not fully checked'};
function lines(r){const out=[];const c=(r.coverage||{}).sentence_counts||{};
 out.push('Verdict: '+(SAY[r.verdict]||r.verdict||'none')+'. '+Object.keys(SENT).filter(k=>c[k]).map(k=>c[k]+' '+SENT[k].replace(/ \(.*\)/,'')).join(', ')+'.');
 for(const x of r.results||[]){if(!SAY[x.status])continue;let t=SAY[x.status]+': '+x.claim+'.';
  if(SAY[x.status]==='Broken'&&x.detail)t+=' '+String(x.detail).replace(/^[\w.]+: /,'').split(';')[0].replace(/_/g,' ').replace(' = ',' recomputes to ')+'.';out.push(t);}
 for(const f of r.flags||[])out.push('Not checked: '+f.phrase+'. '+(KIND[f.kind]||f.kind).split(':')[0]+'.');
 return out.map(t=>t.slice(0,1000));}
let playing=null;
function stop(){if(playing){playing.stopped=true;try{playing.audio&&playing.audio.pause();}catch(e){}}playing=null;
 try{speechSynthesis.cancel();}catch(e){}document.querySelectorAll('.listen').forEach(b=>b.textContent='Listen');}
async function voiced(text){const h={};try{const k=localStorage.getItem('nh_helm_token');if(k)h['X-Helm-Token']=k;}catch(e){}
 const r=await fetch('/speak?text='+encodeURIComponent(text),{headers:h});
 if(!r.ok||!(r.headers.get('content-type')||'').startsWith('audio'))throw new Error('no voice');return r.blob();}
async function listen(r,btn){if(playing){const mine=playing.btn===btn;stop();if(mine)return;}
 const run={btn:btn,stopped:false};playing=run;btn.textContent='Stop';const ls=lines(r);let blobs=null;
 try{const first=await voiced(ls[0]);blobs=[first].concat(await Promise.all(ls.slice(1).map(voiced)));}catch(e){blobs=null;}
 if(run.stopped)return;
 if(blobs){for(const b of blobs){if(run.stopped)return;const u=URL.createObjectURL(b);run.audio=new Audio(u);
   await new Promise(ok=>{run.audio.onended=run.audio.onerror=ok;run.audio.play().catch(ok);});URL.revokeObjectURL(u);}}
 else if('speechSynthesis' in window){for(const t of ls){if(run.stopped)return;
   await new Promise(ok=>{const u=new SpeechSynthesisUtterance(t);u.onend=u.onerror=ok;speechSynthesis.speak(u);});}}
 if(playing===run)stop();}
let LAST=null;
document.getElementById('listen-sample').addEventListener('click',e=>listen(SAMPLE,e.currentTarget));
document.getElementById('listen-out').addEventListener('click',e=>{if(LAST)listen(LAST,e.currentTarget);});
document.querySelectorAll('[data-here]').forEach(e=>{e.textContent=location.origin+e.dataset.here;});
// Before the report: the visitor guesses which sentence breaks. Their pick is answered from the same report, then it shows.
function guess(){const g=document.getElementById('guess'),sb=document.getElementById('sample'),lb=document.getElementById('listen-sample');
 const rows=(SAMPLE.coverage||{}).sentences||[];const src=document.getElementById('sampletext').textContent;
 const bq=document.getElementById('sampletext');
 function reveal(){sb.hidden=false;lb.hidden=false;render(SAMPLE,sb,src);}
 if(!rows.length){reveal();return;}
 const skip=el('button','listen','Just show me');skip.type='button';skip.addEventListener('click',()=>{g.textContent='';bq.hidden=false;reveal();});
 bq.hidden=true;sb.hidden=true;lb.hidden=true;g.appendChild(el('p',null,'Before you look: something in this paragraph breaks. Which sentence? Tap it.'));
 rows.forEach(row=>{const t=fold(row.text);const b=el('button',null,t);b.type='button';b.addEventListener('click',()=>{
  const hit=(SAMPLE.results||[]).filter(x=>t.includes(fold(x.claim)));const fl=(SAMPLE.flags||[]).filter(f=>t.includes(fold(f.phrase)));
  const broke=hit.some(x=>x.status==='MISMATCH');let say;
  if(broke)say='Yes. That one breaks, and the engine shows why below.';
  else if(hit.length)say='Not that one: its numbers were recomputed and hold.';
  else if(fl.length)say='Not wrong as far as anyone can tell here: nothing in the text can check it ('+fl.map(f=>(KIND[f.kind]||f.kind).split(':')[0].toLowerCase()).join(', ')+'). That is a different finding from wrong.';
  else say='Not that one.';
  g.querySelectorAll('button').forEach(x=>{x.disabled=true;});skip.remove();b.classList.add('pick');g.appendChild(el('p',broke?'BROKEN':'muted',say));reveal();});
  g.appendChild(b);});
 g.appendChild(skip);}
guess();
// An answer rewrites the sentence its question is about; the whole text is checked again and the verdict before is shown.
async function check(t,before){const ta=document.getElementById('t');ta.value=t;
 const busy=document.getElementById('busy');busy.textContent='checking...';const out=document.getElementById('out');
 try{const r=await fetch('/audit',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({text:t})});
  const j=await r.json();stop();const lb=document.getElementById('listen-out');if(!r.ok){out.textContent=j.error||('error '+r.status);lb.hidden=true;}else{render(j,out,t,before);LAST=j;lb.hidden=false;}}
 catch(err){out.textContent='could not reach /audit: '+err;}busy.textContent='';if(before)ta.scrollIntoView({behavior:'smooth'});}
document.getElementById('f').addEventListener('submit',e=>{e.preventDefault();const t=document.getElementById('t').value.trim();if(t)check(t);});
"""


_CALLS = frozenset({"/verify", "/discern", "/audit", "/scribe"})
_GET_ONLY = frozenset({"/", "/capabilities", "/ledger/verify", "/seal", "/seals", "/find"})


def _notary_path(path: str) -> bool:
    return path == _notary.PREFIX or path.startswith(_notary.PREFIX + "/")


def route(method: str, path: str, query: Dict[str, Any], body: Dict[str, Any], headers: Any, raw: bytes,
          raw_query: Optional[str] = None):
    seal_on = str(query.get("seal", ["1"])[0]) not in ("0", "false")
    if path == "/health":
        return _json(200, {"ok": True})
    if path.startswith("/mcp"):
        return _mcp_http(method, headers, raw, _CONFIG)
    if _notary_path(path):
        # its own routes, bytes and rules (docs/NOTARY.md); the query as sent, so a blank value is refused, not dropped
        return _notary.route(method, path, urlencode(query, doseq=True) if raw_query is None else raw_query, raw)
    if method == "GET":
        if path == "/capabilities":
            return _json(200, _mcp._call_tool("capabilities", {}, _CONFIG))
        if path == "/ledger/verify":
            return _json(200, _mcp._call_tool("ledger_verify", {}, _CONFIG))
        if path == "/seal":                                   # v2-compatible: GET /seal?hash=<h>
            h = str(query.get("hash", [""])[0])
            rec = _mcp._call_tool("seal_fetch", {"hash": h}, _CONFIG)
            return _json(404 if "error" in rec else 200, rec)
        if path == "/seals":                                  # v2-compatible: GET /seals?limit=N
            from . import ledger as _ledger
            asked = str(query.get("limit", ["20"])[0])
            lim = max(1, min(200, int(asked))) if asked.isascii() and asked.isdigit() and len(asked) < 10 else 20
            entries = _ledger.newest_precedents(lim)
            return _json(200, {"note": "most recent sealed records (newest first); record_hash is the CAS content hash",
                               "count": len(entries),
                               "seals": [{"content_hash": e.get("record_hash"), "summary": e.get("summary"),
                                          "sealed_at": e.get("sealed_at"), "cite_url": f"/s/{e.get('record_hash')}"}
                                         for e in entries]})
        if path == "/find":
            return _json(200, _mcp._call_tool("find_verifier", {"query": query.get("q", [""])[0]}, _CONFIG))
        m = re.fullmatch(r"/schema/([a-z_]+)", path)
        if m:
            from . import schema as _schema
            return _json(200, _schema.schema_for(m.group(1)))
        m = re.fullmatch(r"/s/([0-9a-f]{64})", path)
        if m:
            rec = _mcp._call_tool("seal_fetch", {"hash": m.group(1)}, _CONFIG)
            if "error" in rec:
                return _json(404, rec)
            if query.get("html"):
                if rec.get("kind") == "document":
                    return _document_html(rec, m.group(1))
                return _receipt_html(rec, m.group(1))
            return _json(200, rec)
        if path == "/":
            if _wants_html(headers):
                return _front_html()
            return _json(200, {"engine": "concordance", "routes": __doc__.strip().splitlines()[2:]})
        if path in _CALLS:
            return _wrong_method(path, "POST")
        return _json(404, {"error": "not found"})
    if method == "POST":
        name = path.strip("/")
        if "/" + name in _CALLS:
            args = dict(body)
            refusal = _mcp.check_arguments(name, args)          # judged as sent, before ?seal is folded in
            if refusal:
                return _json(400, dict(refusal, code="INVALID_SPEC", remedy=_mcp.ERROR_CODES["INVALID_SPEC"]))
            if name in ("verify", "audit"):
                args["seal"] = seal_on and args.get("seal", True) is not False
            try:
                return _json(200, _mcp._call_tool(name, args, _CONFIG))
            except Exception as e:  # noqa: BLE001
                return _json(500, {"error": "tool error", "code": "INTERNAL_FAILURE", "detail": type(e).__name__})
        if path in _GET_ONLY:
            return _wrong_method(path, "GET")
        return _json(404, {"error": "not found"})
    return 405, {"Allow": "GET, POST"}, b""


def _wrong_method(path: str, takes: str) -> Tuple[int, Dict[str, str], bytes]:
    status, headers, out = _json(405, {"error": f"{path} takes {takes}", "code": "METHOD_NOT_ALLOWED"})
    return status, {**headers, "Allow": takes}, out


class Handler(BaseHTTPRequestHandler):
    server_version = "concordance/3"
    sys_version = ""                    # the Python version is nobody's business
    timeout = 60                        # seconds a silent socket may hold its thread; a check in progress is not timed by it

    def _read(self) -> Tuple[bytes, Optional[Tuple[int, Dict[str, str], bytes]]]:
        """(the body, None), or (b"", the refusal). A length is a whole number or the request is refused: int() of any
        other text raised, and a read of a negative one waited for ever."""
        if self.headers.get("Transfer-Encoding"):
            return b"", _json(411, {"error": "send a Content-Length; a chunked body is not read", "code": "LENGTH_REQUIRED"})
        stated = (self.headers.get("Content-Length") or "0").strip()
        if not (stated.isascii() and stated.isdigit()):
            return b"", _json(400, {"error": "Content-Length is not a whole number", "code": "BAD_REQUEST"})
        if len(stated) > 12 or int(stated) > MAX_BODY:
            return b"", _json(413, {"error": f"the body is over {MAX_BODY} bytes", "code": "TOO_LARGE"})
        return self.rfile.read(int(stated)), None

    def _answer(self, method: str) -> Tuple[int, Dict[str, str], bytes]:
        raw, refusal = self._read()
        if refusal:
            return refusal
        u = urlsplit(self.path)
        body: Dict[str, Any] = {}
        # /mcp and /notary read the raw bytes themselves; /notary refuses a deep or broken body by its own rules
        if method == "POST" and raw and not u.path.startswith("/mcp") and not _notary_path(u.path):
            try:
                body = json.loads(raw)
            except (ValueError, RecursionError):
                return _json(400, {"error": "the body is not JSON", "code": "BAD_REQUEST"})
            if not isinstance(body, dict):
                return _json(400, {"error": "the body is not a JSON object", "code": "BAD_REQUEST"})
        return route(method, u.path, parse_qs(u.query), body, self.headers, raw, u.query)

    def handle(self) -> None:
        try:
            super().handle()
        except ConnectionError:                      # a kept-open connection closed by its caller: no request, no fault
            self.close_connection = True

    def _serve(self, method: str) -> None:
        try:
            status, hdrs, out = self._answer("GET" if method == "HEAD" else method)
        except (ConnectionError, TimeoutError):      # the caller went away
            self.close_connection = True
            return
        except Exception:                            # ours: the log gets the traceback, the caller gets an answer
            traceback.print_exc()
            status, hdrs, out = _json(500, {"error": "internal error", "code": "INTERNAL_FAILURE"})
        self.send_response(status)
        for k, v in hdrs.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        if method != "HEAD":
            self.wfile.write(out)

    def do_GET(self):     # noqa: N802
        self._serve("GET")

    def do_HEAD(self):    # noqa: N802
        self._serve("HEAD")

    def do_POST(self):    # noqa: N802
        self._serve("POST")

    def do_DELETE(self):  # noqa: N802
        self._serve("DELETE")

    def log_message(self, *a):  # quiet
        return


# ── the watchdog ─────────────────────────────────────────────────────────────────────────────────────
# A second, independent way to stay alive. systemd restarts a process that stops saying WATCHDOG=1, and this one says it
# only after its own read of /health answers, so a process that cannot serve goes quiet, whatever froze it. Cells stop a
# stuck read from freezing this process; this is for what nobody thought of. Plain NOTIFY_SOCKET datagrams, no dependency.
def _notify(message: bytes) -> bool:
    """One datagram to systemd. With no socket named it does nothing, and a socket that fails is a beat that did not
    reach it: systemd restarts on that, which is the right way for it to fail."""
    path = os.environ.get("NOTIFY_SOCKET", "")
    if not path:
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.sendto(message, "\0" + path[1:] if path.startswith("@") else path)
    except OSError:
        return False
    return True


def _self_read(address: Tuple[str, int], timeout: Optional[float] = None) -> bool:
    """Does this process's own /health answer, within its own short timeout? Through the socket, as anyone would ask."""
    conn = http.client.HTTPConnection(address[0], address[1], timeout=SELF_READ_S if timeout is None else timeout)
    try:
        conn.request("GET", "/health")
        answer = conn.getresponse()
        return answer.status == 200 and json.loads(answer.read()).get("ok") is True
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def _beat(address: Tuple[str, int]) -> bool:
    return _self_read(address) and _notify(b"WATCHDOG=1")


def _beats_every(usec: int) -> float:
    """A quarter of the window systemd gives. Reads start on the beat, so after a notify the third read starts three
    beats on and ends at most SELF_READ_S later, inside the window while SELF_READ_S is under a beat: two failed reads
    survive. A third failed read is four beats, the whole window, and does not."""
    return usec / 10 ** 6 / 4


def _watchdog(address: Tuple[str, int], every: float, stop: threading.Event) -> None:
    """Read on a steady beat, counted from when each read starts, so a slow read does not push the next one out."""
    while True:
        began = time.monotonic()
        _beat(address)
        if stop.wait(max(0.0, every - (time.monotonic() - began))):
            return


def _start_watchdog(address: Tuple[str, int]) -> Optional[threading.Thread]:
    """Beat when systemd asks for it, which it does by naming a socket and a window. Otherwise nothing starts."""
    usec = os.environ.get("WATCHDOG_USEC", "")
    if not os.environ.get("NOTIFY_SOCKET") or not usec.isdigit() or not int(usec):
        return None
    stop = threading.Event()
    thread = threading.Thread(target=_watchdog, args=(address, _beats_every(int(usec)), stop), name="watchdog", daemon=True)
    thread.stop = stop                  # type: ignore[attr-defined]
    thread.start()
    return thread


def serve(host: str = "127.0.0.1", port: int = 8000, background: bool = False):
    """Serve with reads in cells (cells.py): what holds Python's global lock must not hold this process. Before it
    binds, the one read-write open of the store file rolls back a write a crash interrupted (notary.recover); with
    no file it opens nothing."""
    note = _notary.recover()
    if note:
        print(note, flush=True)
    srv = ThreadingHTTPServer((host, port), Handler)
    use_cells()
    bound, bound_port = srv.server_address[:2]
    _start_watchdog(("127.0.0.1" if bound in ("", "0.0.0.0") else bound, bound_port))
    if background:
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        return srv
    print(f"concordance API on http://{host}:{port}/  (MCP at /mcp)")
    srv.serve_forever()


__all__ = ["serve", "route", "Handler"]
