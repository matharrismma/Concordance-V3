# The benchmark — the bound behind "0 false positives" (v2.12.0)

A universal zero-false-positive claim is stronger than a finite benchmark can establish, so the claim is
bounded and the bound is this package. **Reproduce:** `PYTHONPATH=src python tools/benchmark.py --json`.

Four tiers, all labelled, FP and FN reported separately (a missed truth is never hidden in an accuracy figure):

| tier | cases | source |
|---|---|---|
| derivation | 60 | equality / inequality / derivative, ported from 1.0's public benchmark (v1.0.0, unchanged) |
| domain | 2 per registered domain | `data/domain_goldens.json` — one true and one false packet per verifier module; `--check` fails the build if a domain lacks a pair |
| lighthouse | 798 (+126 skipped by policy) | the v1 engine's template-generated, perturbation-labelled datasets (`data/benchmark_lighthouse_v1/v2.jsonl`), run unchanged against these verifiers; rows needing execution of caller-supplied code are skipped and counted; one labelled policy disagreement is listed in `tools/benchmark.py` |
| check | one true (and usually one derived false) per **named check** | `data/check_goldens.jsonl`, harvested from the test suite by `tools/harvest_goldens.py`; the false golden is the true packet with its claimed value perturbed ×1.37 and is kept only if the engine actually rejects it |

**Language (a separate measure, not a tier).** The benchmark above is packets. Plain prose is measured by
`tools/language_eval.py --set all` over two labelled sets of invented AI-style paragraphs (`data/language_eval.txt`,
`data/language_eval_heldout.txt`; 120 paragraphs, 339 labels). It reports, per kind of flag, precision and recall;
how many claims the text itself contradicts read BROKEN; **false BROKEN, which must be 0** (the `language` gate in
`tools/check.py` fails otherwise); and how much of the text nothing read. Latest numbers: `MEASURED.md`, measurement 17.
Nobody else publishes what they did not check; this does, clause by clause.

**Mutation evidence.** `tools/mutate.py --sample N` flips one operator token in N random verifier modules
and reports whether the benchmark or the per-domain tests go red. Equivalent mutants exist (an error-message
string, a symmetric balance both sides of which are negated); the score is published in `MEASURED.md`
rather than rounded up.

**What it does not establish:** anything outside these packets. Most cases are the engine's own regression set:
the check tier's false goldens are kept only when the engine already rejects them, and the domain and check tiers
were written alongside the verifiers they test. So 0 FP / 0 FN here says the engine still does what it did, not how
often it is right on documents nobody here wrote. That needs a blind set from outside, scored as three numbers:
wrong claims caught, right claims wrongly rejected, and claims nothing read (the language measure's `not_read`). A verifier with a check no case reaches is
unmeasured; `tools/harvest_goldens.py` and the mutation score are how that gap is found.
