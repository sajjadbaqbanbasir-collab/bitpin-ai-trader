# OpenHands read-only audit and prioritized plan — 2026-12-30 (fifth pass)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch `feature/memecoin-intelligence-paper-first`, at PR #1 head
`ad88884f05814f564eb7d1fc79a1bb52d67f72f0`. No source or test file was changed by this
pass; the only file added is this audit record. No exchange credential, authenticated
endpoint, live order path, deposit, withdrawal, transfer, or paid service was used or
contacted.

This pass is the first audit performed **after** Run 9b landed. It verifies that the
Run 9b commit (`ad88884`) actually satisfies the acceptance criteria the fourth pass set
for it, records the verified CI and local test state at that head, re-checks that no
capability regressed, and re-scopes the next bounded capability. It does not mark any
product capability Done and does not start the next implementation run.

## 1. Verified safety invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `ad88884f05814f564eb7d1fc79a1bb52d67f72f0` | — |
| Remote feature tip equals local HEAD | `git ls-remote origin refs/heads/feature/memecoin-intelligence-paper-first` → `ad88884…` | PASS |
| PR #1 is open | `GET /repos/.../pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 is not merged | `merged=false` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=ad88884…` = `git rev-parse HEAD` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`, unchanged; `main` never checked out for writing | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| Live order lock present | `bitpin/api.py:65` `LIVE_ORDER_EXECUTION_ENABLED = False`; enforced at `api.py:575` (order POST/DELETE) and `api.py:753` | PASS |
| Live CLI entrypoints disabled | `scripts/run_bot.py:970` `cmd_live` and `:1068` `cmd_confirm_live` call `die(...)` on their first line | PASS |

PR #1 metadata observed at this head: `mergeable=true`, `mergeable_state=clean`,
803 commits, 156 changed files, +27697/−106.

## 2. Test evidence at `ad88884`

Local, this sandbox, Python 3.13.15, two independent executions of the same suite:

```
python -m unittest discover -s tests    # first execution
Ran 3072 tests in 132.063s
OK (skipped=21)
EXIT=0

python -m unittest discover -s tests    # second execution, independent fixture dirs
Ran 3072 tests in 132.756s
OK (skipped=21)
EXIT=0
```

- 3072 unique tests; 6144 local executions across the two runs;
  6102 passed, 42 skipped, 0 failed, 0 errors.
- No skip is counted as a pass. The unique-test count grew from 3057 (fourth pass) to
  3072 (+15), matching the 13 CLI tests plus 2 module tests added by Run 9b.

CI on head `ad88884` — all six checks success (via
`/commits/ad88884…/check-runs` and `/actions/runs?head_sha=ad88884…`):

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52697147351/job/163087574727 |
| `unittest (3.12)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52697147351/job/163087575188 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52697147358/job/163087575264 |
| `CodeQL` PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163088292468 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52697147382/job/163087575288 |
| `Public market and RSS research` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52697142187/job/163087558257 |

CI matrix executions: 6144 (6102 passed, 42 skipped, 0 failed). Local and CI counts agree.

## 3. Run 9b verification against the fourth-pass acceptance criteria

The fourth pass set seven acceptance items for Run 9b. Each was re-checked against the
current code at `ad88884`, not trusted from the commit message:

| Run 9b acceptance item | Evidence at `ad88884` | Result |
|---|---|---|
| 1. Add `--governance-journal/-earlier-at/-later-at`; required together; mutually exclusive with `--journal`, `--evaluate-journal`, `--save`, `--execution-notional` | `scripts/memecoin_research.py:915-970` parser + validation; `:1003` dispatch | PASS |
| 2. Emit `governance` block with `schema_version: 1`, `execution_mode=paper_only`, `order_authorized=false`, `compare_windows`, `promotion_gate`, `meaning` | `scripts/memecoin_research.py:817`; `bitpin/forecast_governance.py:75-86` | PASS |
| 2b. Corrupt/unreadable journal refused with exit 4; absent file has one documented status | `journal_corrupt`/`journal_unreadable` → exit 4; absent file → `journal_missing` exit 4; existing-empty → `insufficient_sample` exit 0 (`memecoin_research.py:766-809`); tests `test_forecast_governance_cli.py:139-175` | PASS (N52 resolved by decision) |
| 3. Without the new flags the payload stays byte-identical | no change to non-governance code path; only additive parser/dispatch branch | PASS |
| 4. State the delta rule explicitly (needs `descriptive_evidence_only` on both windows) in docstring, CLI usage, docs | `bitpin/forecast_governance.py:48-56`; `docs/FORECAST_GOVERNANCE_FA.md`; CLI usage block | PASS (closes N43) |
| 5. Tests: compared, insufficient_sample, unreadable, corrupt, chosen absent case, one mutual-exclusion per conflicting option, and no-eligibility-mutation | 13 tests in `tests/test_forecast_governance_cli.py`, including `test_governance_cannot_alter_screening_or_eligibility_outputs` (:114) and `test_governance_rejects_each_conflicting_option` (:194) | PASS |
| 6. Add `forecast_governance.py` to research workflow `push.paths`; confirm a research run on the new head | `.github/workflows/memecoin-research-manual.yml:24`; `Public market and RSS research` run `52697142187` success | PASS (closes N44) |
| 7. Refresh the PR #1 validation block with observed head/counts/links | PR #1 body top block cites `ad88884`, 3072 tests, live check links | PASS (closes N46) |

Additional closures confirmed in code: **N51** (`SCHEMA_VERSION = 1` returned by both
`compare_windows` and `promotion_gate`).

## 4. Capability status against the roadmap (unchanged except governance reachability)

| Roadmap section | State at `ad88884` | Note |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | `create_public_market_client()` passes no credential arguments |
| B. Discovery ingestion | Partial | RSS-only headlines; no free auditable asset→network→contract mapping (G4/G6/G7 blocked) |
| C. Token and market risk gate | Fail-closed by construction | `contract_risk_unknown` default; unchanged |
| D. Market integrity | Implemented | `bitpin/market_integrity.py` freshness/coverage labels only |
| E. Opportunity scoring | Ranking only; weights still unversioned | `bitpin/candle_analysis.py:323` inline `weighting` **N33 open** |
| F. Research / backtest / paper | Pieces exist, not connected end to end | `paper_fill_simulation` still requires `bid_levels`/`ask_levels` (G3/N45) |
| G. Independent risk governor | Paper CLI `Runner` only, by design | `bitpin/paper_first.py` unchanged |
| H. Learning and governance | Delta rule fixed, tested, and now **reachable from the research CLI** | Run 9b closed the reachability gap; N53 doc drift remains |
| I. Global news intelligence | Research path only | unchanged |

## 5. Open findings carried forward (not closed by Run 9b)

- **N33 (P1)** — `bitpin/candle_analysis.py:323` emits `technical_opportunity.weighting`
  as an inline literal `{"1m": 1, "5m": 2, "15m": 3}` with no stable version identifier.
  A consumer cannot tell which weight set produced a stored score. Confirmed: `weighting`
  appears only here on the non-test path, and only `technical_opportunity` lacks a schema
  or weight-set id while adjacent evidence shapes carry `schema_version`.
- **N47 (P2)** — `README.md` / `README_FA.md` still describe a live workflow this branch
  disables.
- **N48 (P2)** — `bitpin/research_snapshot.py` emits no panel-readable `governance`/drift
  section even though `compare_windows` now exists.
- **N49 (blocked)** — no strategy/model version rollback or post-mortem artifact; needs an
  owner-defined version namespace and retention policy.
- **N53 (P2)** — `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still asserts no coding agent
  is connected, contradicting the OpenHands audit/code commits on this branch.
