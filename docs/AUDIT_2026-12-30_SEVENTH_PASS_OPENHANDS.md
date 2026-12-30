# OpenHands read-only audit and prioritized plan — 2026-12-30 (seventh pass)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch `feature/memecoin-intelligence-paper-first`, at PR #1 head
`55aeec26f981779e2d47a13336ba989fd2444381`. No source or test file was changed by this
pass; the only file added is this audit record. No exchange credential, authenticated
endpoint, live order path, deposit, withdrawal, transfer, or paid service was used or
contacted. Public read-only data only.

This is the scheduled-entry audit required before implementation work in this session. It
re-verifies every branch and PR invariant from scratch, records fresh local and CI test
evidence at the current head, re-checks each open finding against the code rather than
against prior commit messages, and confirms the next bounded capability.

## 1. Verified safety invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `55aeec26f981779e2d47a13336ba989fd2444381` | — |
| Remote feature tip equals local HEAD | `git ls-remote origin refs/heads/feature/memecoin-intelligence-paper-first` → `55aeec2…` | PASS |
| PR #1 is open | `GET /repos/.../pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=55aeec2…` = `git rev-parse HEAD` | PASS |
| PR #1 `mergeable_state` | `clean` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`, unchanged; `main` never checked out for writing | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| No live execution enabled | `bitpin/api.py:65` `LIVE_ORDER_EXECUTION_ENABLED = False`; `api.py:575,753,773` refuse order POST/DELETE and both live gates; `scripts/run_bot.py:969,1065` `cmd_live` / `cmd_confirm_live` remain legacy entrypoints, not reachable from the research path | PASS |
| Research path cannot import execution modules | `tests/test_research_isolation.py` pins AST-level imports and proves `bitpin.broker`, `runner`, `notify`, `paper_first`, `llm`, `capital`, `risk` stay out of `sys.modules` after importing every research module | PASS |
| Paper-first guard scope is honestly described | `bitpin/paper_first.py` docstring: the guard wraps only the paper CLI `Runner`; it does not claim to disable every live entrypoint | PASS |
| No secrets in the audit diff | the only added file is this document; no key, token, path, or account identifier appears in it | PASS |

PR #1 metadata observed at this head: 805 commits, 158 changed files, Draft, open.

## 2. Test evidence at `55aeec2`

Local, this sandbox, Python 3.13.15:

```
python3 -m unittest discover -s tests
Ran 3072 tests in 129.739s
OK (skipped=21)
```

- 3072 unique test cases; 3051 passed, 21 skipped, 0 failed, 0 errors, exit code 0.
- The count is unchanged from the sixth pass (`3072` at `820b3b6`), which is expected: only
  documentation changed between that head and this one. No test drift was observed.
- All 21 skips were enumerated with `-v`. Every one is deliberate and branch- or
  platform-scoped, none masks a failure:
  - 11 × live-path skips: 6 × "Legacy live confirmation behavior is disabled in this
    paper-first branch", 3 × "Live confirmation is intentionally unavailable in this
    paper-first branch", 2 × "Legacy live-order integration is intentionally disabled in
    this paper-first branch"
  - 8 × "Linux root-only transaction integration" (requires root-only file descriptors)
  - 1 × "Windows junction regression" (requires Windows)
  - 1 × "research/ is not copied to the server (deploy/lib.sh stage_code)" (deployment-only check)

