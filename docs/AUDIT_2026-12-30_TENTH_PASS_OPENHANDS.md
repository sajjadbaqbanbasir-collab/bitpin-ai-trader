# OpenHands read-only audit and prioritized plan — 2026-12-30 (tenth pass)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch `feature/memecoin-intelligence-paper-first`, at PR #1 head
`7721ce6895b6200f2750023f4a80c25586d5020a`. No source or test file was changed by this
pass; the only file added is this audit record. No exchange credential, authenticated
endpoint, live order path, deposit, withdrawal, transfer, or paid service was used or
contacted. Public read-only data only.

Every invariant and finding below was re-derived in this session from the working tree,
the local test run, and the GitHub API. No prior audit statement was accepted without a
fresh check.

## 1. Verified safety invariants

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `7721ce6895b6200f2750023f4a80c25586d5020a` | — |
| PR #1 is open | `GET /repos/.../pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 is not merged | `merged=false` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=7721ce6…` = `git rev-parse HEAD` | PASS |
| PR #1 `mergeable_state` | `clean` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`; `main` never checked out for writing | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| Live execution disabled | `bitpin/api.py:65` `LIVE_ORDER_EXECUTION_ENABLED = False`, refused at `:575`, `:753`, `:773` | PASS |
| Research path cannot import execution modules | `tests/test_research_isolation.py` AST allowlist + subprocess `sys.modules` assertion | PASS |
| No real secret in the branch diff | `git diff origin/main..HEAD` scanned for key/token/password assignments: every hit is a synthetic fixture, decoy value, or `gitleaks:allow` test constant | PASS |
| No orphaned module | 86 modules under `bitpin/`; all referenced by at least one test file | PASS |

PR #1 metadata observed at this head: 161 changed files, `+28833/-106`, Draft, open,
`mergeable_state=clean`.

## 2. Test evidence at `7721ce6`

Local, this sandbox, Python 3.13.15:

```
python3 -m unittest discover -s tests -v   →  Ran 3078 tests in 133.470s  OK (skipped=21)
```

- 3078 unique test cases; 3057 passed, 21 skipped, 0 failed, 0 errors, exit 0.
- Total executions this session: 3078 (one full run).
- All 21 skips, grouped by reason, are deliberate and branch- or platform-scoped; none
  masks a failure:
  - 8 × `Linux root-only transaction integration`
  - 6 × `Legacy live confirmation behavior is disabled in this paper-first branch`
  - 3 × `Live confirmation is intentionally unavailable in this paper-first branch`
  - 2 × `Legacy live-order integration is intentionally disabled in this paper-first branch`
  - 1 × `research/ is not copied to the server (deploy/lib.sh stage_code): update.sh runs the tests there`
  - 1 × `Windows junction regression`

Focused module runs re-executed this session:

| Module | Tests | Result |
|---|---|---|
| `tests/test_research_snapshot.py` | 30 | OK |
| `tests/test_panel_research.py` | 39 | OK |
| `tests/test_memecoin_research.py` | 42 | OK |

CI on head `7721ce6` — every workflow selected by this head's path filters passed:

