# OpenHands read-only audit — 2027-01-01 (twenty-seventh pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `fe2d239e017ea74df2cf276bbf00466602cb7e4f`
("docs: record twenty-sixth-pass read-only audit (N81 blocks the N80 fix)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe below ran
offline against hand-written fixtures under `/tmp/audit27`.

This is the first pass of a new operating session. It re-establishes the safety
invariants from scratch, re-measures the baseline independently, independently
reproduces all four inherited P1/P2 defects, and reports **one new finding (N85)** — an
echo-safety hazard that the specified Run 19a fix would walk into if implemented
literally.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=fe2d239e…` = local `git rev-parse HEAD` = `fe2d239e…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /git/ref/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/fe2d239e…/check-runs` → 5 of 5 `completed`/`success` | PASS |

Note on the initial workspace state: the sandbox started on
`openhands-workspace-2JFxg7cOkaSQBDpi7ODYoE`, which tracked `main`. The permitted branch
was fetched explicitly
(`refs/heads/feature/…:refs/remotes/origin/feature/…`, `--depth=50`) and checked out
before any other action, because a plain `git fetch origin <branch>` on this shallow
clone does not create the remote-tracking ref. No work was performed while `main` was
checked out, and no commit was made to `main`.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53067128036/job/164325760583 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53067128036/job/164325760990 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53067128045/job/164325760752 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53067128038/job/164325760772 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164326504038 |

Workflow permissions re-read at head and unchanged: `autonomous-development-supervisor.yml`
(`contents: read`, `pull-requests: read`), `python-tests.yml` (`contents: read`),
`free-security-scans.yml` (`contents: read`), `memecoin-research-manual.yml`
(`contents: read`), `codeql.yml` (`actions: read`, `contents: read`,
`security-events: write` — GitHub-managed CodeQL). No workflow was modified and no agent
granted itself write authority.

## 2. Baseline re-measured in this session

```
python3 --version
→ Python 3.13.15

python3 -m unittest discover -s tests
→ Ran 3248 tests in 129.063s
→ OK (skipped=21)
→ exit 0
```

Counting, measured with the loader rather than inferred:

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3248
→ total executions    : 3248
→ distinct bare names : 3234
→ names reused >1     : 14
```

- **Unique test IDs (module + class + method): 3248.** Equals the runner's `Ran 3248`.
- **Total executions: 3248.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3234**, because 14 names are reused across different
  `TestCase` classes.
- **Outcome: 3227 passed, 21 skipped, 0 failed, 0 errors** (3227 = 3248 − 21).
- Delta against the twenty-sixth pass (`fe2d239`, 3248): **0**. That pass added only a
  documentation file, so the baseline is unchanged by construction; the measurement
  confirms nothing was silently lost between sessions.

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

`grep -rn "TODO\|FIXME" bitpin/ scripts/` → no match. No unfinished-implementation marker
exists in product code.

Relevant module sizes for the next run: `tests/test_paper_fill_sim_cli.py` 45 tests,
`tests/test_journal_staged_fill.py` 52 tests, `tests/test_paper_fill_simulation.py`
41 tests.

## 3. N79 independently reproduced (P1, inherited, still open)

Claim under test: `load_journal_snapshots` (`scripts/paper_fill_sim.py:266-298`) calls
`read_journal(path, max_book_age_seconds=…, mid_price_policy=…)` without `now`, so the
adapter falls back to the wall clock and refuses evidence older than
`max_snapshot_age_seconds` relative to **now**, not to the intent's `decision_at`.

Code confirmed at head: `read_journal` (`bitpin/journal_staged_fill.py:517`) accepts
`now` as a keyword and `_clock` (`:153-162`) falls back to `time.time()` when it is
`None`. `load_journal_snapshots` never supplies it. `grep -n "as-of\|as_of\|replay_reference"`
across the CLI, the simulation module and its CLI tests → no match, so no reference-time
control exists anywhere.

Independent probe this session, one intent whose `decision_at` equals the record's
`received_at`, identical journal bytes, only the record age differing:

```
fresh (age=5s)     exit=0 status=filled                        refusals=[]
stale (age=3600s)  exit=0 status=refused_no_recorded_snapshot   refusals=['refused_journal_stale_evidence']
```

The defect reproduces exactly as reported. Identical journal bytes produce a fill or a
refusal depending only on when the replay starts, and
`docs/PAPER_FILL_SIMULATION_FA.md:196-197` instructs the operator to use `--journal` as
the replay route for a recorded book.

This violates traceability matrix **Row 23 (Trade Replay)**, whose acceptance criterion is
"بازپخش deterministic از رویدادهای نسخه‌بندی‌شده" — *deterministic replay of versioned
events*.

Fail-closed: no fill is invented, `execution_mode` stays `paper_only`, `order_authorized`
stays `false`, nothing reaches an order path. The stale case refuses rather than filling.

## 4. N80 independently reproduced (P1, inherited, still open)

Claim under test: `load_journal_snapshots` does not return `unusable_record_symbols` or
`refused_at`, so the `_has_unusable_record` and `_refused_before` branches in
`simulate_intents` (`scripts/paper_fill_sim.py:409-419`) are structurally unreachable on
the `--journal` route, and a refused record is reported as a missing one.

Structural check at head:

```
load_journal_snapshots(...) keys:
  ['index', 'invalid_records', 'journal_records', 'journal_refusals',
   'loaded', 'mid_price_policy', 'refusals', 'symbols']
unusable_record_symbols present: False
refused_at present: False
```

Behavioural probe, one well-formed-but-refused record per case, one matching intent, each
record fresh at probe time:

| Record defect | Named journal refusal | Intent status reported | `no_usable_book` | `no_usable_record` | `no_recorded_snapshot` |
|---|---|---|---|---|---|
| crossed book | `refused_journal_crossed_book` | `refused_no_recorded_snapshot` | 0 | 0 | 1 |
| empty ask side | `refused_journal_empty_side` | `refused_no_recorded_snapshot` | 0 | 0 | 1 |
| zero-amount level | `refused_journal_level` | `refused_no_recorded_snapshot` | 0 | 0 | 1 |
| explicit out-of-spread `mid_price` | `refused_journal_mid_price` | `refused_no_recorded_snapshot` | 0 | 0 | 1 |

All four reachable refused-record classes land in the same bucket.
`STATUS_SNAPSHOT_UNUSABLE_RECORD` (`refused_snapshot_unusable_record`) and
`STATUS_SNAPSHOT_WITHOUT_LEVELS` (`refused_snapshot_without_levels`) are unreachable
through `--journal`, and the two counters that should attribute them are structurally
zero. An operator debugging why a recorded book produced no fill is told the book does not
exist, when it exists and was refused for a specific, named, already-reported reason.

N80 is distinct from N79: it survives any clock fix. Even with a declared reference time,
a genuinely crossed record would still be reported as "no record exists".

Fail-closed: no fill is invented, no live path is touched. Reported as P1 because it
misdirects the operator and blocks trustworthy replay evidence (Row 23).

## 5. N81 independently reproduced (P1, inherited, still open)

Claim under test: the adapter does not expose the refused record's symbol, so Run 19a
cannot be implemented at the `load_journal_snapshots` layer alone.

Measured this session:

```
read_journal(...) refusal row  → {"line": 1, "status": "refused_journal_crossed_book",
                                  "reason": "journal record book is crossed or locked"}
refusal row keys               → ['line', 'reason', 'status']
read_journal(...) return keys  → ['adapted', 'execution_mode', 'invalid_records',
                                  'mid_price_policy', 'order_authorized', 'records',
                                  'refusals', 'snapshots']
read["records"]                → int (a count, not the parsed envelopes)
```

`load_journal_snapshots` receives only `snapshots`, `refusals` and the `records` **count**.
It cannot recover `symbol` for a refused record. At the refusal site
(`bitpin/journal_staged_fill.py:571-577`) the parsed `record` **is** in scope and its
`symbol` **is** validated against `SYMBOL_PATTERN` at `:389` before any book check runs —
the information exists one layer below where Run 19b consumes it.

This also falsifies the docstring justification at `scripts/paper_fill_sim.py:277-280`,
which states "the journal record itself carries no usable symbol". The record does carry a
validated symbol; it is simply not propagated. That false statement is why N80 was
mis-diagnosed as unimplementable for several passes and should be corrected in the same
commit that fixes it.

Recorded as P1 because it blocks Run 19b.

## 6. N85 (new, P1) — echoing the raw record `symbol` would defeat the credential guard

The twenty-fifth pass directs Run 19a to add an "echo-safe `symbol`" to `read_journal`
refusal rows, and the twenty-sixth pass confirms the symbol must come from the parsed
envelope at the refusal site. Neither pass records **where** in the validation order that
envelope field becomes trustworthy.

Measured order in `adapt_journal_record` (`bitpin/journal_staged_fill.py:355-395`):

1. `_credential_key(record, payload)` → `refused_journal_credential_field`
2. unknown envelope field → `refused_journal_unknown_field`
3. missing envelope field → `refused_journal_missing_field`
4. `schema_version`, `source`, `status`, `event_type`
5. `record_symbol` validated with `SYMBOL_PATTERN`
6. payload mapping, payload symbol agreement, execution-mode and authorization flags
7. timestamps, book sides, crossed/locked, mid price

Probe this session, four records differing only in which defect they carry:

| Record | Refusal | `symbol` field content |
|---|---|---|
| credential key + **valid** symbol | `refused_journal_credential_field` | `DOGE_USDT` (never validated) |
| credential key + **invalid** symbol | `refused_journal_credential_field` | `not-a-symbol` (never validated) |
| invalid symbol only | `refused_journal_symbol_mismatch` | `not-a-symbol` (rejected) |
| credential key inside `payload` | `refused_journal_credential_field` | `DOGE_USDT` (never validated) |

The credential guard fires **before** symbol validation and short-circuits. A literal
implementation of "echo the envelope's `symbol`" would therefore read and re-emit an
unvalidated field from exactly the record class the credential guard exists to quarantine.
The record is refused either way, so no secret escapes today — but the fix would create a
new echo path that bypasses the allowlist discipline the rest of the adapter enforces.

Required rule for Run 19a, recorded so it is not rediscovered: bind the symbol only after
step 5 succeeds, and report `symbol: None` for every refusal produced at steps 1–5. That
satisfies the twenty-sixth pass's criterion (3) mechanically rather than by accident.

Fail-closed today: no value from a credential-bearing record is currently echoed. This is a
hazard in the *specified* fix, not a live leak.

## 7. N77 re-verified with a new artifact location (inherited, still open)

```
SNAPSHOT_REFUSAL_STATUSES          → 5 members, all 'refused_snapshot_*'
journal refusal statuses           → 22 members, all 'refused_journal_*'
intersection                       → frozenset()
```

The count invariant holds on the journal route, but the **vocabulary** claim does not.
Probe of `inputs` on a `--journal` run:

```
invalid_snapshot_records: 1
snapshot_refusals: [{'line': 1, 'symbol': None, 'status': 'refused_journal_crossed_book'}]
journal_refusals:  [{'line': 1, 'status': 'refused_journal_crossed_book',
                     'reason': 'journal record book is crossed or locked'}]
```

The count matches, so the module docstring's arithmetic claim at
`scripts/paper_fill_sim.py:30-31` is true; its adjacent claim that the closed status set is
the five `refused_snapshot_*` members "on all three routes" is false, because
`inputs.snapshot_refusals[].status` on `--journal` carries `refused_journal_*` values.
This is N77 restated at the exact field an operator reads.

`SNAPSHOT_REFUSAL_STATUSES` has no production consumer, so this is a contract and
documentation defect today, not a live failure.

## 8. Carried findings re-verified at head

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while the branch carries 29 `AUDIT_*.md` records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `grep -c "confirm-live" README.md` → `5`; `README_FA.md` → `6` | **OPEN** |
| **Row 10** market regime implemented and evaluated but not wired into research | unchanged; classifier reachable only from `scripts/market_regime_eval.py` and its tests | OPEN, deliberately deferred (owner decision) |
| **Row 23** Trade Replay determinism | violated by N79 (§3); reporting also blocked by N80 (§4) | **OPEN** |
| **Row 39** research → paper bridge | `bitpin/portfolio_replay.py:105` requires `paper_eligible is True`; `bitpin/memecoin_policy.py:146` sets `eligible = not reasons`, and `reasons` includes `contract_risk_unknown` whenever `contract_risk_status` is `unknown`/`unavailable` | OPEN, blocked (owner data) |
| **N82** `mid_price` refusal needs an explicit field | confirmed: `mid="500"` → `refused_journal_mid_price`; a record with no `mid_price` field is adapted under `allow_book_derived` | CLOSED (re-verified) |
| **N62** panel source count in docs | unchanged, Run 12 landed | CLOSED (re-verified) |
| **N65/N66 (P3)** `behind_by` / merge-base reporting | `git rev-parse --is-shallow-repository` → `true`; this pass read PR head/base and `main` from the API | CARRIED |
| **N83 (P2)** stale PR #1 description | body still opens with the "fifteenth pass" block while head is the twenty-sixth pass | **OPEN** |
| **N84 (P3)** `__pycache__` in `grep` output | this pass grepped with `--include='*.py'` and saw no binary matches | MITIGATED by practice |
| **N24** 12-hour cadence | `autonomous-development-supervisor.yml:6` still carries `cron: "17 */12 * * *"`, inert while the workflow exists only on a feature branch | OPEN, owner action |

## 9. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 18 (N79)**: make recorded-journal replay possible without weakening freshness. | (1) `load_journal_snapshots` accepts a declared replay reference time and passes it as `now` to `read_journal`. (2) `scripts/paper_fill_sim.py` gains `--as-of EPOCH`; the value is echoed in `config.replay_reference_time` and in the text output; omitting it keeps today's wall-clock behaviour byte-identical. (3) `simulate_staged_fill` still refuses `refused_stale_at_fill` when the record is not fresh at `decision_at + latency_seconds`; every adapter validation stays unchanged. (4) Tests: a journal older than the freshness bound replays with `--as-of` and fills; the same journal without `--as-of` still refuses; `--as-of` before the record's `received_at` still refuses future evidence; `--as-of` after `decision_at + latency + max_age` still refuses at the latency stage; a malformed `--as-of` is an `invalid_input` exit (code 2), not a traceback; the refusal remains a named status on `--journal`. (5) `docs/PAPER_FILL_SIMULATION_FA.md` documents the reference-time semantics and corrects the `read_journal` signature note at `:166`, which presents `now` as caller-supplied while the only production caller omits it. (6) No default changes, no new dependency, no network, no credential, no workflow permission. (7) Identical journal bytes replayed twice with the same `--as-of` produce byte-identical output (Row 23). |
| **P1 — run 19** | **Run 19a (N81 + N85)**: expose the refused record's symbol from the adapter, echo-safe by construction. | (1) `read_journal` refusal rows gain a `symbol` that is a `SYMBOL_PATTERN`-validated string or `None`. (2) The symbol is bound only after step 5 of §6; every refusal raised at steps 1–5 reports `symbol: None`, so a credential-bearing record can never echo an unvalidated field. (3) `STATUS_REFUSED_LINE` (unparseable JSON) keeps `symbol: None`. (4) Existing `read_journal` consumers keep their current keys; the change is additive. (5) Tests: each book/mid/level refusal class reports the envelope symbol; a non-JSON line reports `None`; a credential-bearing record with a valid symbol reports `None`; a credential-bearing record with an invalid symbol reports `None`; the returned row shape is asserted explicitly. (6) Correct the false "carries no usable symbol" docstring at `scripts/paper_fill_sim.py:277-280`. |
| **P1 — run 19** | **Run 19b (N80)**: stop reporting a refused journal record as a missing one. | (1) `load_journal_snapshots` returns `unusable_record_symbols` and `refused_at` with the same semantics as `load_snapshots`. (2) An intent whose only record for its symbol was refused reports `refused_snapshot_unusable_record` (or `refused_snapshot_without_levels` for a level-less record) with the matching summary counter incremented, on the `--journal` route. (3) A symbol with genuinely no record still reports `refused_no_recorded_snapshot`. (4) Tests: one per reachable refused-record class (`crossed book`, `empty_side`, `level`, `mid_price` **with an explicit `mid_price` field**, per §8 N82) proving the intent status and the counter; one proving the missing-record case is unchanged; one proving `no_usable_book`/`no_usable_record` are no longer structurally zero on `--journal`. (5) No change to `_intent_gate`, to the adapter's validations, or to the producer's stripping rule. (6) Full suite green. |
| P2 | **N77**: make the refusal-vocabulary claim true per route | Document that `--journal` passes the adapter's `refused_journal_*` statuses through unchanged, including in `inputs.snapshot_refusals[].status`, and that `SNAPSHOT_REFUSAL_STATUSES` governs `--snapshots`/`--report`; correct `scripts/paper_fill_sim.py:29-38` and `docs/PAPER_FILL_SIMULATION_FA.md:217-227`; add one test asserting every status the journal route emits belongs to one declared set. No behaviour change. Fold into Run 19b. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Record that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path. |
| P2 | **N83**: refresh PR #1's description to the real head | Replace the stale "fifteenth pass" top block with the current head and pass number, and label older validation blocks historical. Requires an owner-authorized PR body edit. |
| P3 | **N65/N66/N84**: correct the audit trail's reporting notes | Cite the compare/PR API for head reporting, keep the two test-count definitions separate, and grep `--include='*.py'` to avoid `__pycache__` false matches. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. `eligible_for_paper` therefore stays
  `False` by construction (`bitpin/memecoin_policy.py:146`), which keeps the Row 39 bridge
  inert and `paper_candidate_shortlist` empty in practice. Correct fail-closed behaviour,
  not a bug to route around.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): owner policy decisions.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: classifier and out-of-sample evaluation exist; wiring
  into scoring is an owner decision after review.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert on a feature branch, and this session has no
  authority to add a schedule on `main` or to grant itself write permission. No automation
  was created, so runs do not overlap; each run must re-verify §1 before touching code.

## 10. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that replay is validated against real market microstructure, that the cost model reflects
  real fills, or that any candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit27`. No Bitpin endpoint, news
  feed, or on-chain source was contacted; no live market claim is made. The `filled`
  outcome in §3 is a simulated fill over a hand-written book with an assumed
  `queue_ahead_ratio`, not real depth.
- The traceability matrix still carries no weights, so an overall progress percentage is
  not calculable from it. No capability moves to Done.
- `guard_paper_runner` governs only the paper CLI `Runner`; nothing here claims it disables
  every live CLI or `LiveBroker` entrypoint.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 11. Next task

Implement **Run 18** per §9 in one bounded commit: add `--as-of EPOCH`, thread it through
`load_journal_snapshots` into `read_journal(now=…)`, keep the wall-clock default
byte-identical, keep every adapter and staged-fill gate intact, cover the six clock cases
plus repeat-replay determinism, and correct the `read_journal` signature note at
`docs/PAPER_FILL_SIMULATION_FA.md:166`. Run 19a (N81 + N85) must precede Run 19b (N80),
because the adapter does not currently expose the refused record's symbol and must not
expose it unsafely.
