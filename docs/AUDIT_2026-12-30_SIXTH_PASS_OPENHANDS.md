# OpenHands read-only audit and prioritized plan — 2026-12-30 (sixth pass)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch `feature/memecoin-intelligence-paper-first`, at PR #1 head
`820b3b663c743a4d28ed2a4c2908039d65b75d3e`. No source or test file was changed by this
pass; the only file added is this audit record. No exchange credential, authenticated
endpoint, live order path, deposit, withdrawal, transfer, or paid service was used or
contacted. Public read-only data only.

This pass is the scheduled-entry audit required before any implementation work in this
session. It re-verifies every branch and PR invariant, records fresh local and CI test
evidence at the current head, re-checks each open finding against the code rather than
against prior commit messages, and confirms or re-scopes the next bounded capability.

## 1. Verified safety invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `820b3b663c743a4d28ed2a4c2908039d65b75d3e` | — |
| Remote feature tip equals local HEAD | `git ls-remote origin refs/heads/feature/memecoin-intelligence-paper-first` → `820b3b6…` | PASS |
| PR #1 is open | `GET /repos/.../pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=820b3b6…` = `git rev-parse HEAD` | PASS |
| PR #1 `mergeable_state` | `clean` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`, unchanged; `main` never checked out for writing | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| No live execution added | `bitpin/api.py` `LIVE_ORDER_EXECUTION_ENABLED = False`; live CLI commands still `die(...)` on entry | PASS |

PR #1 metadata observed at this head: 804 commits, 157 changed files, Draft, open.

## 2. Test evidence at `820b3b6`

Local, this sandbox, Python 3.13.15:

```
python3 -m unittest discover -s tests
Ran 3072 tests in 133.339s
OK (skipped=21)
```

- 3072 unique tests; 3051 passed, 21 skipped, 0 failed, 0 errors, exit code 0.
- No skip is counted as a pass. The count matches the fifth pass (`3072` at `ad88884`);
  only documentation changed between that head and this one, so no test drift is
  expected or observed.

