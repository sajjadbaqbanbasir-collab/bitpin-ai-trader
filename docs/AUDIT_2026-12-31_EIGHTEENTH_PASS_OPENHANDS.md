# OpenHands read-only audit — 2026-12-31 (eighteenth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `971aedeb15a6a427ec5fcd2bd6deb32bd1ed25bf` ("docs: record seventeenth-pass
read-only audit and the Run 13 plan").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented. No network request was made to Bitpin or
any other market/news service; no credential, authenticated endpoint, live order path,
deposit, withdrawal, transfer, or paid service was used. Three local CLI probes were run
against hand-written `/tmp` fixtures; all three are offline and none contacts an exchange.
This record and the plan in §7 are the only deliverables.

This pass is deliberately an **independent re-verification**, not a transcription of the
seventeenth pass. Every claim inherited from it was re-measured here, and one of its
central claims is corrected in §5 (N71).

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=971aedeb15a6…` = local `git rev-parse HEAD` = `971aedeb15a6…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → `count 1`, number 1, open, draft | PASS |
| `main` untouched | `git rev-parse origin/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| No secrets tracked | `git ls-files \| grep -Ei "\.env$\|secret\|credential\|\.pem$\|id_rsa\|\.p12$"` → no match | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/971aede…/check-runs` → 5 of 5 `success` | PASS |

CI at the audit head (5 checks, all `completed`/`success`, none skipped):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52899262994/job/163769778075 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52899262994/job/163769777703 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52899263005/job/163769777554 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52899263020/job/163769777757 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163770562480 |

Five checks ran here, not six: `memecoin-research-manual.yml` only triggers on paths the
previous audit's docs-only commit did not touch. That is a trigger-scope difference, not a
regression.

## 2. Baseline re-measured in this session

```
python3 --version
→ Python 3.13.15

python3 -m unittest discover -s tests
→ Ran 3137 tests in 134.318s
→ OK (skipped=21)
→ EXIT=0
```

Counting method, measured rather than assumed — the seventeenth pass reported "3137
unique" by comparing a `sort -u` name count to the runner total, which is not a like-for-like
comparison. Re-measured with the loader itself:

```
python3 -c "unittest.TestLoader().discover('tests') ..."
→ unique test ids: 3137
→ executions     : 3137
→ distinct bare names: 3125
→ names appearing in >1 class: 12
```

- **Unique test IDs (module + class + method): 3137.** Equals the runner's `Ran 3137`.
- **Total executions: 3137.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3125**, because 12 names are reused across different
  `TestCase` classes. `grep -rho "def test_…" | sort -u | wc -l` → 3125 and
  `grep -rho "def test_…" | wc -l` → 3137. The 3125 figure is *not* the unique test count;
  it is the unique-name count.