| Workflow | Result | Link |
|---|---|---|
| `Python tests` (`unittest (3.11)`) | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52737520087/job/163222251239 |
| `Python tests` (`unittest (3.12)`) | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52737520087/job/163222250780 |
| `CodeQL security analysis` / `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52737520313/job/163222251722 |
| `Free security scans` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52737520057/job/163222251184 |

`Bitpin memecoin research (manual, read-only)` did not run on `7721ce6` because that commit
touched documentation only, which is outside its `push` path filter
(`.github/workflows/memecoin-research-manual.yml:7-29`). The most recent research run is
green at code head `5289cfd`:
https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52724359326.
`bitpin/research_snapshot.py` and `bitpin/memecoin_*.py` are inside that filter, so the next
code commit produces its own green research evidence.

## 3. Findings re-verified against the code in this session

| Finding | Code evidence at `7721ce6` | State |
|---|---|---|
| **N33 (P1)** unversioned scoring weights | `bitpin/candle_analysis.py:22` immutable `_TREND_WEIGHTS` via `MappingProxyType`, `:23` `WEIGHT_SCHEMA_VERSION = 1`, `:26-31` `_weight_set_id()` sha256 slug over key order and values, `:33` `TREND_WEIGHT_SET_ID`, emitted at `:342-343` | **CLOSED** |
| **N47 (P2)** README documents a live workflow this branch disables | `README.md:188,219,242,278,301` still document `confirm-live` / `I ACCEPT THE RISK`; no branch-scope note | OPEN |
| **N48 (P2)** snapshot has no governance/drift projection | `grep -n "governance\|drift" bitpin/research_snapshot.py` → no match; `forecast_governance` exists and is tested, but nothing projects it into the snapshot or panel | OPEN |
| **N53 (P2)** engine-status doc contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still states "No verified, free-to-run coding agent runtime is currently connected…" | OPEN |
| **G3/N45 (P1)** no book depth reaches paper fills | `bitpin/paper_fill_simulation.py:277-302` `_queue_view` returns `None, "<side> is not a level list"` unless the snapshot carries both `ask_levels` and `bid_levels`; no research *report* carries level lists (see N58) | OPEN — design decision |
| **Row 10** market regime is not wired into research | `grep -n "regime" bitpin/memecoin_research.py` → no match; `bitpin/market_regime.py` exists and is covered by `tests/test_market_regime.py` | OPEN, deliberately deferred |
| **Row 12 / N54 / N55 / N56** weight identity never reaches the snapshot, shortlist, or panel | `research_snapshot.py:22` `SCHEMA_VERSION = 1`; `_screened_candidate` return allowlist (`:341-358`) includes `technical_score`/`data_coverage_pct` but not the pair; `_shortlist_row` return allowlist (`:377-385`) likewise; `memecoin_research.py:90-124` drops the pair from shortlist rows; panel candidate table (`:648-660`) renders no score, shortlist table (`:637-645`) renders score only | OPEN — next run (Run 10b) |

### Re-confirmed enablers and constraints for the next change

- `bitpin/memecoin_research.py:463` assigns the whole `candle_analysis` output to
  `row["technical_analysis"]`, and `technical_opportunity` already carries
  `weight_set_id` and `weight_schema_version`. The snapshot has a real input to project.
- No test compares a whole candidate dict or asserts a candidate key set, so an additive
  report-level block cannot silently pass a stale pin.
- `tests/test_research_snapshot.py:186,433,503` assert the version symbolically
  (`SCHEMA_VERSION`), not as the literal `1`.
- `tests/test_panel_research.py:397-416` writes research fixtures with a literal
  `'schema_version': 1`, so a version bump must be a *supported set*, not a replacement.
  The panel gate is the single exact-equality comparison at `bitpin/panel_research.py:347`;
  `:47` is the separate portfolio-replay artifact and must not be touched.
- `bitpin/panel_research.py:18` imports `SCHEMA_VERSION as RESEARCH_SNAPSHOT_SCHEMA_VERSION`;
  that is the only production consumer of the research snapshot version
  (`grep -rn` over `bitpin/`, `scripts/`, `deploy/`).

## 4. New findings from this pass

| ID | Severity | Finding | Evidence |
|---|---|---|---|
| **N57** | P3 | The weight identity can only be projected as **producer-reported** evidence, not independently recomputed. `tests/test_research_isolation.py:35-51` pins `research_snapshot` to an empty intra-package import set, so importing `candle_analysis` to re-derive `TREND_WEIGHT_SET_ID` would require widening the isolation allowlist. Recomputing against the current constant would also mislabel a legitimate older weight set as inconsistent. The snapshot must therefore validate shape and cross-row agreement only, and the panel and docs must label the id as reported by the producer. | `tests/test_research_isolation.py:35-51`, `bitpin/candle_analysis.py:26-33` |
| **N58** | P2 | The order-book levels G3/N45 needs are already collected and already used in the research path; they are dropped at the report boundary by an explicit denylist. `bitpin/memecoin_market_data.py:359-360` emits `bid_levels`/`ask_levels`; `bitpin/memecoin_research.py:430-431` feeds them to `analyze_market_integrity` and `:439-443` to `simulate_round_trip`; `:445-447` removes `recent_trades`, `bid_levels`, `ask_levels`, `candles_by_timeframe` from `public_snapshot`. The Run 11 bridge should add a separate, bounded, versioned capture artifact rather than re-adding levels to the research report (which would enlarge the report and change its allowlist semantics). | `memecoin_market_data.py:359-360`, `memecoin_research.py:439-447` |
| **N59** | P2 | The panel's invalid-state operator text hard-codes the accepted version: "Only schema_version 1, … is accepted" (`bitpin/panel_research.py:607`, bilingual). Bumping the snapshot version with a supported set would leave this guidance false. The message must be derived from `SUPPORTED_SCHEMA_VERSIONS`. | `panel_research.py:605-607` |
| **N60** | P2 | Two snapshot blocks are projected, tested, and never rendered: `news` (status, headline/source/feed counts, per-feed rows) and `execution_cost_floor` (per-candidate feasibility status and round-trip cost bps). `grep -n "snapshot.get('news')\|execution_cost_floor" bitpin/panel_research.py` → no match. Published evidence is invisible to the operator, the same class of gap as N56. | `research_snapshot.py:286-308,431-483`; `tests/test_research_snapshot.py:212`; `panel_research.py:613-660` |

## 5. Capability status against the roadmap

| Roadmap section | State at `7721ce6` | Note |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | the public client takes no credential arguments |
| B. Discovery ingestion | Partial | RSS headlines only; asset→network→contract mapping still blocked (G4/G6/G7) |
| C. Token and market risk gate | Fail-closed by construction | `contract_risk_unknown` remains the default outcome |
| D. Market integrity | Implemented | freshness/coverage labels only, no wash-trade verdict |
| E. Opportunity scoring | Weights versioned and emitted per row | publication into snapshot/panel missing (Run 10b, N54/N55/N56/N57/N59) |
| F. Research / backtest / paper | Pieces exist, not connected end to end | `paper_fill_simulation` needs book depth (G3/N45, refined by N58) |
| G. Independent risk governor | Paper CLI `Runner` only, by design | unchanged |
| H. Learning and governance | Delta rule reachable from the research CLI; not visible in the panel | N48 open, N49 blocked |
| I. Global news intelligence | Research path only | snapshot block exists but is unrendered (N60) |

## 6. Prioritized plan with acceptance criteria

Every implementation run keeps `execution_mode="paper_only"` and `order_authorized=False`,
imports no broker/runner/wallet/notification/order/model module on the research path, adds
focused tests, runs the full suite, inspects the diff, and stops on a failed invariant.

### Run 10b (P1, next) — Publish the weight-set identity, report-level, into snapshot and panel

Traceability: roadmap section E ("وزن‌ها نسخه‌بندی شوند") and matrix row 12
("امتیاز قابل توضیح با وزن‌ها"). Run 10 created the identity; this run makes it observable
end to end.

1. `bitpin/research_snapshot.py`: add one report-level `technical_scoring` object built from
   the `technical_analysis.technical_opportunity` blocks of the projected source rows:
   `weight_set_id` (validated with the existing `_IDENTIFIER`, dropped when malformed or
   over-long), `weight_schema_version` (`_optional_int`), and a boolean `consistent` that is
   `True` only when every row carrying the pair agrees. Missing or malformed input yields
   `None`; disagreeing rows yield `weight_set_id=None, consistent=False`. Never invent a
   default, never raise, never drop the snapshot for this reason alone.
2. Keep the per-candidate identity out of `_screened_candidate` (N55): one copy per report.
3. Compute the block over the rows that reach both `screened_candidates` and `shortlist`, so
   one id explains both rendered tables (N54).
4. Bump `SCHEMA_VERSION` to `2` and export `SUPPORTED_SCHEMA_VERSIONS = frozenset({1, 2})`.
5. `bitpin/panel_research.py`: accept any version in `SUPPORTED_SCHEMA_VERSIONS` at `:347`
   (leave the portfolio-replay gate at `:47` alone); derive the invalid-state message from
   the supported set (N59); render the block once per snapshot section with a bilingual
   header that labels the id as reported by the producer (N57). A version-1 artifact stays
   `accepted` and simply shows no identity.
6. `bitpin/memecoin_research.py`: `_build_paper_candidate_shortlist` copies `weight_set_id`
   and `weight_schema_version` from `technical_opportunity` into each shortlist row, so the
   report payload is self-describing before any snapshot is built.
7. Tests:
   - `tests/test_research_snapshot.py`: the block carries the module constant's values when
     rows carry them; `None`/`consistent=False` when rows disagree; `None` when absent; a
     credential-shaped or over-long id is dropped rather than passed through;
     `SCHEMA_VERSION == 2`, `1 in SUPPORTED_SCHEMA_VERSIONS`; rendered bytes stay
     deterministic; `order_authorized` stays `False`.
   - `tests/test_panel_research.py`: a version-2 snapshot renders the identity; a version-1
     snapshot without it stays `accepted` with no identity row; an unsupported version
     (e.g. `3`) stays `invalid`; a malformed id is not rendered; the invalid-state text names
     both supported versions.
   - `tests/test_memecoin_research.py`: shortlist rows carry the pair and the report payload
     still asserts `order_authorized is False`.
8. No computed value changes: `score`, `weighting`, `data_coverage_pct`, `confidence_pct`,
   `weighted_trend_total`, `available_trend_weight`, `intraday_direction`,
   `research_priority_rank` are untouched.
9. `tests/test_candle_analysis.py` and `tests/test_research_isolation.py` must pass
   unmodified. If either must change, stop and re-scope instead of weakening it.
10. Update `docs/MEMECOIN_INTELLIGENCE_ROADMAP_FA.md` section E and matrix row 12 to
    "published report-level and panel-rendered, producer-reported identity".
11. Run the full suite; confirm a green `Bitpin memecoin research` run on the new head.

### Run 10c (P2) — Render the already-published snapshot blocks (N60)

Render `news` (status, headline/source/feed counts, bounded per-feed rows) and
`execution_cost_floor` (configured notional, per-candidate feasibility status and
round-trip cost bps) in `_research_snapshot_section`, with an explicit "not recorded"
state when a block is absent. No snapshot schema change and no new computation; tests cover
present, absent, and malformed input plus the "no order control" caveat.

### Run 12 (P2) — Panel-readable governance projection (N48)

Add a versioned, allowlisted `governance` section built only from
`bitpin/forecast_governance.compare_windows` / `promotion_gate` output, plus one read-only
panel row. Fail closed on missing, stale, or insufficient sections. Governance is reported,
never applied: no activation control and no promotion switch.

### Run 13 (P2) — Operator runbook truth pass (N47)

Add a short branch-scope note to `README.md` and `README_FA.md`: live entrypoints are
disabled on this branch (`LIVE_ORDER_EXECUTION_ENABLED = False`; `cmd_live` /
`cmd_confirm_live` are legacy and unreachable from the research path) and the documented
live workflow belongs to the upstream product, not to this branch's scope. Documentation
only; no behaviour change.

### Run 9c (P2) — Align the engine-status document with observed provenance (N53)

Documentation only: `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` must state that OpenHands coding
runs produced audit records and code commits on the permitted branch, that the file-based
supervisor workflow itself remains read-only (`contents: read`), and that Phase 2 entry
criteria are recorded per run in the audit trail. No workflow permission change.

### Run 11 (P1, design decision required first) — Bridge research output to paper fills (G3/N45, N58)

Define a separate, versioned, allowlist-only order-book capture artifact with provenance
fields (symbol, exchange observation time, local receive time, depth, source status), fed by
the existing read-only adapter output rather than by re-adding levels to the research report.
Then feed a recorded shortlist plus explicit paper intents into
`bitpin/paper_fill_simulation.py` through deterministic offline files, preserving every
existing refusal. Not startable until the capture format and its provenance fields are
defined and reviewed.

### Blocked — not schedulable by an agent

- G4/G6/G7: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost.
- G10: the historical 40-item list must come from owner records.
- N49 rollback/post-mortem: needs an owner-defined version namespace and retention policy.
- Promotion criteria: owner policy decision, not agent-inventable.
- Scheduling (N24): the 12-hour cadence requires an owner-authorized automation. The
  `autonomous-development-supervisor.yml` cron (`17 */12 * * *`) only runs from the default
  branch and is read-only; `memecoin-research-manual.yml` is serialized by its own
  `concurrency` group, so research cycles cannot overlap.

## 7. Non-claims

- This pass changed documentation only. Run 10b is not started.
- 3078 green tests show that the tested paths behave as their tests assert. They do not show
  that any candidate is paper-eligible, that the weights are well chosen, that forecast
  governance has predictive value, that simulated fills are realistic, or that live trading
  would be safe.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted.
