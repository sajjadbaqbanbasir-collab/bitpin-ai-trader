# OpenHands read-only audit — 2026-12-31 (fifteenth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `370ff364e7933d9441bf517c21749ef9f330b8dc`.

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented. No network request was made to Bitpin or
any other market/news service; no credential, authenticated endpoint, live order path,
deposit, withdrawal, transfer, or paid service was used. This record and the plan in §5 are
the only deliverables.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=370ff364…` = local `git rev-parse HEAD` = `370ff364…` | PASS |
| `main` untouched | local `origin/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`; branch is 12+ commits ahead, 0 behind | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | 5/5 check runs `success` on `370ff36` | PASS |

CI at the audit head (`GET /commits/370ff36…/check-runs`, 5 of 5 success):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52867473474/job/163664254563 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52867473474/job/163664255057 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52867473469/job/163664255558 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52867473519/job/163664255178 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163665133721 |

The earlier passes recorded 7 checks. The difference is trigger scoping, not a regression:
`autonomous-development-supervisor.yml` (push paths: its own file and
`docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md`) and `memecoin-research-manual.yml` (research-code
push paths) did not match a docs-only commit, so no run was created for them. No check on
this head failed or was skipped.

## 2. Baseline re-measured in this session (not inherited)

```
python -m unittest discover -s tests
→ Ran 3101 tests in 133.404s
→ OK (skipped=21)          exit 0
```

```
python -m unittest tests.test_forecast_governance tests.test_forecast_governance_cli \
                   tests.test_research_snapshot tests.test_panel_research
