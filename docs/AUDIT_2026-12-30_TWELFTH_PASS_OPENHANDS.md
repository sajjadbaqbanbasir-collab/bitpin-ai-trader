# OpenHands audit and implementation record — 2026-12-30 (twelfth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft). Audit base head:
`4c06cb53061bb4c8854c7410c3f75505cde3769c` (previous pass, Run 10b).

Scope: read-only audit first, then exactly one bounded product capability (Run 10c from the
tenth-pass plan). No exchange credential, authenticated endpoint, live order path, deposit,
withdrawal, transfer, or paid service was used or contacted. Public read-only data only, and
no network call was made by this run at all.

## 1. Safety invariants verified before editing

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=4c06cb5…` = local `HEAD` at audit start | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db4…` before and after | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| Baseline CI green at audit head | `Python tests`, `CodeQL`, `Free security scans`, `Bitpin memecoin research` all `success` at `4c06cb5` | PASS |

## 2. Audit result at `4c06cb5`

Re-verified against the code rather than accepted from the previous audit:

- `bitpin/research_snapshot.py` publishes `news` (`:287-308`) and an optional
  `execution_cost_floor` (`:493-547`, added to the snapshot at `:575-577`). Both are projected,
  tested (`tests/test_research_snapshot.py`), and the panel never reads either one:
  `grep -n "snapshot.get('news')\|execution_cost_floor" bitpin/panel_research.py` → no match.
  Published evidence stayed invisible to the operator (N60).
- `bitpin/panel_research.py` accepted only allowlisted fields, so adding the two blocks required
  new fail-closed projectors, not just template text.
- Still open after this run: **N47** (README documents the upstream live workflow), **N48**
  (governance projection into the panel), **N53** (engine-status document), **G3/N45 + N58**
  (book depth for paper fills, design decision required).
- Not schedulable by an agent: **G4/G6/G7** (no proven public 24h quote-turnover field and no
  auditable asset→network→contract mapping at zero cost), **G10** (historical 40-item list),
  **N49** (rollback namespace/retention needs an owner policy).

## 3. Prioritized plan and acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| P2 (done this run) | Run 10c — render the published `news` and `execution_cost_floor` blocks | Present blocks render bounded, escaped and counted; absent blocks say "not recorded" and never zero; a block that is not `paper_only` or not `order_authorized=false` is dropped; no order/activation control; focused tests cover present, absent, empty, malformed and hostile input |
| P2 | Run 12 (N48) — versioned, allowlisted `governance` projection from `forecast_governance.compare_windows` / `promotion_gate` | Read-only panel row; fail closed on missing/stale/insufficient sections; reporting only, never applied |
| P2 | Run 13 (N47) — branch-scope truth note in `README.md` / `README_FA.md` | States that live entrypoints are disabled on this branch and the documented live workflow belongs to upstream |
| P2 | Run 9c (N53) — align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | No claim that no coding agent runtime exists; supervisor stays `contents: read` |
| P1, blocked | Run 11 (G3/N45, N58) — bridge research output to paper fills | Needs an agreed, versioned, allowlist-only order-book capture artifact with provenance before any code |

## 4. Implemented capability (Run 10c / N60)

| File | Change |
|---|---|
| `bitpin/panel_research.py` | New allowlisted projectors `_snapshot_news` (status, headline/source counts, tried/ok/failed feeds, ≤8 per-feed rows) and `_snapshot_cost_floor` (configured notional, depth levels, cost-model version, status counts, ≤10 candidate rows). The cost floor is refused unless `execution_mode == "paper_only"` and `order_authorized is False`. A producer-emitted news block carrying no status, no feeds and all-zero counts is treated as *not recorded*, not as zero headlines. Both blocks are rendered once per snapshot section, with explicit "not recorded" states and caveats that they are not order authorizations. |
| `tests/test_panel_research.py` | 7 new tests: bounded/hostile news projection and rendering, absent news, empty-versus-zero news, malformed news, cost-floor projection/rendering, non-paper or authorized cost-floor refusal, absent cost floor. |
| `docs/MEMECOIN_RESEARCH_SNAPSHOT_FA.md` | Panel section documents the two rendered blocks, their bounds and their refusal rules. |
| `docs/MEMECOIN_INTELLIGENCE_ROADMAP_FA.md` | Section I records that the snapshot `news` block reaches the panel (Run 10c). |
| `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` | Row 35 evidence, status, acceptance and tests updated. |

No computed value changed: the snapshot schema, `build_research_snapshot` output, screening,
scoring, ranking and shortlist projection are untouched. The panel only reads documents it
already accepted.

### Finding closed by this run

- **N60** — the published `news` and `execution_cost_floor` blocks are now visible to the
  operator, bounded, escaped, and explicitly "not recorded" when absent.

## 5. Test evidence (local sandbox, Python 3.13)

```
python3 -m unittest discover -s tests   →  Ran 3101 tests in 129.323s  OK (skipped=21)
```

- 3101 unique test cases; 3080 passed, 21 skipped, 0 failed, 0 errors, exit 0.
- Baseline run at the audit head before editing: `Ran 3094 tests … OK (skipped=21)`.
- Focused runs: `tests.test_panel_research` → 51 tests, OK (44 before this run).
- Total executions this session: three full-suite runs (3094 baseline, 3100 mid-change,
  3101 final) plus repeated focused panel-research runs.
- Skips are unchanged (21) and deliberate; none masks a failure.

## 6. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show that
  the news risk score is well calibrated, that the cost model reflects real fills, that any
  candidate is paper-eligible, or that live trading would be safe.
- Rendering stored evidence is not verification of that evidence: the panel republishes what the
  producer recorded and never recomputes it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted.
