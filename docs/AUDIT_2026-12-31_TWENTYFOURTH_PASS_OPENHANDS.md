# OpenHands read-only audit — 2026-12-31 (twenty-fourth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `91f8da596eb0dfa14e27b12528ca900c27b70f15` ("docs: record
twenty-third-pass read-only audit (N78 intent gate ordering)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe below ran
offline against hand-written `/tmp/audit24` fixtures.

This is the first pass of a new operating session. It re-establishes the safety
invariants from scratch, re-measures the baseline independently, re-verifies the two
findings inherited from the twenty-third pass (N78, N77), and reports one new
capability-blocking finding (N79) that earlier passes did not cover.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=91f8da59…` = local `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /commits/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` (unchanged) | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/91f8da59…/check-runs` → 5 of 5 `success` | PASS |

CI at the audit head (5 checks, all `completed`/`success`; the sixth check of the
previous head — `Public market and RSS research` — did not trigger here because
`91f8da5` touches no path in that workflow's allowlist, which is the N64
path-allowlist effect, not a gap):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52970501038/job/164005030428 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52970501038/job/164005030983 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52970501081/job/164005030384 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52970501083/job/164005030481 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164006042625 |

Workflow permissions re-read at head: `autonomous-development-supervisor.yml`
(`contents: read`, `pull-requests: read`), `python-tests.yml` (`contents: read`),
`free-security-scans.yml` (`contents: read`), `memecoin-research-manual.yml`
(`contents: read`), `codeql.yml` (`actions: read`, `contents: read`,
`security-events: write` — GitHub-managed CodeQL). No agent granted itself write
authority; nothing here was modified.

## 2. Baseline re-measured in this session

```
python3 --version
→ Python 3.13.15

python3 -m unittest discover -s tests -v
→ Ran 3235 tests in 134.551s
→ OK (skipped=21)
```

