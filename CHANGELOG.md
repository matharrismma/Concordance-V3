# Changelog

This project versions three surfaces together under semver — the Python library, the MCP tool set,
and the receipt format. See `docs/VERSIONING.md`.

## Unreleased

- A curve against its wave (2026-12-29): `elliptic_curves.curve_and_wave` checks, at one prime, a claimed count of points
  on an elliptic curve over Q and the claimed coefficient of its modular form, exactly. Given the form as an eta product
  it multiplies it out and compares the two sides with no theorem; without one it cites modularity (2001). Bad primes are
  declined. Benchmark v2.13.0: 1,918 cases (+2 by hand), 0 FP, 0 FN. `tests/test_curve_and_wave.py`. MEASURED.md, measurement 19.

- Prime counts past the sieve (2026-12-29): `number_theory.prime_counting` counted to 2e7 and declined past it. Now, to
  10^300, a claimed count is held to the window |pi(x) - li(x)| < sqrt(x) ln(x) / 8 pi. Outside reads BROKEN with the
  window. Inside reads PARTIAL, never HOLDS, because a count one off the true one is inside too. `data.rests_on` names
  what the window stands on: to 1.101e26 the zeros checked to height 3e12 (Johnston, 2022), past it the 2026 Lean proof
  of the Riemann hypothesis, cited and not re-run. A float is refused past the sieve. Benchmark cases unchanged.
  `tests/test_prime_count_window.py`. MEASURED.md, measurement 18.

- A quote's total, said the way a quote says it (2026-12-20): the "N items at $X each" reader takes "totaling", "for a
  total of", "comes to", "adds up to", "amounting to", and "@" as the per-item marker. An outside review found
  "40 chairs at $125 each, totaling $5,500" read nothing while "totals $5,500" read BROKEN. Suite 15,331 passed;
  benchmark 0 FP / 0 FN; language sets unchanged, 0 false BROKEN. `tests/test_audit_extract.py` (+6).

- Front page names what `/mcp` serves: this engine's eight tools, by name (an outside review, 2026-12-20, found
  people reaching narrowhighway.com/mcp and expecting the whole house). `docs/BENCHMARK.md` says plainly that most
  cases are the engine's own regression set (the check tier's false goldens are kept only when already rejected), so
  0 FP / 0 FN is not accuracy on outside documents; the next measure is a blind outside set scored three ways.
  Benchmark re-run: 1,916 / 0 FP / 0 FN.

- Language plan, Phases 2 to 4 (2026-12-19): `audit` flags three more kinds, all CANNOT_CHECK — `attribution` (a named
  source), `citation` (author-year, doi, URL, chapter:verse; nothing is fetched) and `ambiguous` (a time with no anchor,
  an acronym never spelled out) — each with a question back to the writer. The unnamed-authority, superlative, count
  and dated-event readers are wider (trade and crowd names; any -s/-ed verb before a count, never a measure; any -est;
  any past tense before a date). An acronym or reference a check read is not also flagged. A held-out set,
  `data/language_eval_heldout.txt` (60 paragraphs, 195 labels), was committed before the rules;
  `tools/language_eval.py --set first|heldout|all` and `--residue [FILE ...]` (what nothing read, grouped: the growth
  loop). The `language` gate runs both sets. Held-out recall 37% → 96% (an upper bound, see the note), precision 97%,
  false BROKEN 0. `docs/BENCHMARK.md` has the language measure; `tests/test_language_phase2.py` (42). MEASURED.md,
  measurement 17.

- Plain sentences (2026-12-19): two readers. `part_of` reads a part or multiple in words before a number ("half of 90 is
  45", "two thirds of 90 = 60", "twice 7 is 14") and the question form ("is half of 90 45?", "is half of 90 is 40 true?").
  `simple_interest` (slotfill.MONEY) reads I = P·r·t in any word order when the words "simple interest" are there,
  including "Is the simple interest on $12,000 at 6% for 3 years $2,160?"; a question's quote keeps its "Is ... ?" so a host that
  re-reads the quote alone reads the same claim. The structured-form template no longer drops a
  word that acts on a lone number: "half of 90 workers is 40" offers `<Half of 90 workers>` = 40, not 90 = 40.
  `tests/test_plain_sentences.py` (35). MEASURED.md, measurement 16.
- The scribe tool's description now says how a packet takes each writer's value: the literal "<value>" in a step's
  spec, or a `claimed_value` field. Without it every cell reads UNCHECKED, and the description never said so
  (tool map review, 2026-12-19).
- One front door (2026-12-19): `deploy/Caddyfile.com.snippet` sends narrowhighway.com's `/` to V3 for every caller, not only
  browsers asking for HTML, and rewrites `/index.html` to `/`. curl, crawlers and link previews were getting the old landing.
- Help first (2026-12-18): `audit()` adds `crisis: true` and `help` (the crisis words and two lines: 988, findahelpline.com)
  when `text.is_crisis` reads the text as a cry for help; never sealed. The front page shows it above the report, and its
  footer always carries both lines. `deploy/nh-v3.service` adds About, Contact and For agents to the host links. The
  inner function is `_audit`. `tests/test_front_page.py` (+1).
- Front page (2026-12-18): `CONCORDANCE_FRONT_LINKS` ("path|label" pairs, ";"-separated, same-site paths only)
  adds an "Also on this site" list, so the host can point to its own pages. Unset on a bare install: no section.
  `deploy/nh-v3.service` sets it to the sky page on narrowhighway.com. `tests/test_front_page.py` (+1).
- Group theory (2026-12-18): a new domain, `group_theory` (aliases `dihedral`, `symmetry_group`), packet
  `GROUP_VERIFY`, for chains of symmetry moves in the cyclic groups Z<n>/C<n> and the dihedral groups D<n> (the
  n-gon's symmetries, order 2n). Four exact checks: `composition` (a word of moves multiplies out to the claimed
  element), `order`, `inverse` (x·y = e) and `commute` (a·b = b·a). A word is read left to right as a product, so no
  action convention enters; a mismatch carries the recomputed normal form (r^k or r^k s) as the counterexample. Pure
  stdlib, a pure-stratum domain. Benchmark v2.12.0: 1,916 cases (+10 by hand: one domain pair, one pair per check),
  0 FP, 0 FN. `tests/test_group_theory.py` (9) checks every word over {r, s} up to length 10 (2,046 words) against
  D4 as permutations of the square's corners. MEASURED.md, measurement 15.

- Questions back to the writer (2026-12-16): the audit report carries `questions`, one per finding it could not let
  stand (a broken claim, one resting on a broken claim, a declined claim, a missing fact, a flag, an unread clause that
  names a domain), most pressing first, at most 12. Fixed templates keyed to the finding, filled with the writer's own
  words; a question never gives the recomputed answer. The front page lists them under "Questions for you" and folds a
  broken claim's working behind a toggle. Under each question an answer box holds the sentence it is about: the
  writer rewrites it, the whole text is checked again, and the report shows the verdict before and after. Response
  only; the seal is unchanged. MEASURED.md, measurement 14.

- The front page reads a report aloud (2026-12-16): a Listen button under the sample and under your own report. The
  words are built from the report alone (verdict, sentence counts, each checked claim, each flag), the same every time.
  The page asks the host for a voice at `GET /speak?text=` one line at a time; when every line comes back as audio it
  plays that, otherwise it uses the browser's own speech. The engine holds no voice, no key and makes no outbound call:
  on narrowhighway.com `/speak` stays on v2, which voices lines in the owner's ElevenLabs voice (a line already voiced
  replays for anyone; a new one is voiced only for the owner, by v2's rule). Only the front page's CSP adds
  `media-src blob:`; receipt pages still play nothing. `tests/test_front_page.py` (7).

- A front page (2026-12-16): `GET /` with `Accept: text/html` serves one page: paste text, get the audit report
  (verdict, checked claims, flags, sentence by sentence, the seal link). Its sample is this engine's own unsealed audit
  of `http_api.SAMPLE_TEXT`, computed once per process, so it cannot show a result the engine would not give
  (`tests/test_front_page.py`). Every other caller still gets the JSON route list at `/`. Same CSP lock as the receipt
  page: one hashed script, `connect-src 'self'`. `deploy/Caddyfile.com.snippet` routes narrowhighway.com's `/` (browsers), `/audit`
  and `/mcp` to V3; `/s/*`, `/verify`, `/capabilities`, `/seals` and the other pages stay on v2, whose seals are already
  cited there. v2's full tool set stays at api.narrowhighway.com/mcp. The page links a seal by its `cite_url`.

- The language side, measured (2026-12-16): `data/language_eval.txt`, 60 invented AI-style paragraphs (chat answers,
  marketing copy, research summaries, biographies, news briefs, memos; ten each) with 144 labels written before any
  run, and `tools/language_eval.py`, which scores every flag kind (precision and recall by overlapping span), counts
  the contradicted claims read BROKEN and every BROKEN anywhere else, and the clauses nothing read. A new gate in
  `tools/check.py` (`language`) fails on any false BROKEN. First run: MEASURED.md, measurement 13.

- A vocabulary section in each domain (2026-12-16): every verifier module now declares `VOCABULARY`, the everyday
  words and phrases for its claims (984 across 78 domains), moved out of the one central table in `domain_resolver.py`,
  which now reads each module's section from source. Routing is unchanged: the resolver's index is byte-identical
  before and after. A domain without a section fails `tests/test_domain_resolver.py`. The auditor uses it: a sentence
  or clause that nothing read, and that one domain's vocabulary clearly fits, carries `nearest_domain` (the domain and
  the words that matched) — the reader still missing, never a verdict.

