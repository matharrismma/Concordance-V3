"""How well the language side of `audit` reads a labelled set of AI-style paragraphs (data/language_eval.txt).

For each kind of flag (superlative, unnamed authority, hedge, opinion, dated event, count): precision (the flags that
match a label of the same kind, by overlapping span) and recall (the labels a flag of that kind found). Then the
claims the text contradicts (labelled «B|…»): how many read BROKEN, and how many BROKEN verdicts fell anywhere else
(false BROKEN). Then how much of the text nothing read: clauses `not_read`, and how many of those name a domain.

    PYTHONPATH=src python tools/language_eval.py           # exit 1 on any false BROKEN
    PYTHONPATH=src python tools/language_eval.py --misses  # also list every miss and every extra flag
    PYTHONPATH=src python tools/language_eval.py --set heldout   # the set written before the 2026-12-19 rules
    PYTHONPATH=src python tools/language_eval.py --set all       # both; the gate runs this
    PYTHONPATH=src python tools/language_eval.py --residue [FILE ...]   # what nothing read, grouped: the next rules
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

os.environ.setdefault("CONCORDANCE_MEMO", "0")          # a measurement is never served from the memo
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from concordance_core.audit import audit  # noqa: E402
from concordance_core.config import EngineConfig  # noqa: E402

KINDS = {"S": "superlative", "A": "unnamed_authority", "H": "hedge", "O": "opinion", "D": "dated_event", "C": "count",
         "N": "attribution", "R": "citation", "U": "ambiguous"}
SETS = {"first": "language_eval.txt", "heldout": "language_eval_heldout.txt"}


def parse(line: str):
    """(plain text, [(kind letter, start, end)]) from a line with «K|…» labels, which may nest."""
    out, stack, spans, i = [], [], [], 0
    while i < len(line):
        ch = line[i]
        if ch == "«":
            j = line.index("|", i)
            stack.append((line[i + 1:j], len("".join(out))))
            i = j + 1
            continue
        if ch == "»":
            k, s = stack.pop()
            spans.append((k, s, len("".join(out))))
            i += 1
            continue
        out.append(ch)
        i += 1
    assert not stack, line
    return "".join(out), spans


def load(name: str = "first"):
    genre, items = "", []
    for line in (ROOT / "data" / SETS[name]).read_text(encoding="utf-8").splitlines():
        if line.startswith("# genre:"):
            genre = line.split(":", 1)[1].strip()
        elif line.strip() and not line.startswith("#"):
            text, spans = parse(line)
            items.append((genre, text, spans))
    return items


def _where(text: str, phrase: str, sentence: str) -> int:
    s0 = text.find(sentence) if sentence else -1
    p = text.find(phrase, max(s0, 0))
    return p if p >= 0 else text.find(phrase)


def main(show: bool, name: str = "first") -> int:
    cfg = EngineConfig(skip_schema_validation=True)
    tp = {k: 0 for k in KINDS.values()}
    fp = dict(tp)
    fn = dict(tp)
    broken_expected = broken_found = false_broken = 0
    clauses = not_read = named = 0
    asked = unasked = wrong_asks = 0
    asked_by = {}
    notes = []
    items = load(name)
    for n, (genre, text, spans) in enumerate(items, 1):
        r = audit(text, cfg, seal=False)
        labels = [(KINDS[k], s, e) for k, s, e in spans if k in KINDS]
        hit = [False] * len(labels)
        extra = set()
        for f in r.get("flags") or []:
            p = _where(text, f["phrase"], f["sentence"])
            a, b = p, p + len(f["phrase"])
            j = next((j for j, (k, s, e) in enumerate(labels) if k == f["kind"] and s < b and a < e and not hit[j]), None)
            if j is None:
                fp[f["kind"]] += 1
                extra.add((f["kind"], re.sub(r"\s+", " ", f["sentence"]).strip()))
                notes.append(f"  extra {f['kind']:<17} #{n} '{f['phrase']}'")
            else:
                hit[j] = True
                tp[f["kind"]] += 1
        for j, (k, s, e) in enumerate(labels):
            if not hit[j]:
                fn[k] += 1
                notes.append(f"  miss  {k:<17} #{n} '{text[s:e]}'")
        want = [(s, e) for k, s, e in spans if k == "B"]
        broken_expected += len(want)
        for res in r.get("results") or []:
            if res["status"] != "MISMATCH":
                continue
            q = re.sub(r"\s+", " ", res["claim"]).strip()
            p = text.find(q)
            if p >= 0 and any(s < p + len(q) and p < e for s, e in want):
                broken_found += 1
            else:
                false_broken += 1
                notes.append(f"  FALSE BROKEN #{n} '{q}': {res['detail'][:120]}")
        # the questions back to the writer: every finding asked about once, and how many rest on a wrong flag
        qs = r.get("questions") or []
        asked += len(qs)
        for q in qs:
            asked_by[q["kind"]] = asked_by.get(q["kind"], 0) + 1
            wrong_asks += (q["kind"], q["about"]) in extra
        findings = sum(1 for x in r.get("results") or [] if x["status"] in ("MISMATCH", "DECLINED"))
        unasked += max(0, findings - sum(1 for q in qs if q["kind"] in ("broken", "declined")))
        for row in (r.get("coverage") or {}).get("sentences") or []:
            for c in row.get("clauses") or [row]:
                clauses += 1
                if c["status"] == "not_read":
                    not_read += 1
                    named += "nearest_domain" in c
    print(f"language set {name} ({SETS[name]}): {len(items)} paragraphs, {sum(len(s) for _, _, s in items)} labels")
    print(f"{'kind':<18}{'labels':>7}{'flags':>7}{'right':>7}{'precision':>11}{'recall':>8}")
    labelled = [k for k in KINDS.values() if tp[k] + fn[k]]
    unlabelled = {k: fp[k] for k in KINDS.values() if k not in labelled and fp[k]}
    for k in labelled:
        flags, labels_k = tp[k] + fp[k], tp[k] + fn[k]
        prec = f"{tp[k] / flags:.0%}" if flags else "-"
        rec = f"{tp[k] / labels_k:.0%}" if labels_k else "-"
        print(f"{k:<18}{labels_k:>7}{flags:>7}{tp[k]:>7}{prec:>11}{rec:>8}")
    ta, fa, la = (sum(tp[k] for k in labelled), sum(fp[k] for k in labelled),
                  sum(tp[k] + fn[k] for k in labelled))
    print(f"{'all':<18}{la:>7}{ta + fa:>7}{ta:>7}{ta / max(ta + fa, 1):>11.0%}{ta / max(la, 1):>8.0%}")
    if unlabelled:
        print("kinds this set does not label (flags not scored): " + ", ".join(f"{k} {v}" for k, v in unlabelled.items()))
    print(f"contradicted claims: {broken_found} of {broken_expected} read BROKEN; false BROKEN: {false_broken}")
    print(f"clauses: {clauses}; not read: {not_read} ({not_read / max(clauses, 1):.0%}), of which {named} name a domain")
    print(f"questions: {asked} (" + ", ".join(f"{k} {v}" for k, v in sorted(asked_by.items())) + f"); broken or "
          f"declined claims left unasked: {unasked}; asked about a phrase no label marks: {wrong_asks}")
    if show:
        print("\n".join(notes))
    return 1 if false_broken else 0


def _shape(clause: str) -> str:
    """A clause's shape, for grouping the residue: its first verb-like word and whether it carries a number."""
    words = re.findall(r"[A-Za-z][\w'’-]*|\d[\d,.]*%?", clause)
    verb = next((w.lower() for w in words[1:] if re.fullmatch(r"[a-z]{3,}(?:s|ed)|is|are|was|were|has|have|had", w)
                 and not w.lower().endswith("ss")), "-")
    has_num = any(w[0].isdigit() for w in words)
    return f"{verb}{' + number' if has_num else ''}"


