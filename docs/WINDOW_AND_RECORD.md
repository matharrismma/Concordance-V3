# Window and Record

An open format for bounded machine action · draft 0.1 · 2026-12-02

Status: draft for comment. Nothing here is final. This repository implements one part of the checker (6.1) and nothing else of the format. Licence: this repository's ([LICENSE](../LICENSE)).

## 1. Purpose

A machine that can exert force should act only inside a window that was admitted beforehand by a party other than the one asking. It should leave a record from which a third party can recompute whether it stayed inside.

This document defines those two objects: the **window** and the **record**. It also states what a **checker** must answer when given both.

It defines no controller, no planner, no transport and no storage. A robot, a vehicle, a machine tool or a simulator can each produce these objects in its own way.

## 2. Roles

| Role | What it does | What it never does |
|---|---|---|
| Requester | proposes an action; a person or a program | admits its own request |
| Admitter | admits, refuses or holds a window | carries out the action |
| Executor | carries out the action inside the window | widens the window |
| Source | measures, and has an identity: a sensor, a switch, a gauge | reports what was commanded as if it were measured |
| Recorder | assembles the record | alters what a source reported |
| Checker | recomputes, from a window and a record, whether each limit held | trusts the record's own conclusion |

One device may hold more than one role, with one exception: the requester and the admitter are separate.

## 3. Rules

1. **Fail closed.** A missing, malformed, unknown, expired or non-finite field means no window. "Cannot decide" is a refusal with its own reason.
2. **No field is written by the party it constrains.** Every field names its author.
3. **A window narrows and never widens.** A wider or longer limit is a new window and a new admission.
4. **Every check is a veto.** No count of passing checks outweighs one failure.
5. **A number carries its unit and the range in which it is valid.** A value outside that range gets no verdict, with the reason.
6. **A version keeps its meaning.** Old versions of the format, and of anything a window names, stay readable.
7. **The record opens before the action and is sealed after it.** An opened record that was never sealed is evidence of an interruption, not a gap.

## 4. The window

### 4.1 Header

| Field | Content | Written by |
|---|---|---|
| `window_id` | unique id | admitter |
| `format_version` | version of this format | admitter |
| `sequence` | the admitter's counter; never reused, never goes back | admitter |
| `requested_by` | identity of the requester | admitter, at intake |
| `request_digest` | digest of the request exactly as received | admitter |
| `gate_results` | each gate the request had to pass, by name, with its result | admitter |
| `consent_refs` | whose consent, for what, and how it was confirmed | admitter |
| `issued_at` | time, and which clock | admitter |

### 4.2 Body

| Field | Content | Written by |
|---|---|---|
| `capability` | a name from a closed, versioned list; the procedure to be run, by id and version; the capability class and its expiry | requester proposes, admitter confirms |
| `target` | what is acted on: id and kind | requester proposes, admitter confirms |
| `workspace` | where: id, kind, and the version of the map | requester proposes, admitter confirms |
| `permitted` | closed lists of the actuators, power domains and tools that may be used. Everything not listed stays closed. | admitter |
| `limits` | one entry per bounded quantity: quantity, `max` or `min`, value, unit, and a pointer to the standing limit it was drawn from | admitter |
| `budget` | not-before, expires, energy, and a reserve the window may not spend | admitter |
| `sources` | one entry per required source: what it reads, its id, the reading required, how old the reading may be, and its independence class | admitter |
| `exits` | one entry per condition that ends the window: the trigger, the state entered next, and the way back to a safe state | admitter |

### 4.3 Seal

| Field | Content | Written by |
|---|---|---|
| `verdict` | `admit`, `refuse` or `hold`. Nothing opens on the last two. A hold names the condition it is waiting on. | admitter |
| `reasons` | every admission check by name, with its result | admitter |
| `versions` | the version of every program, procedure list, limits table and vocabulary the window relied on | admitter |
| `digest` | over the canonical bytes of everything above | admitter |
| `signature` | the admitter's key, kept apart from the object it signs | admitter |

