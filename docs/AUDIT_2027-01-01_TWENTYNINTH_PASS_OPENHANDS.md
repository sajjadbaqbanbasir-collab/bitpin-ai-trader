# OpenHands read-only audit — 2027-01-01 (twenty-ninth pass, first run of a new session)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `1ba2e0809a0e14f137c8cfc0cd8f3adc6a822191`
("feat(paper): replay a recorded journal at a declared reference time (Run 18)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe ran offline
against hand-written fixtures under `/tmp/audit29`.

This is the first pass of a new operating session. It re-establishes the safety invariants
from scratch, re-measures the baseline independently, **confirms that Run 18 (N79) is
genuinely fixed**, independently reproduces the two inherited P1 defects that remain open
(N80, N81/N85), and adds one new finding (N86).

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=1ba2e08…` = local `git rev-parse HEAD` = `1ba2e08…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /git/ref/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/1ba2e08…/check-runs` → 6 of 6 `completed`/`success` | PASS |

Note on the initial workspace state: the sandbox started on
`openhands-workspace-1ozFZvNx5sT3YfQF2vHZuB`, which tracked `main`. The permitted branch
was fetched explicitly (`refs/heads/feature/…:refs/remotes/origin/feature/…`) and checked
out before any other action, because a plain `git fetch origin <branch>` on this shallow
clone does not create the remote-tracking ref usable by `git checkout --track`. No work
was performed while `main` was checked out, and no commit was made to `main`.

CI at the audit head (6 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53092941107/job/164408447492 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53092941107/job/164408447738 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53092941076/job/164408447523 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53092941073/job/164408447312 |
| `Public market and RSS research` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53092937630/job/164408436523 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164408853020 |

Workflow permissions re-read at head and unchanged: `autonomous-development-supervisor.yml`
(`contents: read`, `pull-requests: read`), `python-tests.yml` (`contents: read`),
`free-security-scans.yml` (`contents: read`), `memecoin-research-manual.yml`
(`contents: read`), `codeql.yml` (`actions: read`, `contents: read`,
`security-events: write` — GitHub-managed CodeQL). No workflow was modified and no agent
granted itself write authority.

## 2. Baseline re-measured in this session

```
python3 -m unittest discover -s tests
→ Ran 3259 tests in 129.561s
→ OK (skipped=21)
→ exit 0
```

Counting, measured with the loader rather than inferred:

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3259
→ total executions    : 3259
→ distinct bare names : 3245
→ names reused >1     : 14
```

- **Unique test IDs (module + class + method): 3259.** Equals the runner's `Ran 3259`.
- **Total executions: 3259.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3245**, because 14 names are reused across different
  `TestCase` classes.
- **Outcome: 3238 passed, 21 skipped, 0 failed, 0 errors** (3238 = 3259 − 21).
- Delta against the twenty-eighth pass (`2429bd1`, 3248): **+11**. Run 18 (`1ba2e08`)
  added 11 test methods to the staged-fill CLI suite, which matches the measured delta
  exactly. Nothing was silently lost between sessions.

The 21 skips, by exact reason as printed by the runner under `-v`:

| Reason | Count |
|---|---|
| `Linux root-only transaction integration` | 8 |
| `Legacy live confirmation behavior is disabled in this paper-first branch` | 6 |
| `Live confirmation is intentionally unavailable in this paper-first branch` | 3 |
| `Legacy live-order integration is intentionally disabled in this paper-first branch` | 2 |
| `research/ is not copied to the server (deploy/lib.sh stage_code): update.sh runs the tests there` | 1 |
| `Windows junction regression` | 1 |

The live-confirmation and legacy live-order families (11) remain the deliberate
paper-first separation, not gaps.

`grep -rn "TODO\|FIXME" --include='*.py' bitpin/ scripts/` → no match. No
unfinished-implementation marker exists in product code.

## 3. N79 verified fixed by Run 18 (was P1, now closed)

The twenty-eighth pass reported that `load_journal_snapshots` called `read_journal` without
`now`, so a recorded book was judged stale against the wall clock and the documented
`--journal` replay route could not replay anything older than `max_snapshot_age_seconds`.

Code at head confirms the fix is present and complete:
`load_journal_snapshots(path, max_snapshot_age_seconds, now=None)` forwards `now` into
`read_journal(..., now=now)`; the CLI exposes `--as-of EPOCH`; the value is echoed in
`config.replay_reference_time` and in the text renderer; `--as-of` with `--snapshots` or
`--report` is an `invalid_input` error (exit 2).

Independent end-to-end probe this session, holding the journal bytes **fixed** at a
record one hour old (`T0 = now − 3600`) and varying only the reference clock:

| Case | Invocation | Exit | Status |
|---|---|---|---|
| A | no `--as-of` (wall clock) | 0 | `refused_no_recorded_snapshot` |
| B | `--as-of T0+2` | 0 | `filled` |
| C | `--as-of T0+2` repeated | 0 | `filled`, output **byte-identical** to B |
| D | `--as-of not-a-number` | 2 | usage error, no traceback |
| E | `--as-of T0−100` (before the record) | 0 | `refused_no_recorded_snapshot` |
| F | `--as-of T0+2`, `max_age=30`, `latency=60` | 0 | `refused_stale_at_fill` |

`config.replay_reference_time` is absent in A and present in B, so the wall-clock default
is unchanged. Additional edge probes: `--as-of nan`, `inf`, `-1`, `0`, `1e400` all exit 2
with an argparse usage error, so a non-finite or non-positive reference time cannot reach
the adapter.

Interpretation: the same bytes that were unusable evidence at replay time (A) become
usable at their own instant (B), and the staged-fill freshness gate still refuses when the
book is not fresh at `decision_at + latency_seconds` (F). **Freshness was not weakened.**
Row 23 (Trade Replay) now has a working deterministic replay route with byte-identical
repeat output (C).

Case E deserves a note: the adapter refused the record with
`refused_journal_future_evidence` and `loaded=0`, yet the operator-facing status is
`refused_no_recorded_snapshot`. That is the N80 symptom, not an N79 regression — the
refusal is correct and fail-closed, only its label is wrong.

## 4. N80 independently reproduced (P1, inherited, still open)

Claim under test: `load_journal_snapshots` does not return `refused_at` or
`unusable_record_symbols`, so the `_refused_before` and `_has_unusable_record` branches in
`simulate_intents` (`scripts/paper_fill_sim.py`) are structurally unreachable on the
`--journal` route, and a refused record is reported as a missing one.

Structural check at head: `simulate_intents` reads
`snapshots.get("refused_at", {})` and `snapshots.get("unusable_record_symbols", ())`,
and `load_journal_snapshots` returns neither key.

Independent probe this session, one fresh record whose only defect is a crossed book
(staleness is not involved):

```
adapter refusal                     : ['refused_journal_crossed_book']
load_journal_snapshots keys         : ['index', 'invalid_records', 'journal_records',
                                       'journal_refusals', 'loaded', 'mid_price_policy',
                                       'refusals', 'symbols']
'refused_at' in result              : False
'unusable_record_symbols' in result : False
refusals rows                       : [{'line': 1, 'symbol': None,
                                        'status': 'refused_journal_crossed_book'}]
intent status                       : refused_no_recorded_snapshot
intent reason                       : 'no recorded snapshot exists at or before the
                                       decision time'
summary counters                    : no_recorded_snapshot=1, no_usable_book=0,
                                      no_usable_record=0
```

The record exists and was refused with a named status, yet the operator-facing result
asserts that no snapshot exists, the summary counts it under `no_recorded_snapshot`, and
both `no_usable_book` and `no_usable_record` stay structurally zero on this route. The
journal route's own `inputs.journal_refusals` retains the true status, so the report is
internally inconsistent rather than silent.

Fail-closed: the outcome is a refusal either way; no fill is invented.

Contrast with the working route: `load_snapshots` (the `--snapshots` route) does build
`refused_at`, `unusable_record_symbols` and a per-row `symbol`, so the two routes disagree
about the same journal content.

## 5. N81 / N85 re-confirmed (P1, inherited, still open)

The adapter does not expose the refused record's symbol, and the specified fix would echo
an unvalidated field if implemented literally.

Measured refusal shape and validation order this session
(`adapt_journal_record` under a fixed `now`):

| Record | Refusal | `symbol` key present | Raw `symbol` in record |
|---|---|---|---|
| credential key + **valid** symbol | `refused_journal_credential_field` | False | `DOGE_USDT` (never validated) |
| credential key + **invalid** symbol | `refused_journal_credential_field` | False | `not-a-symbol` (never validated) |
| invalid symbol only | `refused_journal_symbol_mismatch` | False | `not-a-symbol` (rejected) |
| credential key inside `payload` | `refused_journal_credential_field` | False | `DOGE_USDT` (never validated) |

`_refusal(status, reason, provenance=None)` returns
`{status, reason, snapshot, provenance, execution_mode, order_authorized}` — no `symbol`
key at all. The credential guard (`bitpin/journal_staged_fill.py:362`) fires **before**
the `SYMBOL_PATTERN` validation at `:390` and short-circuits. A literal "echo the
envelope's `symbol`" implementation would re-emit an unvalidated field from exactly the
record class the credential guard exists to quarantine.

Required rule, unchanged: bind the symbol only after step 5 succeeds, and report
`symbol: None` for every refusal produced at steps 1–5.

Fail-closed today: no value from a credential-bearing record is currently echoed — the
refusal rows carry no `symbol` key at all. This is a hazard in the *specified* fix, not a
live leak.

## 6. New finding N86 (P2): the module docstring asserts behaviour the journal route does not have

`scripts/paper_fill_sim.py:36-48` states, without route qualification, that:

1. "`inputs.invalid_snapshot_records` always equals `len(inputs.snapshot_refusals)` **on
   all three routes**";
2. "The closed status set is `refused_snapshot_missing_levels`,
   `refused_snapshot_malformed_levels`, `refused_snapshot_not_a_mapping`,
   `refused_snapshot_unusable_symbol` and `refused_snapshot_unusable_observed_at`; each
   entry carries `line`, `symbol` (echoed only when already a usable non-empty string,
   else `null`) and `status`";
3. "An intent whose only records for its symbol were dropped for identity reasons is
   refused as `refused_snapshot_unusable_record` … keeping `refused_no_recorded_snapshot`
   reserved for symbols with no record at all."

Claims (2) and (3) are false on the `--journal` route: that route emits `refused_journal_*`
statuses (21 of them, none in the quoted closed set), always reports `symbol: None`, and
reports a refused record as `refused_no_recorded_snapshot` (§4). This is the same defect
family as N77/N80/N81 seen from the documentation side, and it is what makes the wrong
label look correct to a reader of the code.

N86 is documentation-only and is folded into Run 19b; it requires no behaviour change
beyond N80/N81 and must not be "fixed" by editing the claim alone while the code still
behaves otherwise.

## 7. Central product blocker re-confirmed (G4/G6/G7)

`bitpin/memecoin_policy.py` appends `contract_risk_unknown` whenever
`contract_risk_status` is `unknown` or `unavailable`, and ends with `eligible = not
reasons`. No free, independent contract-risk verifier exists at zero cost, so the status
stays `unknown` and every candidate is rejected by construction. This is correct
fail-closed behaviour, not a defect to route around: it keeps the Row 39 bridge inert and
`paper_candidate_shortlist` empty in practice.

`scripts/paper_fill_sim.py` imports only `argparse`, `json`, `math`, `os`, `sys`,
`decimal`, and three pure-paper modules (`paper_fill_simulation`,
`execution_feasibility`, `journal_staged_fill`). It imports no broker, opens no socket, and
reads no credential.

## 8. Product capability state (unchanged by this pass)

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` still carries **no weights**, so an overall
completion percentage is not calculable from it and **no capability moves to Done** in
this pass. The matrix's own update policy requires a real file/function reference, a test,
and CI output before any status changes; a read-only audit produces none of those.

Row 23 (Trade Replay) now has a working deterministic replay route thanks to Run 18, but
it cannot be marked Done while N80 mislabels refused records on that same route.

The two capabilities with the clearest remaining gap are unchanged:

- **Row 23 Trade Replay** — deterministic replay works (Run 18); the route's reporting is
  still wrong for refused records (N80).
- **Row 39 Memecoin Research → Paper bridge** — blocked by G4/G6/G7 (no proven free 24h
  quote-turnover field, no auditable asset→network→contract mapping at zero cost).

## 9. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 19a (N81 + N85)**: expose the refused record's symbol from the adapter, echo-safe by construction. | (1) `adapt_journal_record` refusal results gain a `symbol` that is a `SYMBOL_PATTERN`-validated string or `None`. (2) The symbol is bound only after the symbol-validation step of §5; every refusal raised before it reports `symbol: None`, so a credential-bearing record can never echo an unvalidated field. (3) `STATUS_REFUSED_LINE` (unparseable JSON) keeps `symbol: None`. (4) Existing consumers keep their current keys; the change is additive. (5) Tests: each book/mid/level refusal class reports the envelope symbol; a non-JSON line reports `None`; a credential-bearing record with a valid symbol reports `None`; a credential-bearing record with an invalid symbol reports `None`; the returned row shape is asserted explicitly. (6) No default changes, no new dependency, no network, no credential, no workflow permission. |
| **P1 — next run** | **Run 19b (N80 + N86)**: stop reporting a refused journal record as a missing one, and make the docstring true. | (1) `load_journal_snapshots` returns `unusable_record_symbols` and `refused_at` with the same semantics as `load_snapshots`, and its `refusals` rows carry the adapter's validated `symbol`. (2) An intent whose only record for its symbol was refused reports `refused_snapshot_unusable_record` (or `refused_snapshot_without_levels` for a level-less record) with the matching summary counter incremented, on the `--journal` route. (3) A symbol with genuinely no record still reports `refused_no_recorded_snapshot`. (4) Tests: one per reachable refused-record class (`crossed book`, `empty_side`, `level`, `mid_price` **with an explicit `mid_price` field**) proving the intent status and the counter; one proving the missing-record case is unchanged; one proving `no_usable_book`/`no_usable_record` are no longer structurally zero on `--journal`. (5) N86: the module docstring states per-route behaviour instead of the false "all three routes" claim; the `refused_journal_*` vocabulary is documented as the journal route's own set. (6) No change to the adapter's validations or to the producer's stripping rule. (7) Full suite green. |
| P2 | **N77**: make the refusal-vocabulary claim true per route | Document that `--journal` passes the adapter's `refused_journal_*` statuses through unchanged, including in `inputs.snapshot_refusals[].status`, and that `SNAPSHOT_REFUSAL_STATUSES` governs `--snapshots`/`--report`; add one test asserting every status the journal route emits belongs to one declared set. No behaviour change. Fold into Run 19b. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Record that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path. |
| P2 | **N83**: refresh PR #1's description to the real head | Replace the stale "fifteenth pass" top block with the current head and pass number, and label older validation blocks historical. Requires an owner-authorized PR body edit. |
| P3 | **N65/N66/N84**: correct the audit trail's reporting notes | Cite the compare/PR API for head reporting, keep the two test-count definitions separate, and grep `--include='*.py'` to avoid `__pycache__` false matches. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. `eligible_for_paper` therefore stays
  `False` by construction, which keeps the Row 39 bridge inert and
  `paper_candidate_shortlist` empty in practice. Correct fail-closed behaviour, not a bug
  to route around.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): owner policy decisions.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: classifier and out-of-sample evaluation exist; wiring
  into scoring is an owner decision after review.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert on a feature branch (GitHub runs `schedule` triggers
  from the default branch only), and this session has no authority to add a schedule on
  `main` or to grant itself write permission. No automation was created, so runs do not
  overlap; each run must re-verify §1 before touching code.

## 10. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that replay is validated against real market microstructure, that the cost model reflects
  real fills, or that any candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit29`. No Bitpin endpoint, news
  feed, or on-chain source was contacted; no live market claim is made. The `filled`
  outcomes in §3 are validated recorded books over hand-written levels, not real depth.
- The traceability matrix still carries no weights, so an overall progress percentage is
  not calculable from it. No capability moves to Done.
- `guard_paper_runner` governs only the paper CLI `Runner`; nothing here claims it disables
  every live CLI or `LiveBroker` entrypoint.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 11. Next task

Implement **Run 19a** per §9 in one bounded commit: add a `SYMBOL_PATTERN`-validated
`symbol` to `adapt_journal_record`'s refusal results, bound strictly after the symbol
validation step so a credential-bearing record can never echo an unvalidated field, with
the four refusal-shape cases of §5 covered explicitly. Then **Run 19b** (N80 + N86 + N77)
in a second bounded commit, because Run 19b needs the validated symbol that Run 19a
introduces.