def residue(names, paths) -> int:
    """The growth loop of the language plan (Phase 3): every clause that nothing read, grouped by the domain its words
    name and by its shape, largest group first, so the next rule is written for the most common miss. Rules are
    written by a person from this list and measured on a set written after them; nothing is generated here."""
    cfg = EngineConfig(skip_schema_validation=True)
    texts = [(n, t) for n in names for _, t, _ in load(n)]
    texts += [(str(pth), para) for pth in paths
              for para in re.split(r"\n\s*\n", Path(pth).read_text(encoding="utf-8")) if para.strip()]
    groups = {}
    total = 0
    for src, text in texts:
        r = audit(text, cfg, seal=False)
        for row in (r.get("coverage") or {}).get("sentences") or []:
            for c in row.get("clauses") or [row]:
                if c["status"] != "not_read":
                    continue
                total += 1
                dom = (c.get("nearest_domain") or {}).get("domain", "no domain")
                groups.setdefault((dom, _shape(c["text"])), []).append(c["text"])
    print(f"residue: {total} clauses nothing read, in {len(groups)} groups (domain named, verb + number)")
    for (dom, shape), rows in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        print(f"{len(rows):>4}  {dom:<20} {shape}")
        for x in rows[:3]:
            print(f"        {x[:110]}")
    return 0


if __name__ == "__main__":
    if "--residue" in sys.argv:
        extra = [a for a in sys.argv[sys.argv.index("--residue") + 1:] if not a.startswith("--")]
        sys.exit(residue(list(SETS), extra))
    name = sys.argv[sys.argv.index("--set") + 1] if "--set" in sys.argv else "first"
    if name == "all":
        sys.exit(max(main("--misses" in sys.argv, n) for n in SETS))
    sys.exit(main("--misses" in sys.argv, name))