CI on head `55aeec2` via `/commits/55aeec2…/check-runs` — five checks, all success:

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52708834077/job/163125761730 |
| `unittest (3.12)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52708834077/job/163125761414 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52708834071/job/163125761738 |
| `CodeQL` PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163126673033 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52708834066/job/163125761623 |

Job logs confirm the CI matrix numbers directly: `unittest (3.11)` → `Ran 3072 tests in
64.892s`, `OK (skipped=21)`; `unittest (3.12)` → `Ran 3072 tests in 63.046s`,
`OK (skipped=21)`. Matrix executions: 6144 (6102 passed, 42 skipped, 0 failed).

One honest gap, unchanged from the sixth pass: the `Bitpin memecoin research (manual,
read-only)` workflow did not run at this head, because `55aeec2` touched only `docs/` and
that workflow's `push` filter lists source paths. Last research run on a source commit was
`52697142187` (success) at `ad88884`. The next implementation run touches
`bitpin/candle_analysis.py`, which is in that filter, so it must confirm a green research
run on its own head.

## 3. Re-verification of open findings against the code

Each finding was checked in the working tree at `55aeec2`, not trusted from a prior audit.

| Finding | Code evidence at `55aeec2` | State |
|---|---|---|
| **N33 (P1)** unversioned scoring weights | `bitpin/candle_analysis.py:258` builds `weights = {"1m": 1, "5m": 2, "15m": 3}`; `:323` re-emits the same map as an inline literal in `technical_opportunity.weighting`. `grep -rn "weight_set_id\|weight_schema_version"` over `*.py` → no match. The block carries `score`, `data_coverage_pct`, `confidence_pct`, `weighting`, `trend_components`, `weighted_trend_total`, `available_trend_weight`, `intraday_direction`, but no weight-set or schema identifier. | OPEN |
| **N47 (P2)** README documents a live workflow this branch disables | `README.md:188,219,242,278,301` still document `confirm-live` / `I ACCEPT THE RISK`; no branch-scope note marks that flow as out of scope for this branch | OPEN |
| **N48 (P2)** snapshot has no governance/drift projection | `grep -rn "governance\|drift" bitpin/research_snapshot.py` → no match; `_screened_candidate` (`:344-357`) projects only symbol/status/score/reason/status fields | OPEN |
| **N53 (P2)** engine-status doc contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" | OPEN |
| **N49** strategy/model rollback + post-mortem | still no artifact; needs an owner-defined version namespace and retention policy | BLOCKED |
| **G3/N45 (P1)** no book depth reaches paper fills | `bitpin/paper_fill_simulation.py:_queue_view` returns `None` unless the snapshot carries both `ask_levels` and `bid_levels`; no research artifact emits those levels | OPEN, design decision |
| **Row 10 integration** market regime is not wired into research | `grep -n "regime" bitpin/memecoin_research.py` → no match; `bitpin/market_regime.py` exists and is tested standalone | OPEN, deliberately deferred by roadmap wording |

Independent checks added by this pass (not carried from earlier audits):

- Every module in `bitpin/*.py` is imported by at least one test file; the only exception is
  `__init__.py`. There is no orphaned, untested module.
- Timeframe coverage is real, not aspirational: `candle_analysis._ANALYSIS_TIMEFRAMES`
  contains `1m/5m/15m/1h/4h/1d` and `memecoin_market_data._RESEARCH_TIMEFRAMES` requests the
  same six. Row 11's 4h/1d context requirement is implemented and kept out of the intraday
  score by `_INTRADAY_TIMEFRAMES`.
- `.github/workflows/autonomous-development-supervisor.yml` declares `contents: read` and
  `pull-requests: read` only. It is a validator, not a coding agent, and this pass did not
  change any workflow.

Consumer map for N33 (checked so that the next run stays additive):
`bitpin/research_forecast.py:68` reads only `intraday_direction`/score fields;
`bitpin/memecoin_research.py:497-505,510,571` reads `score`, `confidence_pct`,
`data_coverage_pct`; `bitpin/research_snapshot.py:353` projects `score` and
`data_coverage_pct` through an explicit allowlist, so a new key is silently dropped there
rather than breaking it. `tests/test_candle_analysis.py` asserts individual keys, not
whole-dict equality. An additive weight-set identifier is therefore safe, but it will not
reach the snapshot without a deliberate, versioned projection change.

## 4. Capability status against the roadmap

| Roadmap section | State at `55aeec2` | Note |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | public client carries no credential arguments |
| B. Discovery ingestion | Partial | RSS headlines only; asset→network→contract mapping blocked (G4/G6/G7) |
| C. Token and market risk gate | Fail-closed by construction | `contract_risk_unknown` remains the default |
| D. Market integrity | Implemented | freshness/coverage labels only, no wash-trade verdicts |
| E. Opportunity scoring | Ranking only; **weights still unversioned**, although the roadmap explicitly requires "وزن‌ها نسخه‌بندی شوند" | N33 open — the next run |
| F. Research / backtest / paper | Pieces exist, not connected end to end | `paper_fill_simulation` needs book depth (G3/N45) |
| G. Independent risk governor | Paper CLI `Runner` only, by design | unchanged |
| H. Learning and governance | Delta rule reachable from the research CLI (Run 9b) | N48/N49 remain |
| I. Global news intelligence | Research path only | unchanged |

## 5. Prioritized plan with acceptance criteria

Every implementation run keeps `execution_mode="paper_only"` and `order_authorized=False`,
imports no broker/runner/wallet/notification/order/model module on the research path, adds
focused tests, runs the full suite, inspects the diff, and stops on a failed invariant.

### Run 10 (P1, next) — Versioned scoring-weight schema (N33)

Traceability: roadmap section E ("وزن‌ها نسخه‌بندی شوند"), traceability matrix row 12
(Signal Scoring: "امتیاز قابل توضیح با وزن‌ها").

1. Define the weight map once in `bitpin/candle_analysis.py` as a module-level constant and
   derive both the emitted `weighting` block and a new stable identifier (`weight_set_id`,
   a short deterministic slug/hash of the map and its key order) from that single
   definition, so the id and the values cannot drift.
2. Add `weight_schema_version` (int, starting at `1`) beside the existing `weighting` map.
   No other field changes meaning.
3. Do **not** change any computed value. For equal input, `score`, `weighting`,
   `data_coverage_pct`, `confidence_pct`, `weighted_trend_total`, `available_trend_weight`,
   `intraday_direction` and every `trend_components` entry must be identical to the
   pre-change output.
4. Tests in `tests/test_candle_analysis.py`: (a) `weight_set_id` and `weighting` are
   consistent with the module constant; (b) recomputing the id from a *mutated* copy of the
   map yields a different id; (c) the id is stable across two calls and across fixtures;
   (d) the two new keys are the only additions, by set-differencing against a pinned
   pre-change key list; (e) `order_authorized` semantics are unchanged.
5. Confirm no consumer breaks: `tests/test_memecoin_research.py`,
   `tests/test_research_forecast.py`, `tests/test_research_snapshot.py` must pass
   unmodified. If any must change, stop and re-scope instead of weakening it.
6. Run `python3 -m unittest discover -s tests`; confirm a green
   `Bitpin memecoin research (manual, read-only)` run on the new head, since
   `bitpin/candle_analysis.py` is inside that workflow's `push` filter.
7. Record the field in the roadmap/traceability update for row 12 and note that the
   snapshot does not yet project the id (deferred to Run 10b).

### Run 10b (P2, after Run 10) — Project the weight-set id into the research snapshot

Add `technical_weight_set_id` to `_screened_candidate` in `bitpin/research_snapshot.py`,
bump `SCHEMA_VERSION` from `1` to `2`, teach `bitpin/panel_research.py` to read it as an
optional, validated string, and pin the behaviour in `tests/test_research_snapshot.py` and
`tests/test_panel_research.py`. Fail closed (drop the row field, never invent a default)
when a stored snapshot predates version 2.

### Run 9c (P2) — Align the engine-status document with observed provenance (N53)

Documentation only: `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:16-22` must state that
OpenHands coding runs produced audit records and code commits on the permitted branch, that
the file-based supervisor workflow itself remains read-only (`contents: read`), and that
Phase 2 entry criteria are recorded per run in the audit trail. No behaviour change and no
workflow permission change.

### Run 12 (P2) — Panel-readable governance projection (N48)

Add a versioned, allowlisted `governance` section (using
`bitpin/forecast_governance.compare_windows`/`promotion_gate` output only) to the research
snapshot and one read-only panel row; fail closed on missing/stale/insufficient sections;
no activation control and no promotion switch.

### Run 13 (P2) — Operator runbook truth pass (N47)

Add a short branch-scope note to `README.md` and `README_FA.md`: live entrypoints are
disabled on this branch (`LIVE_ORDER_EXECUTION_ENABLED = False`; `cmd_live` /
`cmd_confirm_live` are legacy and unreachable from the research path), and the documented
live workflow belongs to the upstream product, not to this branch's scope.

### Run 11 (P1, design decision required first) — Bridge research output to paper fills (G3/N45)

Choose a versioned, allowlisted order-book capture format (or a paired recording) and feed
a recorded shortlist plus explicit paper intents into `bitpin/paper_fill_simulation.py`
through deterministic offline files, preserving every existing refusal. Not startable until
the capture format and its provenance fields are defined in a doc and reviewed.

### Blocked — not schedulable by an agent

- G4/G6/G7: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost.
- G10: the historical 40-item list must come from owner records.
- N49 rollback/post-mortem: needs an owner-defined version namespace and retention policy.
- Promotion criteria: owner policy decision, not agent-inventable.
- Scheduling (N24): the 12-hour cadence requires an owner-authorized automation. The
  `autonomous-development-supervisor.yml` cron (`17 */12 * * *`) runs only from the default
  branch and is read-only; `memecoin-research-manual.yml` is serialized by its own
  `concurrency` group, so research cycles cannot overlap.

## 6. Non-claims

- This pass changed documentation only. No capability moves to Done and Run 10 is not
  started.
- 3072 green tests show that the tested paths behave as their tests assert. They do not show
  that any candidate is paper-eligible, that the weights are well chosen, that forecast
  governance has predictive value, that simulated fills are realistic, or that live trading
  would be safe.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted.