- **Outcome: 3116 passed, 21 skipped, 0 failed, 0 errors** (3116 = 3137 − 21; the passed
  figure is derived from the runner's printed total and skip count).

Repository size at head: 88 modules matching `bitpin/*.py`, 131 files matching `tests/*.py`,
5 workflows in `.github/workflows/`.

## 3. Independent reproduction of N68/N69/N70

Fixtures were hand-written in `/tmp/audit` in the shapes the producers actually emit. No
market endpoint was contacted; `observed_at` was set to local `time.time() − 5` so the
freshness gate is satisfied on its merits.

### N68 — the versioned allowlisted capture artifact already exists: CONFIRMED

`bitpin/market_journal.py:17` `_SCHEMA_VERSION = 1`; `:18-23` `_EVENT_KINDS` allowlists
three book kinds plus one trade kind; `:24-28` `_TOP_LEVEL_FIELDS`; `:29-33`
`_SECRET_PARTS`. `append` (`:538`) writes `schema_version`, `event_id`,
`source="bitpin_public_market"`, `event_type`, `symbol`, `received_at`, `source_timestamp`,
`payload`, `status="recorded"`.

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
python3 scripts/paper_fill_sim.py --report /tmp/audit/report.json \
                                  --intents /tmp/audit/intents.jsonl
→ status  refused_invalid_snapshot
→ reason  snapshot ask_levels is not a level list
→ order_authorized False
```

Fail-closed and no invented fill. The defect is that the documented route can never
succeed. `tests/test_paper_fill_sim_cli.py` exercises it with a hand-built report whose
snapshot still carries levels, so the suite cannot see the mismatch.

### N70 — a raw journal record is not consumable by `--snapshots`: CONFIRMED

```
python3 scripts/paper_fill_sim.py --snapshots /tmp/audit/journal2.jsonl \
                                  --intents /tmp/audit/intents2.jsonl
→ status  refused_no_recorded_snapshot
→ reason  no recorded snapshot exists at or before the decision time
```

The record loads but is unusable: `load_snapshots` requires top-level `observed_at`, and
the journal carries `received_at`; the book lives at `payload.bids`/`payload.asks`, not at
`ask_levels`/`bid_levels`.

### Control — the simulator itself is healthy: CONFIRMED

```
python3 scripts/paper_fill_sim.py --snapshots /tmp/audit/snapshots2.jsonl \
                                  --intents /tmp/audit/intents2.jsonl
→ status filled | execution_mode paper_only | order_authorized False
→ filled_base 0.01999600079984003199360127974
```

So the three refusals above are contract mismatches, not a broken simulator.

### Two contract constraints the Run 13 adapter must respect

1. **Levels must be `str` or `Decimal`, never JSON numbers.** `_decimal`
   (`bitpin/paper_fill_simulation.py:108`) accepts only `Decimal` or `str`. An otherwise
   valid book written with numeric prices was refused:
   `refused_invalid_snapshot` / "snapshot level price or amount is not a positive finite
   value". A journal record stores `payload.bids` as JSON numbers, so the adapter must
   serialise each price and amount through `str()`/`Decimal`, not pass the parsed value
   through.
2. **`observed_at` must be at or before the intent's `decision_at`.** A snapshot newer than
   the decision was refused with `refused_no_recorded_snapshot` because
   `select_snapshot` (`scripts/paper_fill_sim.py:155`) takes only rows with
   `observed_at <= decision_at`. Mapping `observed_at` to the journal's `received_at` is
   therefore correct and necessary; a synthesized exchange time would move the record out
   of the eligible window.

### CLI shape confirmed at head

`grep -n journal scripts/paper_fill_sim.py` → no match: there is **no** `--journal` route.
`--snapshots` and `--report` are aliases, not a mutually exclusive group:
`snapshots_path = args.snapshots or args.report` (`:425`). If both are supplied,
`--snapshots` silently wins. Run 13's criterion 6 needs an explicit one-of check, because
the current code has no such enforcement to extend.

## 4. Carried findings re-verified at head

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while this branch carries eighteen OpenHands audit records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `README.md:191,222,245,281,304` still document `confirm-live` / `I ACCEPT THE RISK`; no branch-scope note exists | **OPEN** |
| **Row 10** market regime is not wired into research | `grep -c regime bitpin/memecoin_research.py` → `0` | OPEN, deliberately deferred until out-of-sample evaluation exists |
| **N69 follow-up (P3)** report route is not honest about levels | §3 N69 reproduced | OPEN |
| **N64 (P3)** `python-tests.yml` validates through the PR `synchronize` event | Unchanged process note | CARRIED |
| **N65/N66 (P3)** `behind_by` / merge-base reporting | `git rev-parse --is-shallow-repository` → `true`; local merge base not computable | CARRIED |

## 5. New finding

### N71 — a journal→paper route already exists; the Run 13 gap is narrower than stated

The seventeenth pass closed its argument with "the recorded public book evidence that
already exists on disk cannot reach the paper fill simulator by any supported route". As a
statement about `paper_fill_simulation.simulate_staged_fill`, §3 confirms it. As a statement
about the product, it is too strong:

- `scripts/run_portfolio_replay.py:1` — "Run an offline paper portfolio replay from a
  validated Bitpin JSONL journal"; `:30` takes the journal as a positional argument, `:68`
  reads it with `JournalReplayReader`, `:35-37` apply `--latency-seconds`,
  `--max-book-age-seconds`, `--fee`.
- `bitpin/portfolio_replay.py:10-11` imports `simulate_snapshot_execution`, and `:247`
  calls it against validated journal snapshots.

So recorded journal evidence **already reaches paper execution**, with fees, latency and a
freshness bound, through `run_portfolio_replay`. What is genuinely missing is that the
*staged* fill model cannot be driven from recorded evidence. The two models differ:

| | `simulate_snapshot_execution` (wired) | `simulate_staged_fill` (unwired) |
|---|---|---|
| Order size | base quantity | quote notional |
| Latency | seconds offset | staged `decision_at + latency` gate |
| Queue | none | `queue_ahead_ratio` participation scaling |
| Partial fills | depth-limited | explicit `partial_fill` status with staged evidence |
| Output | portfolio accounting | per-fill evidence record + ledger |

Consequence for Run 13: it is still the right next capability — roadmap §F explicitly asks
for fees, slippage, partial fills and conservative scenarios, and only
`simulate_staged_fill` models participation and partial fills. But the change must be
described as **extending staged-fill coverage to recorded evidence**, not as creating the
first journal→paper route. Acceptance criterion 10 must also cross-reference
`run_portfolio_replay` so the two routes are not presented as duplicates.

## 6. Why Run 13 remains the correct next capability

Roadmap §F requires paper simulation with fees, slippage, partial fills and conservative
scenarios; §D/§E require execution feasibility measured from real depth. The staged
simulator, cost model, ledger, journal, provenance validator and a journal→portfolio replay
route all exist and are green. The one missing join is between recorded public book evidence
and the staged model, and it is small, offline and fully testable. Corrected for N71, the
capability is still unimplemented, still unblocked, and still requires no credential,
network call or paid service.

Scope boundary for Run 13 — deliberately excluded, so the change stays reviewable:

- no new capture format and no change to `market_journal.py`'s schema;
- no change to `paper_fill_simulation.py`, `execution_feasibility.py`,
  `portfolio_replay.py`, `event_execution_replay.py`, or their tests;
- no strategy, ranking, eligibility, promotion, or order-authorization logic;
- no runner, broker, wallet, notification, or network import;
- no live or authenticated path of any kind.

## 7. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 13 (G3/N45/N58, N68, N69, N70, N71)**: bridge recorded journal book evidence to the staged paper fill simulator | (1) A new module converts one journal record to the exact `simulate_staged_fill` snapshot contract (`symbol`, `observed_at`, `mid_price` as `Decimal`, `ask_levels`, `bid_levels`, `depth_levels`) and refuses with a **named** status instead of raising or estimating. (2) Provenance rules match `event_execution_replay._validated_snapshot`: `schema_version == 1`, `source == "bitpin_public_market"`, `status == "recorded"`, book-kind `event_type` allowlist, symbol match, `received_at ≥ source_timestamp`, freshness bound, non-empty correctly ordered levels, non-crossed book. (3) `observed_at` is the journal's `received_at`, never a synthesized exchange time; `mid_price` is `Decimal` from best bid/ask, never a float. (4) Levels are emitted as `str`/`Decimal` (never JSON numbers) — see §3 constraint 1. (5) Refused with named statuses: missing/extra/unknown fields, non-paper `execution_mode`, `order_authorized` other than `False`, credential-shaped keys, NaN/Infinity/negative/zero levels, future `received_at`, duplicate or unsorted levels, empty sides. (6) A stream reader converts a JSONL journal with bounded size and per-record named refusals, counts invalid records, and never aborts the whole stream on one bad line. (7) `scripts/paper_fill_sim.py` gains an additive `--journal PATH` route; because `--snapshots`/`--report` are currently aliases rather than a mutually exclusive group (§3), an explicit one-of check must be added and the two existing routes and their tests must stay unchanged. (8) End-to-end test: journal record → adapter → `simulate_staged_fill` yields `filled` or `partial_fill` with `execution_mode="paper_only"` and `order_authorized=False`; a stale, future or crossed record yields the corresponding named refusal, never a fill. (9) The adapter imports no broker, runner, wallet, notification, network, or credential module (import-graph test, as `tests/test_research_isolation.py` does for research). (10) New module added to the `push.paths` filter of `.github/workflows/memecoin-research-manual.yml` in the same commit. (11) `docs/PAPER_FILL_SIMULATION_FA.md` documents the journal route **and** distinguishes it from the existing `run_portfolio_replay` route per N71; `docs/MARKET_JOURNAL_FA.md` cross-references it. (12) Full suite green with zero failures; report the new unique-test count and the `sort -u` name count separately, so the two figures are not conflated again. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Records that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow itself stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only; no workflow permission change. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path itself. |
| P3 | **N69 follow-up**: make the report route honest | Either document that `--report` cannot carry levels (pointing users to the new journal route), or have the CLI return a named `refused_no_levels_in_report` instead of the generic invalid-snapshot status. No change to the producer's stripping rule, which is a safety boundary. |
| P3 | **N65/N66/N64**: correct the audit trail's reporting notes | Cite the compare API, explain `behind_by` through the paired add/revert commits, and state the two test-count definitions separately per §2. No code or workflow change. |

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
- The three CLI probes in §3 used hand-written `/tmp` fixtures. They demonstrate
  producer/consumer contract mismatches; they are not evidence about any live market.
- One of my own control fixtures was initially refused because I wrote numeric levels
  instead of string levels. That refusal was correct module behaviour and is recorded in
  §3 as a contract constraint, not as a product defect.
- The capability matrix carries no weights, so an overall progress percentage is not
  calculable from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted. No Bitpin or news endpoint was called.
- PR #1 remains open and Draft; `main` was not modified.

## 9. Next task

Implement **Run 13** per §7 in one bounded commit: the journal-record adapter that carries
recorded public book evidence into `simulate_staged_fill`, with the `--journal` CLI route
and its one-of enforcement, the focused refusal tests, the isolation test, the workflow path
filter, and the documentation amendments — described as extending staged-fill coverage, not
as creating the first journal→paper route (N71).