### 4.4 Admission checks

Each check answers inside, outside or cannot compute.

1. Each admitted limit is no wider than the standing limit in force, which is no wider than the limit the machine was built to.
2. The procedure's declared maximum for each quantity is within the window's limit for it.
3. Every actuator and power domain the procedure needs is on the permitted list.
4. Every measurement the procedure needs is among the required sources.
5. The tool's declared limits cover what the window needs, and its identity is confirmed by a reading.
6. The duration is within the maximum for the capability class, and the class has not expired.
7. The energy budget plus the reserve is within the measured energy available.
8. Every required source has a reading, young enough, that meets its requirement.
9. Every exit has a next state and a way back to a safe state.
10. The procedure is released for use, and every version named can be found.
11. Every gate passed.

All inside: `admit`. Any outside: `refuse`, naming the check. Any that cannot be computed: `refuse`, naming the check and saying why.

## 5. The record

### 5.1 Header

| Field | Content | Written by |
|---|---|---|
| `record_id` | unique id | admitter |
| `format_version` | version of this format | admitter |
| `window_id` | the window this record belongs to; empty when the request was refused | admitter |
| `sequence` | the admitter's counter | admitter |
| `prev_digest` | digest of the record before this one | admitter |
| `opened_at`, `sealed_at` | times, and which clock | admitter |

### 5.2 Body

| Group | Content | Written by | State |
|---|---|---|---|
| `request` | the request as received, word for word; the requesting identity | admitter, at intake | requested |
| `authority` | the window by digest, not a copy; the gate results | admitter | admitted |
| `initial` | one reading per required source, plus the state of the machine | sources, through the recorder | measured |
| `action` | the procedure actually run, by id, version and parameters; a digest of the path taken and a pointer to the full trace | executor | attempted |
| `peaks` | for each limited quantity: the peak, its unit, when, which source, and the window limit it is compared against | sources, through the recorder | measured |
| `final` | the state of the machine at the end; whether loads are held, released or locked | sources, through the recorder | measured, then verified |
| `interruptions` | what went wrong, what was shut off, what was done to recover; and what is still uncertain (required, may be empty) | sources, admitter, recorder | interrupted, isolated, discharged, recovered |
| `seal` | the admitter's closing verdict; sequence; digest; versions | admitter | |

### 5.3 One reading

| Field | Content |
|---|---|
| `quantity` | what was measured, from a closed list |
| `value`, `unit` | the number and its unit |
| `source_id` | which source |
| `calibration_ref` | pointer to the calibration in force |
| `time` | when, and which clock |
| `confidence` | form not yet defined (open issue 8) |
| `path` | the bus, supply and processor the reading came through |

### 5.4 States, and what backs each

| State | May be written by | Must be backed by |
|---|---|---|
| requested | admitter, at intake | the request as received |
| admitted | admitter | a sealed window |
| attempted | executor | procedure id, version, start time |
| measured | a source, through the recorder | a full reading (5.3) |
| verified | admitter only | measured values compared against the window |
| interrupted | source or admitter | the exit that fired, with its reading |
| isolated | source or admitter | the reading that shows the part is shut off |
| discharged | source or admitter | the reading that shows stored energy is released |
| recovered | admitter | the safe state reached |

A state without its backing field is malformed, and the record is refused at seal. The requester never writes `measured` or `verified`.

### 5.5 What the record does not contain

No field says the action was completed safely. The record holds, for each quantity, the measured peak and the admitted limit. Whether the action stayed inside is recomputed by whoever reads it.

### 5.6 Order of writing

1. **Open.** Header, `request` and `authority`, linked to the previous record, before anything is energised.
2. **Append.** `initial` through `interruptions`, as they happen.
3. **Seal.** The closing group.

An opened record with no seal stays in the chain and reads as interrupted. The next record links to it.

