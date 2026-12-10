# Reading a verdict

What each part of a reply means beyond the table in the README, and the rules behind it.

## How much of the tolerance was spent

HOLDS is not binary either. Every band carries `used` — the share of its tolerance the claim spent — and the
derivation returns a `trace`: the chain shot like an OTDR, one event per step with its depth, its loss, and
whether it reflected (a counterexample) or went dark. `trace.budget` names the tightest step; a chain that
clears at 98% of its allowance is one you redo before you build on it.

## What a survival is worth

A HOLDS also carries `trust`: the Bayesian discount on a survival, from the recorded benchmark counts —
Beta(1+FP, 1+n−FP) on the false-pass rate (today: 1,858 cases, 0 FP → mean 0.05%, 95% upper 0.16%). A
survival updates belief; a counterexample sets it to zero; `trust` is the prior on survival itself, from
counts rather than confidence.

## Rounding at the edge of a band

No band is narrower than the arithmetic that draws it. A value stated in words earns half a unit in its last
stated place, and every check recomputes in doubles (about 16 figures), so a true value written to 15 or more
figures, or one sitting exactly at the edge of its window, could fall outside by the engine's own rounding. Such a
claim is held, and the band says by what: `band.rounding` is the allowance (eight parts in 2^52 of the value,
unless the check declares its own) and the detail says the claim was not checked more closely. A check whose own
value is looser than a double judges its verdict once more against a more exact one, whichever way the first went,
and records which (`recomputed_as`, `unrounded_sum`). Mathematics asks its exact forms at sixty digits
(`settled_exactly`), and their answer stands in place of the doubles' both ways: a true value the doubles lost is
confirmed, and a false one they confirmed is refuted. "0.1 + 0.2 = 0.30000000000000004" is BROKEN: the result
gives `exact_value` and `figures_right`, and no band, since nothing was measured in doubles. A verdict the two
agree on is recorded as it always was. A check whose value is a constant times a product of powers does the same:
a circle's area and circumference, a sphere's volume and surface, a cylinder's and a cube's volume, a rectangle's
area, kinetic energy, the rule of 72, an hourly wage from a salary and a conversion by factors are one law,
written once (`verifiers/product_law.py`). Each records it with its own constant and powers (`shared_law`), and
where a claim is stated in figures the exact forms are asked the question the doubles answered. A check that
works in doubles and nothing else cannot do this: there a false value inside the engine's own rounding still
holds, and says it was not checked more closely.

## When it was given

A reply that gives a judgement (`verify`, `audit`, `scribe`, `ledger_verify`) says when it was given:
`judged_at: {"utc": "2026-12-04T19:07:31Z", "epoch": 1796411251, "clock": "host"}`. The instant is read from the
one clock the whole core reads (`concordance_core/clock.py`), which is the host's own; nothing outside the host
checks it, and `clock` says so. It is put on after the verdict and any seal are finished, so it is in the reply
and in no sealed record, and no check reads the clock. The engine asks no network for the time.

## Marks in plain text

Bold marks do not hide a claim. A pair of `**` that wraps something on one line (`15% of 200 is **30**`,
`**Total:** 2 + 2 = 4`) is set aside before any claim of any kind is read, and the quote in the reply is the
text as you wrote it. A power sign is never taken for a mark (`2**3`, `2 ** 3`). Other marks are not set aside:
a value in `__`, `*`, `_`, backticks, `~~` or `<b>` gets no verdict.

It checks arithmetic and formula application. It does **not** judge whether a correct dose is safe, a
correct abatement is lawful, or a correct payment is affordable; those caveats ride in the receipt headline.

## Documents: a missing fact, a unit, an expression

A step that reads its claim but lacks one fact gets no verdict: its trail entry names the fact (`need`) and the
limit the facts given still prove (`limit`). A step bound to that output is then checked against the limit, where
its check declares it takes one (`<input>_limit`; today the gain in `electrical.miller_input_capacitance`). It can
be refuted, it is never confirmed, and its entry names the step where the fact is missing (`guidance.awaits`), so
one answer there settles every step below it. The reply itself lists each such question once, at the step where
the fact is missing (`asks`: the step, the `need`, the question, an example to send), so a caller need not read
the trail. A document's reply and a plain claim's reply carry the same list.

A bound number keeps its unit. A check records the unit of the value it recomputed, and a field's name ends in the
unit it reads (`battery_wh`, `area_m2`; for `<x>_value`, the unit written beside it in `<x>_unit`). Where both are
units the engine knows and they differ, the number is not put in: kWh wired into a field that reads Wh is correct
arithmetic about the wrong quantity, and every step of it would confirm. The step gets no verdict; its entry names
both units (`unit_mismatch`), the reply asks which was meant, and where the factor table can check the conversion
it names the step that would (`route`). Nothing is converted for the caller and nothing is refuted. Where either
unit is not one the engine knows, nothing is said and the bind resolves as it always did.

A bound expression is the text that was confirmed. A confirmed equality hands on `expr_a` and `expr_b`, a derivative
`function` and `claimed_derivative`, an antiderivative `integrand` and `claimed_antiderivative`, each as the text
the step was given. The next step binds it (`"bind":{"MATH_VERIFY.function":"d1.claimed_derivative"}`) and need not
type it again, and what a caller typed in a bound field is not read. Nothing printed back from a value crosses a
bind. The step that takes the text reads each name in it by its own `variables`. An equality held only to a stated
precision hands on the numbers it compared and no expression.
