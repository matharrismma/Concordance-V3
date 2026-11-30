# Changelog

This project versions three surfaces together under semver — the Python library, the MCP tool set,
and the receipt format. See `docs/VERSIONING.md`.

## Unreleased
- Fiber timing, the hollow core and the OTDR: nine photonics checks. A hollow-core fiber carries light in air (group
  index about 1.003 against 1.468 in silica), which total internal reflection cannot hold - `optics.critical_angle`
  reads an air core BROKEN, "no TIR" - and the engine had no check for what does. `photonics.propagation_delay`
  (t = n_g L / c: 4.90 us per km in glass, 3.35 in hollow core), `latency_reduction` (1 - n_g/n_ref, a fraction: hollow
  core cuts the delay 31.7% and raises the speed 46.4%, so a claim that IS the speed gain n_ref/n_g - 1, the "47% lower
  latency" headline among them, is refused with that said; a percent is refused as not a fraction),
  `thermal_delay_drift` (TCD L dT), and `antiresonance` (a membrane's resonances lambda_m = 2 t sqrt(n^2 - 1) / m,
  between which a hollow core guides; it locates a resonance, it does not price a loss). For the OTDR:
  `otdr_distance` (c t / (2 n_g): a hollow-core fault 10 km out, read with the glass IOR, is shown at 6.83 km),
  `otdr_resolution` (c tau / (2 n_g)), `otdr_range` (c / (2 n_g f_rep)), `otdr_bidirectional_loss` (the mean of the two
  one-way readings, each of which carries half the backscatter step across the joint, so a claim that is one direction
  alone is refused with that said: a joint into hollow core, whose backscatter is some 30-46 dB weaker, reads about
  +15 dB one way and a gain the other) and `otdr_reflectance` (BC_1ns + 10 log10(tau / 1 ns) + 10 log10(10^(H/5) - 1);
  dropping the "- 1" misreads a 1 dB peak by 4.3 dB). Each claim is judged by band() at its default window, or at the
  window its own literal earns (`claimed_literal`, `hedged`); the resonance order is read by THE RULE.
  `tests/test_fiber_checks.py` (45). No benchmark case reaches them, for the reason the explicit formula gave: a golden
  pair grows the cited 1,796, so `tools/unreached.py` lists each with that reason and they join at the next benchmark
  version. `docs/schemas.json` is left as it was, as then; the live schema is derived from the code and takes the new
  fields (pinned in the tests).
- The target's own installer runs the ship. `deploy/install.sh` started from the box's checkout is the deployed
  commit's copy, and bash keeps reading that file after the checkout replaces it, so a change to the installer never
  ran on its own first ship: 4fb6b23's install line gained the `time` extra, the started copy installed without it,
  and the gate rolled the ship back. Once the target commit is checked out, the script now hands the rest of the ship
  to that commit's copy (run from `<DEST>.install.sh`, beside the checkout, which no checkout or rollback reaches),
  once, and only when it differs from the started copy and `bash -n` parses it; the record the started copy made
  stays, so a failure still rolls back to what the ship replaced. The first ship that carries this still runs the
  copy already deployed; every later change to the installer runs on its own first ship.
- One tz database on every machine, named in the record. `calendar_time.utc_offset` read zones through `zoneinfo`,
  which takes the machine's own tz database: Linux and macOS ship one of whatever release the OS last updated to, and
  Windows ships none, so the same claim (New York at UTC-4 on 4 July 2024) read HOLDS on Linux, macOS and a Windows
  machine that had `tzdata`, and INCOMPLETE on Windows without it - found by `tools/seal_portability.py`'s first run on
  four machines, the only verdict among 1,796 cases that differed. Zones now come only from the `tzdata` package,
  pinned in a new `time` extra (`tzdata==2026.6`, IANA 2026f), never the machine's: without it the check declines
  everywhere, naming the extra; a name that is not an IANA zone (a path among them) declines naming the release; and
  the step's detail names the release (the seal keeps a step's detail, not its data; the data carries
  `tz_database` too) so a receipt says which tz data it read. Every install line (CI,
  `deploy/install.sh`, README, RUNBOOK, CLAUDE.md) adds `time`. A tz release is data that changes, so moving the pin
  is a deliberate change of its own. As with any change to a verifier, calendar_time's memo entries miss once.
- Seal portability. `tools/seal_portability.py` fingerprints every benchmark case the way the public door seals it
  and compares machines; `.github/workflows/seal-portability.yml` runs it on Linux x86_64, Linux aarch64, Windows and
  macOS arm64. Any verdict that differs fails; any seal that differs fails unless `tools/seal_portability_known.txt`
  names it with its cause. Twelve are named: margins sealed from the C maths library's last bit (exp, a float power,
  asin, erf, the normal quantile), which differs between platforms; the sealed record carrying no such bit is the
  next change.