- **G3/N45 (P1, design decision first)** — no current artifact carries order-book depth to
  feed `paper_fill_simulation`; needs a versioned, allowlisted book capture choice.

## 6. Prioritized plan with acceptance criteria (next runs)

Every implementation run keeps `execution_mode="paper_only"` and `order_authorized=False`,
imports no broker/runner/wallet/notification/order/model module on the research path, adds
focused tests, runs the full suite, inspects the diff, and stops on a failed invariant.

#### Run 10 (P1, next) — Versioned scoring-weight schema (N33)

1. Add a stable weight-set identifier (e.g. `weight_set_id` / `weight_schema_version`) to
   the `technical_opportunity` block in `bitpin/candle_analysis.py`, derived from the same
   weight map so the id and values cannot drift.
2. Do **not** change any computed value. `score`, `weighting`, `weighted_trend_total`,
   `available_trend_weight` and `trend_components` must stay byte-identical for equal input.
3. Tests in `tests/test_candle_analysis.py`: pin the id and the exact weight map together;
   assert byte-compatibility of every computed field before/after; assert the id is stable
   and changes if (and only if) the weights change.
4. Confirm no consumer of `technical_opportunity` breaks; run the full suite and research
   isolation tests.

#### Run 9c (P2) — Align the engine-status document with observed provenance (N53)

Document only: state that OpenHands runs produced audit records and code changes on the
permitted branch, that the file-based supervisor remains read-only, and that Phase 2 entry
criteria are recorded per run in the audit trail. No behaviour change.

#### Run 12 (P2) — Panel-readable governance projection (N48)

Add a versioned, allowlisted governance/drift section to the research snapshot and a
read-only panel row; fail closed on missing/stale sections; no activation control.

#### Run 13 (P2) — Operator runbook truth pass (N47)

Add a short branch-scope note to `README.md` and `README_FA.md` that live entrypoints are
disabled on this branch.

#### Run 11 (P1, design decision required first) — Bridge research output to paper fill simulation (G3)

Choose a versioned allowlisted book capture or a separate paired recording, then feed a
recorded shortlist plus explicit paper intents into `bitpin/paper_fill_simulation.py`
through deterministic offline files, preserving every existing refusal.

#### Blocked — not schedulable by an agent

- G4/G6/G7: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost.
- G10: the historical 40-item list must come from owner records.
- N49 rollback/post-mortem: needs an owner-defined version namespace and retention policy.
- Promotion criteria: owner policy decision, not agent-inventable.
- Scheduling (N24): the 12-hour coding cadence still needs an owner-authorized automation
  or a default-branch copy of a workflow; this branch's `schedule:` entries are inert for
  the coding agent.

## 7. Non-claims

- This pass changed documentation only; no capability moves to Done and Run 10 is not
  started.
- 3072 green tests show that the tested paths behave as their tests assert. They do not
  show that any candidate is paper-eligible, that forecast governance has predictive
  value, that simulated fills are realistic, or that live trading would be safe.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer or paid service was used or contacted. Public read-only data only.