Counting, measured with the loader rather than inferred:

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3235
→ total executions    : 3235
→ distinct bare names : 3221
→ names reused >1     : 14
```

- **Unique test IDs (module + class + method): 3235.** Equals the runner's `Ran 3235`.
- **Total executions: 3235.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3221**, because 14 names are reused across different
  `TestCase` classes.
- **Outcome: 3214 passed, 21 skipped, 0 failed, 0 errors** (3214 = 3235 − 21).
- Delta against the twenty-third pass (`93224ec`, 3235): **0**. No test was added,
  removed, or silently skipped between the two heads.

The 21 skips, by exact reason as printed by the runner:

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

Repository size at head: 90 modules matching `bitpin/*.py`, 8 strategy modules, 134 files
matching `tests/*.py`, 26 scripts, 5 workflows in `.github/workflows/`, 80 markdown files
in `docs/` including 26 audit records.

`grep -rn "TODO\|FIXME\|NotImplementedError" bitpin/ scripts/` returns only the abstract
base-class raises in `bitpin/broker.py`, `bitpin/backtest.py` and
`bitpin/strategies/trend.py`. No unfinished-implementation marker exists in product code.

## 3. N78 re-verified independently (inherited, still open)

`simulate_intents` (`scripts/paper_fill_sim.py:372-412`) calls `select_snapshot` before
any intent validation exists on that path; `_intent_gate`
(`bitpin/paper_fill_simulation.py:229-275`) is reachable only through
`simulate_staged_fill`. Probed directly and through the CLI with
`/tmp/audit24/snap_unusable.jsonl` (one record whose `symbol` is `""`, therefore
unindexable) and one intent per case:

| Intent | With a usable snapshot | With no usable snapshot |
|---|---|---|
| `execution_mode="live"`, `order_authorized=true` | `refused_non_paper_intent` | **`refused_no_recorded_snapshot`** |
| unknown field `api_key="SECRET-VALUE"` | `refused_unknown_intent_field` | **`refused_no_recorded_snapshot`** |
| `notional_quote="-5"` | `refused_invalid_intent` | **`refused_no_recorded_snapshot`** |
| non-mapping record | `refused_invalid_intent` (direct call) | **`refused_no_recorded_snapshot`** |
| `decision_at="not-a-time"` | **`refused_no_recorded_snapshot`** | **`refused_no_recorded_snapshot`** |
| valid paper-only intent | `filled` | `refused_no_recorded_snapshot` |

Two additions to the inherited description, both confirmed here:

- With **no** usable snapshot, the emitted `stages` list is exactly
  `[('latency', 'refused')]` — the `intent` stage is absent from the report entirely,
  not merely marked `not_reached`. The documented stage order in
  `docs/PAPER_FILL_SIMULATION_FA.md:22-29` therefore cannot be read back from the output
  at all in this case.
- `decision_at="not-a-time"` is refused as `refused_no_recorded_snapshot` **even when a
  usable snapshot exists**, because `select_snapshot` returns `None` for an unparseable
  decision time. `refused_invalid_intent` is unreachable for that intent on every route,
  so the defect is not limited to the no-snapshot branch.

CLI reproduction (live intent + one identity-broken record) prints:

```
→ Intents: 1; filled: 0; partial: 0; refused: 1
→ Refusal counts: refused_no_recorded_snapshot=1
```

while the correct evidence would name a paper-gate violation. Every probe keeps
`execution_mode="paper_only"`, `order_authorized=false`, and never echoes the
unknown-field value (`"SECRET-VALUE" in json.dumps(out)` → `False`), so **N78 remains an
evidence-integrity defect, not a live-trading hole.** It stays P1 because it hides the
one refusal that proves the paper-only gate is working.

## 4. N79 (new, P1) — the `--journal` replay route refuses every journal older than the freshness bound, so recorded-book replay is unusable in practice

`scripts/paper_fill_sim.py:263-296` (`load_journal_snapshots`) calls

```
read_journal(path, max_book_age_seconds=max_snapshot_age_seconds,
             mid_price_policy=MID_POLICY_ALLOW_BOOK_DERIVED)
```

without passing `now`. `read_journal` therefore defaults to `time.time()`
(`bitpin/journal_staged_fill.py:153-158`, `:532`), and `adapt_journal_record` refuses a
record whose `received_at` is older than `max_book_age_seconds` relative to that wall
clock (`bitpin/journal_staged_fill.py:437-439`, status
`refused_journal_stale_evidence`).

Consequence, probed end to end through `simulate_intents` with an intent whose
`decision_at` matches the record exactly (a legitimate, non-look-ahead replay):

| Journal age at replay | Records indexed | Intent outcome |
|---|---|---|
| 5 s | 1 | `filled` |
| 3600 s | **0** | **`refused_no_recorded_snapshot`** |

Refusals for the second row: `['refused_journal_stale_evidence']`.

Why this matters:

1. **The documented route cannot do what its documentation says.** The module docstring
   (`scripts/paper_fill_sim.py:22-34`) and `docs/PAPER_FILL_SIMULATION_FA.md` describe
   `--journal` as "the recorded-book replay route", while a saved research report
   (`--report`) carries no book by design. A journal written during a capture run is
   replayed minutes or hours later in normal use; with a 120 s wall-clock bound, the only
   replay that succeeds is one started within two minutes of capture. The capability
   "replay a recorded book" is therefore effectively unavailable.
2. **The two recorded-snapshot routes apply different freshness semantics.** `--snapshots`
   judges a record against `decision_at + latency_seconds` inside
   `simulate_staged_fill` and never consults the wall clock, so the same book evidence is
   replayable through `--snapshots` but not through `--journal`. The adapter's extra
   wall-clock gate is not part of the staged-fill contract; it is an artefact of the
   capture-time adapter being reused unchanged for offline replay.
3. **The failure is mislabelled on top of being wrong.** The intent is reported as
   `refused_no_recorded_snapshot`, i.e. "no record exists", when in fact a record exists
   and was refused as stale (see §5 for the vocabulary problem this compounds).

This is a fail-closed defect: no fill is invented, `execution_mode` stays `paper_only`,
`order_authorized` stays `false`, and nothing reaches an order path. It is reported as P1
because it blocks a documented product capability rather than because it weakens safety.

The directed fix is small and does not weaken any gate: give the replay a declared
reference time (`--as-of EPOCH`, echoed in `config`) that is passed down as `now`; keep
the default at wall clock so nothing changes silently; keep the adapter's other
validations (schema, provenance, timestamp order, future evidence, mid policy, level
validation) and keep `simulate_staged_fill`'s own freshness check at
`decision_at + latency_seconds`. Deriving the reference time from the intent file without
an explicit flag is deliberately **not** proposed, because it would let an intent file
silently redefine freshness.

## 5. N77 re-verified (inherited, still open)

`load_journal_snapshots` copies the adapter's refusals into `inputs.snapshot_refusals` in
the snapshot-input shape, but the `status` values are the adapter's `refused_journal_*`
vocabulary. Probe over five journal lines (valid, stale, crossed, `schema_version=2`,
non-JSON):

```
→ loaded 0, invalid_records 5, len(refusals) 5, invariant True
→ statuses: refused_journal_stale_evidence, refused_journal_timestamp_order,
            refused_journal_stale_evidence, refused_journal_schema_version,
            refused_journal_line_not_json
→ intersection with SNAPSHOT_REFUSAL_STATUSES: {} (empty)
```

The count invariant (`invalid_records == len(refusals)`) holds on this route. The
vocabulary claim does not: the module docstring (`scripts/paper_fill_sim.py:29-34`,
`:213-227`) and `docs/PAPER_FILL_SIMULATION_FA.md:217-227` present the five-member
`SNAPSHOT_REFUSAL_STATUSES` set as the vocabulary for all three routes.

Additional precision defect found in this pass, folded into N77: the
`load_journal_snapshots` docstring justifies the hard-coded `symbol: None` with "the
journal record itself carries no usable symbol". That reason is inaccurate — the journal
envelope does carry `symbol`; the adapter's refusal rows simply report
`line`/`status`/`reason` only (`journal_refusals` keys are exactly
`['line', 'reason', 'status']`, verified). The `null` is the echo-conservative choice, not
a property of the record, and the docstring should say so.

`SNAPSHOT_REFUSAL_STATUSES` has no production consumer (`grep -rn` → docstring, its test
import, and two assertions in `tests/test_paper_fill_sim_cli.py`), so this is a contract
and documentation defect today, not a live failure.

## 6. Carried findings re-verified at head

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while the branch carries 26 `AUDIT_*.md` records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `grep -c "confirm-live\|I ACCEPT THE RISK" README.md` → `5` | **OPEN** |
| **Row 10** market regime implemented and evaluated but not wired into research | `grep -c regime bitpin/memecoin_research.py` → `0`; imported only by `scripts/market_regime_eval.py` and its tests | OPEN, deliberately deferred |
| **N64 (P3)** CI triggering depends on the research workflow's path allowlist | `91f8da5` ran 5 checks and touched no allowlisted path (post-merge equivalent); `93224ec` ran 6 because `scripts/paper_fill_sim.py` is allowlisted (`.github/workflows/memecoin-research-manual.yml:32`) | CLOSED as explained (path-allowlist effect) |
| **N65/N66 (P3)** `behind_by` / merge-base reporting | `git rev-parse --is-shallow-repository` → `true`; this pass read PR head/base and `main` from the API instead of trusting local merge-base output | CARRIED |
| **N24** 12-hour cadence | `.github/workflows/autonomous-development-supervisor.yml:5-6` still carries `cron: "17 */12 * * *"`, inert while the workflow exists only on a feature branch | OPEN, owner action |