CI on head `820b3b6` via `/commits/820b3b6…/check-runs` — five checks, all success:

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52700483868/job/163098410242 |
| `unittest (3.12)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52700483868/job/163098410682 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52700483848/job/163098410575 |
| `CodeQL` PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163099398098 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52700483881/job/163098410841 |

CI matrix executions: 6144 (6102 passed, 42 skipped, 0 failed). Local and CI counts agree.

One honest gap: the `Bitpin memecoin research (manual, read-only)` workflow did **not**
run at this head, because `820b3b6` touched only `docs/`, and that workflow's `push`
filter lists source paths only. This is expected behaviour, not a regression; the last
research run on a source commit was `52697142187` (success) at `ad88884`. Run 10 (below)
touches `bitpin/candle_analysis.py`, which is in that filter, so the next implementation
run must confirm a green research run on its own head.

## 3. Re-verification of open findings against the code

Each finding was checked in the working tree, not trusted from the previous audit.

| Finding | Code evidence at `820b3b6` | State |
|---|---|---|
| **N33 (P1)** unversioned scoring weights | `bitpin/candle_analysis.py:258` builds `weights = {"1m": 1, "5m": 2, "15m": 3}` and `:323` re-emits the same map as an inline literal under `technical_opportunity.weighting`; `grep "schema_version" bitpin/candle_analysis.py` → no match. The block carries `score`, `weighting`, `trend_components`, `weighted_trend_total`, `available_trend_weight`, `intraday_direction`, but no weight-set or schema identifier. | OPEN |
| **N47 (P2)** README describes a live workflow this branch disables | `README.md:188,219` still document `confirm-live` / `I ACCEPT THE RISK`; no branch-scope note disables it in the docs | OPEN |
| **N48 (P2)** snapshot has no governance/drift projection | `grep "governance\|drift" bitpin/research_snapshot.py` → no match; `bitpin/research_snapshot.py:492-512` payload has `schema_version`, `universe`, `news`, `screened_candidates`, `shortlist`, `rejection_reason_counts`, optional `forecast_journal`, `execution_cost_floor` | OPEN |
| **N49** strategy/model rollback + post-mortem | still no artifact; needs an owner-defined version namespace and retention policy | BLOCKED |
| **N53 (P2)** engine-status doc contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" | OPEN |
| **G3/N45 (P1)** no book depth reaches paper fills | `bitpin/paper_fill_simulation.py:281` refuses unless the snapshot carries both `ask_levels` and `bid_levels`; no research artifact emits those levels | OPEN, design decision |

Consumer map for N33 (checked so that Run 10 can stay additive):
`bitpin/research_forecast.py:68` reads only `intraday_direction`/score fields;
`bitpin/memecoin_research.py:497-505,510,571` reads `score`, `confidence_pct`,
`data_coverage_pct`; `bitpin/research_snapshot.py:353` projects `score` and
`data_coverage_pct` through an explicit allowlist, so a new key is silently dropped there
rather than breaking it. No test asserts full-dict equality on `technical_opportunity`
(`tests/test_candle_analysis.py` asserts individual keys), and no module pins a content
digest of the analysis payload. An additive weight-set identifier is therefore safe, but
it will **not** reach the snapshot without a deliberate, versioned projection change.

## 4. Capability status against the roadmap

| Roadmap section | State at `820b3b6` | Note |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | public client carries no credential arguments |
| B. Discovery ingestion | Partial | RSS headlines only; asset→network→contract mapping blocked (G4/G6/G7) |
| C. Token and market risk gate | Fail-closed by construction | `contract_risk_unknown` remains the default |
| D. Market integrity | Implemented | freshness/coverage labels only, no wash-trade verdicts |
| E. Opportunity scoring | Ranking only; **weights still unversioned**, although the roadmap explicitly requires "weights must be versioned" | N33 open — the next run |
| F. Research / backtest / paper | Pieces exist, not connected end to end | `paper_fill_simulation` needs book depth (G3/N45) |
| G. Independent risk governor | Paper CLI `Runner` only, by design | unchanged |
| H. Learning and governance | Delta rule reachable from the research CLI (Run 9b) | N48/N49 remain |
| I. Global news intelligence | Research path only | unchanged |

## 5. Prioritized plan with acceptance criteria

Every implementation run keeps `execution_mode="paper_only"` and
`order_authorized=False`, imports no broker/runner/wallet/notification/order/model module
on the research path, adds focused tests, runs the full suite, inspects the diff, and
stops on a failed invariant.

### Run 10 (P1, next) — Versioned scoring-weight schema (N33)

Traceability: roadmap section E, "وزن‌ها نسخه‌بندی شوند" (weights must be versioned).

1. Define the weight map once in `bitpin/candle_analysis.py` (module-level constant) and
   derive both the emitted `weighting` block and a new stable identifier
   (`weight_set_id`, e.g. a short deterministic slug/hash of the map and its key order)
   from that single definition, so the id and the values cannot drift.
2. Add `weight_schema_version` (int, starting at `1`) to `technical_opportunity`, beside
   the existing `weighting` map. No other field changes meaning.
3. Do **not** change any computed value. For equal input, `score`, `weighting`,
   `data_coverage_pct`, `confidence_pct`, `weighted_trend_total`,
   `available_trend_weight`, `intraday_direction` and every `trend_components` entry must
   be byte-identical to the pre-change output (verified by a test that compares the whole
   block minus the two new keys against a pinned expectation built from
   `weights`/`weighted_trend_total`).
4. Tests in `tests/test_candle_analysis.py`: (a) `weight_set_id` and `weighting` are
   consistent with the module constant; (b) recomputing the id from a *mutated* copy of
   the map yields a different id (id is sensitive to weights); (c) the id is stable
   across two calls on the same fixture and across fixtures; (d) the new keys are the only
   additions, by set-differencing the opportunity keys against the pinned pre-change key
   list; (e) the block still reports `order_authorized=False` semantics unchanged.
5. Confirm no consumer breaks: `tests/test_memecoin_research.py`,
   `tests/test_research_forecast.py`, `tests/test_research_snapshot.py` must pass
   unmodified. If any of them must change, stop and re-scope instead of weakening it.
6. Run `python3 -m unittest discover -s tests`; confirm a green
   `Public market and RSS research` run on the new head (the workflow's `push` filter
   already includes `bitpin/candle_analysis.py`).
7. Document the field in the roadmap/traceability update for row 12 (Signal Scoring) and
   add a short note that the snapshot does not yet project the id (deferred to Run 10b).

### Run 10b (P2, after Run 10) — Project the weight-set id into the research snapshot

Add `technical_weight_set_id` to `_screened_candidate` in `bitpin/research_snapshot.py`,
bump `SCHEMA_VERSION` to `2`, teach `bitpin/panel_research.py:_snapshot_candidates` to
read it as an optional, validated string, and pin the behaviour in
`tests/test_research_snapshot.py` and `tests/test_panel_research.py`. Fail closed
(drop the row field, never invent a default) when a stored snapshot predates version 2.

### Run 9c (P2) — Align the engine-status document with observed provenance (N53)

Documentation only: `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:16-22` must state that
OpenHands coding runs produced audit records and code commits on the permitted branch,
that the file-based supervisor workflow itself remains read-only (`contents: read`), and
that Phase 2 entry criteria are recorded per run in the audit trail. No behaviour change,
no workflow permission change.

### Run 12 (P2) — Panel-readable governance projection (N48)

Add a versioned, allowlisted `governance` section (using
`bitpin/forecast_governance.compare_windows`/`promotion_gate` output only) to the research
snapshot and one read-only panel row; fail closed on missing/stale/insufficient sections;
no activation control and no promotion switch.

### Run 13 (P2) — Operator runbook truth pass (N47)

Add a short branch-scope note to `README.md` and `README_FA.md`: live entrypoints are
disabled on this branch (`LIVE_ORDER_EXECUTION_ENABLED = False`, `cmd_live` /
`cmd_confirm_live` refuse), and the documented live workflow belongs to the upstream
product, not to this branch's scope.

### Run 11 (P1, design decision required first) — Bridge research output to paper fills (G3/N45)

Choose a versioned, allowlisted order-book capture format (or a paired recording) and feed
a recorded shortlist plus explicit paper intents into `bitpin/paper_fill_simulation.py`
through deterministic offline files, preserving every existing refusal. Not startable
until the capture format and its provenance fields are defined in a doc and reviewed.

### Blocked — not schedulable by an agent

- G4/G6/G7: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost.
- G10: the historical 40-item list must come from owner records.
- N49 rollback/post-mortem: needs an owner-defined version namespace and retention policy.
- Promotion criteria: owner policy decision, not agent-inventable.
- Scheduling (N24): a 12-hour cadence still requires an owner-authorized automation, or a
  `schedule:` entry present on the default branch; scheduled entries on this feature
  branch are inert for the coding agent. Runs must not overlap (the research workflow's
  `concurrency` group already serializes research cycles).

## 6. Non-claims

- This pass changed documentation only. No capability moves to Done and Run 10 is not
  started.
- 3072 green tests show that the tested paths behave as their tests assert. They do not
  show that any candidate is paper-eligible, that weights are well chosen, that forecast
  governance has predictive value, that simulated fills are realistic, or that live
  trading would be safe.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer or paid service was used or contacted.