- A certificate binds the claim's direction. `certificate.binds` bound a certificate to the inputs its check read, so
  a valid proof that 97 is prime under a claim that 97 is NOT prime bound as well as under the true claim; until
  cb7177a the engine read claimed_prime "false" as true and sealed exactly that receipt as HOLDS, and the stranger's
  file passed it (CERT ok, BIND ok). Now, given the step's status, a step that reads CONFIRMED must claim what its
  certificate proves, the claim read by the verifier's own true/false rule; a MISMATCH step may still carry a proof
  its claim agrees with, since another check in the step can refute it. `docs/verify_receipt.py` binds the same way
  with its own copy of the reader, importing nothing; the two agree on all 72 combinations of certificate, claim and
  status in `tests/test_certificate.py`, and the old receipt, re-made and re-hashed, reads CERT ok and BIND FAIL.
  RECEIPT_SPEC §4d says so. A root or a solution is its own claim, bound by its value as before.
- A true/false is read as it is written. Verifiers read a claimed or given true/false with `bool()`, which reads every
  non-empty text as true, so a claim written "false" was read as the claim it denies: "97 is not prime", sent as
  `claimed_prime: "false"`, read HOLDS "97 is prime (matches claim)" on the public door, and of the 208 true/false
  claims the benchmark's true cases carry, 188 written as the text of their opposite held, in 38 domains (the benchmark
  sends only real booleans, so its 0 false positives never saw it). game_theory had met this and fixed it in its own
  module. Now THE RULE (`verifiers/_integer.py`) has one reader, `_exact_bool`: a JSON true or false, or the text
  true, false, yes or no (any case, trimmed) read as written; a number (0 and 1 among them), any other text and null are
  malformed and read SYSTEM_ERROR; an optional flag names the default an absent field takes. Every packet read goes
  through it: 175 `bool()` reads in 38 files, the reads that went around `bool()` (sound_law's claim by truthiness,
  linguistics' and scale_base's as an argument, count_residual's trigger), and game_theory's and the explicit
  formula's own readers, so the explicit formula's text "false" now reads as the claim false, BROKEN, where it read
  SYSTEM_ERROR. game_theory still reads "no" as false, as its review of 2026-10-02 decided, and no longer takes 0 or
  1. The named miss in tests/test_number_theory_mode.py (137 claimed_prime "false" read HOLDS) is closed. Two checks
  never read their claim: `agriculture.rotation_compatible` held a compatible rotation claimed not compatible, and the sound laws
  held a regular correspondence claimed not regular; both read it now. Measured over the 208 claims: the real opposite
  and the text of the opposite each read BROKEN 208 of 208, the text of the claim HOLDS 208, a number SYSTEM_ERROR 208;
  over 2,190 other cases (938 benchmark domain and check cases, every domain empty and with a wrong key, 89 packets
  given but missing fields, the 765 stick seal steps) no verdict, step status, seal, shared law or certificate moved.
  `tests/test_exact_booleans.py` pins the reader, those cases, and a walk that no verifier reads a packet field
  through `bool()` again.
- A no-verdict step keeps its check's own reason. `derivation._reduce_domain_results` gave every step with no
  applicable check one line, "no applicable secular verifier for this domain/artifact", whatever the check had said:
  the explicit formula past 356 had worked out that the zeros cannot hear that far and to lower X, and calc_chain's
  Kind B framing (its question, the structure it needs, an example and the route) never reached the trail's
  `guidance`. Now the step names each check and its reason, as a verdict's detail does, with its data and its
  refutations; only a domain no check answered at all keeps the generic line. `verifiers.base.dispatch` no longer
  calls a given artifact absent: one that fires no rule names the fields it was given. Measured over 2,190 cases
  (938 benchmark domain and check cases, every domain empty and with a wrong key, 89 packets given but missing
  fields, the 765 stick seal steps): no verdict, step status, seal, shared law or certificate moved, and 482 of the
  483 no-verdict steps now give their check's own reason. A decline's data is never bound: a bind reads a source
  only once it is confirmed. `tests/test_no_verdict_reason.py` (6); the dispatch pin in
  `tests/test_verifier_consistency.py` now names the fields.
- The zeros give the primes: `number_theory.explicit_formula`, ported from concordance-2 (9735558). From the 10,000
  stored zeta zeros alone (data/zeta_zeros.jsonl) it reads the prime powers up to X two ways, the explicit formula's
  staircase (von Mangoldt 1895) and Landau's formula's spectrum (1912), each windowed against the Gibbs ringing, and
  checks both against the sieve; the step's height names the prime. A reading counts only when it is clearly a
  prime-power step or clearly none, so with all the zeros it confirms through X = 356 and gives no verdict from 357;
  100 zeros cannot hear every number to 30. Both formulas are theorems with or without RH, so this shows the stored
  zeros reproduce the primes and is no evidence for RH. NUM_VERIFY {explicit_formula_to, claimed_zeros_give_primes
  or claimed_primes, explicit_formula_zeros?}; domain aliases explicit_formula and zeros_to_primes. Its fields read
  by THE RULE: concordance-2 confirmed explicit_formula_to 100.7 (read as 100), claimed_zeros_give_primes "false" (a
  non-empty text is true, so a claim that the zeros do not give the primes confirmed) and a claimed list ending 29.5
  (read as 29); here the first two read SYSTEM_ERROR and the third BROKEN. The roots and powers it names are exact
  integers (Newton on integers, division), never round(). Fake zero tables with the right density (smooth, jittered,
  shifted) never confirm. `tests/test_explicit_formula.py` (18). No benchmark case reaches it: a golden pair would
  grow the cited v2.2.0 count of 1,796 and the measurements MEASURED.md takes over those cases, so it is listed in
  `tools/unreached.py` with that reason and joins at the next benchmark version.
- Certificates: a proof of the verdict anyone can re-check without this engine, the pattern bbchallenge sealed BB(5)
  with, ported from concordance-2 (d3c4a0f, cf07081, b369b4f) as `verifiers/certificate.py`. A primality check for
  2 <= n <= 10^12 carries a factor for a composite and a Pratt/Lucas proof for a prime; a polynomial root carries its
  coefficients and the rational root; an exact solution of A x = b carries A, b and x. The proof rides the trail and
  the sealed record (RECEIPT_SPEC section 4d), and `docs/verify_receipt.py` re-checks it by arithmetic with its own
  copy of the checker (`CERT`), and with `--spec` binds it to the inputs the step checked (`BIND`). Until now that
  file proved a record is the one sealed; a certificate lets it re-confirm the verdict itself. Concordance-2's
  checker accepted four forgeries, measured: "17.9 is prime" carrying 17's proof, "2 is a root of x - 2.5", a
  coefficient written true, and a valid proof for 17 in a record about 19. Here every integer is a JSON integer and
  every rational the text p or p/q, the certificate is bound to the checked spec, and the checker refuses what is past
  its bounds. `tests/test_certificate.py` pins those four and 19 more forgeries as refused by both checkers, holds the
  two checkers to the same answer on 3,000 random mutations of valid certificates, and certifies every n to 3,000 and
  300 more to 10^12 in agreement with the primality check. The memo entries of number_theory, polynomial and
  linear_algebra miss once.
- The log scale summed. `H = k * sum(p * log_b(p))`, the p-weighted sum of the shared law's levels with k = -1, was
  written out four ways in three verifiers: Shannon entropy and the binary entropy inside a binary symmetric
  channel's capacity (information_theory, base 2), the Shannon diversity index (ecology, base e) and the von
  Neumann entropy (quantum_computing, base 2, eigenvalues at or below 1e-15 left out). It now lives beside the law
  as `log_scale.entropy`, each term p * (k * log_b(p)) and the terms added by Python's sum() from 0.0, and each
  check records `shared_law` with the summed `law` text (RECEIPT_SPEC section 4c). Measured over 14,000 random,
  true and broken inputs, and the 60,000 forward and inverse cases again: no status changed anywhere, and three
  things moved. A certain outcome (H = 0) read -0.0 in Shannon and von Neumann entropy, so its detail said
  "-0.000000 bits"; it reads 0.000000 now (777 results). Ecology added its terms one at a time, which lands on
  the exactly rounded sum of its own terms in 5,403 of 22,867 distributions measured; the shared sum lands there
  in all 22,867, so 1,670 of 3,000 diversity indices move by at most 12 units in the last place, in the data only,
  with every status and detail as before. The binary entropy and every nonzero Shannon and von Neumann entropy are
  the same bit for bit. A control that adds the terms by a plain loop moves about 1,700 results in each of the
  three checks, so the comparison sees a move of one unit in the last place. As with any change to a verifier,
  every memo entry of these domains and of every domain whose closure reads log_scale misses once.
- The log scale read backwards. `value = reference * b^(level / k)`, the shared law turned round, was written out
  separately thirteen times in eleven verifiers: a distance from its distance modulus (k = 5, base 10), a Richter
  amplitude ratio (base 10), the Elo odds ratio in the expected score and the rating update (k = 400, base 10), a
  note's frequency (k = 12, base 2, reference 440 Hz), a subnet's addresses (base 2), what remains after half-lives
  (geology, k = -T, base 2) or e-folds (nuclear decay, Beer-Lambert, an RC charge, logistic growth, base e), the
  Boltzmann factor (k = k_B T, through thermal_scale and so chemistry) and the Magnus saturation vapour pressure
  (reference 6.112 hPa). It now lives beside the forward law as `log_scale.inverse`, and each check records
  `shared_law` with the same `form` and the backward `law` text (RECEIPT_SPEC section 4c). The arithmetic is the
  same bit for bit: bases 10 and 2 are the power operator and base e is math.exp; the level is divided by k only
  when k is not 1, so a /8's 2 ** 24 addresses stay an exact integer; the reference multiplies last. Geology wrote
  0.5 ** (t / T) and the law writes 2 ** (t / -T); `tests/test_log_scale.py` pins the two equal wherever the suite
  runs. Measured: 28,000 random, true and broken inputs through all fourteen functions, and the 32,000 forward
  cases again, give identical status, detail and data before and after; a control that computes base-10 powers as
  exp(x ln 10) changes 4,764 of them, all in the four base-10 checks. Left as they are, and why: compound interest
  and discounting (economics, finance, public_finance, real_estate) and trophic efficiency take their base from
  the claim, so it is no scale's constant; Poisson's e^-lambda is a normalisation, not a level; the phonon
  occupation uses expm1, a different function. As with any change to a verifier, every memo entry of the
  nineteen domains whose closure reads log_scale (acoustics, archaeology, astronomy, chemistry, cybersecurity,
  ecology, electrical, electrochemistry, geology, materials_science, meteorology, music_theory, neuroscience,
  nuclear_physics, optics, photography, photonics, sports_analytics, thermodynamics) misses once and stays on
  disk unread.
- One law, many constants. `level = k * log_b(value / reference)` was written out separately fifteen times in
  eleven verifiers (acoustics, optics, electrical, neuroscience x3, electrochemistry, thermodynamics x2 through
  thermal_scale, photography, cybersecurity, archaeology x3, meteorology), each with its own constant. It now
  lives once in `verifiers/log_scale.py`; each check supplies its own `k`, base and reference and records
  `shared_law {form, law, base, k, reference}` in its data, and the sealed record carries it (RECEIPT_SPEC
  section 4c), so a receipt names the law and the constants that grounded the check. The arithmetic is the same
  bit for bit: 32,000 random and broken inputs through all sixteen functions give identical status, detail and
  data before and after (`tests/test_log_scale.py` pins each function against its old formula). A record from a
  check that applies no shared law is unchanged.
- Every other verifier reads a claimed or input integer the same way, so no verifier drops a fraction or takes a bool for an integer through int(), round(), math.floor, math.ceil or math.trunc: `tools/integer_probe.py` and its walk each find nothing, and both known lists are empty. An input with a fraction, a bool or other text reads SYSTEM_ERROR, naming the field, and a claimed value with a fraction stands as written and reads BROKEN: a claimed occupant count of 109.25 or a claimed subnet host count of 254.25 reads BROKEN where it read HOLDS, and a year, a key length, a CIDR prefix, a MIDI note or a polynomial coefficient with a fraction reads SYSTEM_ERROR where it read HOLDS. Shor's period is the value whose validity is claimed, so a period with a fraction is no period: claimed valid reads BROKEN. Inputs that int() took through float() now refuse what float() let through: '2.0' and true for a trophic level count, a nucleon count or a game's strategy index read SYSTEM_ERROR where they read HOLDS or BROKEN. A claimed count given as the text of a 401-digit whole number reads as that integer and so BROKEN in architecture and construction, where it declined. claimed_minimal_terms given as other text reads SYSTEM_ERROR where it read INCOMPLETE. Twenty roundings of real values the checks compute (Meeus's calendar floors, the ceilings of counts of whole things, a repeat count, the Riemann-Siegel table size) are named in `tests/integer_fields.json`, each with a test. The benchmark reads 1796 of 1796, every verdict as before, and its counterexample count stays 955. `base.py` now reads its exponent digits through the shared module, so it is in every domain's memo closure, and every memo entry misses once and stays on disk unread. `tests/test_exact_integers_rest.py` holds every case.
- combinatorics, periodic_table, atomic, number_theory, wordcraft and operations_research read every claimed or input integer as the exact integer it writes, never by dropping its fraction or taking a bool for one. They read through mathematics' two readers, now one shared module (`verifiers/_integer.py`): an input with a fraction, a bool or other text reads SYSTEM_ERROR, naming the field, and a claimed value with a fraction stands as written and reads BROKEN. So P(5,2) claimed 20.9 and iron claimed atomic number 26.5 read BROKEN where they read HOLDS; P(5.5,2) claimed 20, iron claimed 'twenty-seven' or '26.0' and hydrogen claimed true read SYSTEM_ERROR where they read HOLDS, and P(5,2) claimed true where it read BROKEN. A quantum number with a fraction is invalid, so a set with n 2.7 claimed valid reads BROKEN and claimed invalid HOLDS, and m_l true reads SYSTEM_ERROR, as does m_l given as other text, which read invalid. A claimed text with a fraction, which int() refused, reads BROKEN, and a claimed count written '3.0' reads SYSTEM_ERROR, as '20.0' did. Mathematics reads exactly as before, its refusal sentence included. `tests/test_exact_integers.py` holds every case. The benchmark still reads 1796 of 1796 with no false positive and no false negative, and its counterexample count, which `/capabilities` reports from `data/benchmark_last.json`, moves from 954 to 955: the number_theory golden's false spec claims an inverse of 15.5, which int() read as 15, the true inverse of 3 mod 11, so that check confirmed inside a packet that read BROKEN on its other checks, and now it is a counterexample. As with any change to a verifier, every memo entry of these domains, of mathematics and of physics, whose closures now read the shared module, misses once and stays on disk unread.
- A polynomial claim that states its ring and generators can be read. Through mode polynomial, or mode number_theory or a MATH_VERIFY packet holding generators or ring, a claim gives gcd or lcm as a list of two or more polynomial texts, claimed_gcd or claimed_lcm as a text, generators as a list of names and ring as ZZ or QQ, and the answer compares up to a unit: plus or minus one over ZZ, any nonzero rational over QQ, and zero equals only zero. So gcd(x**2 - 1, x - 1) = x - 1, which reads INCOMPLETE as an equality, reads HOLDS with ring QQ and generators [x], as does the claim 2*x - 2, and the gcd of y - x and x - y is x - y and y - x alike with [x, y] or [y, x]. Over ZZ the gcd of 2*x + 2 and 4*x + 4 is 2*x + 2 or -2*x - 2, and x + 1 reads BROKEN. A text must be a polynomial by its form, read on its syntax tree before anything is evaluated: the generators, numbers, signs, sums, products, division by a number and powers to a whole number. A missing field, another ring, a symbol outside the generators and any other text read INCOMPLETE and say what to state, so a text whose value is a polynomial and whose form is not reads INCOMPLETE too, as exp(0)*x does. The verify tool's mode enum gains polynomial, so the tool hash `/capabilities` reports moves, and there is no ninth tool. No benchmark case reaches this mode, so the moat and `tools/unreached.py`'s count do not move and `MEASURED.md` says so.
- Mode number_theory reads a number as the exact integer it writes: an int, a finite float with no fraction or a text of an integer, and never a bool, a fraction or anything not finite. So {factorial: 5.9, claimed_factorial: 120} reads SYSTEM_ERROR where it read HOLDS, as do {gcd: [12.7, 18], claimed_gcd: 6}, {gcd: [true, 2], claimed_gcd: 1}, {gcd: '24', claimed_gcd: 2}, which was read digit by digit, {is_prime: 17, claimed_prime: 'false'}, since claimed_prime must be a real boolean, a binomial or modulo of more than two values, and {gcd: [12, 18], claimed_gcd: 6, lcm: [4, 6], claimed_lcm: 99}, since a spec holds one claim. {gcd: [12, 18], claimed_gcd: 6.9} reads BROKEN where it read HOLDS, with the computed value in the data, since it is a number the answer is not. The domain number_theory has its own reads and is not closed: {gcd_a: 48.7, gcd_b: 36, claimed_gcd: 12} still reads HOLDS through NUM_VERIFY, and `MEASURED.md` names the rest. As with any change to `verifiers/mathematics.py`, every mathematics memo entry misses once and stays on disk unread. A verdict no longer rests on a value the claim never bound, on a side of a limit the claim never named, or, in mathematics' number_theory mode, on a fraction dropped from a number; and a polynomial claim that states its ring and generators can be read.
- A limit is read from both sides, and at a finite point only for a form on an allow-list. Limit mode takes an optional `direction`, '+', '-' or '+-', and absent means both: Abs(x)/x at 0 = 1 reads BROKEN where it read HOLDS, Abs(x)/x at 0 dir + = 1 reads HOLDS, sides that disagree read BROKEN for every claimed value with left and right in the data, and 1/x**2 at 0 = oo reads HOLDS where it read BROKEN, since a value compares by equality before any subtraction. limit and Limit answer through the same helper and refuse anything else, so limit(Abs(x)/x, x, 0) = 1 reads INCOMPLETE. Claims that now need a stated side: a function that leaves the reals on one side where sympy's sides disagree, as Abs(x)*(1 + sqrt(x))/x at 0 = 1. sympy's sides can agree and be wrong, as on 1/(exp(acot(x)) - exp(pi/2))**2 at 0 = oo, so off the list a limit at a finite point reads INCOMPLETE, true ones with the false and even with a stated side: x*sin(1/x) at 0 = 0 and x**x at 0 = 1 read HOLDS before this, and tan(x) at pi/2, floor(x) at 1 and sin(1/x) at 0 lose their readings. The list holds plain real numbers alone, settles each value by a read and never by sympy's is_zero, and keeps a cut out of a cut, so x + log(2) at 0 = log(2), anything holding I and anything at a point past 10**6 read INCOMPLETE. The list reads every sum, call and non-integer power for a hidden zero, and a read must keep its digits, so a zero that is 0 everywhere is off it wherever it stands: (sin(a)**2 + cos(a)**2 - 1)/x**2 at 0 = 0 and ((a + 1)**2 - a**2 - 2*a - 1)/x**2 at 0 = 0, which read BROKEN though each is true, read INCOMPLETE, as do log(1 + x**7)/x**7 at 0 = 1, sin(x**70) at 2 = sin(2**70) and x + exp(exp(x)) at 50 = 50 + exp(exp(50)), which read HOLDS. A form with a pole has every other part rational at the point, so exp(x)/(x - 1)**2 at 1 = oo, (exp(x) - E)/(x - 1) at 1 = E and sin(x)/(x - a) at b = sin(b)/(b - a) read INCOMPLETE where they read BROKEN or HOLDS, and a form that cancels more than 10 digits at the point is off the list, so cosh(x) - sinh(x) at 100 = exp(-100) reads INCOMPLETE where it read HOLDS. A non-integer power of a power is off the list at any finite point, so sqrt(x**2) - 1 at -1 = -2, a false HOLDS, and sqrt(x**2) at -2 = 2, a true one, read INCOMPLETE, and (sqrt(x**2) - 2)**2/(x + 2)**2 at -2 = 1 where it read BROKEN. Abs and sign are placed by where they stand and never by value, so Abs(x)/(Abs(x) + x) at 0 dir - = 0 reads INCOMPLETE. Limit reads the function simplified at oo and -oo, as it did, so a finite reading there stands as before in every spelling. An infinite reading confirms only in a rational function with rational coefficients at a rational point, where zero is decidable: 1/x**2 at 0 = oo and 1/(x - 1/3)**2 at 1/3 = oo read HOLDS where they read BROKEN. Anywhere else a claim equal to one reads INCOMPLETE, true ones with the false, where it read BROKEN: log(x) at 0 dir + = -oo, 1/sqrt(x) at 0 dir + = oo, exp(1/x**1000) at 0 dir - = oo, 1/x**2 + sin(x) at 0 = oo, 1/(x - sqrt(2))**2 at sqrt(2) = oo, a/x**2 at 0 = oo*sign(a) and x at oo = oo. x at oo = 5 stays BROKEN. A limit-mode claim that spells neither limit nor Limit moves by this only where a reading equals it, so (cosh(x)**2 - sinh(x)**2 - 1)*x at oo = 0 stays a false BROKEN. Limit refuses an infinite reading at any point, and limit where the claim wrote the infinity, so Limit(log(x), x, 0) = 5, limit(x, x, oo) = 5 and x at limit(x, x, oo) = 5 read INCOMPLETE where they read BROKEN, and 1/x at limit(x, x, oo) = 0 where it read HOLDS. A claimed limit inside an AccumBounds reads INCOMPLETE. A decimal in a limit reads as what it writes, so sign(3*x - 0.3) at 0.1 = 1 reads BROKEN where it read HOLDS. In prose, right-hand and left-hand at the head of a claim, the start of the text after at most the or a, state the side, with or without side after them, as do right side and left side, and one-sided and any other word naming a side directly before limit of extract nothing, with any dash. Anywhere else prose reads no side and writes direction 'unstated', read as both sides: where they disagree a claim equal to one side reads INCOMPLETE, naming direction, and a claim equal to neither reads BROKEN, so the limit of e^(-1/x) as x approaches 0 is 0, a false HOLDS, and for positive x, the limit of e^(-1/x) as x approaches 0 is 0, a true one, read INCOMPLETE, and the limit of e^(-1/x) as x approaches 0 is 5 stays BROKEN. Where the sides agree nothing moves. The list is measured by a slow sweep, not proved, and MEASURED.md gives its counts. A verdict no longer rests on a side of a limit the claim never named.
- A pole written two ways reads as one, on proof. The equality guard compares pole bases as written, so 1/(y + x) = 1/(x + y), 1/(x - y) = -1/(y - x), 1/(2*x - 2*y) = 1/(2*(x - y)), 1/(x*y) = (1/x)*(1/y), 1/(x**2 - y**2) = 1/((x - y)*(x + y)) and 1/(x**60 - y**60) = 1/((x**30 - y**30)*(x**30 + y**30)), each true, read HOLDS where they read BROKEN. The guard itself is unchanged and there is no new refusal: a compare can only lift its BROKEN, and only on proof, for a rational function with rational coefficients written out on each whole side, so a term that cancels and a call that evaluates away cannot hide a pole from it. It proves by multiplying and never by factoring: each side's unmatched factors are multiplied out sparsely and the two products must be one polynomial up to a nonzero rational. A claim it cannot prove keeps its BROKEN, the true ones with the false: a float, a non-rational constant, a non-polynomial base, anything off the list, a claim past the term bound, or a power's multiplicity the written factors drop. So x/x = 1 and (x**2 - 1)/(x - 1) = x + 1 do not move, and 1/(x**2 - 2*x*y + y**2) = 1/(x - y)**2 and 1/simplify(y + x) = 1/(y + x) stay BROKEN though each is true. The exact-decimal and stated-precision paths confirmed without reading the guard, and now every confirm reads this answer: 0.1*x/x + 0.2 = 0.3 reads BROKEN where it read HOLDS, as does x/x*3.14159 = 3.14 stated to 3.14, and so does a pole in a term 0 multiplies inside a window, so a removable singularity no longer reads HOLDS by arithmetic or inside a window. A confirmed equality keeps its plain detail when a side is no rational function of its free symbols or past 500 estimated terms, and when the proof lifted it.
- A verdict no longer rests on a value the claim never bound. gcd and lcm are read over exact rationals alone, as the fold of sympy's two-argument function, so a third number is never read as a generator and a sequence of one reads as its absolute value: gcd(12, 18, 5) = 1 and lcm(4, 6, 5) = 60 read HOLDS where they read BROKEN, and = 6 and = 12 read BROKEN where they read HOLDS. A gcd or lcm of anything else, a Poly or degree on generators nobody named, and a degree or Poly with a free symbol inside Sum, Product, Subs, limit, solve, solveset or a definite integral, or in modes system, limit and solve, now raise `UnboundRefused` before the call runs and read INCOMPLETE in every mode, with a reason that says what would bind them. So Sum(gcd(k, 12), (k, 1, 4)) = 4, Subs(gcd(x, 12), x, 6) = 1, gcd(x, x + 2) = 1, gcd(12.0, 18.0) = 1, gcd(y - x, x - y) = x - y, degree(Poly(x**2 + y**3)) = 2 and degree(x**2 + 1, x + 1) = 0 no longer read HOLDS, and a true polynomial claim such as gcd(x**2 - 1, x - 1) = x - 1 reads INCOMPLETE with them. A passing check beside an unbound one no longer carries a packet to HOLDS, and an unbound step never hides a false one in a chain or a system.
- A process that freezes is restarted, whatever froze it: `serve` tells systemd `WATCHDOG=1` by the plain `NOTIFY_SOCKET` protocol only after its own read of `/health` answers, and `deploy/nh-v3.service` sets `WatchdogSec=150` with `NotifyAccess=main`, long enough that two failed reads survive and a busy engine, which answers late, is not killed for it. The memory wall stands outside the cells: `MemoryMax=1G` with `OOMPolicy=continue`, from the measured PSS of the front, the forkserver and four cells. `deploy/install.sh` keeps a record of the previous commit and unit until the service has held past WatchdogSec with MainPID and NRestarts unchanged, and any failure, each `set -e` exit among them, checks that commit out in place, restores the unit, restarts and reports `/health`. Nothing moves or deletes data/ or .env on any exit, so a seal written during the hold survives, and a failed gate leaves `data/benchmark_last.json` as it was. Any failure on a cell's pipe ends that cell and reads as ERROR, and a cell does not outlive its forkserver.
- A read the window could not stop no longer stops the engine. `serve()` runs every read in a worker process the front can kill (`concordance.cells`), so one bad read costs one cell, the rest of the engine keeps answering, and it comes back by itself. A stuck cell is killed at the window and sheds to the same ERROR as before; a used cell retires after `CONCORDANCE_CELL_READS` reads and an idle one after `CONCORDANCE_CELL_IDLE_S` seconds, new cells fill the space, and never more than `CONCORDANCE_VERIFY_WORKERS` are alive. A cell that dies, cannot start or sends what cannot be read is ERROR, never a verdict. Cells read and write nothing, so seals, the ledger and the CAS stay in the front, and sympy never enters it: a sympy value leaves a cell as the string JSON prints for it, and a numpy value leaves as it is. The moat reads the same through cells on all 1,796 cases, 0 false positives and 0 false negatives. Library use stays on its threads and importing starts no process. As with any change to `derivation.py`, every domain's memo entries miss once and stay on disk unread. Measured in `MEASURED.md`.
- A claim's stated precision belongs to the claim. A literal written beside a claim sets its window only when it is the number the claim states, compared in the claim's own unit up to float representation; any other literal can only narrow, and the data says it was not the claim's, so a structured request can no longer hand a false claim a window it never stated. `window_for` now requires the claimed value, every reader goes through that test (`base.literal_is_claim`), and the hedged flag widens only a literal that passed. The equation extractors state the value plus its residual over the slope against the value itself, wherever a float can carry that sum; where it cannot, the residual stands alone with no literal. `band()` never counts a value that is not finite as inside: a finite recomputed value against a claim not finite is a mismatch, a recomputed value or a window not finite is an error, and every consumer of a band result keeps an error an error, so could-not-compare is neither a pass nor BROKEN. The memo fingerprint of each domain now hashes the import closure of its verifier and of the runner, plus `derivation.py`, so a change to any module a verdict reads moves the key: every domain's entries miss once and stay on disk unread.
- The parser refuses a value with no meaning at the node that built it: anything holding zoo, nan or AccumBounds or an infinity nobody wrote, so a later step cannot collapse it into an ordinary number; a written oo stays legal. In a MATH_VERIFY or PHYS_VERIFY packet a refused text removes only the passing checks beside it, so a false or erroring check still reads. In mathematics' numeric mode a value not finite as a float passes no comparison, and a finite value against a claim not finite reads as a mismatch. The memo's fingerprint for mathematics and for physics now covers verifiers/mathematics.py, so a verdict stored under older source is not served: each such entry misses once and stays on disk unread. scribe reads each recompute's composite verdict, so a claim refused or errored in any step reads UNCHECKED, and neither reads CONVERGED nor leaves its writer clean. Deferred objects and the other forms the run names stay open.
- Security: text from a request is never evaluated. One parser, `mathematics.parse_expression`, reads every expression by walking Python's ast and building sympy objects, so no request text reaches `sympify`, `parse_expr` or any sympy entry that parses a string, in any verifier; a refused text never reads HOLDS.
- Post-quantum durable receipts (`concordance-receipt/3.1`, additive). Beside the Ed25519 COSE
  statement, a receipt now carries `attest.pq`: an **ML-DSA-65** (FIPS 204, module-lattice / Regev's
  LWE) signature over the same canonical record bytes, binding the same `content_hash`. Ed25519 rests
  on a problem a quantum computer breaks; ML-DSA's hardness survives it, so a receipt proves its
  integrity permanently (crypto-agility: both ride together — Ed25519 for today's tooling, ML-DSA for
  permanence). `CONCORDANCE_PQ_ISSUER_KEY` enables it; `docs/verify_receipt.py` reports a `PQ-SIG`
  line and a receipt is "durable" when it passes; `transparency.pq_envelope` + `signing.pq_*` (the
  `cryptography` library's vetted FIPS 204 implementation — never rolled); RECEIPT_SPEC §2d. The
  golden receipt and conformance suite now pin the PQ signature too.

## 3.0.0a1 — 2026-10-24
- Receipt format named and pinned as an open standard, `concordance-receipt/3.0` (the version rides
  in the attestation's `spec`). The COSE_Sign1 statement now carries the registered CWT Claims
  header (RFC 9597, label 15) with CWT claims (RFC 8392: `iss` = kid, `sub` = content_hash, `iat`),
  so a SCITT-aware consumer reads it directly; the same verdict is also emitted as an in-toto
  Statement v1 in a DSSE envelope (`attest.in_toto`) for in-toto/SLSA consumers. The record's
  `content_hash` is unchanged. `tools/mint_golden_receipt.py` + `tests/test_receipt_conformance.py`
  validate the committed golden and reject tampered copies with the no-import `docs/verify_receipt.py`.
- Packaging and listings prepared (owner publishes): PyPI metadata and `[project.urls]`;
  `server.json` MCP-registry manifest; `docs/RUNBOOK.md` "Publishing and listings (owner only)".
- Harness adapters under `integrations/` (`concordance-integrations`, outside the lean core): a
  DeepEval metric + an autoevals/Braintrust scorer, a LangGraph/AutoGen verify node, and a
  Guardrails validator. One rule — `HOLDS` passes, `BROKEN` fails, everything else abstains (a claim
  the engine could not test is never scored a failure).
- Monte-Carlo fuzz (`tools/mc_fuzz.py`, seeded) over the engine invariants: no false certify, every
  seal re-verifies, bounded time and memory per verify, adversarial text never crashes or seals
  garbage. It found and this fixes a ReDoS: a long digit run made several extractor patterns
  backtrack for tens of seconds. `audit._clamp_digits` collapses any run longer than `MAX_DIGITS`
  (40) before recognition — removing only numbers the engine would never check, so the
  zero-false-positive guarantee is untouched. Pinned by `tests/test_redos_guard.py` and
  `tests/test_mc_fuzz.py`.
- Governance: `docs/VERSIONING.md` (semver across the three surfaces, deprecation policy) and
  `tests/test_public_api.py` (pins the tool set, the receipt spec id, the semver shape of the
  version, and the public exports; fails if the current version has no changelog entry).
- Recall: unit-anchored slot-fillers for Newton's second law (`x_force_units`) and kinematics
  (`x_kinematics_units`, with m/s-vs-m/s² lookaheads) reach claims the word-order regexes miss, any
  order, each slot exactly once — recall grows, 0 false positives unchanged.
- Interchange: `transparency.agentledger_pob` maps a receipt to the AgentLedger proof-of-behavior
  shape (`payload_hash`/`result_hash`/`prev_hash`, signed by the record's COSE_Sign1, chained on the
  engine's ledger); `seal_fetch` carries it at `attest.agentledger`. RECEIPT_SPEC §2c.

## 3.0.0a0 — 2026-10-23
- Core carved from v2 (`concordance-2`): 32 top-level modules, 8 MCP tools, stdlib HTTP API; the .org
  application (`witness`) calls it over HTTP and registers its own verifiers via entry points.
- Coverage: compound sentences report the unchecked clause; slot-fillers quote tight spans.
- Packet schemas generated for every domain; `SCHEMA_ERROR` names the field and its nearest valid name.
- `public_finance` verifier (amortization with interest-only prefix, issuance gross-up, ad valorem,
  depreciated value, abatement ladder, PV).
- `concordance.scribe`: many-writer claim matrix, SVD disagreement axis, recompute verdicts, UNDERDETERMINED.
- Benchmark v2.2.0: 1,669 cases over four tiers, 0 false positives; mutation tool.
- `compose.py`: documents as trees of sealed steps (`bind` inputs to earlier outputs), one root hash,
  parents, `/s/<root>?html=1` tree page with whole-chain re-check. Driven by a synthetic memo only.
- License: MIT.
- Transparency: `transparency.py` mints COSE_Sign1 (Ed25519) statements over every served record and logs them
  on Rekor as `rekord` entries (Rekor re-verifies the signature on admission); `attest` rides beside the record
  in `seal_fetch` / `/s/<hash>` and the receipt and tree pages; `python -m concordance keygen`;
  `tools/publish_seals.py` flushes pending entries; `docs/verify_receipt.py` checks hash, signature, log entry
  and Merkle inclusion with no Concordance import; `docs/RECEIPT_SPEC.md`. The v2 in-toto/DSSE `envelope.py`
  and `tools/publish_seal.py` are removed — one statement format, not two.
- Inverted reading — not a truth engine: `band()` / `bound()` in verifiers.base; `refutations` manifest and
  `read` sentence per verdict, sealed into the record; counterexamples (recomputed value, band, off_by) first-class;
  receipt page shows bands; scribe `narrow_way` (eliminated / surviving / [min, max] bracket). 68 verifier
  modules converted (260 checks), verdicts and tolerances unchanged; benchmark reports band coverage (50.6%).
- Context loop closed on every door: `airlock.strip_fields` de-identifies free-text fields in packets and
  documents with one stable map; `reveal_deep` puts context back into the response (never the seal);
  `context` in every verify/discern/scribe result names what travelled and where it was reapplied. Scribe
  writers see only the skeleton; `drafts_revealed` is the user's copy. compose strips title/labels/prose.
- Margin and trace: every band carries `used` (share of tolerance spent); each step a `margin`; each
  derivation a `trace` (OTDR view: distance = depth in `uses`, event = pass | reflection | dark, used, off_by)
  and a `budget` (the worst event), sealed into the gate details and shown on the receipt page.
- `bucket.py` — the smallest bucket: a verdict memo keyed by (packet bytes, domain, engine version, verifier
  source fingerprint); hits are served and labelled on the trail, trace, record and page; errors never memoised.
- `trust` on every HOLDS: Beta(1+FP, 1+n−FP) from `data/benchmark_last.json` (`tools/benchmark.py --record`),
  mean and 95% upper bound on the false-pass rate, in capabilities and the verify response.
- Plugins declare `STRATUM`; the scripture verifier pack (witness/canon) registers as `scripture`, pure.
- `CLAUDE.md`: working notes and the non-negotiables for anyone (or any agent) working in this repo.