## 7. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 17 (N78)**: make the paper-first intent gate authoritative and independent of snapshot availability | (1) `bitpin/paper_fill_simulation.py` exposes one public helper that builds the intent-stage refusal from `_base_result` + `_intent_gate`; `simulate_staged_fill` and `scripts/paper_fill_sim.py` both call it, so the rules exist exactly once. (2) `simulate_intents` calls it **before** `select_snapshot`; on refusal the emitted result carries that named status with stage `intent` = `refused` and later stages `not_reached`. (3) The three snapshot-family statuses are produced only for intents that pass the gate, including the `decision_at="not-a-time"` case, which must become `refused_invalid_intent`. (4) `summary` gains a named counter for gate refusals and the text renderer prints it. (5) Gate-passing intents are byte-identical to `91f8da5` in `filled`/`partial_fill`, `spent_quote`, `net_quote`, `total_round_trip_cost_bps`. (6) Tests: one per gate status with no usable snapshot; one regression keeping a valid intent's `refused_no_recorded_snapshot`; one proving an unknown-field value is never echoed; one on `--journal` and one on `--report` so ordering cannot be route-dependent; one asserting a live intent never reaches the ledger. (7) `docs/PAPER_FILL_SIMULATION_FA.md` states the `intent` stage is evaluated first and independently of snapshot availability. (8) No change to `_intent_gate`'s rules, the snapshot validation contract, `bitpin/journal_staged_fill.py`, or the producer's stripping rule; no new dependency, network, credential, or workflow permission. (9) Full suite green with zero failures. |
| **P1 — run 18** | **Run 18 (N79)**: make recorded-journal replay possible without weakening freshness | (1) `load_journal_snapshots` accepts a declared replay reference time and passes it as `now` to `read_journal`. (2) `scripts/paper_fill_sim.py` gains `--as-of EPOCH`; the value is echoed in `config.replay_reference_time` and in the text output; omitting it keeps today's wall-clock behaviour exactly. (3) The staged simulation still refuses `refused_stale_at_fill` when the record is not fresh at `decision_at + latency_seconds`; the adapter keeps schema, provenance, timestamp-order, future-evidence, mid-policy and level validation unchanged. (4) Tests: a journal older than the freshness bound replays with `--as-of` and fills; the same journal without `--as-of` still refuses; `--as-of` before the record's `received_at` still refuses future evidence; `--as-of` after `decision_at + latency + max_age` still refuses at the latency stage; a malformed `--as-of` is an `invalid_input` exit, not a traceback; the refusal remains a named status on `--journal`. (5) `docs/PAPER_FILL_SIMULATION_FA.md` documents the reference-time semantics and that replay determinism is bounded by the declared time. (6) No default changes, no new dependency, no network, no credential, no workflow permission. |
| P2 | **Run 19 (N77)**: make the refusal vocabulary claim true per route | Document that `--journal` passes the adapter's `refused_journal_*` statuses through unchanged and that `SNAPSHOT_REFUSAL_STATUSES` governs `--snapshots`/`--report`; correct `scripts/paper_fill_sim.py:29-34`, `:213-227` and `docs/PAPER_FILL_SIMULATION_FA.md:217-227`; fix the "journal record carries no usable symbol" justification. Add one test asserting every status the journal route emits belongs to a single declared set. No behaviour change. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Record that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path. |
| P3 | **N65/N66**: correct the audit trail's reporting notes | Cite the compare/PR API, explain `behind_by` through the paired add/revert commits, and state the two test-count definitions separately per §2. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. Paper eligibility stays unreachable by
  construction, which is correct fail-closed behaviour and also means
  `paper_candidate_shortlist` (`bitpin/memecoin_research.py:90-129`) is empty in practice.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): owner policy decisions.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: classifier and out-of-sample evaluation exist; wiring
  into scoring is an owner decision after review.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert on a feature branch, and this session has no
  authority to add a schedule on `main` or to grant itself write permission.

## 8. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that drift metrics are calibrated, that the cost model reflects real fills, or that any
  candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit24`. No Bitpin endpoint,
  news feed, or on-chain source was contacted; no live market claim is made.
- The `filled` outcome in §4 is a simulated fill over a hand-written book with an assumed
  `queue_ahead_ratio`, not real depth.
- The capability matrix still carries no weights, so an overall progress percentage is not
  calculable from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 9. Next task

Implement **Run 17** per §7 in one bounded commit: extract the intent gate into one public
helper, evaluate it before snapshot selection in `scripts/paper_fill_sim.py`, surface the
gate count in the summary and text output, and cover every gate status on `--snapshots`,
`--report` and `--journal` — with no change to the gate's rules, the snapshot validation
contract, the producer's stripping rule, or any workflow permission. Run 18 (N79) follows
as the next bounded capability.
