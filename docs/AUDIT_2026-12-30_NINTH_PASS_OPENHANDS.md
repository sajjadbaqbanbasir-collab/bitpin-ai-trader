# OpenHands read-only audit and prioritized plan — 2026-12-30 (ninth pass)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch `feature/memecoin-intelligence-paper-first`, at PR #1 head
`7cfc1f80601e09d650e34767e37eb2f930ecfce0`. No source or test file was changed by this
pass; the only file added is this audit record. No exchange credential, authenticated
endpoint, live order path, deposit, withdrawal, transfer, or paid service was used or
contacted. Public read-only data only.

Every invariant and every finding below was re-derived in this session from the working
tree and the GitHub API. No prior audit statement was accepted without a fresh check.

## 1. Verified safety invariants

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `7cfc1f80601e09d650e34767e37eb2f930ecfce0` | — |
| PR #1 is open | `GET /repos/.../pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 is not merged | `merged=false` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `headRefOid=7cfc1f8…` = `git rev-parse HEAD` | PASS |
| PR #1 `mergeable_state` | `clean` | PASS |
| `main` untouched | `git rev-parse origin/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` (unchanged since the eighth pass); `main` never checked out for writing | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| Live execution disabled | `bitpin/api.py:65` `LIVE_ORDER_EXECUTION_ENABLED = False`, refused at `:575`, `:753`, `:773` | PASS |
| Research path cannot import execution modules | `tests/test_research_isolation.py` AST allowlist + subprocess `sys.modules` assertion | PASS |
| No real secret in the branch diff | `git diff origin/main..HEAD` scanned for key/token/password patterns: only code identifiers, credential-name allowlists, documentation prose, and synthetic fixtures | PASS |
| No orphaned module | every `bitpin/*.py` except `__init__.py` is referenced by at least one test file | PASS |

PR #1 metadata observed at this head: 808 commits, 160 changed files, `+28607/-106`,
Draft, open, `mergeable_state=clean`.

## 2. Test evidence at `7cfc1f8`

Local, this sandbox, Python 3.13.15. Two independent full runs were executed:

```
python3 -m unittest discover -s tests            →  Ran 3078 tests in 133.966s  OK (skipped=21)
python3 -m unittest discover -s tests -v         →  Ran 3078 tests in 132.820s  OK (skipped=21)
```

- 3078 unique test cases per run; 3057 passed, 21 skipped, 0 failed, 0 errors, exit 0.
- Total executions across both local runs: 6156.
- All 21 skips were enumerated from the verbose log and grouped by reason. Every group is
  deliberate, branch- or platform-scoped, and none masks a failure:
  - 6 × `Legacy live confirmation behavior is disabled in this paper-first branch`
  - 3 × `Live confirmation is intentionally unavailable in this paper-first branch`
  - 2 × `Legacy live-order integration is intentionally disabled in this paper-first branch`
  - 8 × `Linux root-only transaction integration`
  - 1 × `Windows junction regression`
  - 1 × `research/ is not copied to the server (deploy/lib.sh stage_code)`

CI on head `7cfc1f8` — every workflow that this head's path filters select ran and passed:

