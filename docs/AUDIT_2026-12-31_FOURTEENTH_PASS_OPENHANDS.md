# OpenHands read-only audit — 2026-12-31 (fourteenth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `a5d95432ac5c977f560cb493f57c1c42c967b901`.

Scope: **read-only audit only.** No source, test, workflow, or configuration file was edited.
No network request was made to Bitpin or any other service; no credential, authenticated
endpoint, live order path, deposit, withdrawal, transfer, or paid service was used or
contacted. This record and the implementation plan are the only deliverables.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=a5d9543…` = local `git rev-parse HEAD` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` and `GET /git/ref/heads/main` both → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | 7/7 checks `success` on `a5d9543` | PASS |

Note on `pulls/1.base.sha`: the API reports `9724059a…`, which is **not** the current `main`
tip. `9724059a` is a merge commit on `main` and an ancestor of `fe41db4`; GitHub reports the
merge base used for mergeability, not a moved branch. Both authoritative ref reads agree that
`main` is still `fe41db4`, so this is not a change to `main`. Recorded so a later pass does not
mistake it for one.

CI runs on the audit head:

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52794060714/job/163414492700 |
| `unittest (3.12)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52794060714/job/163414492243 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52794060695/job/163414491884 |
| `CodeQL` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163415313457 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52794060597/job/163414491933 |
| `Public market and RSS research` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52794050493/job/163414456460 |
| `Verify project guardrails and validate current head` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52794050245/job/163414456837 |

## 2. Findings re-verified against code (not accepted from prior records)

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N48 (P2)** governance evidence has no panel-readable projection | `grep -rn "governance\|drift" bitpin/research_snapshot.py bitpin/panel_research.py bitpin/panel_i18n.py` → no match. The only callers of `compare_windows`/`promotion_gate` are `scripts/memecoin_research.py:805,810`, which print text/JSON (`:1009`) and persist nothing. `docs/FORECAST_GOVERNANCE_FA.md` contains no occurrence of persist/panel/artifact. | **OPEN — next capability** |
| **N47 (P2)** READMEs document a live workflow this branch disables | `git diff 83138eb a5d9543` shows a 3-line branch-scope admonition added to `README.md` and `README_FA.md` stating the live commands are not instructions for this branch. | **CLOSED** (`38e79bf`, `a5d9543`) |
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure", while this branch carries fourteen OpenHands audit records and code commits. | **OPEN** |
| **G3/N45 + N58 (P1)** research output does not reach paper fills | `scripts/paper_fill_sim.py` requires explicit `bid_levels`/`ask_levels`; `bitpin/memecoin_research.py` strips book levels and the snapshot carries no book section. | **OPEN — blocked on a design decision** |

### New findings

| Finding | Evidence | Severity |
|---|---|---|
| **N60** branch history contains a full-tree deletion | `38e79bf` ("docs: clarify paper-first branch scope in readmes") deletes **every** file in the repository (≈ -30,000 lines); `a5d9543` restores it. `git diff 83138eb a5d9543 --stat` → only `README.md` (+3), `README_FA.md` (+3), and the thirteenth-pass audit doc (+125). Net content is byte-identical to the pre-deletion tree, so no capability was lost. | P3 process risk |
| **N61** PR #1 body is stale again (recurrence of N46) | The body's top block says "Run 10 … current head `5289cfd`", but the real head is `a5d9543`, which already contains Run 10b and Run 10c. | P3 reporting accuracy |

N60 consequence, stated precisely: because the net tree is unchanged, no test, module, or
documentation was harmed. The risk is limited to any future `git bisect`, shallow or partial
checkout, or archive taken inside `38e79bf..a5d9543`, which would see an empty tree. No
remediation is proposed here; rewriting published history on an open PR is out of scope for an
agent, and force-pushing the PR branch would destroy reviewable evidence.

## 3. Why N48 is the next capability

The "Learning & Governance" section of the roadmap (`docs/MEMECOIN_INTELLIGENCE_ROADMAP_FA.md`
§H) asks for calibration and drift evaluation that feeds decisions. Prediction journaling,
point-in-time evaluation, drift comparison and a non-promoting gate are all implemented and
tested. The evidence is then printed to a terminal and discarded, so the operator panel — the
only surface where research evidence is meant to be reviewed — cannot see it. Persisting that
payload closes the last link in §H that is reachable without an owner policy decision. The
remaining §H items (rollback retention, promotion criteria) are owner decisions (N49).

## 4. Design decision for Run 12 (recorded, not implemented)

Route **A** is chosen: a **separate** versioned governance document plus its own panel source.

| Route | Decision |
|---|---|
| **A — separate artifact (chosen)** | `scripts/memecoin_research.py` gains an opt-in `--save-governance PATH` that writes the existing `governance` payload atomically, reusing the snapshot module's atomic-writer and validation discipline. The panel gains a seventh fixed source with its own allowlist projector. Snapshot schema v1/v2, `build_research_snapshot`, screening, scoring and ranking stay byte-for-byte unchanged. The governance run remains a no-scan, write-only-when-asked command. |
| B — embed in the research snapshot (rejected) | Would couple the screening scan to journal and candle availability and change the snapshot payload contract, risking a completed scan failing because governance is unavailable. |

Rejected route B is recorded so the decision is auditable rather than implicit.

## 5. Prioritized plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P2 — next run** | **Run 12 (N48)**: panel-readable, allowlisted governance projection | (1) A `paper_only` / `order_authorized=false` governance document can be written atomically and re-validated on read; unknown `schema_version`, non-paper mode, authorized orders, and malformed or hostile fields are refused. (2) Refusal renders an explicit named status ("not recorded"), never zeros and never a clean comparison. (3) The panel renders one read-only block: comparison status and reason, both window verdicts with counts, at most four bounded deltas, and the promotion-gate outcome; a delta of `"unavailable"` renders as unavailable, never `0`. (4) No activation, promotion, or order control is added; a projection containing anything other than `paper_only`/`order_authorized=false` is dropped. (5) Stale or invalid artifacts render a named status using the existing freshness rule. (6) `build_research_snapshot`, scoring, ranking and the existing snapshot tests are untouched; `tests/test_forecast_governance.py`, `tests/test_forecast_governance_cli.py`, `tests/test_research_snapshot.py` pass unmodified. (7) New focused tests cover present, absent, empty-vs-zero, malformed, hostile, stale and non-paper cases. (8) If a new module is added, it is added to the `push.paths` filter of `.github/workflows/memecoin-research-manual.yml` in the same commit (recurrence guard for the N36/N44/N40 class of findings). (9) Full suite green. |
| P2 | **Run 9c (N53)**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Records that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow itself stays `contents: read`, and that Phase 2 criteria are tracked per run in the audit trail. Documentation only; no workflow permission change. |
| P3 | **N61**: refresh the PR #1 validation block | Top of the PR body names the actual head and its checks, or the stale block is labelled historical. Reporting accuracy only. |
| P1 — blocked | **Run 11 (G3/N45, N58)**: bridge research output to paper fills | Requires an agreed, versioned, allowlist-only order-book capture artifact with provenance fields, documented before any code. Not startable without that decision. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable asset→network→contract mapping at zero cost.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria**: an owner policy decision, not agent-inventible.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation; the supervisor workflow's cron is inert off the default branch and read-only by design.

## 6. Test evidence (local sandbox, Python 3.13.15)

```
python -m unittest discover -s tests
→ Ran 3101 tests in 133.081s  OK (skipped=21)

python -m unittest tests.test_forecast_governance tests.test_forecast_governance_cli \
                     tests.test_research_snapshot tests.test_panel_research
→ Ran 118 tests in 0.199s  OK
```

- 3101 test cases executed: 3080 passed, 21 skipped, 0 failed, 0 errors, exit 0.
- Focused baseline for the modules Run 12 will touch: 118 tests, all passing
  (14 + 13 + 40 + 51 definitions; no inherited duplication in this set).
- The 21 skips are pre-existing and unchanged by this pass; none masks a failure.

## 7. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show that
  the drift metrics are calibrated, that the cost model reflects real fills, that any candidate
  is paper-eligible, or that live trading would be safe.
- No product capability was implemented by this pass. Nothing was marked complete.
- The capability matrix carries no weights or weighted completion formula, so an overall
  progress percentage is not calculable from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted.
- PR #1 remains open and Draft; `main` was not modified.

## 8. Next task

Implement **Run 12 (N48)** on Route A per §5, in one bounded commit, with the design decision
recorded in a dedicated governance-artifact document in the same commit.
