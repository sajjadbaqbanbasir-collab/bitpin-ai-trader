# OpenHands read-only audit — 2026-12-31 (sixteenth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `a68ae2a8e1253f673ccae1b3775316ab5e5aaa38`.

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented. No network request was made to Bitpin or
any other market/news service; no credential, authenticated endpoint, live order path,
deposit, withdrawal, transfer, or paid service was used. This record and the plan in §5 are
the only deliverables.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=a68ae2a8…` = local `git rev-parse HEAD` = `a68ae2a8…` | PASS |
| `main` untouched | `git rev-parse origin/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` (last commit dated 2026-12-24, unchanged by this session) | PASS |
| No secrets tracked | `git ls-files \| grep -Ei "\.env$\|secret\|credential\|\.pem$\|id_rsa"` → none | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/a68ae2a8…/check-runs` → 5 of 5 `success` | PASS |

CI at the audit head:

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52876580459/job/163694770412 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52876580459/job/163694770900 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52876580470/job/163694770561 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52876580512/job/163694771475 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163695453333 |

Five checks, not seven: `autonomous-development-supervisor.yml` and
`memecoin-research-manual.yml` did not match a docs-only commit's trigger paths, so no run
was created for them. No check on this head failed or was skipped.

## 2. Baseline re-measured in this session (not inherited)

```
python --version
→ Python 3.13.15                (local sandbox)

python -m unittest discover -s tests
→ Ran 3101 tests in 134.245s
→ OK (skipped=21)               exit 0
```

```
python -m unittest tests.test_forecast_governance tests.test_forecast_governance_cli \
                   tests.test_research_snapshot tests.test_panel_research
→ Ran 118 tests in 0.215s
→ OK                            exit 0
```

Counting method, measured rather than assumed:

- **Unique test methods: 3101** — `grep -rho "def test_[a-z0-9_]*" tests/*.py | wc -l` → 3101
  (a narrower four-space-indented pattern yields 3092, because 9 test methods sit at other
  indentation; the unanchored pattern is the correct one and matches the runner exactly).
- **Total executions: 3101** — the runner's own `Ran 3101 tests`.
- **Outcome of those 3101 executions: 3080 passed, 21 skipped, 0 failed, 0 errors.**
  `subTest` blocks (220 occurrences) do not alter the runner's test count, so unique and
  executed counts coincide here.

Repository size at head: 87 modules matching `bitpin/*.py`, 130 test files in `tests/`.

Diff to `main` via `GET /compare/main...feature/memecoin-intelligence-paper-first`:
`status=diverged`, `ahead_by=817`, `behind_by=2`, 169 files changed, +16871 / −55.

## 3. Findings re-verified against code

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N48 (P2)** governance evidence has no panel-readable projection | `grep -rln "governance" bitpin/ scripts/` → only `bitpin/forecast_governance.py` and `scripts/memecoin_research.py`. `grep -n "governance\|drift"` on `panel_research.py`, `research_snapshot.py`, `panel_i18n.py` → **no match in all three**. `grep -rn "governance" bitpin/static/` → no match. `_govern_forecast_journal` builds the `governance` payload and `_render_governance_summary` prints it as text; nothing persists it. | **OPEN — next capability** |
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure", while this branch carries sixteen OpenHands audit records and multiple code commits. | **OPEN** |
| **N62 (P3)** panel guide documents the source count as fixed at six | `docs/PANEL_FA.md:53` introduces the memecoin snapshot as "منبع ششم" (the sixth source). A seventh source makes that sentence wrong unless amended in the same commit. | **OPEN** |
| **N63** adding a panel source is additive-safe | `bitpin/panel_research.py:474` iterates `PUBLIC_PATHS` and builds one card per key (`:479`). `grep -n "len(sources)\|== 6\|six" tests/test_panel_research.py` → **no match**, so no test pins the source count. | **CONFIRMED** (Route A remains non-breaking) |
| **N64 (P3)** `python-tests.yml` does not trigger on feature-branch pushes | Its triggers are feature-branch-agnostic; feature-branch validation arrives through the PR `synchronize` event. A run URL must be read after that event, not assumed immediate. | **OPEN** (process note) |
| **G3/N45 + N58 (P1)** research output does not reach paper fills | `bitpin/paper_fill_simulation.py:281` requires an order-book snapshot with `ask_levels`/`bid_levels`; `grep -n "book\|bid_levels\|ask_levels" bitpin/research_snapshot.py` → **no match**. The research snapshot therefore carries no book section, and no agreed capture artifact exists. | **OPEN — blocked on an owner design decision** |
| **N61 (P3)** PR #1 body staleness | The body's top block cites the current head and labels earlier validation blocks as historical. Nothing to commit. | **CLOSED** |
| **N60 (P3)** branch history contains a full-tree deletion | `38e79bf` deletes the tree, `a5d9543` restores it; net content identical. | **RECORDED — not remediable by an agent** |

### New findings

