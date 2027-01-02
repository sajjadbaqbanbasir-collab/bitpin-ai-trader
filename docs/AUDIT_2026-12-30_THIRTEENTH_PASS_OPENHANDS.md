# OpenHands read-only audit — 2026-12-30 (thirteenth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `83138ebb86c1b6b27ddc4b790b039beecd8e2087` (previous pass, Run 10c).

Scope: **read-only audit only.** No code, test, config, workflow, or documentation of
existing behaviour was edited by this run. No network request was made to Bitpin or any
other service; no credential, authenticated endpoint, live order path, deposit, withdrawal,
transfer, or paid service was used or contacted. This record and the implementation plan are
the only deliverables.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=83138eb…` = local `git rev-parse HEAD` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db4…` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `Python tests` [52768596694], `Free security scans` [52768596675], `CodeQL` [52768596677] all `success` on `83138eb` | PASS |

Workflow run URLs:
- https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52768596694
- https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52768596675
- https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52768596677

## 2. Capability status re-verified against code

This pass re-checked the code rather than accepting the previous audit's conclusions. Three
P2 findings survive unchanged, and the P1 bridge remains blocked on a design decision.

### Open findings

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N48 (P2)** governance evidence has no panel-readable projection | `grep -rn "governance\|drift" bitpin/research_snapshot.py bitpin/panel_research.py bitpin/panel_i18n.py` → no match. `bitpin/forecast_governance.py:14` `SCHEMA_VERSION = 1`, `:45` `compare_windows`, `:90` `promotion_gate` are reachable only from `scripts/memecoin_research.py:805,810`, which prints text/JSON (`:1009`) and never persists a document. | OPEN |
| **N47 (P2)** user-facing runbooks document a live workflow this branch disables | `README.md:188,219,242,278,301` still document `confirm-live` / `I ACCEPT THE RISK`; no branch-scope note exists. `README_FA.md` likewise unchanged. | OPEN |
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure", while this branch carries thirteen OpenHands audit records and code commits. | OPEN |
| **G3/N45 + N58 (P1)** research output does not reach paper fills | `scripts/paper_fill_sim.py` needs explicit `bid_levels`/`ask_levels`; `bitpin/memecoin_research.py` deliberately strips book levels and the snapshot has no book section. | OPEN, needs design decision first |

### Confirmed implemented (spot-checked, not accepted from prior records)

| Capability | Evidence |
|---|---|
| Versioned research snapshot, schema 1 and 2 | `bitpin/research_snapshot.py:22-23`; atomically written only through `save_research_snapshot` (`:687`) behind a paper-only, `order_authorized is False` contract (`:550-551`). |
| Snapshot publication of news + cost floor | `build_research_snapshot` emits `news` (`:562`) and optional `execution_cost_floor` (`:577`); refusal rules in `_cost_floor` (`:493`). |
| Panel renders published news and cost-floor blocks | `bitpin/panel_research.py:702` `_snapshot_news_block`, `:734` `_snapshot_cost_floor_block`, wired at `:775`. |
| Panel snapshot acceptance is fail-closed | `bitpin/panel_research.py:416-464`: non-paper mode, authorized orders, unsupported schema, unknown status, or staleness all refuse to `invalid`/`stale`. |
| Governance comparison never promotes | `bitpin/forecast_governance.py:90-108` returns `not_promoted` or `insufficient_evidence`; no promotion branch exists. |
| Public read-only market adapter | `bitpin/memecoin_market_data.py` uses only public `markets()`/`tickers()`/`orderbook()`; 24h quote turnover stays `unknown`. |

## 3. Why N48 is the highest-value next capability

N48 is the only remaining P2 finding that adds a *product capability* rather than correcting
documentation. Today the drift/calibration evidence is computed, tested, and printed to a
terminal, then lost. The operator panel — the only surface where research evidence is meant to
be reviewed — cannot see it. That is the last broken link in the "learning and governance"
section of the roadmap before the P1 bridge, which cannot start without an artifact format.

## 4. Design decision required before N48 code

The governance result currently has **no persistence path at all**: `--governance-journal`
explicitly refuses `--save` (`scripts/memecoin_research.py:958`) and the governance run writes
nothing (`:1001-1011`). Two routes exist; the choice must be recorded before implementation.