- A quotation is held to the passage it cites (2026-12-16): four or more quoted words beside a "Work chapter:verse"
  reference ('"In the beginning was the Word" (John 1:1)', 'John 1:1 says, "…"') are read (extractor `quotation`) and
  checked by `linguistics.quotation` against the passage the host's library holds. `library.passage(ref)` is new and
  optional on a library: (the words, the edition's name). Words that stand in the passage word for word hold; words
  that do not are declined with where they part, never called wrong, because another edition or translation may word
  the passage as quoted. With no library, or none that holds the passage, the claim is declined. The core ships no
  passage text. Benchmark unchanged. `tests/test_library.py`, `tests/test_language_flags.py`.

- A count is held to the items it lists (2026-12-16): "serves five counties: Ash, Birch, Cedar and Dale" lists four,
  and reads BROKEN with no outside source (extractor `list_count`, routed to the mathematics equality check, one per
  item). Read only when the list is plainly whole: a colon, dash or parenthesis after the counted noun, comma-split
  items with one final "and"/"or". A list that may be partial ("including", "such as", "etc"), an approximate count
  ("about", "at least") or an item with its own "and" ("Smith and Sons") is not read, so a wrong split never calls a
  true count wrong. The count's own claim about the world ("serves five counties") stays CANNOT_CHECK beside it.
  Benchmark unchanged. `tests/test_language_flags.py`.

- Dated events and counts are read (2026-12-16): "founded in 1987", "opened on May 4, 2004", "serves six towns",
  "employs 250 people" are flagged CANNOT_CHECK (`kind: "dated_event"` / `"count"`), with the reason and what would
  settle it (a cited record), never as wrong. A date or count that a reader took into a checked claim ("the word
  'apple' has 5 letters") is not flagged twice. The fixture now reads 6 clauses, 6 flagged, 0 not read. Benchmark
  unchanged. `tests/test_language_flags.py`.

- The language side, phase 1 (2026-12-16): `audit` now names the sentence shapes arithmetic cannot check, beside the
  unnamed authority. A superlative ("its first project", "the only bank", "the largest employer") is CANNOT_CHECK: it
  speaks for every other case and no held source covers them, so the headline cannot be HOLDS beside it. A hedge
  ("may", "reportedly", "is believed to") and an opinion, advice or forecast ("should", "must", "it is important",
  "is expected to") are UNCHECKABLE: listed, never counted as checked, never changing a verdict. All of them are in
  one list, `flags` (`kind`, `phrase`, `sentence`, `status`, `reason`); the one-day-old `unnamed_authority` key is
  folded into it (`kind: "unnamed_authority"`). `coverage.sentences` accounts for every sentence that says something:
  `checked`, `declined`, `cannot_check`, `uncheckable` or `not_read` (the residue, the text's own words), with
  `coverage.sentence_counts`; a text with nothing to check now carries it too. `audit.sentences` splits on spans of the
  text (abbreviations, initials and decimal points do not end a sentence). `audit.clauses` splits a sentence on a
  semicolon, a ", which"/", who" relative clause, and "and"/"but" before a finite verb; a sentence of more than one
  clause lists each with its own status (`clauses`), and `coverage.clause_counts` counts them. No seal moves; benchmark unchanged (1,906,
  0 FP, 0 FN). `tests/test_language_flags.py`, with an invented fixture `tests/fixtures/language_001.txt`.

- A negation inside the claim is declined, never read BROKEN (2026-12-15): "A force of 10 N on a 2 kg mass does not
  give an acceleration of 7 m/s^2" and "a $300,000 loan at 6% for 30 years never has a monthly payment of $2,100" are
  true and read BROKEN, because the slot readers stepped over the "not" and the governor looked only outside the quote.
  `audit._negation_ignored` reads the quote again with the negation made positive; the same packet means the negation
  was ignored, and the claim is declined. Readers that encode a negation ("2024 is not a leap year") are unchanged.
  `tools/negations.py` (a new gate): 24 cases, wrong verdicts 11 → 0 (MEASURED.md, measurement 12). Benchmark
  unchanged. `tests/test_negation_in_claim.py`.
- The Rust receipt checker verifies signatures (2026-12-15): `verify-rs/` now applies every rule
  `docs/verify_receipt.py` does to the Ed25519 statement (CBOR tag 18, alg EdDSA, the header claim set's and the CWT
  subject's `content_hash` against the payload, the payload against the record) and verifies the ML-DSA-65 signature
  (RustCrypto `ml-dsa` 0.1.3) where it only reported a gap before. `--public-key` / `--pq-public-key` pin the issuer's
  keys; without them only internal consistency is proven, and the CLI says so. Its golden test reads the repo's one
  fixture (its copy is deleted). `cargo test`: 24 receipt + 7 certificate tests; `verify-rs/crosscheck.py`: Rust and
  Python agree on the golden and 8 tampers (9/9). A `verify-rs` CI job runs fmt, clippy, the tests and the cross-check.
- Two false goldens claim a falsehood, not a malformed value (2026-12-15): agriculture's false golden claimed
  `claimed_zone: "7b_NOT"` and oceanography's `claimed_classification: "marine_NOT"`, values outside each verifier's
  vocabulary, so both read SYSTEM_ERROR, never BROKEN (MEASURED.md's open verifier gap). The verifiers were right: a
  malformed value is not a falsehood. The goldens now claim tomato in zone 13a (its range is 4a to 11b) and 35 ppt as
  brackish (it is marine); both read BROKEN with a counterexample. Benchmark v2.11.0: 1,906 cases, 0 FP, 0 FN; the
  benchmark's SYSTEM_ERROR count is 0 (was 2) and the band count is 1,502 of 3,061 (was 1,501 of 3,059). No verifier
  changed.

- Money sentences in any word order (2026-12-15): the loan-payment, compound-interest, LTV and DSCR readers now find
  their slots by label, whatever the word order. Four fixed-order regexes are deleted. "My mortgage is $300,000 at 6%
  for 30 years and the payment is $1,798.65 a month" now holds, and the same sentence with a wrong payment breaks.
  Two readings that called true claims BROKEN are fixed: a scale ("$300k" was read as 300) and a stated compounding
  frequency ("monthly" was read as annual). `tools/money_orders.py`: 26 cases, right verdicts 4 → 26, wrong 2 → 0
  (MEASURED.md, measurement 11). `tests/test_money_any_order.py`.
- An unnamed authority is not a source (2026-12-15): `audit` reports phrases such as "studies show", "experts agree"
  and "it is well known" in `unnamed_authority` (CANNOT_CHECK, with the reason), never as wrong. A number beside one is
  still checked, and the headline is PARTIAL rather than HOLDS. No seal moves. `tests/test_unnamed_authority.py`.
- The trace beside the seal (2026-12-13): every seal minted through `receipts.mint` now files, beside it and outside its
  hash, which checker gave the verdict: `cas/traces/<seal hash>/<trace hash>.json` names the engine version, the
  checker's commit (from the install's address, a release archive or pip's recorded commit, or from the checkout's
  HEAD read from .git's own files; "not known" otherwise, never guessed) and, for each domain on the trail, the verifier
  fingerprint and every file it hashes with its sha256, the same files bucket.py keys a remembered verdict by. The seal's
  address does not move: the same record under a changed checker keeps its one address and gains a second trace; the
  same checker sealing it again writes nothing new, because a trace holds no clock. A trace that cannot be written
  leaves the seal as it is. A verdict given while a host's library was in use says it is not traced to bytes.
  `tools/trace.py seal HASH` reads each trace against today's bytes and names the files that changed. It lives in
  `receipts.py`, which no verdict rests on, so no fingerprint, seal or count moves, and the core keeps 39 top-level
  modules. `tests/test_seal_trace.py` (33). A seal made before this has no trace.

- A key's strength has a date (2026-12-13): `cryptography.key_strength` says the years its verdict holds for, and
  `as_of` (a year or `YYYY-MM-DD`) judges one year on NIST's schedule. RSA of 2048 bits or more is acceptable through
  2030, deprecated after 2030 and disallowed after 2035 (NIST IR 8547, October 2026, Tables 2 and 4, which replace
  SP 800-57's projected 2031 end of 112-bit public keys); a shorter modulus is disallowed after 2013 (SP 800-131A);
  AES-128, -192 and -256 have no transition (IR 8547, Table 6). A dated claim may use NIST's own word: `{"cipher":
  "RSA", "key_bits": 2048, "as_of": 2033, "claimed_key_strength": "deprecated"}` holds. "strong" reads as acceptable
  and "weak" as disallowed; in a deprecated year neither is decided. A year before 2014 is not decided. An undated
  claim reads as before and now carries `periods`, `holds_through` (2030 for RSA-2048 strong) and `source`, so a seal
  of it says when it goes stale; NIST's words with no year are not decided. Benchmark v2.10.0: 1,906 cases, 0 FP,
  0 FN, with 3 new per-check rows written by hand. `tests/test_key_strength_dates.py`.
- The trace (2026-12-13): `tools/trace.py` reads a verdict back to the source bytes it rests on, and changed bytes
  forward to the verdicts. `domain D` lists the files a verdict in D rests on, each with its sha256, and the
  fingerprint they hash to: the same files, in the same order, that key a remembered verdict (`bucket.py`), so the
  list can be re-hashed by hand. `file PATH...` and `since REF` name every domain whose verdicts rest on changed
  files; a file every domain rests on is said once. `remembered` reads each remembered verdict against today's bytes
  and counts those made by code that has since changed. It reads only. What it does not reach is said in the tool: a
  host's library, and the printed source behind a table, which a verifier still names by label and not by hash.
- The Moon among the stars (2026-12-13): `ephemeris.separation` reads `"moon"`, seen from `lat`/`lon` (its parallax
  worked out; within 29" of JPL Horizons from Babylon and Cape Town) or from Earth's centre with the parallax in the
  reach, and `clock_hours` narrows any pair's window to hours on the date's own clock. Two stars join: Zavijava
  (β Virginis) and Zubeneschamali (β Librae). VAT 4956's lunar lines below β Librae and the Pleiades hold in 568/567 BC
  and are refuted 20 years earlier; its line at β Virginis fits neither (MEASURED.md, measurement 10). Benchmark
  v2.9.0: 1,900 cases.
- Whether the new crescent could be seen on an evening at a place (2026-12-12): `ephemeris.crescent`.
  `{"iso_date": "1860-01-23", "lat": 38.0, "lon": 23.7, "claimed_crescent_visible": false}` holds (Athens, q -0.48);
  the same claimed seen is refuted. Yallop's q at the best time, from the Moon of ELP 2000-82B (194 terms, its tidal
  term fitted to DE441; within 296" of JPL Horizons from 2000 BC to AD 3000) and the Sun's elements, across ΔT's
  error; held seen above q 0.6, unseen below -0.293, open between: the bounds Yallop's 271 evening records keep with
  room (MEASURED.md, measurement 9). Benchmark v2.8.0: 1,896 cases.
- A radiocarbon age read as calendar years on IntCal20 (2026-12-12): `archaeology.calibration`.
  `{"radiocarbon_age_bp": 4990, "radiocarbon_sigma_years": 30, "claimed_range": [["3936 BC", "3874 BC"],
  ["3804 BC", "3697 BC"], ["3684 BC", "3654 BC"]], "claimed_percent": 95.4}` holds; the same range for an age a century
  older is refuted. `claimed_at_least_percent` and `claimed_at_most_percent` judge any range. The curve (Reimer et al.
  2020, CC BY 4.0) ships as `concordance_core/data/intcal20.14c`, pinned by its hash; read against currycarbon's worked
  example, every range end agrees to within a year (MEASURED.md, measurement 8). Benchmark v2.7.0: 1,890 cases.
- How near two planets, the Sun or a bright star stood on a date (2026-12-12): `ephemeris.separation`.
  `{"iso_date": "-0567-06-20", "bodies": ["mercury", "mars"], "claimed_within_deg": 1}` holds, and the same claim on
  `-0587-06-20` is refuted: a planet line of the Babylonian diary VAT 4956 fits 568 BC and not 588 BC. Planets by
  JPL's approximate elements for 3000 BC to 3000 AD (Standish and Williams 1992), each given JPL's stated error half
  again; six bright stars near the ecliptic by Hipparcos and their proper motions. Measured against JPL Horizons
  (DE441) at 400 instants from -1999 to 3000: every place inside its stated error, every one of 11,200 angles inside
  the check's reach (MEASURED.md, measurement 7; `tools/planet_positions.py`). The reach is about 0.9° for Jupiter
  and Saturn, so an angle claimed closer than that is not decided. Whether the two could be seen is not checked, and
  the Moon is not read. Benchmark v2.6.0: 1,884 cases, 0 FP, 0 FN. `tests/test_ephemeris_separation.py`.

- Four checks read true records as they were written (2026-12-12), found by going through every domain for an object
  anyone can recompute against an outside record. `history_chronology.year_arithmetic` counts no year 0: it had held
  44 BC to AD 1453 at 1497 years and refused 1496, against its own `elapsed_years_bce_to_ce` and the sealed record of
  the same span; year 0 is now an ERROR. `calendar_time.day_of_week` and `leap_year` read a date in its calendar,
  Julian to 1582-10-04 and Gregorian from 1582-10-15 as `ephemeris` does, or the one `"calendar"` names: they had read
  every date as Gregorian and refused Hastings (Saturday 1066-10-14), Columbus's landfall (Friday 1492-10-12), the
  Fridays 3 April AD 33 and 7 April AD 30, and 1500 as a leap year; a date between 1582 and 1923 carries a note that
  Britain kept the Julian until 1752 and Russia until 1918. `archaeology.radiocarbon` holds the conventional
  radiocarbon age every laboratory reports (Stuiver & Polach 1977: Libby half-life 5568 yr, years before AD 1950) as
  well as the decay age at 5730 yr, names which one held, and says a radiocarbon age is not a calendar date; it had
  refused every reported age. `physical_constants` is CODATA 2022 (NIST): nine measured values moved since 2018, and
  today's value judged at its own precision was refused; `"codata": 2018` reads the old one, and the molar volume's
  note names the pressure its value is at (101.325 kPa, not 100). Benchmark v2.5.0: 1,878 cases, 0 FP, 0 FN, with 12
  new per-check cases from those records; the two per-domain and per-check goldens that held 1497 years now hold
  1496. `tests/test_records_read_as_written.py`.

- The sky checks read a year before AD 1, and check an eclipse (2026-12-12). A date may carry a signed, astronomical year
  (`-0762-06-15` is 763 BC June 15, Julian), read by `ephemeris.julian_day`, `moon_phase` and the new `ephemeris.eclipse`:
  `{"iso_date": "-0762-06-15", "claimed_eclipse": "total solar"}` holds, and an annular, partial or lunar claim on that
  date is refuted. Meeus ch. 54, measured against NASA's Five Millennium Canon on 347 eclipses from -1999 to 3000 with no
  true claim refuted and no false one held; near an edge it does not decide (MEASURED.md, measurement 6). `moon_phase`
  counts its lunations in Terrestrial Time with Meeus's T² term, so a date far from 2000 reads as near the true moon as
  a modern one. A date is a day of its own calendar (1500-02-29 is one; 1582-10-10 is not), the solstice check counts
  days by the day count, and `sunrise_sunset` reads a date that is no day as an ERROR, where it said "polar night or
  day". Benchmark v2.4.0: 1,866 cases, 0 FP, 0 FN, with 8 new per-check cases written by hand; the halt telemetry and the
  restatement audit read again (only the counts moved, 0 changes). `tests/test_ephemeris_eclipse.py`,
  `tools/eclipse_canon.py`.
- A bad input no longer reads HOLDS (2026-12-11). An outside pressure test sent wrong data, impossible premises and
  mis-built packets, as a careless or hostile agent would; each fault it found is pinned in `tests/test_adversarial_inputs.py`.
  A bearing claim more than a full turn from the true one was confirmed, because the circular difference went negative:
  10,000° and Infinity both matched 158°. A claim outside 0 to 360 is now outside the formula's range, and a claim that is
  not finite is false. A packet with a number that is not finite outside its named claims (a float inf or nan, or text
  that reads as one) confirms nothing: every confirmation drawn from it becomes an error naming the field
  (`verifiers.not_finite_inputs`, run by `verifiers.run_for_domain`); infinite load and inverter ratings had passed. NaN
  is no number at all, so a counterexample drawn from it is an error too; an infinite value may sit in a field that is a
  claim without the name (`to_value`, `true_value`), so a counterexample from it stands, as before. The mathematics
  forms read text as expressions, where `inf` is the symbol, so only their floats are judged. F = m·a and
  ½mv² take a positive mass. An abatement share past 100% or a negative full tax is outside the formula's range (a
  negative step had priced a negative payment). A schedule with one id twice, a prerequisite that names no task or a
  negative duration is refused, and so is a linear constraint on a variable with no stated value, which was read as 0.
- Scribe confirms nothing it did not recompute (2026-12-11). A packet that never takes the writer's value (no `"<value>"`
  and no `value_key` field) checked its own numbers, so three writers $3.6M wrong read CONFIRMED; such a cell is UNCHECKED
  now. A pass with a claim that had no recompute stays OPEN, never CONVERGED (`no_packet`, `no_packet_total`): agreement is
  not evidence, as the module says of its own spectrum. This reverses the rule that a claim with no packet read as it did.
- A document is checked only as far as its steps, and says so (2026-12-11). Steps that all hold under prose that says
  something of its own give PARTIAL, with `prose_checked: false` and the sentences in `unchecked_text`; a document with a
  false sentence beside one right sum had been sealed HOLDS. Labels around `{step}` references say nothing of their own
  and still hold. The plain-text audit now counts a sentence standing on its own with two content words as unchecked text,
  where it took three ("The moon is cheese." beside a right sum read HOLDS); a lead-in inside a checked sentence keeps three.
- Personal data never enters a permanent record (2026-12-11). An email given as a step id was kept in the receipt, and so
  was one in an input no check read. A packet with personal data in a step id, a `uses` entry or a field name, or an email
  address or US SSN in a value, is checked and not sealed, and a document with one stores no root (`receipts.personal_data`).
- Replies are strict JSON (2026-12-11). A value that is not finite is written "NaN", "Infinity" or "-Infinity" over HTTP
  and MCP, where a bare NaN had been sent (`validate.reply_json`). What is hashed is unchanged, so no seal moves.
- A wrong name in a math request is answered with the right ones (2026-12-11). A mode nobody has (`sum`) read SYSTEM_ERROR,
  as if the failure were ours, and a right mode with guessed fields (`left`, `right`) read INCOMPLETE with nothing to go on.
  Both are SCHEMA_ERROR now, with the modes or the fields that mode reads, and so is a request with no mode. It is read
  beside the verdict, never in place of one: a claim that was settled stands, whatever else its packet names
  (`schema.refused`). A missing artifact key names the fields that go under it. `tests/test_schema_error.py`.
- A host can keep its own receipts and route its own verifiers (2026-12-11). `audit(..., attach=...)` seals with the host's
  function, and `domain_resolver.resolve_domain(..., more=index_of(...))` reads a host's words beside this core's, whose
  answers do not move. The resolver's unused second surface is gone.
- Plain arithmetic is measured before it is made (2026-12-11): `compute` declines a text over 500 characters, and a power or
  a product whose exact result would pass the bound the math forms keep. `tests/test_compute.py`.
- The scan of Riemann's zeros sums a long even block by one Fourier transform (2026-12-11), from concordance-2. The formula is
  the same and the zeros are still counted one by one near each crossing, so it is a speed and no verdict.
  `tests/test_riemann_fft.py` holds it to the point-by-point sum.
- A packet holds only when every claim in it was checked (2026-12-10). A check that lacks an input does not run, and it
  said nothing of the claim it would have tested, so beside another check's confirmation the packet read HOLDS with that
  claim unread: a right decibel level confirmed a wrong harmonic whose number had been left out. With one claim of every
  known-true packet made false and one other field taken out, 296 of 3,096 held, in 36 domains; none does now, and every
  true packet still holds. Where everything decided is a confirmation, each claim is swapped for another and the packet is
  read again; a claim that can be swapped for anything without changing the answer was not read, so the step is
  INCOMPLETE and names it (`verifiers.base.claims_not_read`, run by `verifiers.run_for_domain` and by the math forms), and
  the gates (`engine.validate_packet`) quarantine a packet with a claim left open, where they passed it. A caller that
  sent a claim no check reads, and read HOLDS, now reads INCOMPLETE. `tests/test_every_claim.py`.
- An atom's shell and subshell capacities are both checked when both are claimed (2026-12-10); the second was passed over.
  Eigenvalues claimed as not-a-number are refused; they were confirmed.
- The Robin, Schoenfeld, Lagarias and Nicolas searches and the Turing count of zeros keep their last four results in the
  process (2026-12-10), so judging a second claim against one costs nothing. Every verdict, detail and figure is as it was.
- A host can hand the engine a library (2026-12-10): `library.use(...)`, an object that answers how a word sounds, where
  it came from and what Strong's lexicon says of a number. The word-sound, word-origin, morphology and Strong's checks
  had been looking for modules of the application this core was split from, which are not here, so they declined
  every claim that did not carry its own pronunciation or etymology. With a library they decide it. With none,
  they still decline, and the reason given says there is none. A library that cannot be read is ERROR, never a miss. A
  read in a cell that needs it is read again by the front, which holds it. No verdict is memoised while one is in use.
  The card parsers in `wordcraft` are gone with the lookups they served. `tests/test_library.py`.
- The Strong's checks say what a lexicon proves and no more (2026-12-10). No library had ever reached them here, so these
  answers were the older engine's, found on its lexicon before this one was given it. A gloss HOLDS when every word of it
  that means something stands in the definition, whole: "the horse" held for H430 on the word "the", and "hatred or
  love" for G26 on half of it. Two numbers are cognate where the lexicon derives one from the other: G25 was found inside
  G2564, and two words that both begin with a preposition were confirmed. Where the lexicon does not say, the claim is
  declined; it was called wrong. A Hebrew romanization that differs is declined (elohim, hesed and ruach were called
  wrong). An occurrence count is judged only in a text the library holds whole, and the verdict names the text.
- A word claim that was read and not settled keeps its step open (2026-12-10). `{"word": "table", "claimed_letters": 5,
  "claimed_syllables": 9}` HELD on its letters, and nobody had read its syllables. It is INCOMPLETE now, and the reason
  names what was not settled (`verifiers.base.not_settled`). The word and Strong's checks use it.
- "butter ends with an r sound" holds (2026-12-10): ARPABET writes that r and its vowel as one sound, ER.
- The package is `concordance-core`, imported as `concordance_core` (2026-12-10). It was `concordance`, which is an
  unrelated project on PyPI and also the package concordance-2 imports, so no process could hold both engines. Change
  `import concordance` to `import concordance_core` and `python -m concordance` to `python -m concordance_core`. What
  callers of a running server see is the same: the `concordance` command, the `concordance.verifiers` entry-point group,
  the `CONCORDANCE_*` settings, the receipts and their hashes, and the name the HTTP and MCP servers give.
- A piece of a number is not the number (2026-12-10). The plain-text reader took the nearest figure before a verb, whatever
  stood in front of it. `−5 + 3 = 8`, with the typographic minus, lost its sign and came back HOLDS, and the true `−5 + 3 = -2`
  came back BROKEN; `x2 + 3 = 5` was read as `2 + 3 = 5`. The minus is read now, and a figure counts only when nothing before
  it belongs to it (an operator, a bracket, a root, a letter, a decimal point, badly grouped commas). Where something does,
  the claim gets no verdict and the text is named as unread. `tests/test_a_piece_of_a_number.py`.
- A receipt page runs its own script and no other (2026-12-10). A step named `</script><script>...` ended the page's
  script and began the sender's, on the address the whole site is served from. The three values written into the script
  are escaped, and the page is sent with a Content-Security-Policy naming the one script by its hash.
  `tests/test_receipt_page_holds.py`.
- A seal's file is there whole or not at all (2026-12-10): written under another name, flushed and renamed. A damaged
  file found at a seal's address is written again instead of being taken for the seal. `ledger/verify` reports `head`,
  the newest hash, and `cut` when the last entry written is gone. `tests/test_store_whole.py`.
- One request has one share of the clock (2026-12-10). Each step had its own eight seconds and a body holds thousands of
  steps. After 30 seconds in all (`CONCORDANCE_DERIVATION_BUDGET_S`) the rest come back as not checked, which is ours
  and never a verdict on the claim. `tests/test_one_request.py`.
- MCP: a batch holds at most 20 messages; a `params` that is not an object, and a tool call without a name, get a JSON-RPC
  error where the connection was dropped. `tests/test_mcp_messages.py`.
- `GET /seals?limit=N` reads N entries, not the whole ledger.
- `docs/SEAL_SPEC.md` says what a record holds, what it does not (the packet, the time, the engine's version) and how
  numbers are written, which a checker in another language has to match.
- `server.json` no longer names the PyPI package `concordance`, which is someone else's.
- The HTTP server answers every request it can read (2026-12-10). A `Content-Length` that is not a number, a `limit`
  that is not one and a body nested past the parser's depth each dropped the connection with no answer, and a negative
  length held its thread until the caller hung up. They now get 400, the default, 400 and 400. A body over the limit is
  a 413 (it was cut short and judged empty), a chunked one a 411, a body that is not a JSON object a 400 that says so,
  and the wrong method a 405 with `Allow`. HEAD answers as GET does, without the body. A fault in the engine is a 500
  the log explains. A silent socket is let go after 60 s, and the `Server` header no longer names the Python version.
  `tests/test_http_requests.py`.
- README: the install command is the one that works. `concordance` on PyPI is an unrelated package. The counts are
  today's, and the long notes moved to `docs/READING_A_VERDICT.md`.
- Unused imports and variables are gone, and `ruff` now fails on new ones. The v2 baselines moved to `docs/plans/v2_baseline/`.

## 3.0.0a2 — 2026-12-07
- The conversion check carries angle (2026-12-07, plan D3). An angle and a rate of turning are dimensions of their
  own, A and A/T, and their units go into `compute._UNITS` from one table, `compute._PI_FACTORS`: the radian, the
  degree, the arcminute, the arcsecond, the gradian and the turn (revolution, cycle), and the radian per second, the
  degree per second, the hertz (revolution or cycle per second) and the rpm. Each factor is q * pi**n, kept exact, so
  `units.verify_conversion` opens a claim again with pi itself, by one fixed form (`_PI_CONVERSION`): each unit's
  ratio q, and pi where its factor has one, so the lookup names the law an angle conversion records. A cycle is 2 pi rad and the hertz counts cycles. That is what the SI Brochure (9th
  edition, 2019) says of them, in Table 4's notes (b) and (d) and on pp. 136-137. So "1 radian is 57.2958 degrees" and
  "60 rpm is 1 Hz" hold, and "1 Hz is 1 rad/s" is refuted, though the SI's base units write both as s^-1; the
  verdict's source says so. Until now all three were declined. Two bare degrees ("350 degrees is 177 degrees") are
  declined, because the word is also a temperature's, on scales the claim does not name. Bare "rev", "rps" and "grad"
  are left out, because the same letters name something else. `si_units._ROWS` names the new rows as a check records
  them ("degrees" is "deg", "hertz" is "Hz"), so no bind is refused on a spelling. `si_units.parse` still has no
  radian, so Hz and rad/s never meet there as s^-1. Benchmark unchanged: 1,858 cases, 0 FP, 0 FN, the same bands.
  Pinned in `tests/test_angle.py`.
- Benchmark v2.3.0: 1,858 cases, 0 false positives, 0 false negatives (v2.2.0: 1,796). Each of the 30 checks added
  after v2.2.0 froze now has a golden pair, a true case and a false one: the nine photonics checks, the seven radio
  and amplifier checks, the nine chord and key checks, `geometry.quadrilateral_area`, `probability.predictive_value`,
  `manufacturing.peaks_within_limits`, `number_theory.explicit_formula` and `ephemeris.sky_coincidence`. So does
  `elliptic_curves.bsd_formula`, whose stated reason, over the 8 s budget, does not hold for the curve 11a3: it
  reads in 0.15 s. The per-check tier grows from 782 to 844 cases. 46 of the 62 new cases come from
  `tools/harvest_goldens.py`'s own rule, run to a scratch file, so the 428 lines `data/check_goldens.jsonl` already
  held are unchanged byte for byte. 16 are written by hand and marked `source: hand`. The false cases of the nine
  music checks and of `peaks_within_limits` claim a chord, a key list or a peak, which the harvester cannot
  perturb because it changes numbers only. `chord_to_chord_plr` and `number_of_keys_of_notes` take the module
  docstring's own example, because the suite's first confirmed packets were a chord to itself and no notes at all.
  `explicit_formula` and `sky_coincidence` are written whole, because their tests call the check directly. Every
  true case HOLDS and every false case is BROKEN, each refuted or survived by the check it was written for.
  `tools/unreached.py`: 455 of 473 `verify_*` functions are reached (was 424). The 18 left each carry a stated
  reason: the check would run caller code, needs data that only the .org app has, runs past the 8 s budget, or is
  reached through the gate. `data/benchmark_last.json` is recorded again, so `trust` now reads 1,858 cases: mean
  0.05%, 95% upper bound 0.16%. No seal moves, since `trust` is not in the sealed record. MEASURED.md's numbers
  over the benchmark were measured again. Halt telemetry: 1,858 cases, each settled in 2 passes, with the same 1
  INCOMPLETE and 2 SYSTEM_ERROR. Restatement audit: 2,227 restated runs, 0 changes. Each number those sections
  quote, and the tests that pin them, moved with them.
- How often the sky lines up by chance: `ephemeris.sky_coincidence`. A claimed coincidence ("it happened at a full
  moon") is a test, and a test has a false-alarm rate: the share of days that would have matched anyway. Given a
  `sky_event` (a moon phase, an equinox or a solstice), a span of dates (`span_from_iso`, `span_to_iso`, years 1000 to
  3000, at most 400 years) and `within_days`, the check counts the days of the span near the event, read at noon UT
  by the same mean moon and season dates `ephemeris.moon_phase` and `ephemeris.equinox_solstice` judge one date by,
  and judges a `claimed_share` against the count (a thousandth of the share, no flat floor; `claimed_literal` reads
  the claim's own precision). With no claim it answers the count and judges nothing. One minus the share is handed on
  as the specificity `probability.predictive_value` reads. Measured: over 1900 to 2099 (73,049 days) all 24 counts
  (eight events, three windows each) equal the days the two date checks confirm, one day at a time; 7,572 generated
  claims, 0 judged wrongly. Routing: 7,972 held texts, 0 sent to another domain (2 now list ephemeris as a low
  runner-up, from the word "sky"). Not in the frozen benchmark: `tools/unreached.py` gives the reason.
  `tests/test_sky_coincidence.py` (61).
- The music module's docstring lists its nine chord and key checks (`chord_of_notes` to `notes_to_chord_in_key`)
  with the fields each reads, and every example packet there holds. `docs/schemas.json` is regenerated from the code
  (`tools/schema_gen.py`). Last made on 2026-10-23, it listed names the checks use inside themselves as packet
  fields (`diff`, `actual_db`); it now lists the fields each check reads, with the laws, meanings and units the live
  schema already gave, for the same 78 domains.
- The suite loads sympy, numpy and scipy before its first test (`tests/conftest.py`, part 5), as the server does at
  boot. Used as a library, a read runs on a thread the engine waits on for 8 seconds, and the first read that needed
  them paid their import inside that window: on 2026-12-05 one mathematics read of `tests/test_stated_window.py`
  read red once after a long run and passed in ten runs after. `tests/test_heavy_libraries_loaded_first.py` (2).
- Where a formula holds, when the asking cannot show it: the rest of the range audit of 2026-12-02. Some formulas
  hold only under a condition the packet does not carry: the ideal gas law for a gas far from condensing, F = m a far
  below the speed of light, Hooke's law below the elastic limit, the deep-water wave speed in water deeper than half a
  wavelength. Such a check cannot tell whether a claim is inside, so it keeps its verdict and now says what the verdict
  is by and where that holds (`where_it_holds` in `verifiers/base.py`), as `medicine.drug_dosage` says it judges
  arithmetic only. The sentence follows a confirmation's or a refutation's detail and is kept in `data["scope"]`; the
  status and every other field are as they were. Thirteen checks: ideal gas law, specific heat, entropy change,
  Clausius-Clapeyron, Manning, Darcy, the rational method, Dulong-Petit, deep-water wave speed, Kepler's third law,
  Newton's second law, Hooke's law both ways (sigma = F / A defines the stress and says nothing more), thermal
  expansion; and Tanaka's maximum heart rate and the zone built on it say one person scatters about 10 beats/min
  around the average (Tanaka, Monahan & Seals, J Am Coll Cardiol 2001;37:153-6). Where the asking does show the
  formula past its range, there is no verdict, with the reason (`outside_range`): Clausius-Clapeyron where it gives
  no temperature at all (was ERROR); Tanaka's maximum and the zone under 18, an equation for adults checked in a
  laboratory study of ages 18 to 81; Bragg's law where n lambda / (2d) passes 1 (was ERROR); a grating order past
  grazing (was a bare NOT_APPLICABLE, which a step did not hold open beside another check's confirmation). Left as
  they are: `hydrology.bernoulli_head`
  sums the terms that define total head; the p-value checks recompute the test the asking names; `energy.efficiency`
  above 1 is an impossible input, not a range. Measured by asking the 17 checks a fixed grid of 5,314 askings before
  and after: 4,639 keep their status and data exactly, with the sentence added; 225 are byte for byte as they were;
  450 are new declines with reasons (230 heart-rate askings under 18 that had a verdict, 184 that were ERROR, 36 that
  dropped their reason); none changed in any other way. The benchmark is as it was, 1,796 of 1,796, and
  `benchmark.json` is unchanged. Tests: tests/test_where_it_holds.py; 37 defects planted one at a time in the new
  code (the helper, each sentence, each guard at its edge) all fail it.
- A formula's verdict only inside the range where the formula holds. A check recomputes a claim with a formula, and a
  formula holds over a range: the classical kinetic energy while a body is slow beside light, a small-angle form
  while the angle is small, a fit over the people it was fit to. Outside that range a check answered as surely as
  inside. The read-only audit of 2026-12-02 found 15 checks that confirmed the formula's value where it does not hold
  or refuted the true one: the classical energy of a body at 0.9 c held, an escape speed past light held from inside
  a horizon, a glucose of -18 mg/dL held, and at a rate of 1% `economics.rule_of_72` refused the true doubling time
  and confirmed its own. The guards that existed answered ERROR, which reads as a failure of the engine, and it is
  not one. Now there is one way to answer there, in `verifiers/base.py`. `outside_range`: no verdict, and the reason
  in the asking's own figures, where an input is past what the formula is for. `held_in_range`: where a fuller law
  exists, the formula's verdict stands only where that law gives the same one, a confirmation inside the law's
  window too and a refutation outside it, each allowing the engine's own rounding; where the law takes a verdict
  back, the formula's approximation was deciding it, and there is no verdict, with what each gave, to as many
  figures as tell them apart. A decline carries `outside_range` in its data, and a step reads it as a claim left
  open, so it is never confirmed beside another check's confirmation. Fuller laws: the relativistic kinetic energy,
  momentum (de Broglie) and Fermi energy; the Dirac levels of a hydrogen-like ion, the lowest and highest level of a
  shell and the shortest and longest line between two shells, every other lying between (Bohr's value stands where
  Dirac's agrees across them); asin and tan for the Rayleigh angle and the first fringe; for the rule, the doubling
  time compounding once a period, ln 2 / ln(1 + r/100). Ranges: a speed below light (kinematics, kinetic energy, de
  Broglie); each party slower than the wave (Doppler, whose source guard was ERROR); a radius outside the horizon
  (escape speed); no more second harmonic out than fundamental in; λ/d and 1.22 λ/D below 1; a glucose and a
  clearance above zero, a height of five feet or more (Devine), an adult age (Cockcroft-Gault, made from patients
  aged 18 to 92); pH 0 to 14 (outside it was BROKEN); -40 °C to +50 °C for the Magnus constants 17.625 and 243.04 °C,
  the span they were fit over (temperature and dew point); a depth no greater than any ocean's; the heat index and
  both wind chills keep their stated ranges and now say why instead of ERROR. Measured by asking the 21 checks a
  fixed grid of 12,583 askings before and after, each verdict judged against a reference worked apart at 50 digits:
  4,965 verdicts were wrong before (3,613 given outside the range, 1,029 confirmations and 323 refutations the
  reference does not give), and none after; 7,416 replies are as they were; 5,118 are now declines, none of them
  where the reference gives the formula's verdict; 49 refusals by the rule keep their verdict and data and no longer
  offer a value the doubling time contradicts. The benchmark is as it was, 1,796 of 1,796, no verdict moved. What
  changes at ordinary inputs, and is meant to: a claim stated more finely than the formula is right. At 7% the rule
  gives 10.29 years and the doubling time is 10.24, so "doubles in 10.3 years" (to within 0.05) has no verdict
  where it held, and "about 10 years" still holds; where the two agree to the claim's figures (9.0 years at 8%) it
  holds as before. A classical kinetic energy written to fifteen figures has no verdict where relativity moves the
  figures it states (2 kg at 30 m/s: 6.75e-12 J). Tests: tests/test_formula_range.py; nine files that pinned a
  formula's value as the truth at such inputs now say why, and the product-law and rounding tests ask the formula
  alone where what they pin is its arithmetic.
- Six faults fixed in the code every check shares and in the probability checks, and a limit set on two counts.
  A verdict with no seal. `band()` and `bound()` recorded `inside` as the comparison's own yes or no. A check
  that works in numpy (statistics, through scipy) hands in numpy's numbers, numpy's yes or no is not one JSON
  can write, and the record of the verdict raised where it was written: 84 of the benchmark's 1,796 cases, each
  a statistics p-value check, came back with a verdict and no seal (`seal: null` and a `seal_error`). `inside`
  is now a plain true or false. Sealed again on the source before and after, each of the other 1,712 cases has
  the verdict and the seal it had, and each of the 84 has a seal (42 hold, 42 are broken).
  `tools/seal_portability.py` wrote a case that raised as a fingerprint like any other, so 84 cases that raised
  alike on every machine agreed everywhere and the comparison passed over them; `compare` now fails on any case
  that raised, listed or not, and `emit` names each one. The first comparison of the 84 between machines
  (CI, four machines) found no verdict that differs; 46 of the seals differ on some machine and 38 agree on
  all four. Each record holds the p-value to the last bit of a double and the band, margin and budget built
  from it, and the p-value comes from scipy's distribution functions, a C maths library; the 46 are listed
  with that cause in `tools/seal_portability_known.txt`, so each is re-computable only on a machine that
  agrees with the one that made it. A stated figure past a double. A window is half a unit
  in the last place of the number as written (`claimed_literal`), and for a place past 1e308 that half unit is
  no double: the power raised OverflowError, and an exponent of thousands of digits raised before that, so every
  check that reads a stated literal raised with it. Over the 23 readers, nine such literals, hedged and not, 202
  of 414 replies were a raised exception; now none is. Such a literal states no window, as a literal that is not
  read states none, so it can only narrow: the claim is judged exactly. (Half a unit of infinity was the other
  way to stop the raise. It is refused: "about 0e400" is nought with a hedge, and a hedge would have granted it
  a window that holds every number.) `music.note_in_keys_of_notes` had an error of its own for such a literal;
  it now reads one as every other check does. The probability checks and figures that are not fair ones. A whole
  number of more than 308 digits in an outcome, a chance or a claim raised OverflowError in every check; each is
  now an ERROR that names the field. A variance raised wherever the square of a distance passed a double (an
  outcome of 1e155 is enough); it is now answered where a double holds the variance itself, and is an ERROR
  where none does. `probability.independence` took any three numbers and anything for the claim: an infinite
  chance was confirmed independent, and not-a-number was confirmed not independent. Each figure must now be from
  0 to 1 and `claimed_independent` a true or a false. It is not asked that the three could be the chances of one
  pair of events (the joint no larger than either, no smaller than their sum less one): from 0 to 1 the product
  always lies inside those bounds, so figures no pair of events has are never confirmed independent, and figures
  honestly rounded (0.67, 0.67 and 0.33 for two thirds, two thirds and one third) break the bounds by the
  rounding alone. `probability.binomial_mean` answered for a chance of 7 and for minus three trials; the chance
  must be from 0 to 1 and the count nought or more. Of 592 askings with one field made unfair, 74 raised before
  and none does now, and of the 13 that were confirmed the 7 still confirmed are the ones whose value is a fair
  one after all (a true read as 1). Bayes where the doubles lose the value on the way. `probability.bayes` gave
  an ERROR whenever a product of its figures fell under about 1e-308, though the answer itself is often an
  ordinary number (chances of 1e-160, 1e-160 and 1e-320 give a P(A|B) of one half). The value worked in ratios
  of the figures as written now stands in wherever a double holds it, P(B) is nought only where the figures make
  it so, and the reply's `p_b` is null where no double holds P(B). Where the check gave a verdict before, its
  working and its reply are untouched. A count has a limit. `probability.poisson` takes the factorial of k whole
  and `probability.binomial` counts the ways of choosing k from n whole, and the time that takes grows without
  end. Served, the read's cell is killed at its window, so such an asking held a cell that long and had no
  answer; used as a library the read is on a thread, which the engine's limit stops waiting for and cannot stop.
  Measured on one laptop, a count of a million is answered in under six seconds and three million in 38 or more.
  Past a machine's own whole number the factorial is refused at once, at 2**31 on Windows and 2**63 on Linux, so
  the same asking was an error on one and a working with no end on the other; and a k past 2**63 raised in the
  binomial. Each check now has one limit, the same on every machine: `poisson_k` up to 1,000,000, and for the
  binomial the smaller of k and n - k, times the bits n is written in, up to 10,000,000 (any k for n up to
  1,000,000, and a few chosen from as many as there are). Over either is an ERROR that says so. Measured over
  74,014 askings of fair figures on the source before and after: each of the 63,463 that had a verdict has the
  same reply, whole. 2,830 Bayes askings that were an ERROR are answered: the 634 true claims among them are
  confirmed, every one, the 1,620 false by a hundredth or more are refused, every one, and 576 lie nearer the
  edge of the window than either. 3 variance askings that raised are answered and 924 that raised are an ERROR,
  each where no double holds the true variance; 5,625 Bayes errors keep their status and change their words (the
  value "is past what this check can hold"). The counts in `MEASURED.md`, `README.md` and `docs/ARCHITECTURE.md`
  are the ones the tools give today. Of 91 planted defects all but one failed the tests at once. The one that
  passed showed that nothing held the Bayes reply to the last bit where the doubles keep the value; a test now
  does, and that defect fails it.
- Four checks join music to counting chance. `music.keys_of_notes` and `music.number_of_keys_of_notes`: the
  major keys whose scale holds every note given, as the keys or as how many (`notes`, and `claimed_keys` or
  `claimed_key_count`). `music.note_in_keys_of_notes`: what one further note tells about the key, in bits
  (`notes`, `next_note`, `claimed_bits`). Of the major keys that hold the notes heard, those that hold the
  further note as well are left, and the note tells log2(keys before / keys after) bits: its surprise when every
  key still possible is taken as equally likely. After C, E and G three keys are left (C, F and G); a further C
  tells nothing, an F tells 0.585 bits, and an F sharp tells 1.585 bits and leaves G alone.
  `music.notes_to_chord_in_key`: each note that, with the notes given, makes exactly a major, minor, diminished
  or augmented triad lying wholly in the key (`chord_notes`, `key`, optionally `mode`,
  `claimed_completing_notes`); the reply names the chord each note makes. In C major, C and E are completed by G
  (C major) and by A (A minor). How they read. A claimed key is a major key by its first note ('C', 'F#', 'Bb',
  'C major'). A major key has the same seven notes as the natural minor key three semitones below it, so the
  notes alone do not tell those two apart, and a minor key named in the list is an ERROR that says which major
  key to name. In the completing check the key may be major or minor, written whole ('A minor', 'Am') or as its
  first note with a `mode`, and a minor key is the natural minor. Only two notes are ever completed by one more:
  one note, or three or more, or a note outside the key, has no completing note, and the reply says which of
  those it was. A claimed count is read as every claimed whole number is. A bare number of bits is judged to one
  part in a thousand of the larger of the value and the claim, with nothing flat under it; with
  `claimed_literal` the claim is judged to the figures it states, as the probability checks judge theirs. The
  value is worked to fifty figures before it is made a double, so the double is the value's nearest (a logarithm
  taken in doubles is up to three steps off it). Notes or a key that are not read, no major key holding the
  notes heard, a further note in none of the keys left, or a claim that is no number, is an ERROR and never a
  verdict. Checked against the truth worked apart from the checks: a scale walked a tone or a semitone at a
  time, the keys that hold a set of notes found by asking each of the twelve, a triad stacked from its two
  thirds, the bits from a base-ten logarithm at sixty figures. The domain is small enough to ask whole: each of
  the 2**12 sets of notes against each of the 2**12 lists of keys and every count from 0 to 12; every set heard
  with every further note, the true bits and claims near and far, bare and in stated figures; every major and
  natural minor key with every set of notes, against the true list and every list one note off, and with every
  two notes against every list there is. In all 24,807,932 claims: the 178,784 true ones are confirmed, every
  one, and every other is refused. A further 14,688 claims in stated figures fall within the engine's own
  rounding of a window's edge, where either reply stands, and the 43,032 askings where no key holds the notes
  heard or none is left are each an ERROR. What the count shows, pinned in the tests: each note lies in seven of
  the twelve major keys; no two notes pin a key; of the 35 sets of three notes in C major, 5 pin it, and each of
  the 5 holds both F and B; and in every major and natural minor key, of the 21 pairs of its notes, 7 have no
  completing note, 7 have one and 7 have two. The function names were chosen so that the words a caller's claim
  is routed by do not move: the resolver's index gains four phrases for the music domain, and no other entry
  changes. The benchmark is frozen at v2.2.0 and has no case for these, so the four functions carry that reason
  in `tools/unreached.py` until the next benchmark version, and the module's own list of named checks is left as
  it was. Of 193 planted defects all 193 failed the tests. Two were for this check's own error for a literal
  past a double, which it no longer has (the entry above). Of the 191 that remain, the 73 run again since,
  every one in that check among them, all fail.
- Five chord checks join the music domain. `music.chord_of_notes`: the notes given are the chord named
  (`chord_notes`, `claimed_chord`), for the major, minor, diminished and augmented triads on each of the twelve
  keys. `music.notes_in_two_chords` and `music.number_of_notes_in_two_chords`: the notes two chords share, as
  the notes or as how many (`chord_a`, `chord_b`, and `claimed_shared_notes` or `claimed_shared_count`).
  `music.chord_plr`: a major or minor triad after one or more of the three flips P, L and R, taken in the order
  written (`chord`, `flips`, `claimed_chord_after`). A flip keeps two notes of the triad, moves the third and
  changes the triad's kind: P keeps the root and fifth (C major to C minor), L keeps the minor third (C major to
  E minor), R keeps the major third (C major to A minor). `music.chord_to_chord_plr`: the fewest such flips from
  one triad to another (`chord_from`, `chord_to`, `claimed_fewest_flips`); the reply gives one shortest way and
  the chords it passes. A chord is given by name ('C major', 'F# minor', 'Bb dim', 'E aug', 'Am', 'C') or as a
  list of its notes, and is judged by the keys its notes fall on, twelve to the octave: octave, order, doubling
  and spelling (C# or Db) do not change a chord, and a note more or a note fewer is another chord. A name or a
  note that is not read, a chord the flips do not act on, flips that are not the three letters, or more than 100
  of them in one claim, is an ERROR and never a verdict. A claimed count is read as every claimed whole number
  is. Checked against the truth worked apart from the checks: keys counted round a circle of twelve, a triad
  stacked from its two thirds, a flip found as the triad that shares two keys, the fewest flips by all pairs.
  The domain is small enough to ask nearly whole: every one of the 4,095 sets of keys against each of the 48
  triad names (196,560 claims, 48 of them true); the notes shared by every pair of the 48 triads against the
  true set and every set one key off it, and every count from 0 to 4; every major and minor triad under each
  flip against all 48 chords, and under every row of two to five flips against all 24; every pair of the 24
  against every count from 0 to 7; and 20,000 pairs of any two sets of notes. In all 773,456 claims: the 53,944
  true ones are confirmed, every one, and every other is refused. The way a reply gives arrives in the fewest
  flips for all 576 pairs. No two of the 24 are more than five flips apart, and the one chord five flips from C
  major is B flat minor. The function names were chosen so that the words a caller's claim is routed by do not
  move: the resolver's index gains the word "plr" and five phrases for the music domain, and no other entry
  changes. The benchmark is frozen at v2.2.0 and has no chord case, so the five functions carry that reason in
  `tools/unreached.py` until the next benchmark version, and the module's own list of named checks is left as it
  was. Of 144 planted defects all 144 fail the tests.
- The nine probability checks that take a number judge a claim to the figures it states.
  `probability.expected_value`, `probability.variance`, `probability.binomial`, `probability.binomial_mean`,
  `probability.normal_cdf`, `probability.normal_within_std`, `probability.poisson`, `probability.conditional`
  and `probability.bayes` now read `claimed_literal` and `hedged` by the one rule the other checks use
  (`base.window_for`), as `probability.predictive_value` already did. Until now they ignored the text a claim
  was written in and judged every claim to the check's share of the value, which failed both ways. A table's
  figure was refused: the share of a normal curve below two deviations down is 0.02275, and 0.0228 is outside a
  thousandth of it. A figure wrong in a place it states was confirmed: 0.6830 for one deviation either way
  (0.6827) is inside five thousandths of it. Sent as written, a claim is held to half a unit in its last stated
  place: "0.0228" and "0.023" are confirmed, "0.0227" is refused, and "0.6830" is refused while "0.683" is
  confirmed. One figure alone is judged exactly unless `hedged` is true, which doubles the window and grants one
  figure its half unit: "0.02" is refused and "about 0.02" is confirmed. A claim sent as a bare number is judged
  as it was, to the check's share, and its reply does not change by a bit. A literal that is not the number
  claimed, or cannot be read, can only narrow the window. A `hedged` that is not true or false is an ERROR.
  `probability.independence` takes true or false and is not changed. With a literal the claim is judged against
  the exact value's own nearest double, and the reply shows that double: a stated window can be narrower than
  what the double the check carried had kept (five flips, one head, a chance of 0.3 each is 0.36015 exactly, and
  the doubles make it 0.3601499999999999). Below the mean of a normal curve the complementary error function
  itself loses figures far down the tail, so there the reply allows for the engine's own rounding, 8 parts in
  2**52 of the value and 2 z squared more, and says so when a claim is held by that allowance and not checked
  more closely. A value above nought and under the smallest double that keeps its figures (about 2.2e-308)
  cannot be judged to stated figures at all, because doubles down there are 5e-324 apart whatever their size:
  the reply is an ERROR that says so, and says a bare number is still judged to the check's share. Measured with
  the truth worked apart from the checks, from the figures as sent, on 10,000 generated cases a check. Each
  value was claimed as written to 1, 2, 3, 4, 6, 9, 12, 15 and 17 significant figures, and with that text moved
  one and two units in its last place, each with and without a hedge. Of 2,219,590 claims inside the window the
  rule gives, 1,750,915 were confirmed before and all are now. Of 4,251,902 outside it by more than twice the
  engine's rounding, 2,207,020 were confirmed before and none is now. 950,480 more lie within that rounding of a
  window's edge, where either verdict stands: all were confirmed before and 827,134 are now. The true value
  written to two, three and four figures was confirmed 17,919, 52,994 and 76,638 times of 82,305 before and
  every time now; written to one figure after a hedge, 8,267 of 82,305 before and every time now. 1,960 claims
  in figures are about a value under the smallest normal double: 1,320 were confirmed before and all are an
  ERROR now, as are 44 more sent with a literal for some other number. With a literal for some other number,
  82,299 true claims stay confirmed, and 82,305 claims the share alone had confirmed are refused. Verdicts that
  moved between confirmed and refused: CONFIRMED to MISMATCH 2,330,366, MISMATCH to CONFIRMED 468,675. With no
  literal, 1,380,170 replies compared whole (status, sentence, data) are the same, all of them. On the benchmark
  no verdict and no seal changes. Of 188 planted defects, 122 restated from the entry below and 66 aimed at this
  change, all 188 fail the tests.
- The other nine probability checks no longer confirm a small value as something else:
  `probability.expected_value`, `probability.variance`, `probability.binomial`, `probability.binomial_mean`,
  `probability.normal_cdf`, `probability.normal_within_std`, `probability.poisson`, `probability.conditional`
  and `probability.independence`. Each window was the larger of a flat floor and a share of the larger of the
  value and the claim, and wherever the floor was the larger it decided. The chance of 30 heads in 30 fair flips
  (9.3e-10) was confirmed as nought, as twice itself and with its sign turned; so were the chance of 12 events
  at a rate of 1, the share of a normal curve four deviations below its mean, a P(A|B) of four in a million and
  a mean of one in a billion. `probability.independence` confirmed that two events with a chance of 0.01 each,
  which never happen together, are independent. The floors were 0.000001 (expected value, variance, binomial,
  binomial mean), 0.00001 (poisson), 0.0001 (normal_cdf, conditional, independence) and 0.005
  (normal_within_std, where it reached every share there is). Each window is now the check's share alone, of the
  larger of the value and the claim, with nothing flat under it. The shares are the ones the checks always had:
  one part in ten thousand for expected value, variance and binomial mean, one in a thousand for binomial,
  normal_cdf, poisson, conditional and independence, five in a thousand for normal_within_std. Where the floor
  did not decide, the window is the old one to the bit and the sentence is the old sentence. Where it decided,
  the three checks that print fixed decimal places (normal_cdf, conditional, normal_within_std) show the value
  in its own figures: four deviations down printed 0.000032 in a window from -0.000068 to 0.000132. A second
  road to the same false confirmation is closed with it. A value can be lost in the doubles on the way: a
  product under about 1e-308 comes out as nought, a count or a power over about 1e308 raised an exception, and
  outcomes that cancel leave a remainder where the mean is nought (outcomes 0.3 and -0.1 with chances 0.25 and
  0.75 came to -1.4e-17, which the floor had hidden). Each check now works its value a second way beside its
  doubles: in ratios of the figures as written, to fifty figures for binomial and poisson, and through the
  complementary error function for the low tail of the normal curve. The double the check always computed stands
  wherever it holds the value to a billionth of it, so a reply that was right does not move by a bit. Where it
  does not, the value's own nearest double stands in. Where no double holds the value (above nought and under
  about 1e-308, or over about 1e308) the reply is an ERROR, never a verdict. `probability.conditional` refused a
  P(A and B) above P(B) only past a flat billionth, so 2e-10 over 1e-10 was confirmed as a P(A|B) of 2: the
  allowance is now a billionth of P(B). What this costs: a true value rounded more coarsely than the check's
  share is refused, as the same rounding of a larger value always was. The share of a normal curve below two
  deviations down is 0.02275; a table's 0.0228 was inside the floor and is a MISMATCH now, while 0.02275 and the
  upper share 0.9772 are confirmed. Sent with the text it was written in (`claimed_literal`), the table's 0.0228
  is judged to the figures it states and is confirmed: the entry above this one. `probability.normal_within_std`
  still confirms 0.68, 0.95 and 0.997 for one, two and three deviations, which its share of five in a thousand
  was chosen for, and refuses 0.38 for half a deviation (0.3829). Measured with the truth worked apart from the
  checks (ratios of whole numbers, and series for the normal curve and for e), on 20,000 generated cases a
  check, built to reach under the old floors. The eight checks with a number for a claim: 475,625 of 1,208,374
  false claims were confirmed before and none is now; 584,360 of 597,925 true claims were confirmed before (the
  rest raised) and all are now; 770 more, at a window's edge, are set aside. Of 868,397 claims of the value
  rounded to two, three or four places or figures, 429,713 lie within the check's share: 625,038 were confirmed
  before and 429,713 are now. 37,134 claims are about a value no double holds: before, 22,232 were confirmed,
  1,276 refuted and 13,626 raised; all are an ERROR now. 6,432 claims are over a P(A and B) above P(B): before,
  1,097 were confirmed, 3,231 refuted and 2,104 refused; all are refused now. `probability.independence`, 19,996
  cases each claimed both ways: 3,210 false claims confirmed before and none now, 16,786 true claims confirmed
  before and all now. Every verdict that moved, all nine checks: CONFIRMED to MISMATCH 682,130; CONFIRMED to
  ERROR 23,329; MISMATCH to ERROR 4,507; MISMATCH to CONFIRMED 3,210 (true claims of "not independent" the floor
  had refuted); raised before and now CONFIRMED 21,139, MISMATCH 58,223, ERROR 13,626. Where the old floor did
  not decide, 1,153,261 replies are the same whole (status, sentence, data), 69,683 differ only in a number the
  old doubles had lost (the value, or the mean shown beside a variance), and none differs otherwise. On the
  benchmark every verdict is the same and one seal of 1,796 changes: the confirmed
  `probability.normal_within_std` case, whose window is narrower. Of 121 planted defects all 121 fail the tests.
- `probability.bayes` no longer confirms a small P(A|B) as something else. Its window was the larger of 0.0001
  and a thousandth of the larger of the value and the claim. Under a value of 0.1 the 0.0001 decided, and under
  0.0001 it was wider than the value itself: a P(A|B) of two in a hundred thousand was confirmed as nought, as
  twice itself and with its sign turned. The window is now a thousandth of the larger of the value and the
  claim, with no flat floor under it. Where the floor did not bind, the reply is the one the check always
  gave: the same window, the same sentence, the same data. Where it bound, the sentence shows the value in its
  own figures (six decimal places printed it as 0.000020, in a window from -0.000080 to 0.000120). A second
  road to the same false confirmation is closed with it. Figures so small that the working loses the value (a
  product of them under about 1e-308) came out as nought, and a claim of nought matched that: they now get an
  ERROR, never a verdict. `probability.predictive_value`, which works in ratios of whole numbers and loses
  nothing on the way, refuses the same way where the value itself is under what a double holds; it had
  confirmed nought there and reported 0%. Measured with the truth worked by counting people in whole numbers:
  of 20,000 generated cases, 19,187 of 153,096 false claims were confirmed before and none is now, and the
  69,067 true claims are confirmed before and after (8 more, at the window's edge, set aside). Claim by claim
  19,187 verdicts move, every one from CONFIRMED to MISMATCH. On a second 20,000 cases the whole reply (status,
  sentence, data) is the same for 274,745 of 274,745 claims where the floor did not bind; of the 84,193 where
  it bound, 20,141 verdicts move, every one from CONFIRMED to MISMATCH. Of 36 planted defects all 36 fail the
  tests. The other probability checks' floors are closed in the entry above this one. What this cost, which
  this entry did not say when it was written: a true value rounded more coarsely than a thousandth of itself
  is refused where the floor had passed it (0.0194 for 0.019434). Measured on 20,000 cases: of 63,224 rounded
  claims about a value under 0.1, 21,548 lie within a thousandth of it; 45,438 were confirmed before and
  21,548 are now. At 0.1 or more, 34,410 of 53,581 were confirmed before and are now.
- A screening test's result can be checked: `probability.predictive_value`. A test is published by its
  sensitivity and its specificity, and neither says what a result means for the person tested: that takes the
  prevalence among the people being tested. Sent the three as shares from 0 to 1 (`sensitivity`,
  `specificity`, `prevalence`) and a `claimed_predictive_value`, the check works the value of a positive
  result, or of a negative one (`test_result: "negative"`), and judges the claim against it. The reply carries
  both values, the share who test positive, the count of people behind the value (`of_people`) and one
  sentence that says it (`in_words`). A value carried from the group a test was studied in to another group
  is refuted: at a sensitivity of 0.71 and a specificity of 0.807, a claim of 0.762 is confirmed at a
  prevalence of 0.465 and refuted at 0.0322, where the value is 0.109. A claim sent without one of the three
  figures stays open: NOT_APPLICABLE, so INCOMPLETE, with the missing figure asked for (`need`), and beside
  another check's confirmation it keeps the step from CONFIRMED (`limit`). The three figures sent with no
  claim are answered and nothing is judged. A percentage is refused with the number to send ("send 0.71 for
  71%"); a figure of 1 or less is read as a share, and the count of people in the reply shows how it was
  read. Where nobody would get the result asked about there is no value: an ERROR, never a verdict. The
  arithmetic is in ratios of whole numbers. The window is one part in a thousand of the value itself, with no
  flat floor under it; a caller may tighten it (`tolerance_relative`) and never loosen it, and a claim sent
  as written (`claimed_literal`) is judged to the figures it states. Added after benchmark v2.2.0 froze, so
  it has no golden case and is listed in `tools/unreached.py`; `docs/schemas.json` is not regenerated here.
  No reply of any other check changes. Measured with the truth worked by counting people in whole numbers: of
  20,000 generated tests, each read for a positive and for a negative result, 39,857 values are the counted
  value rounded once and 143 have no value; of 391,786 claims about them the 131,762 true ones are all
  confirmed and the 260,024 false ones all refuted (5 more, at the window's edge, set aside). The same
  claims about a positive result put to `probability.bayes`, whose window has a flat floor of 0.0001:
  17,180 of 134,333 false ones are confirmed, a claim of nought among them 1,805 times. That floor is
  closed in the entry above this one. Routing: the resolver gives 7,972 of 7,972 texts held in this repository the same reply
  whole; of 14 sentences about a screening test 9 reach probability where 2 did, and of 22 that share a word
  with them none is routed differently. Of 136 planted defects 134 fail the tests (133 as first written, 1
  after a pin); the other 2 each take a routing word from one of the two module lines that carry it, and no
  test sentence is routed differently.
- A read in a cell is stuck when the clock says its window has passed. The pool asked a cell's pipe for the
  answer with one timed wait, and ended the cell when the wait came back empty. A timed wait can end before its
  time (on Windows up to a timer tick), so a cell was ended, and its read shed as "verification timed out", up
  to 8 ms short of a 0.3 s window by the clock the tests read. Now the pipe is asked again for what is left
  until the clock has passed the window's end (`cells.py`, `_ask`): an answer that comes after an early wake
  and inside the window is taken, and the window is never stretched. No reply changes its shape or its words.
  `test_a_stuck_read_costs_its_cell_and_nothing_else` reads that clock. On the source before this it failed 4
  of 60 runs alone and in 2 of 3 runs of the whole gate on 2026-12-05; after, 0 of 30 alone. Reads on threads
  (library use) wait as they did: there a 0.3 s wait was measured 0.04 ms early in 2 of 60.
  7 of 7 planted defects fail the tests.
- What stands beside a step a worked chain graded is read, or the reply says it was not. A chain that left a
  line reads PARTIAL (the entry below), and four things still read HOLDS over something nobody checked, or
  called a true line false. Steps that are no list: `calc_steps` sent as a dict was read by its keys and what
  it held was dropped without a count (HOLDS), sent as a text it was read letter by letter and a true step was
  called false (BROKEN), sent as a number it raised (SYSTEM_ERROR). Each is now refused with a question that
  asks for a list: NOT_APPLICABLE, and so INCOMPLETE. A dict with a false key, which read BROKEN, is refused
  with the rest. A `solution_text` sent beside a list of steps was ignored without a word: now the count says
  so (`coverage.not_read: ["solution_text"]`, `complete: false`), the detail ends "; the solution text given
  beside the steps was not read", and the verdict over it is PARTIAL. An equals sign nobody read: a line was
  graded in full where a step was read from it, whatever else it said, so "12 = 3 + 5 = 8" and
  "3 + 5 = 8 = 9" were. Now every equals sign on a counted line is part of something read, or the line is
  read in part: "an equals sign stands outside what was read". A name before the arithmetic
  ("Total = 3 + 5 = 8") is such a sign with a reason of its own, "a name before an equals sign was not
  checked", so a caller can tell the two apart; "Total: 3 + 5 = 8" and "The total is 3 + 5 = 8" are graded in
  full as they were. Beside an annotation: "4 + 5 = <<3+5=8>>8" and "3 + 5 = <<3+5=8>>9" were graded in full,
  since the annotation holds. The sign before an annotation was its own wherever it stood. Now it is the
  annotation's own only where what is written before it is the annotation's left side (the same text, or
  plain arithmetic of the same value) and no tail of something longer, and a number written onto an
  annotation is its result; otherwise the line is read in part: "what is written beside an annotation is not
  what the annotation says". No annotation is graded differently and nothing more is graded. An operator said
  in a word: "3 times 4 + 5 = 17" was read as "4 + 5 = 17" and called false, and "3 times 4 + 5 = 9" was
  confirmed. Now a word on a closed list joins as a sign does, and the line is left alone. Before a left
  side: times, plus, minus, twice, thrice, double, triple, than, mod, modulo, divided by, multiplied by; of,
  over and by after a number, a closing bracket or a percent sign; of after a fraction word, percent, twice,
  double, triple, root, square, cube or power; and after a number that a word stands before. After a result,
  with a term after the word: times, plus, minus, over, mod, modulo, divided by, multiplied by, and squared
  and cubed. This rule moves statuses: such a line is NOT_APPLICABLE where it was MISMATCH or CONFIRMED. A
  word that is not on the list is prose, as every word was: "3 lots of 4 + 5 = 17" is still called false,
  "3 into 4 + 5 = 9" is still confirmed, and so is "3 and 4 + 5 = 9" at the start of a line, where the number
  may be a result. This re-labels replies and moves statuses, which `docs/VERSIONING.md` holds to the major
  contract: the release that carries it decides the bump. Measured against the tree before this change, every
  reply compared whole. Of 12,000 generated texts sent as one worked-chain step, 10,739 replies are the same
  and 1,261 differ, each by a cause named from the reply and the text: 763 by the count alone (a name 176, a
  name and a sign outside 6, a sign outside 581) and 498 by an operator said in a word. By verdict: HOLDS to
  PARTIAL 411, HOLDS to INCOMPLETE 122, BROKEN to INCOMPLETE 77, BROKEN to PARTIAL 42, PARTIAL to INCOMPLETE
  49, and 560 keep their verdict with other words. Of 5,000 generated solutions whose lines are known, the
  verdict is what is known of the lines in 2,747 before and in all 5,000 after: of the 4,024 with a line that
  says something false 1,589 read HOLDS and now none does, and of the 864 whose every line is true as written
  113 read BROKEN and now none does. Over the 5,000 solutions of the entry below, 3,000 solutions every
  equation of which is graded and 88 hand-checked texts, every reply is the same. Of 7,972 texts held in this
  repository, every reply is the same as a plain claim and through the audit tool, and 25 differ as a worked
  chain: 21 HOLDS to PARTIAL (20 for a sign or a name unread, 1 where algebra stands before an annotation), 1
  BROKEN with a longer count, and 3 left alone for a word (1 that read HOLDS, 2 that read BROKEN). Of 3,588
  texts sealed into a temporary store, 3,414 seals are the same hash for hash. Of the 174 that differ, 67
  that were PASS and ledgered are QUARANTINE and not ledgered, 16 that were REJECT are QUARANTINE, and 91
  keep what they were with other words. No seal of a verdict other than HOLDS is a pass.
  184 of 184 planted defects fail the tests (172 as first written, 12 after a pin was added).
- A worked chain that held over a line it did not read is PARTIAL, not HOLDS. A chain is confirmed when every
  step it graded holds, and since the entry below its reply counts the lines and steps it left. The verdict over
  it still read HOLDS, and the verdict is what gets quoted: "3 + 5 = 8" and then "3 - 5 = -2" held, the second
  line never checked. Now a check that held over less than it was given carries that cause beside its rails
  (`derivation.py`, `_PARTIAL`), and where every step holds and one of them is such a step the derivation reads
  PARTIAL. BROKEN, SYSTEM_ERROR and INCOMPLETE come before it as they come before HOLDS: a false line is false
  whatever was left beside it. The step is CONFIRMED as it was, and a step that uses it stands on it. The reply's
  new `partial_at` names the first such step in listed order (null where there is none), `read` says how many
  lines or steps were left, and the reply carries no `trust`. The seal of a PARTIAL verdict is held and not
  passed: `overall` is QUARANTINE, it is never ledgered, and the gate's details name PARTIAL and `partial_at`, a
  key no record without such a step gains. The sealed packet holds the lines nobody read, so a pass would be a
  pass on them. The audit tool's own PARTIAL is what it was: its seal covers the claims it checked and none of
  the text around them. The scribe scores a cell over such a chain UNCHECKED with the composite PARTIAL, where
  it scored CONFIRMED. The rule is the derivation's, for any check that reports a `coverage` whose `complete`
  is false; the worked chain is the only one today. This re-labels replies that read HOLDS, which
  `docs/VERSIONING.md` holds to the major contract: the release that carries it decides the bump. Measured
  against the tree before this change, every reply compared whole. Of 12,000 generated texts sent as one
  worked-chain step, 1,598 of the 4,606 that read HOLDS now read PARTIAL, and every other reply is the reply it
  was with `partial_at: null` added. Of 5,000 generated solutions whose lines are known, the verdict is right
  by what is known in all: 3,173 BROKEN, 1,313 PARTIAL, 514 HOLDS. Over 3,000 solutions every equation of
  which is graded and 88 hand-checked texts no verdict moves. Of 7,972 texts held in this repository and sent
  as a worked chain, 42 of the 443 that read HOLDS now read PARTIAL; sent as a plain claim or to the audit tool,
  every reply is the same. Of 3,588 of these texts sealed into a temporary store, the 568 now PARTIAL went from
  PASS and ledgered to QUARANTINE and not ledgered, and the other 3,020 seals are the same hash for hash.
  81 of 81 planted defects fail the tests (80 as first written, 1 after a pin was added).
- A worked chain's reply says what it graded and what it left alone. A chain is confirmed when every step it
  graded holds, and a line it could not read was skipped without a word: "3 + 5 = 8" and then "3 - 5 = -2" was
  confirmed as one step, and nothing in the reply said that the second line was never checked. An entry of
  `calc_steps` that was no "lhs = rhs" was dropped the same way. Now the reply counts. Of a `solution_text`,
  the lines that hold an equals sign: a line is graded when a step was read from it and no equation found on
  it was left alone, so a line read in part is not graded. Of `calc_steps`, the steps given. The count is
  `coverage` in the reply's data and on a tool's trail entry: `complete`, `unit`, `found`, `graded`, `unread`,
  and `unread_at`, which lists up to 20 of the lines or steps left, each with its number, why it was left, and
  `in_part` where a step was read from the line. Where anything was left the detail ends with the count in
  words, inside the 300 characters a seal keeps: "all 3 steps verified; 2 of 4 lines with an equals sign were
  not graded in full (lines 2, 4)". Where every line was graded the detail is what it was. No status changes:
  a chain confirmed over a line it left is still CONFIRMED, and now says which line (the verdict over such a
  chain is the entry above). Measured against the tree
  before this change: over 12,000 generated texts, 3,000 generated solutions and 88 hand-checked texts, the
  status, the data and the detail of every reply are what they were but for the count. Of the 4,606 confirmed
  texts among the 12,000, 1,598 hold a line not graded in full and now say so. Of 5,000 generated solutions
  whose lines are known (an equation this reader grades, or a line of one of eight kinds it does not), the
  counts, the lines listed, their reasons and the words are exact in all 5,000, and 1,313 of them are confirmed
  over a line left alone. In the 3,000 solutions every equation of which is graded the count says so in all,
  and the 16 hand-checked texts that cannot be told all list their lines. Over 7,972 texts held in this
  repository, through the verify tool as a plain claim and through the audit tool, nothing in either reply
  changes: the count reaches a caller who sends a worked chain as a step. Counting 8,000 lines takes 0.01 s.
  100 of 100 planted defects fail the tests (97 as first written, 3 after a pin was added).
- Every line of a worked solution is graded. In a `solution_text` written one equation a line, the reader of
  `calc_chain` graded the first line and skipped the rest: the rule that leaves a mixed number alone
  ("1 1/2 + 2") looked back across the line break, found the digit that ended the line above, and took the
  line for the fraction of a mixed number. So "3 + 5 = 8" and then "4 + 4 = 9" was confirmed. Of a bulleted
  list only the last item was graded: the bullet that opened the next line was read as an operator after the
  result, so the result was no result, and "- 3 + 5 = 9" then "- 4 + 4 = 8" was confirmed. And a result
  written before a comma was no number to the reader, so its line was skipped as prose:
  "5 + 1 = 7, so 7 + 1 = 8" was confirmed by its second half, and "2.5 + 10 = 13.5." (a decimal before a full
  stop) was not graded. Now a left side is read on one line, and the rules that leave a line alone look at
  that line. A result is the number, and a comma after it, or a full stop after its decimals, is the
  sentence's. A line break with an operator beside it is decided once, for the line above and the line below:
  items of one list (the same sign and a blank open this line and the line before or after it), or one
  expression on two lines. Where that cannot be told, neither line is graded: "10 -" then "3 + 5 = 8" was
  confirmed and is left alone, and so is "6 + 6 = 12" then "- 3 + 5 = 8", which was graded on its second line.
  A blank line, a word or a full stop before the sign separates. Measured against the tree before this change:
  of 88 hand-checked texts, 38 of the 63 with a false line were confirmed, 7 of the 16 that cannot be told
  were given a verdict, and in 59 not every line was graded; none now, and no true text was called false
  before or after. Of 3,000 generated solutions holding 10,495 equations whose truth is known by exact
  fractions (one a line in six layouts, or run together in a sentence), 502 of the 2,319 with a false equation
  were confirmed and 2,325 had an equation left ungraded, with 6,595 graded; now every false one is BROKEN,
  every true one HOLDS and all 10,495 are graded. Of 12,000 generated texts of the shapes read before, 1,523
  read differently: 898 of one line, where a result before a comma or a decimal result before a full stop is
  now graded; 598 of more lines, which now read exactly as their lines read one by one; 27 where a line break
  has an operator beside it and lines are left alone (in 2 of them a false line that was graded is now left
  alone, and the text is confirmed on its other lines); none unexplained. Over 7,189 texts held in this
  repository, through the verify tool as a plain claim and through the audit tool, nothing in either reply
  changes. A text of 4,000 lines is read in half a second. 65 of 65 planted defects fail the tests.
- A line of a worked solution is graded by its whole left side, or it is not graded. In a `solution_text`, the
  reader of `calc_chain` found an equation wherever numbers joined by + - * / x ended at an "=". A line that
  opened with a power or a bracketed group was read from the first place such a run could start, which is its
  tail: "2^3 + 5 = 13" was read as "3 + 5 = 13" and called false, and "2^3 + 5 = 8" as "3 + 5 = 8" and
  confirmed. The left side is now read whole: numbers and bracketed groups joined by + - * / ^ `**` and the
  multiplication sign, with a minus sign written onto a term ("-3 + 5 = 2"). Where what can be read is the tail
  of something this reader does not read (a call, a word, another kind of bracket, a factorial or a percent
  sign, a typeset minus, an en dash, a division sign, a multiplication dot, a hyphen written onto the first
  number), the line is left alone and not graded by that tail: "sqrt(4)*3 + 1 = 4" was confirmed. A result with
  a power or one of those signs after it is no result ("3 + 5 = 8^2" was graded as "3 + 5 = 8"). "A = B op C = D"
  on one line is graded from B and not from C ("6 + 6 = 12 - 4 + 2 = 6" was confirmed by "4 + 2 = 6"). A closing
  emphasis star is no multiplication ("*Step 2* 3 + 5 = 8" was read as 2*3 + 5 and called false), and two stars
  are a power only where they are written alike on both sides. A bullet, an emphasis mark and a dash after a
  word are read as they were, and so are calculator annotations, explicit steps, the final answer and every
  rule that already left a line alone. Measured against the tree before this change: of 104 hand-checked lines,
  33 were judged wrongly (a true line BROKEN or a false line HOLDS) and none is now; of 3,000 generated lines
  with groups, powers and signs whose truth is known by exact fractions, 68 were judged wrongly (48 true lines
  called false, 20 false lines confirmed) with 1,253 graded, and none is now with 2,796 graded; of 12,000
  generated texts of the shapes read before, 2,815 read differently, each for a cause named here, and the 5,857
  that hold none of those causes and one equation a line read the same in all 5,857. Over 7,172 texts held in
  this repository, through the verify tool as a plain claim and through the audit tool, nothing in either reply
  changes. The slowest of 19 hard shapes at 40,000 characters took 13.4 s and takes 2.0 s: a run that ends at no
  "=" is read once, not once from each of its terms. 131 of 131 planted defects fail the tests. Still as it
  was, and wrong: a word that joins numbers ("3 times 4 + 5 = 9") is no operator to this reader, so that line
  is graded by its tail; a negative result ("3 - 5 = -2") is not graded. (A solution written one equation a
  line was graded on its first line, and a bulleted list on its last: the entry above.) A
  bracketed number then a dash ("(1) - 3 + 5 = 8") is now read as arithmetic, where it was graded by its tail.
- A text past a bound was not checked, whatever the mode. The expression parser refuses a text past a bound on
  what a read may cost: its length (4,000 characters), the nodes of its tree (2,000, so 668 ones), its depth
  (60, so 58 nested roots), an exponent over 10,000 and a power over 2**20 bits. Equality, solve, derivative,
  integral and limit mode read that refusal NOT_APPLICABLE. Numeric, system and inequality mode read it ERROR,
  which the composite calls SYSTEM_ERROR, "a failure on our side". A worked chain counted a true step or answer
  past a bound as a false one (BROKEN), and skipped an inline sum past a bound as prose, so a chain holding a
  sum of 668 terms with a wrong total was confirmed. Such a refusal is now a kind of its own (`BoundRefused`)
  and every mode reads it NOT_APPLICABLE ("cannot parse expression: expression too large"); a chain names the
  step or the answer nobody read. A false equation or a false step beside the unread one is still found and
  named, and nothing is confirmed with a part of it unread. Where Python's own parser gives out on the nesting
  before the tree can be counted (over 200 open brackets; a long run of signs on Python 3.12), that is the same
  kind in the same words ("expression too deeply nested"). Each bound is where it was. A text that is not
  mathematics ("1 +") and a value with no meaning ("1/0 + 5") read in every mode as they did. Measured against
  the tree before this change, 14 kinds of text in each of 25 places a mode can be handed one (350 cases): 205
  are the same; 80 go from SYSTEM_ERROR to INCOMPLETE; 8 from SYSTEM_ERROR to BROKEN (a system with a false
  equation beside the unread one); 32 from BROKEN to INCOMPLETE (a chain with a true step or answer nobody
  read); 4 from HOLDS to INCOMPLETE (the inline sum); 21 change their wording and no verdict. The 150 cases
  under a bound, not mathematics or with no meaning are the same in all 150. Over 7,159 texts held in this
  repository, through the verify tool as a plain claim and through the audit tool, nothing in either reply
  changes. 62 of 62 planted defects fail the tests. The long-sum tests now build chains of twice the recursion
  limit and not three times it: Python 3.12's own parser gives out near three times (2,997 terms at a limit of
  1,000), and 25 of those tests failed there.
- A claim too large to check says so, and is not called our failure. Two guards refuse a packet over a size
  bound (4,000 characters, `CONCORDANCE_MAX_EXPR_CHARS`) before any check reads it. Each answered ERROR, which
  the composite reads as SYSTEM_ERROR, "a failure on our side". Nothing had failed: the claim was not checked.
  Both now answer NOT_APPLICABLE ("expression too large to check (> 4000 chars)", "packet too large to check
  (> 4000 chars)") and the composite reads INCOMPLETE. The bound is where it was, to the character, and a packet
  at it or under it is judged as before. The memo keeps no such answer. Its key is the packet and the code, so a
  refusal kept there would still be served after an operator raised the bound, and the guard exists to spend
  nothing on an oversize packet. The plain-claim reply of the verify tool says what happened as well: where a
  check read a claim, gave no verdict and asked for nothing, the reply said "no deterministic extractor
  recognised a checkable claim" and offered the arithmetic template. It now says a check read the claim and
  could not judge it, and points at each check's reason. Measured against the tree before this change: of 20
  cases at and round the bound (a spec, a domain packet, a text, and the verify and audit tools), the 16 that
  read SYSTEM_ERROR from a size guard read INCOMPLETE, and the other 4 are as they were (a false small claim
  beside an oversize one BROKEN, a packet under the bound HOLDS, an unknown mode and the numeric case below
  SYSTEM_ERROR). A true column of 420 money amounts (4,210 characters) is one of the 16: it gets no verdict, and
  no longer one that blames the engine. Over 7,132 texts held in this repository, through the verify tool as a
  plain claim and through the audit tool, no verdict, no check's status or detail and nothing else in either
  reply changes, save that explanation in 39 replies (limits with no one value, arithmetic with no meaning, a
  word the pronunciation list lacks). 37 of 37 planted defects fail the tests. Found here: in numeric, system
  and inequality mode an expression the parser refuses for its size (over 667 terms, or nested too deep) inside
  a packet under the bound was an ERROR, so 668 ones sent in numeric mode came back SYSTEM_ERROR ("could not
  evaluate"), where equality and solve mode read the same text NOT_APPLICABLE. That is the entry above.
- A long sum is judged. Python reads "a + b + c" as a tree that goes down its left side one level for every
  term, and the expression parser refuses a tree deeper than 60, so a sum of 60 terms that stated its total came
  back INCOMPLETE ("expression too deeply nested"); 59 terms were judged. Now, where a tree is arithmetic on
  written numbers and nothing else (+, -, *, / and a sign, on integers and decimals), a step down the left side
  that carries the same sum or product on is not counted as a level, and everything that walks a tree (the
  reader, the read that builds nothing, and the three lists read on a tree) goes along such a chain in a loop. A
  tree that holds a name, a call, a power or a % is counted as before, because there the depth also bounds what
  sympy is handed: "x + 1 + 1 ..." is still refused at 59 terms. Nesting is still bounded in a tree of numbers:
  brackets on the right, signs, and a sum inside a product inside a sum each count a level. And a long sum that
  is judged true now reads HOLDS. The arithmetic reader cut its quote of a claim at 160 characters and the report
  finds what was checked by that quote, so a true sum of 40 terms came back PARTIAL with its own tail listed as
  "not checked", and what governs a claim ("... is false") was looked for 160 characters in instead of where the
  claim ends. The quote is now the claim whole. Measured: sums of ones are judged up to 667 terms (the node
  bound, 2,000, is where it was; 668 terms are INCOMPLETE, "expression too large"); a column of 364 money
  amounts (3,649 characters) HOLDS, and is BROKEN a cent off, in 0.2 s; differences, products, quotients and
  quantity-times-price lines of 100 to 600 terms likewise. It is the same reader: against the one before, 205,200
  reads of 22,800 generated expressions and chains (nine ways each) give the same value with its arguments in
  the same order, or the same refusal, except the 4,968 where a flat sum of numbers is now read and one where
  both refuse and sympy's exception name differs from call to call; with both bounds lifted the loop and the
  recursion agree on 800 chains of 100 to 400 terms; 400 long sums agree with exact fractions worked without the
  engine. No held text is quoted differently: none of the 1,301 claims read from 9,258 texts held in this
  repository reached 160 characters. 62 of 62 planted defects fail the tests. Found here: a claim over 4,000
  characters came back SYSTEM_ERROR ("expression too large"), which is not the word for "too long to check".
  That is the entry above. Seen here and not from this change: under some hash seeds sympy refuses the first unevaluated read of a text
  holding 0/0 in a process and reads it the next time.
- A long chain of terms is read once, and brackets nested too deep to be a claim no longer raise. The arithmetic
  grammar tries each term of a text as the start of a claim. Where a parse found none it started again one term
  on, and it copied the parts read so far at every term, so a text that is one chain with no claim in it
  ("12 - 12 - 12 ...") cost about the cube of its length in each of the five grammar readers: one `verify` call
  on such a text at the 20,000-character bound took 376 s. A bracket that never closes fails only after
  everything inside it is read, and each bracket inside it then read the same text again. And the parser calls
  itself once for each bracket it enters: brackets nested 1,000 deep (a 2,009-character text of "(" and digits)
  raised RecursionError from `verify`, `audit` and `discern`, and `POST /verify` answered 500. Now the reader goes
  on from where a parse with no claim ended (no later start inside it can give one: it reads on to the same verb
  and the same right side, or ends inside a bracket), the parts are built in place, and a place where no term
  was found is not tried again. `audit.MAX_NESTING` (64) bounds the stack: a run of the text (a stretch of
  numbers, signs, brackets and verbs with nothing else between them) that nests brackets deeper is left unread
  whole, because the inner part of an equation is not the equation, and the runs beside it are read as before.
  After, at the bound: 0.5 s for that `verify` call; the five readers together take at most 0.14 s on each of 39
  shapes of chain and nest, and the whole reading pass at most 0.52 s (before the last of the three changes, 64
  unclosed brackets ahead of a chain still took 3.1 s). The claims are the same: against this grammar with the
  three changes undone, 0 differ on 9,027 texts held in this repository's tests, tools and docs (505 claims;
  none holds a run that deep), on 200,000 generated texts (32,198 claims) and on 17,760 long chains and nests
  (11,324 with a claim). What changes in a reading: a nest deeper than 64 gets no verdict, where one of 65, 100
  or 200 got one ("(((...1 + 1...))) = 2", 65 deep: HOLDS before, nothing to check now); at 400 deep it was
  already INCOMPLETE, and at 1,000 the RecursionError. 43 of 45 planted defects fail the tests; the 2 that pass
  change no claim. Found here, in the verifier and not the reader: a chain of 100 terms that does state a claim
  came back INCOMPLETE ("expression too deeply nested"; 50 terms were judged). That is the entry above.
- A long run of blank characters no longer stalls the reading pass. Reader patterns let blanks stand between the
  parts of a claim and are tried from every character of the text, so a run of N blanks cost N * N steps or worse.
  Measured before, on one small claim followed by blanks: 3,000 of them took about 5 s on every text route
  (`verify` with a `claim`, `audit`, `discern`, `POST /verify`), the same for spaces, line breaks, tabs, CR LF
  and no-break spaces; at the 20,000-character bound one `verify` call took 180 s, and numbers set 64 spaces apart
  took 16.5 s. `audit._clamp_blanks` now gives the readers any run longer than `MAX_BLANKS` (8) as its first four
  and last four characters plus one of each kind of blank that stood only between them, so a line break stays a
  line break; the digit clamp runs first. After, at the bound: 0.01 s on each route for each of six kinds of run,
  0.2 s for the spaced numbers. The bound is 8 because the cost grows with the square of the run that is left:
  numbers set 8 spaces apart cost 1.1 s at the bound, against 0.5 s a single space apart, 2.5 s at 16 and 23 s at
  64. The report is the one the same text gets with short runs; quotes are whitespace-normalised and cite the text
  as it was sent. What changes in a reading: a reader's bounded window now reaches across padding, so a padded
  sentence reads as the sentence with less padding ("a 240,000 loan", 60 spaces, "on a 300,000 property is 80%
  LTV" got no verdict and now HOLDS). Measured on 652 sentences from this repository's tests, tools and docs that
  give a claim as written, each with gaps widened to 9, 20, 46, 101 or 600 spaces, tabs or no-break spaces (7,172
  padded readings): none that read as the sentence itself before reads otherwise now; up to 16 more per width do
  (none at 9, 15 or 16 at 101 and 600 spaces); in 5 the reading changed without matching either (3 are the
  wording below, 2 a piece of an equation system that was read and now is not). Of this repository's 177 texts
  that hold a run longer than 8, the claims changed in 0. What it costs: a number written with a long run inside
  it ("27", blanks, "million") keeps at most 8 of them in its spec's `claimed_literal`; and a run that cycles
  through all 29 kinds of blank is not shortened below 33 characters, so numbers set that far apart still take
  4.8 s at the bound. Also, in the de-identifying step, the attribution frame's pattern was given the blanks that
  open a text, and when no frame followed, two of its gaps shared them every possible way: 110 s at the bound
  through `context.run_verified` (library callers only; the tools trim a claim first). The blanks are now stepped
  over and counted in the offset: 0.01 s. 35 of 35 planted defects fail the tests; 2 survived first and showed a
  time test that could not fail. Found here: a text that is one long chain of plus or minus terms with no equals
  sign ("12 - 12 - 12 ...") took 376 s at the bound, because five grammar readers each started again from every
  term. That is the entry above.
- Bold marks are not part of the claim. A caller that writes markdown puts its answer in bold, and a claim with
  `**` in it got no verdict. With only the value in bold ("15% of 200 is **30**") no reader of any kind read it:
  0 of 14 sentences on main, and 1 of 31 claims of kinds other than plain arithmetic. The arithmetic grammar read
  neither "**2 + 2 = 4**" nor "**Total:** 2 + 2 = 4", because a number after two stars was taken for a power's
  operand. Now a pair of star runs that wraps something on one line is taken out of the text before any reader
  runs, so a text in bold is read as exactly the same text without it: the same claims, the same verdict, the
  same declining of a claim the text does not assert, the same chain, the same coverage. A run is a mark only by
  what stands outside it: an opening run has a non-space after it and no letter, digit or closing bracket before
  it; a closing run has a non-space before it and no operand after it. So a power sign is never a mark: `2**3`,
  `x**2`, `(1 + 1)**2`, `2 ** 3`, `10**-3`. The quote of each claim is cut from the text as it was written, marks
  and all, in the reply and in the sealed record. What governs a claim ("which is false") is looked for on the
  text without the marks, because on the text as written the marks stand between the claim and those words.
  Measured over the sentences in this repository's tests, tools and docs that give a claim when read plain, each
  sent in a dressing and compared with the same text without the marks. Whole in bold: 315 of 456 kept their
  claims on main, 455 of 455 do now. After a bold label: 391 of 456, now 455 of 455. The value in bold: 7 of 264,
  now 263 of 263. A bold label and the value in bold: 3 of 264, now 263 of 263. The same as a list item: 3 of
  264, now 263 of 263. A bold note after the claim was read already (456 of 456, now 455 of 455). One sentence
  fewer gives a claim in this tree than on main. Of the 383 texts here that hold two stars in a row (powers,
  globs, bold), what is taken changed in 0; of 2,289 sentences, what the arithmetic grammar takes changed in 0.
  Taking the marks out of a text at the 20,000-character bound takes under 5 ms (eight shapes). What it costs:
  two star runs that pair up without being meant as bold are taken out, as a markdown renderer would take them
  ("src/**/*.py and docs/**/*.md" on one line); the bold and the plain wording of one claim seal to different
  records, because a record cites the wording; and two stars with no partner on their line, before a digit, are
  a power sign that carries the side on, so "5 + 3 = 2 **3" gets no verdict where it was called BROKEN as
  "5 + 3 = 2", and a claim followed on its line by an unclosed bold run that opens with a digit gets none
  either. Left as they were, each still without a verdict: a value in `__`, `*`, `_`, backticks, `~~` or `<b>`
  (0 of 14 each). 56 of 56 planted defects fail the tests.
- Each side of a plain equality is read whole, or the claim is not read. The plain reader (verify's `claim`, and
  audit) took an arithmetic claim as an expression, a verb and one number: right of the verb it took the first
  number and dropped the rest. "2 + 2 = 1 + 3" was checked as "2 + 2 = 1" and called BROKEN. "2 + 2 = 4 + 1" was
  checked as "2 + 2 = 4" and its true piece confirmed. "8 / (2 + 2) = 2" raised ValueError in the reader, an
  internal failure over the wire and a 500 over HTTP. The same equalities sent as a packet (`mode: equality`)
  were judged right, 18 of 18; only the reader cut them. Now the right side is an expression too, and both sides
  go to the one equality check. One signed number on the right is the claimed value exactly as before. A piece of
  an equation is not the equation, so where either side goes on with something the grammar does not read,
  nothing is taken and no verdict is given: on the right a power, a percent, `1e3`, a product written without a
  sign (`2(3 + 1)`), a minus written tight (`4-1`), a mixed number, an operator before a letter (`4 + x`); on
  the left a call (`sqrt(16) + 1 = 5`), a tight minus (`5-2 + 2 = 5`) or an operator whose left side was not read
  (`x + 2 + 2 = 5`), each of which was read from its tail and called BROKEN. The right side stays on its line.
  In "a = b + c = d" the first equality is not taken, because it is a chain to one writer and a running
  calculation to another ("2 x 3 = 6 + 4 = 10"); "b + c = d" is taken, unless a spaced dash in it may be the
  dash between two statements. Measured on two sets of sentences, the first written before the change and the
  second after its design and before its code: wrong verdicts or raises went from 37 of 76 to 1, and from 49 of
  101 to 2. The 19 sentences of the first set with one number on the right did not change. Of the 32 sentences of
  the second set that had to stay as they were, 31 did, and 1 changed for the better: a dash that opens the text
  is a list mark, as a dash that opens any later line already was. Over every sentence in this repository's
  tests, tools and docs that holds a digit and a claim verb (2,289), what the grammar takes changed in 2, and in
  each a piece of a longer expression was dropped. 120 generated equalities with an expression on each side, their
  truth worked out in Python, get the right verdict, 120 of 120. On one line of 32,000 equalities the grammar
  takes 0.5 s where it took 0.4 s. What it costs: a running calculation with a label in it ("2 x $3.50 = $7.00 + $0.56 tax = $7.56")
  had its first step confirmed and now gets no verdict; a number followed by an operator and a word ("= 108 +
  tax", "= 108 plus tax") or by a percent sign ("40 + 60 = 100%") was read as the bare number and now is not
  read. Left as they were, each read as the bare number: an exclamation mark ("3 * 2 = 3!"), a letter on a
  number ("= 4x"), a lone bracketed number after a space ("= 2 (4)"). A number alone on the left ("24 = 6 * 4")
  is still not a claim. 77 of 77 planted defects fail the tests.
- One verdict, one seal. A verdict served from the memo is the verdict that was worked out, and it now has the
  one sealed record and the one hash. Before, with the memo on (its default), the record of a hit held
  `data.bucket {hit, verified_at, engine}`, a reading of the host's clock among them, and every record's budget
  held `bucket_hits`. Measured over seven shapes (steps, two domains, a plain claim that holds and one that is
  broken, a mode call, a document, an audit), each sealed three times: the three seals named one hash in 1 of 7
  before and 7 of 7 after, and that hash was the one the memo-off engine gives in 0 of 7 before and 7 of 7 after.
  The reply still says a verdict was served and when the memo was filled (the trail's `memo`, the trace's
  `bucket` events and `bucket_hits`); the record no longer does, and a record now holds no reading of the clock.
  What it costs: `bucket_hits` was in every record's budget, 0 included, so every record sealed from here on has
  a different hash from the same packet sealed by an earlier engine. A record sealed earlier keeps its hash,
  comes back as it is, and its page still shows the "served from the bucket" line. `data.bucket` was absent from
  every record that was not a hit, so a reader already read a record without it, and `docs/verify_receipt.py`
  read neither field. This changes what `tests/test_bucket.py` pinned, that the record and its page name the
  bucket, on the owner's decision of 2026-12-04. 12 of 12 planted defects fail the tests.
- The time is stated, and the core has one clock. A reply that gives a judgement (`verify` in every shape it
  answers in, `audit`, `scribe`, `ledger_verify`) carries `judged_at {utc, epoch, clock}`: the instant it was given,
  as text to the second in UTC and as that whole second, with whose clock it is (`"host"`: the host's own, which
  nothing outside the host checks). Before, no reply said when it was given (measured on main: 0 of 20 verify
  replies carried a time). It is put on after the verdict and any seal are finished, so it is in the reply and in
  no sealed record: with the memo off, 20 of 20 replies given a day apart are the same apart from `judged_at`, and
  the same packet sealed at the two instants has one hash (3 of 3 shapes). `seal_fetch` returns the record as it
  is. `discern`, `find_verifier` and `capabilities` judge nothing, state no time and read no clock. A reply that
  is only an error states none and keeps its type on the wire. Every read of the instant goes through the new
  `concordance/clock.py`: the host's clock was read for itself in seven modules and is now read in one place,
  which a test sets. `tests/test_one_clock.py` parses every module of the package: none but `clock.py` reads the
  host's clock, and each of the 8 readers of the one clock is listed with what it reads it for. No check reads
  it, so no tool's verdict depends on it; the one gate that does is the wait gate of the gated library path. A
  span (a timeout, a rate) stays on the monotonic counter. The core asks no network for the time. Not built: a
  claim about the present ("Today is Friday") is still
  INCOMPLETE. A new reply field is a minor change under VERSIONING.md, and it has a cost a caller should know:
  two replies to one call are no longer equal as wholes. One test here compared two `/ledger/verify` replies
  whole and failed in a full run when a second ticked between them. So the suite's own clock now ticks a second
  on every read (`tests/conftest.py`, rule 4), which makes such a test fail every time; under it no other test
  of 9,691 did. 50 of 50 planted defects fail the tests.
- The seven conversion factors are their definitions. `compute._UNITS` held an ounce, a gallon, a quart, a pint,
  a cup, a tablespoon and a teaspoon cut to six to eight figures (a US gallon is 231 cubic inches, 3.785411784 L
  exactly, and the table held 3.785411), and a conversion in one of them was left to the doubles and never
  opened again on the exact forms. So the definition was refuted and the cut value confirmed: "1 gallon =
  3.785411784 liters" MISMATCH, "1 gallon = 3.785411 liters" CONFIRMED, "1 gallon = 16.000000 cups" MISMATCH.
  Measured on every pair of units through one of the seven, five amounts, 7 to 12 stated figures, with truth
  from the definitions as exact fractions: true claims confirmed, 278 of 1,980 before and 1,980 of 1,980 after;
  the cut table's own value, wherever it is false to its figures, refuted, 6 of 1,707 on main (0 of 1,707 on
  this branch before the change) and 1,707 of 1,707 after. Each factor is now the definition written in full
  (an ounce is 28.349523125 g, a sixteenth of the pound of 453.59237 g; the quart, pint, cup, tablespoon and
  teaspoon are the gallon's 4th, 8th, 16th, 256th and 768th), the list of units left to the doubles is gone,
  and every conversion by factors is opened again. Of the false values the product-law entry below counts as
  still confirmed, the 93 conversions are now 0 of 185 (all 16 families: 1,136 of 5,262, was 1,229 of 5,294),
  and no true claim there is refuted (0 of 19,638).
  What stays as it was: a claim sent with no literal (140 of 140 the same, at the check's 1e-3), a claim stated
  to four or five figures (70 of 70 the same), and what `compute.answer` prints (six questions, identical; it
  prints six figures). What changes for a caller: a claim in one of these units stated to seven figures or
  more is now judged against the definition, and a record sealed for a conversion in one of them holds a
  different recomputed value after this change than before it. No factor moved by more than one part in a
  million (the pint and the cup). 29 of 29 planted defects are caught, 24 of them by a claim being judged
  wrongly and not by the pin that compares the table with the definitions row by row.
- The rule of 72 tells a refused claim only what is true of it. A refused doubling time was told how to say it
  in one sentence, the same for every claim: that it states one figure and no hedge and is judged exactly, and
  that 'about' the claimed figure or the value to one decimal would hold. Each statement of that sentence was
  checked against the check itself, on a grid of 22 rates, four numbers of decimals, 13 offsets, hedged and not.
  Before, 1,365 of 1,374 sentences held a false statement: the count of figures in 1,301, "no hedge" in 639,
  "judged exactly" in 1,310, the hedged wording in 1,210, and the named value in 98. '10.30' states four figures,
  a hedged claim has a hedge, and 'about 71.4 years' at 1% does not hold. Now the figures, the hedge and the
  window are the ones the claim's own band recorded, and a wording is offered only once the check, asked that
  wording, confirms it: the hedge where it would hold, and the value to the fewest decimals (one to three) that
  hold. After, 0 of 1,373 hold a false statement and all 1,373 name a wording that holds. The verdict, the band
  and the returned data are unchanged; only the sentence after the band's own differs. 27 of 27 planted defects
  are caught (three got past the first tests and each got one). See `tests/test_the_advice_says_what_is_true.py`.
- An expression rides a bind. A confirmed equality, derivative or antiderivative handed nothing to the next step
  of a derivation, so a chain typed the confirmed expression again and nothing held the two texts to be one. Of
  9 true chains bound by an expression, 0 read HOLDS, and of 4 whose second step was false of what the first
  confirmed, 0 read BROKEN: each stopped at an unresolved binding. Each of the three checks now hands on what it
  read, under the field it read it by (`expr_a`, `expr_b`; `function`, `claimed_derivative`; `integrand`,
  `claimed_antiderivative`), as the text it was given and only once it is confirmed. After: 9 of 9 HOLDS and 4 of
  4 BROKEN. The 3 chains whose first step is false still stop there, and the 2 binds to a key no step hands on
  stay unresolved. A printed value never crosses a bind: sympy prints a float to 15 digits, and the next step
  would refute a claim on the engine's own rounding. The step that takes a text reads its names by its own
  variables. An equality held only to a stated precision hands on no expression. Nothing here enters a trail or
  a seal.
- A true identity with a call on a side is no longer refused for a pole both sides share. The equality check's
  pole guard compares denominators as written, and its one lift read only sides written out with no call, so
  `sin(x)/a/a = sin(x)/a**2` and `diff(s/a, s)**2 = 1/a**2` read MISMATCH and were told a removable singularity
  made them no identity. A second proof, `_same_singular_set`, is asked only once the first has declined and only
  where a side holds a call. It takes `sin`, `cos`, `exp`, `sinh` and `cosh`; `sqrt` and `Abs` outside a `diff`
  or an `integrate`; and `diff` and `integrate` over what has every derivative. It reads every denominator
  written anywhere in a side, those inside what a `diff` or an `integrate` was handed too, and a denominator such
  a call hands back that it was not handed ends the proof. It can only lift a MISMATCH, and only on proof. The
  guard is as it was, and so is every row of `tests/test_poles.py`.
  Measured on 73 labelled claims: of 38 true identities with the same poles on both sides, 5 were confirmed
  before and 33 are now; the 30 with a removable singularity are refused before and after, and so are the 5
  false ones. Still refused though true: `log`, `tan`, a pole in a name a definite integral binds, `Sum`, and a
  `diff` or an `integrate` over a root or an absolute value. A claim with a call that nothing lifts is now told
  its denominators "are not proved to vanish at the same places"; before, it was told of a removable
  singularity that nothing had shown. A claim with no call keeps its sentence.
  The proof reads each `diff` and `integrate` again, so within one `verify_equality` each now runs once for each
  exact way the claim writes its arguments, in a record that lasts for that claim in that thread and no longer.
  Without it, an integral that took 2.0 s on main took 4.1 s; with it, 1.3 s. Over the 96 rows of
  `tests/test_poles_with_calls.py`, sympy's cache cleared before each ask: 0.64 s before, 0.70 s after.
- The lookup answers by law. `find_verifier` named a domain and its packet and said nothing of the law a check
  computes by: asked by name for each of the 25 modules whose checks record a shared law, 0 of 25 replies named
  one. Each schema now lists `laws`, the record a check writes in `shared_law` with the arguments that are fixed
  before a claim arrives (those the claim sets are listed under `from_claim` and given no value), and `units`,
  the unit each input field reads and each output hands on, read the way a bind between steps reads them. The
  reply carries `by_law`: for each law the decided domain's checks compute by, and each law the query names by
  its form ("log scale", "product of powers"), every check in any domain that computes by it. Where no one
  domain is decided, only a law the query names is answered there; a cry for help is answered with none.
  The index is read from the checks themselves (`schema.py`): each `verify_*` function's own calls to a law's
  builder and to `band()`, the second through at most one helper of its own module. Nothing is assigned by
  hand. A call the source does not spell out adds nothing, and where the source does not fix which output a
  band weighs nothing is said of any output of that check.
  Measured: 42 checks in 25 modules, 33 on the log scale and 9 products of powers. The 210 law records the
  benchmark's steps write when run all fit the index, 0 disagreeing. Of the outputs handed on with a unit, 123
  are named; 106 of them are run by the benchmark and agree, 0 differ, and 8 that run with a known unit are not
  named because the claim sets their unit. 301 input fields in 47 modules read a unit. Asked by module name, 25
  of 25 replies now list the law in that module's schema and 20 of 25 under `by_law` (in the other five the
  lookup decides no single domain). The cost is the size of the reply: those 25 grow from 191,591 bytes to
  325,683, and "decibel ratio" from 18,634 to 27,049. The index loads no sympy, scipy, numpy or mpmath.
  Nothing here enters a verdict, a trail or a seal. The reply gains fields and loses none.
- The product of powers is written once. Twelve values in nine checks were each a formula written by hand in
  doubles: a circle's area and circumference, a rectangle's area, a sphere's volume and surface, a cylinder's
  volume, a cube's volume and surface, kinetic energy, the rule of 72, an hourly wage from a salary and a
  conversion by factors. Each is now a `Form` in `verifiers/product_law.py`, a constant and the power of each
  input. The form computes the double as the line did, writes the same value as exact text, and records itself:
  `shared_law {form, law, of}` in the check's data, the trail and the sealed record (`docs/RECEIPT_SPEC.md` 4c),
  so seals from different fields say in the same words that they are one law with different constants. A seal of
  one of the nine checks made from now on carries that record, so its content differs from a seal of the same
  claim made before.
  The doubles are unchanged, bit for bit: each form against the line it replaced on 600 draws, and on inputs
  found for the purpose where `x ** 2` is not `x * x` (985 of 2,000,000 doubles here); `1e200 ** 2` still raises
  where `1e200 * 1e200` would have answered inf.
  Where a claim is stated in figures the exact forms are asked the question the doubles answered, and the exact
  answer stands whichever way it goes. Measured on 155,545 results recorded on this tree before the law and run
  again after it, `shared_law` left out of the comparison (it is new on every result of the nine checks):
  127,102 identical to the last byte; 23,855 false claims confirmed before and refuted now, every one in the
  eleven families the law covers; no true claim changed verdict; 4,588 the same verdict in another sentence (most
  held before by the allowance for the engine's own rounding and settled exactly now); nothing else. The
  benchmark's 1,796 are identical. False values written out to the last figure and confirmed: 4,669 of 5,294
  before, 1,229 after. False by a few units in the last place and confirmed: 27,220 of 60,127 before, 6,805
  after. Every true claim that held still holds (19,606 of 19,606; 30,554 of 30,554; 1,800 of 1,800 at the
  halfway point).
  What still confirms a false value in its last figures is outside the law. Of the 1,229: compound interest
  1,071 and molar mass 65, whose second look is itself a double, and 93 conversions through one of seven factors
  `compute._UNITS` cuts short of its definition (ounce, gallon, quart, pint, cup, tablespoon, teaspoon). Those
  are left to the doubles, because an exact answer worked from a factor that is itself cut short would be exact
  about the wrong number; correcting the table is its own change (made since: the entry on the seven
  conversion factors above, after which the 93 are 0). Sums are outside the law too (a rectangle's
  perimeter, a cylinder's surface), and a temperature conversion, which adds.
  Each geometry form's constant and powers are what the shape's own parametrization integrates to (the area
  element of a surface, the speed of a curve, the determinant of a solid's map), derived exactly and compared
  with what the form records and writes, 8 of 8. The sphere's element comes out as `r**2*Abs(sin(t))`: the form
  is the integral over one chart, 0 to pi.
  `mathematics._exact_text` is read at sixty figures and rounded once to the figures it shows. It was read at
  twenty, where the twentieth figure is not always the rounded one. It shows two figures past what the claim
  states, fifty at most, so a claim of more than twenty figures is seen to miss.
  Found and left: where the doubles refute it, the rule of 72 tells a claim of several figures that it states
  one figure and no hedge (3 of 3, on main and here). A claim the doubles held and the exact forms refute is not
  told that.
  The stored-verdict closure of five domains grows with the law, and of no other (78 compared with main):
  economics, geometry, labor, physics and units now move with `product_law.py`, and the four of them that did
  not read `mathematics.py` now do.
  `tests/test_product_law.py` (114); 61 of 61 planted defects fail it.
- A bound number keeps its unit. A bind handed one step's confirmed number to another step's field and never
  looked at either unit, so a value wired into a field of another unit (a day's kWh into `battery_wh`, m2 into
  `volume_m3`, N into `total_load_kn`) with the next claim worked from the numbers as wired confirmed at every
  step. Measured before, on 8 such wirings of 300 chains each (truth from 60-digit decimals, never from the
  checks): HOLDS 2,400 of 2,400, the unit named 0 times. On 7 right wirings (5 across two domains) the true claim
  held 2,100 of 2,100 and a claim 1%, 2% or 10% off was BROKEN 6,293 of 6,300.
  Now the unit a check recorded for an output (`band.unit`) is compared with the unit the bound field reads: the
  one its name ends in, or for `<x>_value` the one written beside it in `<x>_unit`. Both are read from two closed
  tables in `verifiers/si_units.py`; a spelling that is not listed names no unit and nothing is said about it. Where
  both are known and differ the number is not put in: the step is a gap (never BROKEN, its check never runs), the
  trail names both units (`unit_mismatch`), the reply asks which was meant (`asks`), and where the factor table
  carries both units in one kind of quantity it names the conversion step (`route`). Nothing is converted.
  Measured after, same chains: wrong wirings HOLD 0 of 2,400 and are refused with the unit named 2,400 of 2,400;
  right wirings exactly as before (2,100 of 2,100; 6,293 of 6,300; a false first step never held, 2,100 of
  2,100). With the rule switched off on the same tree the census is byte-identical to main's.
  On the benchmark's own packets: of 287 outputs a bind can read, 116 carry a unit the tables name;
  of 791 input fields, 183 read one. 747 chains binding an output into a field of its own
  unit and 2,296 where either unit is not known: the whole reply identical with the rule on and off,
  747 of 747 and 2,296 of 2,296. 3,480 chains where both are known and differ:
  refused at the bound step with both units named and one question, 3,480 of 3,480. With the rule off
  those read HOLDS 1,061, BROKEN 2,181, an engine error 236 and INCOMPLETE 2: a
  refutation built on the wrong quantity is not given either. Where a check's recorded unit and its own output's
  name are both known they agree, 81 of 81.
  Left out of the tables on purpose, because the same letters mean two things somewhere in the checks: "C", one
  lower-case letter ending a field, "ev", "mol", and energy per day (`solar_daily_yield` hands on a day's kWh as
  "kWh"). So a kelvin value bound into `temperature_f` is not caught, nor a fraction bound into a `_pct` field.
  Not built: the factor table (`compute._UNITS`) carries length, mass, volume and time, so for kWh into Wh or N
  into kN the conversion the reply asks for has no check of its own yet; that table also feeds the plain-text
  reader, so widening it is its own change. The benchmark has no bind, so its 1,796 results cannot move.
  The factor table, which knows a unit written out ("kilometers"), is handed to `si_units.py` by the chain and
  not imported there. Seventeen domains read that module for dimensions; with the import, `compute.py` was in
  the stored-verdict closure of 18 domains where main has it in 1 (the first whole gate caught it), and it is 1
  again.
  `tests/test_the_unit_rides_the_bind.py` (218); 79 of 79 planted defects fail it. Every name the
  reader takes a unit from (467 in 41 units, of 2,314 name-shaped texts in the checks) is pinned in that file: a
  new field ending like a unit fails there until it is read and listed.
- A verdict the doubles gave is opened again wherever something more exact can be asked, and the more exact answer
  stands, whichever way it goes. Until now only a refutation was opened again, so a false value the doubles
  CONFIRMED stayed confirmed: "0.1 + 0.2 = 0.30000000000000004" was called exact to 17 figures, and where a sum
  cancels the doubles lose the value at any number of figures ("10000000000000000 + 5.455 - 10000000000000000 is
  6.00000" was confirmed, and the true 5.455, sent with no literal, refuted). Measured before, on 300 sums that
  cancel (truth from 60-digit decimals, never from the checks): of the values the doubles gave, written to six
  figures, 235 were false and all 235 were confirmed.
  Mathematics. `numeric` asks the exact forms at the window the doubles judged at: the half unit of the stated
  figures, the one-figure window, or the flat window of a claim sent with no literal. `equality` asks them where
  both sides are plain numbers and a decimal took part, and `inequality` does the same ("0.1 + 0.2 > 0.3" held and
  "0.1 + 0.2 <= 0.3" was refuted). A refutation made this way carries `settled_exactly`, `doubles_agree`, the
  value on the exact forms (`exact_value`) and how many of the stated figures are right (`figures_right`), and no
  band or counterexample: nothing was measured in doubles. Where sixty digits cannot tell, the doubles' verdict
  stands as it was. A claim of zero is settled as before, on a proof of zero, and is not asked. Compound interest
  and molar mass judge a confirmation again as they already judged a refutation (`verifiers.base.judged_again`,
  now both ways).
  Measured with the rule on and off on the same tree, 155,545 results: 145,869 byte-identical; 6,103 false claims
  confirmed before and refuted now; 1,551 true claims refuted before and confirmed now (900 sums that cancel sent
  with no literal, 651 inequalities); 2,022 with the same verdict and a more exact sentence; nothing else. The
  benchmark's 1,796 results are byte-identical. Through the four routes into mathematics (20,400 claims), false
  claims confirmed 4,586 before and 0 now, true claims refuted 900 and 0. Of 6,000 comparisons of a decimal sum,
  651 false ones held and 651 true ones were refuted before, 0 and 0 now. Of 15 plain sentences, the 7 false ones
  all held and are all BROKEN; the 8 true ones hold as before.
  Two defects found on the way, both fixed. The exact comparison of the entry below gave one hedged figure a whole
  unit where the rule grants it half ("about 5" held for 5.9). And a test pinned "x^2 = 2 has solution
  x = 1.41421356237310" as BROKEN: it is the root to its 15 figures, the doubles lost the residual to
  cancellation, and it holds.
  Not changed: a check that works in doubles and nothing else. Of 5,294 false claims of 15 figures or more that are
  a check's own double, or the double nearest the truth, written back (16 families of 300), 5,240 held before and
  4,669 hold now: `numeric` and `equality` 564 and 0, compound interest 1,078 and 1,071 (its second look is a
  double too), the rest as before. The same values written to 12 figures are true in 4,800 of 4,800. Not covered
  either: an equality with a symbol in it and decimal coefficients, which is still judged in doubles.
  `tests/test_the_doubles_are_asked_again.py` (147) with `tests/test_the_engines_own_rounding.py` (130); 174 of 174
  planted defects fail them (95 new, and the 79 of the 89 below that still apply).
- No stated window refutes below the arithmetic that checks it. A value stated in words earns half a unit in its
  last stated place, and every check recomputes in doubles, about 16 figures, so the value a claim is compared with
  is itself a few parts in 2^52 from the true one. Two kinds of TRUE claim were refuted by that: a value written to
  15 or more figures, and a value exactly at the edge of its window at any number of figures ("1.1 x 1.05 is 1.15":
  the product is 1.155, exactly half a unit away, and which side the doubles put it on was chance). Measured before,
  on 17 families of 300 generated cases (5,100; truth from 60-digit decimals, never from the checks): true values
  not refuted 5,100 at 6 figures, 5,036 at 12, 4,626 at 15, 3,971 at 16, 2,755 at 17 and 2,789 at 20; and of 600
  claims at the edge, 471 held in each of three checks (a rectangle's area, `numeric`, `equality`).
  Three things answer it, each where it fits. One, `verifiers.base.held_to_rounding`: a claim its window would
  refute by less than the engine's own rounding (`rounding_allowance`: eight parts in 2^52 of the recomputed value;
  the largest error measured over the plain formulas was 3.44 units in the last place of a double) is held, and the
  result says so: `band.rounding`, `rounding_allowance` beside the stated window, the rule's own words, and in the
  detail "held by +-X allowed for the engine's own rounding, and not checked more closely". A check whose formula
  loses more declares its own figure: the cyclic quadrilateral's area, where each (s - x) is a difference (8 plus
  the sum of s/(s - x) parts). Two, `verifiers.base.judged_again`: a check whose own value is looser than a double
  judges a refuted claim once more against a more exact one, and a confirmation carries which. Compound interest:
  the power (1 + r/n)^(n t) multiplies its base's rounding by n t (daily over decades, up to 11,533 units in the
  last place: 45 of 300 values true to 12 figures were refuted), so the second look is at P exp(n t log1p(r/n))
  (`recomputed_as`, with `power_form_value` kept beside it). Molar mass: the sum is rounded to six decimals for
  display and a table sum runs to eight (NaCl is 58.43976928: 13 of 300 refuted at 12 figures or more), so the second
  look is at the sum itself (`unrounded_sum`). Three, mathematics asks its exact forms at sixty digits before it
  refutes a stated value, in `numeric` and `equality` (`settled_exactly`): a true value holds and a false one is
  still refuted at any number of figures, and only where the exact forms cannot be asked does the allowance apply
  (`within_rounding`, never called exact).
  In this step only a refutation was opened again. A census of 104,150 results, the rule on and off on one tree:
  68,314 byte-identical, 35,836 that were refuted and are not now, and no other difference; the benchmark's 1,796
  results byte-identical and 1,796 of 1,796 correct. After: true values refuted 0 of 30,600 (6,323 before); 5,100 of
  5,100 hold at every number of figures; 600 of 600 at the edge in each of the three checks; claims false by one
  unit in their last stated place refuted 4,669 of 4,669 at 3 figures, 4,988 of 4,988 at 6, 5,097 of 5,097 at 9 and
  5,094 of 5,100 at 12, each as before. In plain sentences a circle's area and a sphere's volume written in full
  hold in 300 of 300 at every number of figures (at 17: 147 and 89 before), and no true four-sided area is refuted
  by the first reply (32 of 300 before).
  The price, stated. A check that works in doubles and nothing else cannot tell a claim false by less than its own
  rounding from a true one, and no longer refutes it. Of 5,100 claims that are the double nearest the truth moved j
  units in its last place and written out in full, refuted before and now: j=1 3,425 and 345; 2: 4,216 and 497;
  4: 4,842 and 565; 8: 4,986 and 599; 12: 5,039 and 2,207; 16: 5,056 and 3,889; 32: 5,076 and 4,907. Before, those
  refutations came with 2,345 of 5,100 true 17-figure values refuted beside them: the doubles could not tell the
  two apart then either. In the census, 7,071 of the results that moved are claims right to every figure they
  state and 27,866 are not, the farthest 32.44 units in the last place of a double outside its window. Mathematics
  pays almost none of it (`numeric` at j=1: 170 of 300 refuted against 176). A circle of radius 48.825 with its
  area claimed as 7489.1818585351, false in its 14th figure by 0.55 of a unit, now holds, and says it was not
  checked more closely. A constant held this way is no longer said to be right to its stated figures.
  Not changed by this step: a false value the doubles CONFIRM. Six of 300 daily-compounding claims false in their
  12th figure were confirmed on the power's own error, and "0.1 + 0.2 = 0.30000000000000004" was called exact; the
  entry above closes that where something more exact can be asked. Not covered: a check that
  multiplies its rounding past eight parts and declares nothing (the quadrilateral's diagonal path, the photonics
  and scale checks at many figures), and an expression the exact parser refuses (it falls back to the allowance).
  The exact comparison takes the last stated place from the literal's text as an integer
  (`verifiers.base.stated_place`), never by rounding a float back to a power of ten.
  `tests/test_the_engines_own_rounding.py` (130); 89 of 89 planted defects fail it.
- When the facts given do not fix the answer, the check names the missing fact and gives the limit it can still
  prove. Three checks answer this way, and the plain-text reader reaches the first.
  `geometry.quadrilateral_area`. Three sides fix a triangle; four sides do not fix a quadrilateral, whose area is
  anything above zero up to the cyclic one's, sqrt((s-a)(s-b)(s-c)(s-d)) (Brahmagupta; for every quadrilateral K^2
  is that product less abcd cos^2 of half the sum of two opposite angles, Bretschneider 1842, cited). Until now a
  quadrilateral's fields were read by no check: a claimed area got no verdict and no reason, and beside a true
  rectangle in the same packet an area no shape can have read HOLDS. Now `quad_cyclic: true` fixes the area. A
  diagonal (`quad_diagonal` from the a-d corner to the b-c corner, `quad_diagonal_2` the other one) cuts the figure
  into two triangles (Heron), which lie either side of it (added) or on the same side (one taken from the other: a
  figure only when one triangle's far corner is inside the other, since otherwise two sides cross). So one diagonal
  leaves one figure, which is judged, or two. `quad_convex` picks between two when only one of them is convex, the
  other diagonal always does, and both diagonals fix every figure, bent inward or not. With no such fact, or with
  two figures left, a claim above the limit, or one that is neither figure's area, is BROKEN, false whatever the
  shape; any other claim gets no verdict, never a confirmation, with the missing fact (`need`), the question, an
  example and the proved limit (`limit`) in the trail's guidance. Sides 7, 24, 20, 15: on a circle 234, the diagonal
  25; on four sides 200 and 234 are not settled and 240 is false. Sides 17, 17, 10, 10 with the diagonal 16: 168 (a
  kite) or 72 (a dart), and 100 is false. Facts that contradict each other, or cannot be, are an error. The window
  is the scale of the area with no flat floor; a tolerance sent with the claim can only narrow it.
  The reader. "A cyclic quadrilateral with sides 7, 24, 20 and 15 has area 234" is judged; "a quadrilateral with
  sides 7, 24, 20 and 15 has area 240" is BROKEN; four sides with an area within the limit are left open, and the
  reader's result now carries the step's guidance, so the missing fact reaches whoever sent the sentence. Only what a
  sentence states without a drawing is read: the four sides, and the word cyclic or convex in front of
  "quadrilateral". A diagonal is never read from prose (which corners it joins depends on the order of the sides),
  "non-cyclic" is never read as cyclic, and sides in two units extract nothing. A claim is judged at the figures it
  states, by the rule every reader pattern shares, so "area 230" holds beside 234 here as it does for a rectangle.
  `electrical.loaded_gain` (A = mu R / (r + R): a source of open-circuit gain mu behind the resistance inside it,
  into a load; a triode stage with its amplification factor and plate resistance is this, and so is any amplifier's
  output) and `electrical.miller_input_capacitance` (C_in = C_i + C_f (1 + A); Miller, 1920). With the load or the
  resistance missing, a gain above mu is BROKEN whatever the missing fact is and any other is left open. With the
  gain missing, a capacitance below C_i + C_f (or, with mu given, above C_i + C_f (1 + mu)) is BROKEN and any other
  is left open. Their windows are the scale of the quantity: a capacitance is 1e-12 of a farad, and a flat floor a
  millionth wide would hold every claim about one.
  One rule changes in the derivation: a check that read a claim and could not settle it (a decline that carries a
  proved `limit`) keeps its step from CONFIRMED beside another check's confirmation; a refutation or an error still
  outranks it, and a decline with nothing read stands aside as before. No check on main carries that key, so no
  existing packet moves.
  A second rule: the limit travels down a bind. A step that binds an input from an open step's output is no longer
  left unrun when its check declares that the input takes a limit (a module-level `LIMIT_INPUTS`, read as
  `<input>_limit` by `verifiers.base.limit_in`; today `miller_gain`). The step is run on the limit in place of a
  value, and a value the caller left at that path is dropped. It is BROKEN when the limit already refutes its claim,
  it is never CONFIRMED (a check that confirms from a limit is our ERROR), and otherwise it stays open with a limit
  of its own, which the next bind carries in turn. Its trail entry lists the bind under `limit_carried`, names the
  step where the fact is really missing under `guidance.awaits`, and asks no question that step already asks. Only
  an open claim hands on a limit, only for the output it was proved for, and only as sides the shared reader takes;
  a refuted, errored or unread source leaves the bind unresolved as before, and no module on main declares such an
  input, so no existing packet moves. A stage of gain 20 behind 10 kilohm with its load missing has a gain above 0
  and below 20, so beside 3 pF and 8 pF a claimed input capacitance of 200 pF is BROKEN whatever the load is, and
  131 pF waits on the load. Measured on one generated family of 200 such stages (truth from the numbers, never from
  the check): 796 of 796 chains answered as the facts allow, against 396 of 796 with the declaration withdrawn; 400
  of 400 refutable claims refuted, each still BROKEN under six other loads (2,400 retries); none confirmed.
  A third: the question is at the top of the reply. Every question the trail asks is listed once on the reply
  itself (`asks`: the step, then the `need`, the question, the example and the route, copied from that step's
  guidance), at the step where the fact is missing; a step that only waits on a fact asked for upstream adds none,
  and what a step proved stays on the trail. Until now the top named a step (`gap_at`), and with the steps listed
  in another order it named a step that only waits, whose entry asks nothing. A document's reply carries the same
  list. So do an audit's and a plain claim's, with the claim's source quote and its domain; and a plain claim that
  a check read and asked about no longer says that no extractor recognised it. The list is on the reply only: no
  sealed record and no document root names it, so every hash is as it was. Measured on the same 796 chains, each
  listed forward and in reverse, by a caller that reads only the verdict and `asks` and sends each fact asked for
  where it is asked: the true verdict in 1,592 of 1,592, as steps and as documents, in two replies at most. A
  caller that follows `gap_at` to that step's entry reaches it in 1,196 of 1,592: in none of the 396 reversed
  chains whose verdict waits on the load. On 600 plain sentences giving four sides, the same caller reaches the
  true verdict in 568 of 600, against 95 of 600 with the questions withheld; of the 473 left open by the first
  reply, 473 carry one question naming their claim and domain, and none says no extractor recognised it (all 473
  did). The 32 were true areas written to 16 or 17 figures and refuted by the first reply, with or without the
  questions: past 15 figures half a unit in the last stated place is narrower than a double's own rounding. The
  rounding rule above closes that: with it the same caller reaches the true verdict in 600 of 600, and the
  505 left open by the first reply each carry their one question.
  Measured on 300 generated shapes whose truth comes from coordinates and the shoelace formula (100 on a circle, 100
  convex and off it, 100 bent inward), with the figures each set of facts allows built from coordinates too: 5,988 of
  5,988 calls answered as the facts allow, no confirmation the facts do not give and no true area refuted; following
  the named fact from four sides reaches the verdict for 600 of 600 claims, in at most three rounds. 23 of 24
  hand-labelled sentences (the one is "area 230", above) and 17 of 17 hand-labelled stage packets.
  `tests/test_quadrilateral_area.py` (156), `tests/test_loaded_gain_and_miller.py` (96),
  `tests/test_limit_down_a_bind.py` (79), `tests/test_the_question_at_the_top.py` (42). Not built: one input takes
  a limit, and none takes a limit that is only a list of values (a quadrilateral's two areas), so a chain of real
  checks is two steps deep; a sentence's question names the domain and the fields to send, not a ready packet;
  the reader reads no gain or capacitance from a sentence; no benchmark case reaches the three checks (a golden
  pair grows the cited 1,796, so `tools/unreached.py` lists them with that reason and they join at the next
  benchmark version); the older checks in `electrical.py` and `geometry.py` keep their flat floors.
- The superheterodyne's own arithmetic: five electrical checks. A transistor radio moves every station to one fixed
  intermediate frequency (IF) by mixing it with a local oscillator one IF away, and filters there; the price is the
  image, two IFs away, which converts to the same IF and cannot be told from the wanted station afterwards. The engine
  checked Ohm's law and a Smith chart and nothing a receiver's design rests on. `electrical.local_oscillator`
  (f_signal + f_IF with the oscillator above, f_signal - f_IF below: 660 kHz through 455 kHz is 1115 kHz) and
  `image_frequency` (f_signal + 2 f_IF or - 2 f_IF: 1570 kHz) each refuse the other's value with that said, and the
  value from the other side of the signal likewise. `image_share_in_band` (max(0, 1 - 2 f_IF / (f_high - f_low)), a
  fraction, the same above or below: over 540-1600 kHz a 455 kHz IF leaves 14.2% of the dial with its image inside the
  band and a 262 kHz IF 50.6%; a claim that counts one IF for two is refused with that said, and a percent is refused
  as not a fraction). `tuning_capacitance_ratio` ((f_high / f_low)^2: 8.78 to 1 for a 2.96 to 1 range; the frequency
  ratio named as the capacitance ratio is refused with that said) and `loaded_q` (f_0 / bandwidth: 45.5 for 10 kHz at
  455 kHz; the inverse is refused with that said). Each claim is judged by band() at its default window, or at the
  window its own literal earns (`claimed_literal`, `hedged`). `tests/test_radio_checks.py` (41). No benchmark case
  reaches them, for the reason the fiber checks gave: a golden pair grows the cited 1,796, so `tools/unreached.py`
  lists each with that reason and they join at the next benchmark version. `docs/schemas.json` is left as it was; the
  live schema is derived from the code and takes the new fields (pinned in the tests).
- Each measured peak against its admitted limit: `manufacturing.peaks_within_limits`, one part of the checker
  `docs/WINDOW_AND_RECORD.md` describes (section 6; the page now says so in 6.1). It takes a window's `limits` and its
  record's `peaks` and compares every reading listed for a quantity with every limit on it through bound(), exactly:
  no tolerance, no unit conversion, and a peak equal to its limit is inside. All inside reads HOLDS; any outside reads
  BROKEN with the two numbers; anything that cannot be determined, with nothing outside, reads INCOMPLETE and says
  why (a limit with no reading, units that differ, a number that is missing, not finite, text, true/false or an
  integer past 2**53, an entry that is not an object, more than 256 comparisons). None of those is an ERROR, because
  an ERROR reads as a fault of the engine and each is the caller's to mend. Each comparison travels out as a band in
  the step's refutations, and what is still needed as the trail's guidance, since a step's data does not travel.
  bound() reads how close a value is to its limit as a ratio, which is a share only where the limit is positive and
  the reading is not negative: for a bound below zero it read a joint held at -30 against a minimum of -45 as 150%
  spent, on a result that is inside. This check states no share there; bound() itself is unchanged. It reads no
  chain, seal or state, and nothing checks that the limits sent are the ones a window admitted. It lives in the
  manufacturing module because a new domain needs a golden pair, which grows the cited 1,796: so
  `tools/unreached.py` lists it with that reason and it joins at the next benchmark version.
  `tests/test_peaks_within_limits.py` (51). `docs/schemas.json` is left as it was; the live schema is derived from
  the code and takes the two fields (pinned in the tests).
- The whole request: a call is answered only when every part of it is one the tool handles. Until now the server
  read the arguments it knew and said nothing of the rest. On main, of 166 valid calls each given one argument
  the tool's schema does not declare, 165 came back exactly as the call without it (the one that differed echoed
  `domain` beside a plain claim as `domain_hint` and did not use it); of the 6 pairs of verify's four forms sent in
  one call, 6 were answered as one form alone, so a false plain claim beside a true step read HOLDS;
  `seal: "false"` sealed; steps sent as a JSON string, or nothing sent at all, read SYSTEM_ERROR, which blames
  the verifier. The law is the tool's own schema in `tool_registry`, which already publishes
  `additionalProperties: false`: every argument sent is one the schema declares, of the JSON type it declares
  (and, for `mode`, in its list); every argument the schema requires is sent; `verify` is sent exactly one form
  (claim, or steps, or mode with params, or document; a form sent with nothing in it is not a second form, and
  sent alone it is still answered by verify itself, as `tools/mc_fuzz.py` requires of a blank claim); a null is an
  argument not sent. A call that breaks it is not answered: nothing is computed and nothing is sealed, and the
  reply (code `INVALID_SPEC`; HTTP 400 on the POST routes) names every such part in `detail`, with `taken_by`
  listing the tools that do take that argument and `available` listing what this tool takes. An unknown tool name
  is answered with the tool names. One check, `mcp.server.check_arguments`, called by the dispatcher every route
  uses (MCP, HTTP, the command line) and by the HTTP route before `?seal` is folded in.
  `tests/test_whole_request.py`: the 166 calls and the 6 pairs above are all refused and named, the 11 valid
  calls are answered, 17 calls with a null are answered as the call without it, a refused call reaches no
  component (each armed to raise, and each valid call shown to reach one) and writes no seal.
  The price: a caller that sent an extra argument the tool never read, a plain `claim` beside `steps` as a label,
  or `domain` beside a claim is now refused and told why, where before it got an answer.
  One level down, inside `steps` and `document`, the published schema sets no rule (a step is an object), so
  nothing is refused there: the verdict stands on what was read and the reply names what was not, in `not_used`,
  put beside the record after the seal and never inside it. Before, a key on a step and a field in a packet
  that nothing reads were dropped with nothing said in all 172 golden packets of the 86 domains (only the packet's
  hash moved). A document is read as `title, steps, parents, text` and a step as
  `id, domain, spec, uses, bind, claim, label` (`schema.DOCUMENT_KEYS`, `schema.STEP_KEYS`, pinned by running
  the composer and the derivation on dicts that record every key asked of them); any other key is named. A packet
  has no closed set, so a field is named only on two grounds together: no check of the domain names it
  (`schema.stray_fields`), and the step's own check, run again without it, gives the same result. The second
  ground is needed: `tolerance` is in no string of `public_finance`'s module, yet its check reads it, and it is
  not named there while it is in `acoustics`. Labels and notes (`schema.ANNOTATIONS`) and the extractor's
  `*_as_written` ride along unnamed. A clean packet nominates nothing and is never run twice (none of the 172
  golden packets carries a field outside its domain's net); a step that binds from another is not run again,
  one call runs again at most 16 steps and lists the rest as untested. A second run that gives out (an error, or
  out of time) settles nothing: two such runs are equal to each other, so the step is listed as unsettled and no
  field of it is named (a decline is the check's own answer and does count). In the same test file (425 in all): in
  each of the 86 domains a stray key on the step, beside the packet and inside it is named and the verdict is
  the clean call's; a call with a stray key on a step seals the record the clean call seals (the same hash); a
  document refused for a parent not held carries no names.
  Not touched: fields nested deeper inside a packet, a math form's `params`, and the steps inside `scribe`'s
  `packets` are not looked at; `discern` still sends every text with no checkable claim to `find_verifier`. The
  tool descriptions, the schemas and `docs/schemas.json` are as they were; no benchmark case changes.
- The whole clause: the plain-text logic reader no longer checks a piece of a clause as if it were the clause. It
  takes the longest run of tokens it knows (single capital letters, not, and, or, implies, then, parentheses) beside
  "is a tautology / a contradiction / satisfiable", "is equivalent to" or "entails". Where the clause held a connective
  it does not know, that run was only a piece, and the piece was checked alone: "P xor Q is equivalent to Q" was read
  as 'q' === 'q' and HELD, "P ∨ ¬P is a tautology" was read as 'p' and BROKEN, and "Plan B is a contradiction in
  terms" was read as the formula 'b'. A claim is now kept only when the piece read is the clause: nothing stands
  between the start of its sentence and the piece but a lead-in from a short closed list ("the formula", "clearly",
  "so", "in classical logic", ...) or words that govern it (the audit declines those as governed, as before); a piece
  that ends in a formula is followed by the end of the sentence, a comma, a colon or "in classical logic"; and the rest
  of the sentence holds no letter or symbol that could belong to a formula. A sentence ends at . ! ? ; at a blank line
  or at a new list item; a line break alone ends nothing, and neither does a full stop beside a bare formula ("P . Q").
  The audit's note now names a logic sentence it saw and did not read, with the way in (a packet to formal_logic).
  Measured by `tests/test_whole_clause.py` (323) on sentences generated from formulas whose answers an oracle in that
  file computes: the 32 in known words are all still read and answered rightly, and none of the 226 with a connective
  or notation the reader does not know yields a logic claim. The price: a sentence with a lead-in off the list, two
  logic claims in one sentence, or a stray capital letter after the claim ("see Theorem B") is left unread. Not
  touched: the syllogism check still does not read the conclusion's terms, and a bare chain "P implies Q implies R"
  is still grouped to the left. No benchmark case changes; `docs/schemas.json` is as it was.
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