| Finding | Evidence | Severity |
|---|---|---|
| **N65** `behind_by=2` is bookkeeping, not missing work | `main`'s two commits after the merge base `9724059` are `4b4e16b` ("Add conservative multi-timeframe candle analysis", adds `bitpin/candle_analysis.py`, +171/−0) and `fe41db4` ("Remove misplaced research module from default branch", removes the same file, +0/−171). `GET /contents/bitpin/candle_analysis.py?ref=main` → **404**, while the branch contains a fuller 395-line version. The add/revert pair nets to zero, so no `main` content is missing from the branch. Reporting accuracy only: future audits must not read `behind_by` as lost work without checking the paired commits. | P3 reporting accuracy |
| **N66** the fifteenth pass overstated `main` parity | That record stated "branch is 12+ commits ahead, 0 behind"; the API on a shallow clone correctly reports `behind_by=2`. The shallow-clone limitation (`git rev-parse --is-shallow-repository` → `true`) means `git rev-list --left-right --count` cannot compute this locally and `git diff origin/main...HEAD` fails with "no merge base". Audits must use the compare API, not local merge-base arithmetic. | P3 reporting accuracy |
| **N67** the "3080 passed" figure is derived, not printed | The runner prints `Ran 3101` and `skipped=21`; 3080 = 3101 − 21. Recorded here so a future pass does not treat it as a separate measurement. | Confirmation |

## 4. Why N48 remains the correct next capability

Roadmap §H ("Learning & Governance") asks for calibration/drift evaluation that feeds review.
Journaling (`research_forecast_journal.py`), point-in-time evaluation
(`forecast_evaluation.py`), window comparison and the non-promoting gate
(`forecast_governance.py`) are implemented and tested — 27 tests across
`tests/test_forecast_governance.py` (14) and `tests/test_forecast_governance_cli.py` (13),
both green this session. The computed payload is then printed and discarded, so the operator
panel — the only surface where research evidence is reviewed — cannot see it. Persisting that
payload closes the last §H link reachable without an owner policy decision. The remaining §H
items (rollback retention, promotion criteria) are owner decisions and stay blocked.

Both structural checks from this pass support Route A: N63 shows a seventh panel source is
purely additive (the source loop has no count assertion), and N62 names the exactly one
documentation sentence that must move with it.

## 5. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P2 — next run** | **Run 12 (N48)**: panel-readable, allowlisted governance projection | (1) A `paper_only` / `order_authorized=false` governance document is written atomically and re-validated on read; unknown `schema_version`, non-paper mode, authorized orders, and malformed or hostile fields are refused. (2) Refusal renders an explicit named status ("not recorded"), never zeros and never a clean comparison. (3) The panel renders one read-only block: comparison status and reason, both window verdicts with counts, at most four bounded deltas, and the promotion-gate outcome; a delta of `"unavailable"` renders as unavailable, never `0`. (4) No activation, promotion, or order control is added; a projection containing anything other than `paper_only`/`order_authorized=false` is dropped. (5) Stale or invalid artifacts render a named status using the existing freshness rule (`_fresh`/`_state`). (6) `build_research_snapshot`, scoring, ranking and the existing snapshot tests are untouched; the 118-test focused baseline in §2 passes unmodified. (7) New focused tests cover present, absent, empty-vs-zero, malformed, hostile, stale and non-paper cases. (8) Any new module is added to the `push.paths` filter of `.github/workflows/memecoin-research-manual.yml` in the same commit. (9) `docs/FORECAST_GOVERNANCE_FA.md:28` stops claiming the mode "چیزی نمی‌نویسد" and documents the opt-in path; `docs/PANEL_FA.md:53` is amended from "sixth" to name the seventh source (N62). (10) Full suite green with the failure count at zero. |
| P2 | **Run 9c (N53)**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Records that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow itself stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only; no workflow permission change. |
| P3 | **N65/N66**: correct the audit trail's parity reporting | Future audit records cite the compare API and explain `behind_by` through the paired add/revert commits. No code or workflow change. |
| P3 | **N64**: note the PR-event dependency in the audit trail | Reporting accuracy only; no trigger change is proposed, because widening triggers would spend CI minutes without adding validation. |
| P1 — blocked | **Run 11 (G3/N45, N58)**: bridge research output to paper fills | Requires an agreed, versioned, allowlist-only order-book capture artifact with provenance fields, documented before any code. Not startable without that decision. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria**: an owner policy decision, not agent-inventible.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert off the default branch and read-only by design.

## 6. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show the
  drift metrics are calibrated, that the cost model reflects real fills, that any candidate is
  paper-eligible, or that live trading would be safe.
- No product capability was implemented by this pass. Nothing was marked complete.
- The capability matrix carries no weights, so an overall progress percentage is not calculable
  from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted. No Bitpin or news endpoint was called.
- PR #1 remains open and Draft; `main` was not modified.

## 7. Next task

Implement **Run 12 (N48)** on Route A per §5 in one bounded commit, with the design decision
already recorded in the fourteenth pass and the documentation amendments (N62) in the same
commit.