| Workflow | Result | Link |
|---|---|---|
| `Python tests` (`unittest (3.11)`) | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52728190101/job/163190720541 |
| `Python tests` (`unittest (3.12)`) | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52728190101/job/163190719918 |
| `CodeQL security analysis` / `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52728190119/job/163190719914 |
| `CodeQL security analysis` / PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163191626188 |
| `Free security scans` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52728190124/job/163190719800 |

`Bitpin memecoin research (manual, read-only)` did not run on `7cfc1f8` because that commit
touched only documentation, which is outside its `push` path filter
(`.github/workflows/memecoin-research-manual.yml:7-29`). The most recent research run is
green at the previous code head `5289cfd`:
https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52724359326.
Because `bitpin/research_snapshot.py` **is** inside that filter, the next code run will
produce its own green research evidence.

## 3. Findings re-verified against the code in this session

| Finding | Code evidence at `7cfc1f8` | State |
|---|---|---|
| **N33 (P1)** unversioned scoring weights | `bitpin/candle_analysis.py:22` immutable `_TREND_WEIGHTS` via `MappingProxyType`, `:23` `WEIGHT_SCHEMA_VERSION = 1`, `:26-31` `_weight_set_id()` sha256 slug over key order and values, `:33` `TREND_WEIGHT_SET_ID`, emitted at `:342-343`. Six dedicated tests confirmed by running them: `test_trend_weights_constant_is_single_immutable_definition`, `test_weight_set_fields_are_consistent_with_module_constant`, `test_weight_set_id_changes_when_map_is_mutated`, `test_weight_set_id_is_stable_across_calls_and_fixtures`, `test_only_weight_version_keys_are_added`, `test_weight_schema_does_not_change_order_authorized_semantics` (`tests/test_candle_analysis.py`, 20 tests in that module, all pass). | **CLOSED** |
| **N47 (P2)** README documents a live workflow this branch disables | `README.md:188,219,242,278,301` still document `confirm-live` / `I ACCEPT THE RISK`; `grep -n "LIVE_ORDER_EXECUTION_ENABLED" README.md` → no match, so no branch-scope note exists. | OPEN |
| **N48 (P2)** snapshot has no governance/drift projection | `grep -n "governance\|drift" bitpin/research_snapshot.py` → no match. `forecast_governance` exists and is tested, but nothing projects it into the snapshot or panel. | OPEN |
| **N53 (P2)** engine-status doc contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while this branch carries nine OpenHands audit records and code commits. | OPEN |
| **G3/N45 (P1)** no book depth reaches paper fills | `bitpin/paper_fill_simulation.py:277-302` `_queue_view` returns `None, "<side> is not a level list"` unless the snapshot carries both `ask_levels` and `bid_levels`; no research artifact emits level lists. The refusal is correct; the missing input is the product gap. | OPEN — design decision |
| **Row 10** market regime is not wired into research | `grep -n "regime" bitpin/memecoin_research.py` → no match; `bitpin/market_regime.py` exists and is covered by `tests/test_market_regime.py`. Deferred by roadmap wording, not by accident. | OPEN, deliberately deferred |
| **Row 12** weight identity is dropped by the snapshot allowlist | `bitpin/research_snapshot.py:22` `SCHEMA_VERSION = 1`; `_screened_candidate` (`:343-356`) allowlists `technical_score` and `data_coverage_pct` from `technical_analysis.technical_opportunity` but never `weight_set_id` / `weight_schema_version`. | OPEN — next run (Run 10b) |

### Re-confirmed enablers and constraints for the next change

- The weighted identity is present in the research payload per row: `bitpin/memecoin_research.py:463`
  assigns the full `candle_analysis` output to `row["technical_analysis"]`, and
  `technical_opportunity` inside it now carries `weight_set_id` and `weight_schema_version`.
  The snapshot therefore has a real input to project; nothing has to be invented.
- No test compares a whole candidate dict or asserts a candidate key set
  (`grep -n "set(\|sorted(" tests/test_research_snapshot.py tests/test_panel_research.py`
  returns only `credential_keys_in(snapshot) == set()` and two unrelated `sources` key sets),
  so an additive allowlist key cannot silently pass a stale pin.
- Snapshot version is asserted symbolically in the snapshot tests
  (`tests/test_research_snapshot.py:186,433,503` use `SCHEMA_VERSION`, not a literal `1`).
- The panel writes research fixtures with a literal `'schema_version': 1`
  (`tests/test_panel_research.py:87,115,399`). Acceptance of a new version therefore has to
  be a *supported set*, not a replacement, or those existing artifacts would flip to
  `invalid`. The panel's research gate is the single exact-equality comparison at
  `bitpin/panel_research.py:347` (`:47` is the separate portfolio-replay artifact and must
  not be touched).
- `bitpin/research_snapshot.py` is inside the research workflow's `push` filter, so the next
  code commit produces its own research CI run as independent evidence.

## 4. New findings from this pass

| ID | Severity | Finding | Evidence |
|---|---|---|---|
| **N54** | P2 | The paper shortlist score has no weight provenance either. `bitpin/memecoin_research.py:90-124` `_build_paper_candidate_shortlist` copies `technical_score` and `data_coverage_pct` from `technical_opportunity` but not the weight identity, and `bitpin/research_snapshot.py:373-383` `_shortlist_row` allowlists only the same two numbers. Publishing the identity only on `screened_candidates` would leave the shortlist — the artifact an operator reads first — still unexplained. | `memecoin_research.py:90-124`, `research_snapshot.py:373-383` |
| **N55** | P3 | Every row in one report shares the module-level constant, so a per-candidate copy of the identity duplicates the same string up to `MAX_SCREENED_CANDIDATES` (200) times and creates a divergence surface. A single report-level block, validated to be identical across rows and refused/clamped when rows disagree, is both cheaper and strictly stronger evidence. | `research_snapshot.py:22-33`, `candle_analysis.py:33` |
| **N56** | P3 | The panel candidate table (`bitpin/panel_research.py:648-660`) renders symbol, screening status, score, rank and rejection reasons only; `technical_score` is rendered on the shortlist table (`:637-645`). Whichever artifact carries the identity must also be rendered once per section, or the publication reaches the file but never the operator. | `panel_research.py:637-660` |

## 5. Capability status against the roadmap

| Roadmap section | State at `7cfc1f8` | Note |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | the public client takes no credential arguments |
| B. Discovery ingestion | Partial | RSS headlines only; asset→network→contract mapping still blocked (G4/G6/G7) |
| C. Token and market risk gate | Fail-closed by construction | `contract_risk_unknown` remains the default outcome |
| D. Market integrity | Implemented | freshness/coverage labels only, no wash-trade verdict |
| E. Opportunity scoring | Weights versioned and emitted per row | publication into snapshot/panel missing (Run 10b, N54/N55/N56) |
| F. Research / backtest / paper | Pieces exist, not connected end to end | `paper_fill_simulation` needs book depth (G3/N45) |
| G. Independent risk governor | Paper CLI `Runner` only, by design | unchanged |
| H. Learning and governance | Delta rule reachable from the research CLI; not visible in the panel | N48 open, N49 blocked |
| I. Global news intelligence | Research path only | unchanged |

## 6. Prioritized plan with acceptance criteria

Every implementation run keeps `execution_mode="paper_only"` and `order_authorized=False`,
imports no broker/runner/wallet/notification/order/model module on the research path, adds
focused tests, runs the full suite, inspects the diff, and stops on a failed invariant.

### Run 10b (P1, next) — Publish the weight-set identity, report-level, into snapshot and panel

Traceability: roadmap section E ("وزن‌ها نسخه‌بندی شوند") and matrix row 12
("امتیاز قابل توضیح با وزن‌ها"). Run 10 created the identity; this run makes it observable
end to end, which is the part of row 12 still missing.

1. `bitpin/research_snapshot.py`: add a single report-level `technical_scoring` object built
   from the `technical_analysis.technical_opportunity` blocks of the projected rows:
   `weight_set_id` (validated against `_IDENTIFIER`), `weight_schema_version`
   (`_optional_int`), and a boolean `consistent` that is `True` only when every row that
   carries the pair agrees. Missing or malformed input yields `None`; disagreeing rows yield
   `weight_set_id=None, consistent=False`. Never invent a default, never raise, never drop
   the snapshot for this reason alone.
2. Keep the per-candidate identity out of `_screened_candidate` (N55): one copy per report.
3. Cover the shortlist too (N54): the same block is computed over the rows that reach
   `screened_candidates` and `shortlist`, so both rendered tables are explained by one id.
4. Bump `SCHEMA_VERSION` to `2` and export `SUPPORTED_SCHEMA_VERSIONS = frozenset({1, 2})`.
5. `bitpin/panel_research.py`: accept any version in `SUPPORTED_SCHEMA_VERSIONS` at `:347`
   (leave the portfolio-replay gate at `:47` alone) and render the block once per snapshot
   section with a bilingual header (N56). A version-1 artifact stays `accepted` and simply
   shows no identity.
6. Also stop `bitpin/memecoin_research.py` from dropping the pair: `_build_paper_candidate_shortlist`
   must copy `weight_set_id` and `weight_schema_version` into each shortlist row so the
   report payload itself is self-describing before any snapshot is built.
7. Tests:
   - `tests/test_research_snapshot.py`: the block appears with the module constant's values
     when rows carry them; `None`/`consistent=False` when rows disagree; `None` when absent;
     a credential-shaped or over-long id is dropped rather than passed through;
     `SCHEMA_VERSION == 2`, `1 in SUPPORTED_SCHEMA_VERSIONS`; rendered bytes stay
     deterministic; `order_authorized` stays `False`.
   - `tests/test_panel_research.py`: a version-2 snapshot renders the identity; a version-1
     snapshot without it stays `accepted` with no identity row; an unsupported version
     (e.g. `3`) stays `invalid`; a malformed id is not rendered.
   - `tests/test_memecoin_research.py`: shortlist rows carry the pair and the report payload
     still asserts `order_authorized is False`.
8. No computed value changes: `score`, `weighting`, `data_coverage_pct`, `confidence_pct`,
   `weighted_trend_total`, `available_trend_weight`, `intraday_direction`,
   `research_priority_rank` are untouched.
9. `tests/test_candle_analysis.py` must pass unmodified. If it must change, stop and
   re-scope instead of weakening it.
10. Run the full suite; confirm a green `Public market and RSS research` run on the new head.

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

### Run 11 (P1, design decision required first) — Bridge research output to paper fills (G3/N45)

Choose a versioned, allowlist-only order-book capture format (or a paired recording) and
feed a recorded shortlist plus explicit paper intents into `bitpin/paper_fill_simulation.py`
through deterministic offline files, preserving every existing refusal. Not startable until
the capture format and its provenance fields are defined and reviewed.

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