| Route | Shape | Trade-off |
|---|---|---|
| **A (recommended)** separate versioned governance document + panel section | New `--save-governance PATH` flag writes the governance payload atomically, reusing the existing validator/atomic-writer discipline; the panel gains a `governance` source path and its own allowlist projector | Leaves snapshot schema v1/v2, `build_research_snapshot`, screening, scoring and ranking byte-for-byte unchanged; the governance run stays a no-scan command |
| B embed `governance` into the research snapshot | The screening run would also read the journal and candles to compute governance | Couples the scan to journal/candle availability, changes the snapshot payload contract, and risks making a completed scan fail because governance is unavailable |

Route A keeps the blast radius small and preserves every existing refusal. It must be confirmed
in writing before code is written.

## 5. Prioritized plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P2, next run** | **Run 12 (N48)** — panel-readable, allowlisted governance projection | (1) A paper-only, `order_authorized=false` governance artifact can be persisted atomically and validated on read; unknown schema, non-paper mode, unauthorized orders, malformed or hostile fields are refused and render as explicitly "not recorded", never as zero. (2) The panel renders one read-only row: comparison status/reason, window verdicts and counts, ≤4 bounded metric deltas, and the promotion-gate outcome — with `unavailable` deltas shown as unavailable, never as `0`. (3) No activation, promotion, or order control is added; a projection containing anything but `paper_only`/`order_authorized=false` is dropped. (4) Stale/invalid artifacts render a named status with the existing freshness rule. (5) `build_research_snapshot`, scoring, ranking and all existing snapshot tests are untouched; `tests/test_forecast_governance.py`, `tests/test_forecast_governance_cli.py`, `tests/test_research_snapshot.py` pass unmodified. (6) New focused tests cover present, absent, empty-vs-zero, malformed, hostile, stale and non-paper cases. (7) Full suite green. |
| P2 | **Run 13 (N47)** — branch-scope truth note in `README.md` / `README_FA.md` | States that live entrypoints are disabled/out of scope on this branch and the documented live workflow belongs to upstream; documentation only, no behaviour change. |
| P2 | **Run 9c (N53)** — align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Records that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow itself stays `contents: read`, and that Phase 2 criteria are tracked per run in the audit trail. No workflow permission change. |
| P1, blocked | **Run 11 (G3/N45, N58)** — bridge research output to paper fills | Requires an agreed, versioned, allowlist-only order-book capture artifact with provenance fields, documented before any code. Not startable this run. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable asset→network→contract mapping at zero cost.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace/retention needs an owner policy.
- **Promotion criteria**: an owner policy decision, not agent-inventable.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation; the file-based supervisor workflow's cron is inert off the default branch and read-only by design (see N53).

## 6. Test evidence (local sandbox, Python 3.13)

```
python3 -m unittest discover -s tests
→ Ran 3101 tests in 136.016s  OK (skipped=21)

python3 -m unittest tests.test_forecast_governance tests.test_forecast_governance_cli \
                     tests.test_research_snapshot tests.test_panel_research
→ Ran 118 tests in 0.204s  OK
```

- 3101 unique test cases; 3080 passed, 21 skipped, 0 failed, 0 errors; exit 0.
- Focused baseline for the modules Run 12 will touch: 118 tests, all passing
  (14 + 13 + 40 + 51 definitions, no parameterised duplication observed).
- Total executions this session: two runs (one full suite, one focused baseline).
- The 21 skips are pre-existing and unchanged by this pass; none masks a failure.

## 7. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show that
  the drift metrics are calibrated, that the cost model reflects real fills, that any candidate
  is paper-eligible, or that live trading would be safe.
- No product capability was implemented by this pass. Nothing was marked complete.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted.
- PR #1 remains open and Draft; `main` was not modified.

## 8. Next task

Implement **Run 12 (N48)** on Route A, after recording the design decision in
`docs/MEMECOIN_RESEARCH_SNAPSHOT_FA.md` (or a dedicated governance-artifact doc) within the same
bounded commit. Stop before coding if the route disagreement cannot be resolved from existing
documentation.