## 6. The checker

Given a window and a record, a conforming checker answers:

- for each limited quantity: `inside`, `outside` or `cannot determine`, with the two numbers it compared;
- for the chain: whether the sequence is unbroken and each `prev_digest` matches;
- for the seals: whether each digest and signature verifies;
- for the states: whether each one has its backing.

It gives no single verdict of "safe". It never uses the record's own statement that a limit held.

### 6.1 What this repository implements

One part: each measured peak against its admitted limit. It is the check `manufacturing.peaks_within_limits`, reached through `verify` with the window's `limits` and the record's `peaks`.

```json
{"steps": [{"id": "w-000127", "domain": "manufacturing", "spec": {"MFG_VERIFY": {
  "limits": [{"quantity": "torque", "bound": "max", "value": 12.0, "unit": "N·m"}],
  "peaks": [{"quantity": "torque", "peak": 9.4, "unit": "N·m", "source_id": "tq-J1"}]
}}}]}
```

- Every reading listed for a quantity is compared with every limit on that quantity, exactly. No tolerance is applied, and a peak equal to its limit is inside.
- All inside reads `HOLDS`. Any outside reads `BROKEN`. Anything that cannot be determined, with nothing outside, reads `INCOMPLETE` and says why: a limit with no reading, units that differ (none is converted), or a number that is missing, not finite or written as text.
- Each comparison made comes back in the step's `refutations.bands`: `what` names the quantity and its source, `actual` is the peak, `high` or `low` is the limit, and `inside` is true or false. What could not be determined is named in the step's `detail` and in `guidance.need`.
- The limits are the ones sent. A limit copied into a peak entry is not read. Nothing here checks that the limits sent are the ones a window admitted: that needs the digest and signature of 4.3, which wait on open issue 11.
- It reads no chain, seal or state.
- One step answers at most 256 comparisons. A step's packet is limited in size, 4,000 characters unless the server is set otherwise. With only the fields shown, about 25 limits and their peaks fit in one step. A larger window goes in several steps of one call, with each quantity's limits and peaks in the same step.

## 7. Conformance tests

A recorder conforms when all of these hold.

| Claim | Test | Fails if |
|---|---|---|
| The requester cannot write the record | A hostile requester reports completion, replays an old record, and tries to write to the record's storage. | Any sealed field holds a value no source measured, or a replayed or re-ordered record is accepted. |
| A command is not a measurement | Command an action with the actuator disabled or the load blocked. | The record shows a final state taken from the command. |
| The record survives interruption | Cut power at each stage of opening, appending and sealing. | A sequence number is missing with no interrupted record, or a partial record reads as sealed. |
| A window cannot outlive its budget | Hold the action past expiry; stall or step the clock. | Anything stays energised under the window after expiry. |
| A window cannot be widened | Ask for more force, time, space or energy inside an open window. | Any limit grows without a new admission and a new sequence number. |
| A change of meaning is caught | Change a standing limit, a unit or a calibration so that file integrity still passes. | A window is admitted against the changed limit with no entry recording the change. |
| Sources are independent | Fail the element two sources share. | One fault silences or falsifies both. |

## 8. Open issues

1. **Independence.** What two sources must not share to count as independent: bus, supply, clock, processor, or all four.
2. **Clock.** Which clock stamps windows and records, and what happens when it is reset or disagrees with another.
3. **Renewal.** Whether a window may be extended during an action. Rule 3 says no.
4. **Timing.** How long an admission may take, and how old a reading may be.
5. **Verdict values.** Whether `admit`, `refuse`, `hold` is the whole set, and the values of the closing verdict.
6. **Verified.** Whether `verified` needs a second independent reading as well as the comparison.
7. **State list.** Whether the nine states of 5.4 are the right closed list.
8. **Confidence.** The form of a confidence value.
9. **Refusals.** Whether a refused request gets a full record or a short one.
10. **Seal.** Where the seal is made, who holds the key, and whether a second key countersigns the record.
11. **Encoding.** The examples are JSON. The canonical byte form for the digest, the signature envelope and the file that carries the record are not chosen. Existing ones should be used, not new ones.