→ Ran 118 tests in 0.197s
→ OK                        exit 0
```

3101 executions: 3080 passed, 21 skipped, 0 failed, 0 errors. Python 3.13.15, local sandbox.
These numbers match the fourteenth pass exactly, so no test was silently lost or added since
`a5d9543`. Repository size at head: 87 modules in `bitpin/`, 130 test files, 168 files changed
versus `main` (+30124 / −106).

Method note recorded to prevent a future false finding: `python -m unittest discover -s tests
-t .` fails with `ImportError: Start directory is not importable` because `tests/` has no
`__init__.py`. Only the documented form `discover -s tests` is valid.

## 3. Findings re-verified against code

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N48 (P2)** governance evidence has no panel-readable projection | `grep -rln "governance" bitpin/ scripts/` → only `bitpin/forecast_governance.py` and `scripts/memecoin_research.py`. `grep -n "governance\|drift"` on `panel_research.py`, `research_snapshot.py`, `panel_i18n.py` → **no match in all three**. Only callers of `compare_windows`/`promotion_gate` are `scripts/memecoin_research.py:805,810`, which render text (`_render_governance_summary`) and persist nothing. `docs/FORECAST_GOVERNANCE_FA.md` states the mode "writes nothing" (چیزی نمی‌نویسد). | **OPEN — next capability** |
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure", while this branch carries fifteen OpenHands audit records and multiple code commits. | **OPEN** |
| **N61 (P3)** PR #1 body stale | The body's top block now cites head `370ff36` and correctly labels the "Run 10" validation block as historical. | **CLOSED** (fixed outside the tree; nothing to commit) |
| **N60 (P3)** branch history contains a full-tree deletion | `38e79bf` deletes the tree, `a5d9543` restores it; net content identical. Unchanged by this pass. | **RECORDED — not remediable by an agent** |
| **G3/N45 + N58 (P1)** research output does not reach paper fills | Unchanged: `scripts/paper_fill_sim.py` still requires explicit `bid_levels`/`ask_levels` and the research snapshot carries no book section. | **OPEN — blocked on a design decision** |

### New findings

| Finding | Evidence | Severity |
|---|---|---|
| **N62** the panel guide documents the source count as fixed at six | `docs/PANEL_FA.md:53` introduces the memecoin snapshot as "منبع ششم" (the sixth source). Run 12 adds a seventh source, so this sentence becomes wrong unless it is amended in the same commit. | P3 documentation accuracy |
| **N63** adding a panel source is additive-safe (confirms Route A is non-breaking) | `bitpin/panel_research.py:869` and `:880` iterate `PUBLIC_PATHS` and build one source card per key; `grep -rn "len(sources)\|== 6" tests/test_panel_research.py` → **no match**, so no test pins the source count. A seventh key therefore extends rendering without altering existing rows. | Confirmation, not a defect |
| **N64** `python-tests.yml` does not trigger on feature-branch pushes | Its triggers are `push: [main]` and `pull_request: [main]`. Feature-branch validation therefore depends on the PR synchronize event. Consequence for planning: a commit pushed to the branch does produce a `unittest` run, but a run URL must be read after the PR event fires, not assumed immediate. | P3 process note |

## 4. Why N48 remains the correct next capability

Roadmap §H ("Learning & Governance") asks for calibration/drift evaluation that feeds review.
Journaling, point-in-time evaluation, window comparison and the non-promoting gate are all
implemented and tested (`tests/test_forecast_governance.py`,
`tests/test_forecast_governance_cli.py` — 27 tests). The computed payload is then printed and
discarded, so the operator panel — the only surface where research evidence is reviewed —
cannot see it. Persisting that payload closes the last §H link reachable without an owner
policy decision. The remaining §H items (rollback retention, promotion criteria) are owner
decisions and stay blocked.

Both independent observations from this pass strengthen Route A rather than change it: N63
shows a seventh panel source is purely additive, and N62 shows exactly what documentation must
move with it.

## 5. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P2 — next run** | **Run 12 (N48)**: panel-readable, allowlisted governance projection | (1) A `paper_only` / `order_authorized=false` governance document is written atomically and re-validated on read; unknown `schema_version`, non-paper mode, authorized orders, and malformed or hostile fields are refused. (2) Refusal renders an explicit named status ("not recorded"), never zeros and never a clean comparison. (3) The panel renders one read-only block: comparison status and reason, both window verdicts with counts, at most four bounded deltas, and the promotion-gate outcome; a delta of `"unavailable"` renders as unavailable, never `0`. (4) No activation, promotion, or order control is added; a projection containing anything other than `paper_only`/`order_authorized=false` is dropped. (5) Stale or invalid artifacts render a named status using the existing freshness rule (`_fresh`/`_state`). (6) `build_research_snapshot`, scoring, ranking and the existing snapshot tests are untouched; the 118-test focused baseline in §2 passes unmodified. (7) New focused tests cover present, absent, empty-vs-zero, malformed, hostile, stale and non-paper cases. (8) Any new module is added to the `push.paths` filter of `.github/workflows/memecoin-research-manual.yml` in the same commit. (9) `docs/FORECAST_GOVERNANCE_FA.md` stops claiming the mode writes nothing and documents the opt-in path; `docs/PANEL_FA.md:53` is amended from "sixth" to name the seventh source (N62). (10) Full suite green with the failure count at zero. |
| P2 | **Run 9c (N53)**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Records that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow itself stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only; no workflow permission change. |
| P3 | **N64**: note the PR-event dependency in the audit trail | Reporting accuracy only; no workflow trigger change is proposed, because widening triggers would spend CI minutes without adding validation. |
| P1 — blocked | **Run 11 (G3/N45, N58)**: bridge research output to paper fills | Requires an agreed, versioned, allowlist-only order-book capture artifact with provenance fields, documented before any code. Not startable without that decision. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable asset→network→contract
  mapping at zero cost.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria**: an owner policy decision, not agent-inventible.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The supervisor
  workflow's cron is inert off the default branch and read-only by design.

## 6. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show the
  drift metrics are calibrated, that the cost model reflects real fills, that any candidate is
  paper-eligible, or that live trading would be safe.
- No product capability was implemented by this pass. Nothing was marked complete.
- The capability matrix carries no weights, so an overall progress percentage is not calculable
  from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted.
- PR #1 remains open and Draft; `main` was not modified.

## 7. Next task

Implement **Run 12 (N48)** on Route A per §5 in one bounded commit, with the design decision
already recorded in the fourteenth pass and the documentation amendments (N62) in the same
commit.
