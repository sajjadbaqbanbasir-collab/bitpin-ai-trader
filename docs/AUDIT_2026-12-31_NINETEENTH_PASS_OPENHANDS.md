# OpenHands read-only audit — 2026-12-31 (nineteenth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `07c839c5ed1527403767db4ca02ac34f5db9b554` ("docs: record eighteenth-pass
read-only audit and the Run 13 plan").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented. No network request was made to Bitpin or
any other market/news service; no credential, authenticated endpoint, live order path,
deposit, withdrawal, transfer, or paid service was used. Four local probes were run against
hand-written `/tmp/audit19` fixtures; all are offline and none contacts an exchange.

This pass is an independent re-verification. Every inherited claim below was re-measured
here, and one refinement (§5, N72) narrows the Run 13 contract that the eighteenth pass
described more loosely.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=07c839c5ed15…` = local `git rev-parse HEAD` = `07c839c5ed15…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → `count 1`, number 1, open, draft | PASS |
| `main` untouched | `git rev-parse origin/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/07c839c5…/check-runs` → 5 of 5 `success` | PASS |

CI at the audit head (5 checks, all `completed`/`success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52905901023/job/163791514771 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52905901023/job/163791514957 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52905901014/job/163791514665 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52905901055/job/163791514599 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163792014365 |

Five checks ran, not six: `memecoin-research-manual.yml` triggers on `push` only for a path
allowlist that a docs-only commit does not touch. Trigger-scope difference, not a regression.

## 2. Baseline re-measured in this session

```
python3 --version
→ Python 3.13.15

python3 -m unittest discover -s tests
→ Ran 3137 tests in 135.640s
→ OK (skipped=21)
→ EXIT=0
```

Test counting, measured with the loader rather than inferred:

```
python3 -c "unittest.TestLoader().discover('tests') …"
→ unique test ids      : 3137
→ total executions     : 3137
→ distinct bare names  : 3125
→ names reused >1 class: 12
```

- **Unique test IDs (module + class + method): 3137.** Equals the runner's `Ran 3137`.
- **Total executions: 3137.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3125**, because 12 names are reused across different
  `TestCase` classes. The 3125 figure is the unique-name count, not the unique test count.
- **Outcome: 3116 passed, 21 skipped, 0 failed, 0 errors** (3116 = 3137 − 21).

Repository size at head: 88 modules matching `bitpin/*.py`, 131 files matching
`tests/*.py`, 5 workflows in `.github/workflows/`. Local `HEAD` is a shallow clone
(`git rev-parse --is-shallow-repository` → `true`), so no local merge base with `main` is
computable.

## 3. Independent reproduction of N68/N69/N70/N71

Fixtures were hand-written in `/tmp/audit19` in the shapes the real producers emit, with
`observed_at` set to local `time.time() − 5` so the freshness gate passes on its merits.

### Control — the simulator is healthy

```
python3 scripts/paper_fill_sim.py --snapshots /tmp/audit19/snapshots.jsonl \
                                  --intents /tmp/audit19/intents.jsonl --format text
→ Execution: paper_only (orders authorized: False)
→ Intents: 1; filled: 0; partial: 1; refused: 0
→ mean round-trip cost bps: 93.21…
```

A correctly shaped snapshot produces `partial_fill` with `execution_mode=paper_only` and
`order_authorized=False`. The refusals below are contract mismatches, not a broken model.

### N68 — the versioned allowlisted capture artifact already exists: CONFIRMED

`bitpin/market_journal.py:17` `_SCHEMA_VERSION = 1`; `:18-23` `_EVENT_KINDS` allowlists
three book kinds plus one trade kind; `:24-28` `_TOP_LEVEL_FIELDS`; `:29-33` `_SECRET_PARTS`.
`append` (`:538`) writes `schema_version`, `event_id`, `source="bitpin_public_market"`,
`event_type`, `symbol`, `received_at`, `source_timestamp`, `payload`, `status="recorded"`.

`bitpin/event_execution_replay.py:75` `_validated_snapshot` enforces exactly the provenance
the Run 13 plan cites: `schema_version == 1`, `source == "bitpin_public_market"`,
`status == "recorded"`, book-kind allowlist, symbol match, `received_at − source_timestamp`
non-negative and within bound, payload symbol agreement, level parsing, and a non-crossed
book. Read at head; no change needed.

### N69 — the `--report` route is structurally dead: CONFIRMED

`bitpin/memecoin_research.py:445-449` builds `public_snapshot` by excluding `recent_trades`,
`bid_levels`, `ask_levels`, `candles_by_timeframe`. A report produced by the real CLI
therefore can never carry levels.

```
python3 scripts/paper_fill_sim.py --report /tmp/audit19/report.json \
                                  --intents /tmp/audit19/intents.jsonl
→ status_counts  refused_invalid_snapshot: 1
→ reason         snapshot ask_levels is not a level list
→ order_authorized False
```

Fail-closed and no invented fill. The defect is that the documented route can never
succeed. The blind spot is in the suite: `tests/test_paper_fill_sim_cli.py:211`
`test_saved_research_report_is_accepted` builds its report from the local `_snapshot()`
helper, which still carries `bid_levels`/`ask_levels`. The test therefore asserts a shape
the real producer never emits, so the mismatch is invisible to CI.

### N70 — a raw journal record is not consumable by `--snapshots`: CONFIRMED

```
python3 scripts/paper_fill_sim.py --snapshots /tmp/audit19/journal.jsonl \
                                  --intents /tmp/audit19/intents.jsonl
→ status_counts             refused_no_recorded_snapshot: 1
→ invalid_snapshot_records  1
→ snapshot_symbols          []
```

The record loads but is unusable: `load_snapshots` requires top-level `observed_at`, and
the journal carries `received_at`; the book lives at `payload.bids`/`payload.asks`, not at
`ask_levels`/`bid_levels`.

### N71 — a journal→paper route already exists: CONFIRMED

`scripts/run_portfolio_replay.py:1` runs "an offline paper portfolio replay from a
validated Bitpin JSONL journal"; `:30` takes the journal positionally, `:35-37` apply
`--latency-seconds`, `--max-book-age-seconds`, `--fee`. `bitpin/portfolio_replay.py:11`
imports `simulate_snapshot_execution` and `:247` calls it against validated journal
snapshots.

Recorded journal evidence **already reaches paper execution** with fees, latency and a
freshness bound. What is genuinely missing is that the *staged* fill model cannot be driven
from recorded evidence:

| | `simulate_snapshot_execution` (wired) | `simulate_staged_fill` (unwired) |
|---|---|---|
| Order size | base quantity | quote notional |
| Latency | seconds offset | staged `decision_at + latency` gate |
| Queue | none | `queue_ahead_ratio` participation scaling |
| Partial fills | depth-limited | explicit `partial_fill` status with staged evidence |
| Output | portfolio accounting | per-fill evidence record + ledger |

Run 13 therefore **extends staged-fill coverage to recorded evidence**; it does not create
the first journal→paper route, and its documentation must not present the two as duplicates.

### CLI shape confirmed at head

`grep -n journal scripts/paper_fill_sim.py` → no match: there is **no** `--journal` route.
`--snapshots` and `--report` are aliases, not a mutually exclusive group:
`snapshots_path = args.snapshots or args.report` (`scripts/paper_fill_sim.py:425`). If both
are supplied, `--snapshots` silently wins. Run 13's one-of requirement must add a check that
does not exist today, while leaving both existing routes and their tests unchanged.

## 4. The consumer contract the adapter must satisfy

Read from `bitpin/paper_fill_simulation.py` and `bitpin/execution_feasibility.py`, and
confirmed by probe:

| Requirement | Evidence |
|---|---|
| Levels must be `str` or `Decimal`, never JSON numbers | `_decimal` (`:108-118`) accepts only `Decimal`/`str`; numeric levels → `refused_invalid_snapshot` / "snapshot level price or amount is not a positive finite value" |
| `mid_price` must be `str` or `Decimal` | float `mid_price` → `refused_cost_model`; string `mid_price` → `partial_fill` |
| `observed_at` must be at or before `decision_at + latency` | `simulate_staged_fill` refuses a later snapshot as future data |
| Book must be non-crossed and correctly ordered | `execution_feasibility` monotonicity checks |
| The canonical producer already emits this shape | `bitpin/memecoin_market_data.py:360-361` emits `tuple((str(p), str(q)) …)` levels with `mid_price` as a `Decimal` |

## 5. New finding

### N72 — a malformed `mid_price` is attributed to the cost model, not to the input contract

The eighteenth pass required `mid_price` to be a `Decimal`. Measured here, the requirement
is `str`/`Decimal`, and the failure is misattributed:

```
float mid  -> refused_cost_model  | cost model status unknown_price: snapshot mid_price is
                                    missing or not a positive finite str/Decimal
str mid    -> partial_fill
no mid     -> refused_cost_model  | same reason
```

A float or absent `mid_price` passes the snapshot stage and is refused one stage later as
`refused_cost_model`. That status names the wrong component: nothing was wrong with the cost
model, the *record* was malformed. For a journal adapter whose entire purpose is to report
named, attributable refusals, this matters:

- the adapter must validate and normalise `mid_price` itself (emit `Decimal`/`str`), so a
  bad mid is named at the adapter boundary;
- the adapter must not rely on `refused_cost_model` as evidence that a record was
  structurally valid;
- the Run 13 refusal-status set must therefore include a mid-price case, not only
  level cases.

This is a contract gap, not a defect to patch inside `paper_fill_simulation.py`; Run 13's
scope boundary still excludes changing that module.

## 6. Carried findings re-verified at head

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while this branch carries nineteen audit records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `README.md:191,222,245,281,304` still document `confirm-live` / `I ACCEPT THE RISK`; no branch-scope note exists | **OPEN** |
| **Row 10** market regime is not wired into research | `grep -c regime bitpin/memecoin_research.py` → `0` | OPEN, deliberately deferred until out-of-sample evaluation exists |
| **N69 follow-up (P3)** report route is not honest about levels, and its test asserts a shape the producer never emits | §3 N69 plus `tests/test_paper_fill_sim_cli.py:211` | OPEN |
| **N64 (P3)** `python-tests.yml` validates through the PR `synchronize` event | Unchanged process note | CARRIED |
| **N65/N66 (P3)** `behind_by` / merge-base reporting | shallow clone; local merge base not computable | CARRIED |

## 7. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 13 (G3/N45/N58, N68, N69, N70, N71, N72)**: bridge recorded journal book evidence to the staged paper fill simulator | (1) A new module converts one journal record to the exact `simulate_staged_fill` snapshot contract (`symbol`, `observed_at`, `mid_price`, `ask_levels`, `bid_levels`, `depth_levels`) and refuses with a **named** status instead of raising or estimating. (2) Provenance rules match `event_execution_replay._validated_snapshot`: `schema_version == 1`, `source == "bitpin_public_market"`, `status == "recorded"`, book-kind `event_type` allowlist, symbol match, `received_at ≥ source_timestamp`, freshness bound, non-empty correctly ordered levels, non-crossed book. (3) `observed_at` is the journal's `received_at`, never a synthesized exchange time. (4) `mid_price` is emitted as `Decimal`/`str` and validated **at the adapter boundary**, with its own named refusal — per N72 a float mid would otherwise surface as `refused_cost_model` and misattribute the fault. (5) Levels are emitted as `str`/`Decimal`, never JSON numbers. (6) Named refusals cover: missing/extra/unknown fields, non-paper `execution_mode`, `order_authorized` other than `False`, credential-shaped keys, NaN/Infinity/negative/zero levels or mid, future `received_at`, duplicate or unsorted levels, empty sides. (7) A stream reader converts a JSONL journal with bounded size and per-record named refusals, counts invalid records, and never aborts the whole stream on one bad line. (8) `scripts/paper_fill_sim.py` gains an additive `--journal PATH` route **plus** an explicit one-of check across `--journal`/`--snapshots`/`--report`; the two existing routes and their tests stay unchanged (they are aliases today — §3). (9) End-to-end test: journal record → adapter → `simulate_staged_fill` yields `filled` or `partial_fill` with `execution_mode="paper_only"` and `order_authorized=False`; a stale, future, crossed or float-mid record yields the corresponding named refusal, never a fill. (10) The adapter imports no broker, runner, wallet, notification, network, or credential module (import-graph test, following `tests/test_research_isolation.py`). (11) New module added to the `push.paths` filter of `.github/workflows/memecoin-research-manual.yml` in the same commit. (12) `docs/PAPER_FILL_SIMULATION_FA.md` documents the journal route **and** distinguishes it from `run_portfolio_replay` per N71; `docs/MARKET_JOURNAL_FA.md` cross-references it. (13) Full suite green with zero failures; report the unique-ID count and the `sort -u` name count separately. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Records that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow itself stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only; no workflow permission change. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path itself. |
| P3 | **N69 follow-up**: make the report route honest, and make its test honest | Either document that `--report` cannot carry levels (pointing users to the new journal route), or have the CLI return a named `refused_no_levels_in_report`. The test fixture must be rebuilt from the producer's real stripped shape so CI can see the mismatch. No change to the producer's stripping rule, which is a safety boundary. |
| P3 | **N64/N65/N66**: correct the audit trail's reporting notes | Cite the compare API, explain `behind_by` through the paired add/revert commits, and state the two test-count definitions separately per §2. No code or workflow change. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria**: an owner policy decision, not agent-inventible.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert off the default branch and read-only by design.

## 8. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that drift metrics are calibrated, that the cost model reflects real fills, that any
  candidate is paper-eligible, or that live trading would be safe.
- No product capability was implemented by this pass. Nothing was marked complete.
- The four probes in §3 and §5 used hand-written `/tmp/audit19` fixtures. They demonstrate
  producer/consumer contract mismatches; they are not evidence about any live market.
- The control fixture's `partial_fill` reflects the assumed `queue_ahead_ratio` over a
  hand-written book, not real market depth.
- The capability matrix carries no weights, so an overall progress percentage is not
  calculable from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted. No Bitpin or news endpoint was called.
- PR #1 remains open and Draft; `main` was not modified.

## 9. Next task

Implement **Run 13** per §7 in one bounded commit: the journal-record adapter that carries
recorded public book evidence into `simulate_staged_fill`, with adapter-boundary `mid_price`
validation (N72), the `--journal` CLI route and its one-of enforcement, the focused refusal
tests, the isolation test, the workflow path filter, and the documentation amendments —
described as extending staged-fill coverage, not as creating the first journal→paper route
(N71).