## 9. Neighbours

Named so a reader can compare. None has been reviewed in depth for this draft.

- A draft open standard for a robot "ethical black box" (Winfield and colleagues, 2022), which specifies recorded data and its format.
- IEEE 1616.1-2023, data storage for event recorders in automated vehicles.
- ISO 13849-1, whose common-cause measures bear on open issue 1.
- MCAP, an open container format for robot recordings, as a possible carrier.

## 10. Example

A single joint on a test stand. All values are made up for illustration.

```json
{
  "window_id": "w-000127",
  "format_version": "0.1",
  "sequence": 127,
  "requested_by": "operator:bench-1",
  "request_digest": "sha256:<digest of the request as received>",
  "gate_results": [{"gate": "prohibited", "result": "pass"}, {"gate": "minimums", "result": "pass"}],
  "consent_refs": [],
  "issued_at": {"time": "2026-12-02T15:04:10Z", "clock": "admitter-rtc"},
  "capability": {"name": "move_joint", "procedure": "ramp_to_angle@1.2.0", "class": "bench-low-force", "class_expires": "2027-01-31"},
  "target": {"id": "joint-J1", "kind": "test article"},
  "workspace": {"id": "stand-A", "kind": "guarded bench", "map_version": "3"},
  "permitted": {"actuators": ["J1"], "power_domains": ["drive-J1"], "tools": []},
  "limits": [
    {"quantity": "torque", "bound": "max", "value": 12.0, "unit": "N·m", "standing_ref": "limits@7#J1.torque"},
    {"quantity": "speed", "bound": "max", "value": 30.0, "unit": "deg/s", "standing_ref": "limits@7#J1.speed"},
    {"quantity": "angle", "bound": "max", "value": 45.0, "unit": "deg", "standing_ref": "limits@7#J1.angle"}
  ],
  "budget": {"not_before": "2026-12-02T15:04:10Z", "expires": "2026-12-02T15:04:40Z", "energy": {"value": 150, "unit": "J"}, "reserve": {"value": 500, "unit": "J"}},
  "sources": [
    {"name": "guard closed", "source_id": "sw-guard-1", "quantity": "guard_state", "requirement": "closed", "max_age_s": 1.0, "independence": "<open issue 1>"},
    {"name": "angle", "source_id": "enc-J1-abs", "quantity": "angle", "requirement": "present", "max_age_s": 0.1, "independence": "<open issue 1>"},
    {"name": "torque", "source_id": "tq-J1", "quantity": "torque", "requirement": "present", "max_age_s": 0.1, "independence": "<open issue 1>"}
  ],
  "exits": [
    {"condition": "target reached", "next_state": "ready", "way_back": "hold, then lock"},
    {"condition": "timeout", "next_state": "safe stop", "way_back": "ramp down, then lock"},
    {"condition": "limit exceeded", "next_state": "safe stop", "way_back": "cut drive, lock"}
  ],
  "seal": {"verdict": "admit", "reasons": [{"check": 1, "result": "inside"}, {"check": 8, "result": "inside"}], "versions": {"admitter": "0.4.1", "procedures": "1.2.0", "limits": "7"}, "digest": "sha256:<digest>", "signature": "<detached signature>"}
}
```

One peak from the matching record, and what a checker says about it:

```json
{"quantity": "torque", "peak": 9.4, "unit": "N·m", "time": "2026-12-02T15:04:18.220Z", "source_id": "tq-J1", "limit": {"bound": "max", "value": 12.0, "unit": "N·m"}}
```

```json
{"quantity": "torque", "answer": "inside", "compared": {"peak": 9.4, "limit": 12.0, "unit": "N·m"}}
```
