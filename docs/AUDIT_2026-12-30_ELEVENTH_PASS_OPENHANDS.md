# OpenHands audit and implementation record — 2026-12-30 (eleventh pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft). Audit base head:
`611bbb32c0b9f62ad881db4afe2cd45add5bda76` (previous pass, documentation only).

Scope: read-only audit first, then exactly one bounded product capability (Run 10b from the
tenth-pass plan). No exchange credential, authenticated endpoint, live order path, deposit,
withdrawal, transfer, or paid service was used or contacted. Public read-only data only.

## 1. Safety invariants verified before editing

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=611bbb3…` = local `HEAD` at audit start | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db4…`; `main` never checked out for writing | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| Live execution still disabled | `LIVE_ORDER_EXECUTION_ENABLED = False` in `bitpin/api.py`; research path imports no execution module (`tests/test_research_isolation.py`) | PASS |

## 2. Audit finding that scoped this run

The tenth-pass plan (Run 10b) was re-verified against the code rather than accepted:

- `bitpin/candle_analysis.py:22-33` derives `weight_set_id` / `weight_schema_version` from the
  single immutable `_TREND_WEIGHTS` map and emits them in `technical_opportunity`
  (`:336-343`). The identity existed but reached no consumer.
- `bitpin/research_snapshot.py` had `SCHEMA_VERSION = 1` and no projection of the identity, so a
  saved artifact did not say which weights produced `technical_score`.
- `bitpin/memecoin_research.py:90-127` dropped the pair from shortlist rows.
- `bitpin/panel_research.py:347` accepted exactly one version and `:606-607` hard-coded
  "schema_version 1" in the operator message, so a version bump would have made that text false.
- `tests/test_research_isolation.py:50` pins `research_snapshot` to an empty intra-package
  import set, so the snapshot cannot recompute the weight hash. The published id is therefore
  producer-reported evidence, not independent verification.

## 3. Implemented capability (Run 10b)

| File | Change |
|---|---|
| `bitpin/research_snapshot.py` | `SCHEMA_VERSION = 2`, `SUPPORTED_SCHEMA_VERSIONS = {1, 2}`; new report-level `technical_scoring` block (`weight_set_id`, `weight_schema_version`, `consistent`, `reporting_row_count`, `execution_mode`, `order_authorized=false`) built from every candidate's `technical_analysis.technical_opportunity` and every shortlist row. Disagreement yields `None` instead of a guessed id; an over-long or malformed id is refused rather than truncated. |
| `bitpin/memecoin_research.py` | `_build_paper_candidate_shortlist` copies `weight_set_id` and `weight_schema_version` from `technical_opportunity` so the report payload is self-describing. |
| `bitpin/panel_research.py` | Accepts any version in `SUPPORTED_SCHEMA_VERSIONS` (the portfolio-replay gate is untouched); derives the invalid-state message from that set; projects and renders the identity once per snapshot section, labelled producer-reported, with "Not recorded" for a malformed or absent id. |
| `docs/MEMECOIN_RESEARCH_SNAPSHOT_FA.md` | Schema 2 documented, including the block's rules and the no-recomputation caveat. |
| `docs/MEMECOIN_INTELLIGENCE_ROADMAP_FA.md`, `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` | Section E and row 12 updated to "published report-level and panel-rendered, producer-reported identity". |

No computed value changed: `score`, `weighting`, `data_coverage_pct`, `confidence_pct`,
`weighted_trend_total`, `available_trend_weight`, `intraday_direction`, `research_priority_rank`,
screened-candidate and shortlist projections are byte-identical for the same input.

### Findings closed by this run

- **N54/N55/N56** — the weight identity now reaches the saved snapshot, the shortlist rows and
  the panel, once per report, never per candidate.
- **N57** — the panel labels the id as reported by the producer; nothing recomputes the hash.
- **N59** — the invalid-state operator text is derived from `SUPPORTED_SCHEMA_VERSIONS`.

Still open after this run: **N47** (README documents the upstream live workflow), **N48**
(governance projection into the panel), **N53** (engine-status document), **N60** (unrendered
`news` and `execution_cost_floor` blocks), **G3/N45** (book depth for paper fills), **Row 10**
(regime not wired into research).

## 4. Test evidence (local sandbox, Python 3.13)

```
python3 -m unittest discover -s tests   →  Ran 3094 tests in 127.939s  OK (skipped=21)
```

- 3094 unique test cases; 3073 passed, 21 skipped, 0 failed, 0 errors, exit 0.
- Total executions this session: four full runs plus focused runs of
  `tests.test_research_snapshot`, `tests.test_panel_research`, `tests.test_memecoin_research`,
  `tests.test_research_isolation` and `tests.test_candle_analysis`.
- 16 new tests: 10 in `tests/test_research_snapshot.py` (`SnapshotTechnicalScoringTests`),
  5 in `tests/test_panel_research.py`, 1 in `tests/test_memecoin_research.py`. One existing
  assertion was retargeted from `schema_version: 2` to `3` because 2 is now supported.
- Skips are unchanged (21) and deliberate; none masks a failure.

## 5. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show that
  the weights are well chosen, that any candidate is paper-eligible, that simulated fills are
  realistic, or that live trading would be safe.
- The identity is a producer-reported label, not an independently recomputed proof of the
  weights that scored a report.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted.
