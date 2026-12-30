# OpenHands read-only audit and prioritized plan — 2026-12-30 (fourth pass)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch `feature/memecoin-intelligence-paper-first`, at PR #1 head
`a18dc6348334d07343cfa5d72fee2f66cbf24a7e`. No source or test file was changed by this
pass; the only file added is this audit record. No exchange credential, authenticated
endpoint, live order path, deposit, withdrawal, transfer, or paid service was used or
contacted. The public Bitpin API was not reachable from this sandbox in earlier passes and
was not probed again here.

This pass re-verifies the third 2026-12-30 audit at the head that came after it, checks
each prior finding against the current code instead of trusting the record, and records
two observations that were not in the earlier records (N52, N53). It does not mark any
product capability Done and does not start Run 9b.

## 1. Verified safety invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `a18dc6348334d07343cfa5d72fee2f66cbf24a7e` | — |
| Remote feature tip equals local HEAD | `git ls-remote origin refs/heads/feature/memecoin-intelligence-paper-first` → `a18dc63…` | PASS |
| PR #1 is open | `GET /repos/.../pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 is not merged | `merged=false` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=a18dc63…` = `git rev-parse HEAD` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`, unchanged; `main` never checked out for writing | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| Live order lock present | `bitpin/api.py:65` `LIVE_ORDER_EXECUTION_ENABLED = False` | PASS |
| Live CLI entrypoints disabled | `scripts/run_bot.py` `cmd_live` and `cmd_confirm_live` call `die(...)` on their first line | PASS |
| Research path imports no execution/wallet/alerting module | `tests/test_research_isolation.py` AST allowlist plus subprocess import test over 15 modules including `forecast_governance` | PASS |
| Research CLI stays unauthenticated | `scripts/memecoin_research.py:94-102` constructs `BitpinClient` with no key/secret/state_dir; `_PublicMarketClient` rejects any credentialed client | PASS |

PR #1 metadata observed: `mergeable=true`, `mergeable_state=clean`, 801 commits,
154 changed files, +26993/−106.

## 2. Test evidence

Local, this sandbox, Python 3.13.15, two independent executions of the same suite:

```
python -m unittest discover -s tests -v   # first execution
Ran 3057 tests in 131.991s
OK (skipped=21)
EXIT=0

python -m unittest discover -s tests      # second execution, independent fixture dirs
Ran 3057 tests … OK (skipped=21)
EXIT=0
```

- 3057 unique tests; 6114 local executions across the two runs;
  6072 passed, 42 skipped, 0 failed, 0 errors.
- No skip is counted as a pass.

CI on head `a18dc63` — all five checks success (observed via
`/commits/a18dc63…/check-runs`):

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52676932489/job/163021410130 |
| `unittest (3.12)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52676932489/job/163021409892 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52676932419/job/163021409635 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52676932492/job/163021410296 |
| `CodeQL` PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163021997574 |

Only three workflow runs exist for this head (`Python tests`, `CodeQL security analysis`,
`Free security scans`). No `Public market and RSS research` run was triggered, because
the head changes only a Markdown file outside that workflow's `push.paths` (N44).

## 3. Capability status against the roadmap

No status moved in this pass. Independent spot checks agree with the third pass:

| Roadmap section | State at `a18dc63` | Evidence inspected this pass |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | `create_public_market_client()` passes no credential arguments |
| B. Discovery ingestion | Partial | RSS-only headlines; no free auditable asset→network→contract mapping |
| C. Token and market risk gate | Fail-closed by construction | `contract_risk_unknown` default; unchanged |
| D. Market integrity | Implemented | `bitpin/market_integrity.py` freshness/coverage labels only |
| E. Opportunity scoring | Ranking only; weights unversioned (N33) | `bitpin/candle_analysis.py` inline weight dict unchanged |
| F. Research / backtest / paper | Pieces exist, not connected end to end (G3, N45) | `paper_fill_simulation` still requires `bid_levels`/`ask_levels` |
| G. Independent risk governor | Paper CLI `Runner` only, by design | `bitpin/paper_first.py` unchanged |
| H. Learning and governance | Delta rule fixed and tested; unreachable from any entrypoint | `grep -rn "compare_windows\|promotion_gate" --include=*.py .` matches only `bitpin/forecast_governance.py` and `tests/test_forecast_governance.py` |
| I. Global news intelligence | Research path only | `bitpin/news_risk.py`, `news_rss_only.py` unchanged |

The governance delta rule is in fact pinned by tests
(`tests/test_forecast_governance.py:39-51` asserts every metric delta is `unavailable`
when either window is `insufficient_sample`), so N43 remains documentation drift only, not
an untested safety rule.

## 4. Findings of this pass

**N43 re-confirmed — governance documents understate the actual delta rule.**
`bitpin/forecast_governance.py:61-69` requires `descriptive_evidence_only` on both windows
before any delta becomes numeric, while the docstring (lines 44-51) and
`docs/FORECAST_GOVERNANCE_FA.md` state only that each side must have a valid value.

**N44 re-confirmed — governance has no production caller and is absent from the research
workflow trigger.** `.github/workflows/memecoin-research-manual.yml:10-29` `push.paths`
still omits `bitpin/forecast_governance.py`. Top unblocked product gap.

**N45 re-confirmed — no current artifact carries order-book depth.** Budget for Run 11
remains a versioned, allowlisted book capture or a separate paired recording.

**N46 re-confirmed — PR #1 validation block is stale.** The PR body still cites PR HEAD
`74a1909d01674c95c919a2331fe4f7a0a22b6a84` and 2026-12-25 runs, while the observed head is
`a18dc63` with 801 commits and 154 changed files.

**N47 re-confirmed — `README.md` / `README_FA.md` still describe a live workflow that this
branch disables.**

**N48 re-confirmed — no panel-readable governance projection.** `research_snapshot.py`
emits no `governance` or `drift` section.

**N49 re-confirmed — no strategy/model version rollback or post-mortem artifact exists.**

**N51 re-confirmed — `compare_windows` returns no schema identifier**, while adjacent
evidence shapes (`forecast_evaluation`, `research_snapshot`) carry `schema_version: 1`.

**N52 (new) — journal-path absence is asymmetrically handled between a missing directory
and a missing file, and evaluation mode reports exit 0 either way it can.** A path whose
parent directory does not exist is refused
(`bitpin/research_forecast_journal.py:47-49`, CLI exit code 4, `journal_unreadable`). A
path whose parent directory exists but whose file does not is read as an empty journal
(`_read_bytes` returns `b""` on `FileNotFoundError`; `inspect()` returns
`status="empty"`) and `--evaluate-journal` then prints `status: evaluated`,
`record_count: 0`, `verdict: insufficient_sample` and exits `0`. This is documented
behaviour, not an escape: `docs/RESEARCH_FORECAST_JOURNAL_FA.md:112` already states
`status = "empty"` means the file is missing or empty, the verdict is never
`descriptive_evidence_only`, and `order_authorized` stays `false`. The residual risk is
provenance and automation: an operator typo inside an existing directory is
indistinguishable at the exit-code level from a legitimately fresh journal, and
`tests/test_forecast_evaluation.py:342-356` deliberately pins that an existing empty file
evaluates with exit 0. Run 9b must therefore decide explicitly whether a *governance*
journal that is absent (not merely empty) is refused, and must not silently copy this
asymmetry into the new governance block without documenting it.

**N53 (new) — the engine-status document still asserts that no coding agent is
connected, contradicting the observed commit provenance on this branch.**
`docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` states "No verified, free-to-run coding agent
runtime is currently connected to this repository/infrastructure" and that the phase "is
NOT a code-generation or code-editing agent", while `git log` shows four consecutive
`openhands <openhands@all-hands.dev>` audit commits on the permitted branch
(`a18dc63`, `0e87320`, `a3fac58`, `67c747d`). This is documentation drift about authoring
provenance rather than a safety escape, but a reviewer reading the engine document would
mis-state who produced the branch and whether the Phase 2 entry criteria were ever
recorded as met.

## 5. Prioritized plan with acceptance criteria

Every implementation run keeps `execution_mode="paper_only"` and
`order_authorized=False`, imports no broker, runner, wallet, notification, order or model
module on the research path, adds focused tests, runs the full suite, inspects the diff,
and stops on a failed invariant.

#### Run 9b (P0, next) — Make governance reachable from the supported entrypoint

Unchanged from the third pass, with one added acceptance item from N52:

1. Add `--governance-journal PATH`, `--governance-earlier-at <epoch>` and
   `--governance-later-at <epoch>` to `scripts/memecoin_research.py`; all three required
   together and mutually exclusive with `--journal`, `--evaluate-journal`, `--save` and
   `--execution-notional`. Reuse the `--evaluation-*` and `--min-evaluation-sample`
   options and the same bounded per-symbol public candle reads.
2. Emit a `governance` block carrying `schema_version: 1` (closes N51),
   `execution_mode="paper_only"`, `order_authorized=false`, the `compare_windows`
   summary, the `promotion_gate` outcome and the module `meaning` string. A corrupt or
   unreadable journal is an explicit refusal with the existing exit code `4`; never a
   zero-sample "pass". **An absent governance journal file must map to an explicit,
   documented status — either the same `journal_missing` refusal with exit code `4` or a
   documented `journal_status="empty"` plus exit code `0` with verdict
   `insufficient_sample`. Pick one, test it, and document it (N52).**
3. Without the new flags the payload stays byte-identical to current behaviour for equal
   input.
4. Update the `compare_windows` docstring, the CLI usage docstring and
   `docs/FORECAST_GOVERNANCE_FA.md` to state the rule explicitly: a delta additionally
   requires `descriptive_evidence_only` on both windows (closes N43).
5. Tests: CLI acceptance (compared and `insufficient_sample`), unreadable-journal
   refusal, corrupt-journal refusal, the chosen absent-journal case, one
   mutual-exclusion case per conflicting option, and a test proving the governance block
   cannot alter `eligible_for_paper`, `order_authorized`, screening reasons or shortlist
   order.
6. Add `bitpin/forecast_governance.py` to the `push.paths` of
   `.github/workflows/memecoin-research-manual.yml` and confirm a
   `Public market and RSS research` run on the new head (closes N44).
7. Refresh the PR #1 validation block with observed head, counts and check links
   (closes N46).

#### Run 9c (P2) — Align the engine-status document with observed provenance (N53)

State, without inventing policy, that OpenHands runs have produced audit records and
code changes on the permitted branch, that the file-based supervisor remains read-only,
and that Phase 2 entry criteria are recorded per run in the audit trail. Documentation
only; no behaviour change.

#### Run 10 (P1) — Versioned scoring-weight schema (N33)

Add a stable weight-set identifier to `technical_opportunity` output without changing any
computed value; tests pin byte-compatibility of `score`, `weighting`,
`weighted_trend_total` and `trend_components`.

#### Run 11 (P1, design decision required first) — Bridge research output to the
paper-only fill simulation (G3)

Choose a versioned allowlisted book capture or a separate paired recording, then feed a
recorded shortlist plus explicit paper intents into `bitpin/paper_fill_simulation.py`
through deterministic offline files, preserving every existing refusal.

#### Run 12 (P2) — Panel-readable governance projection (N48)

Add a versioned, allowlisted governance/drift section to the research snapshot and a
read-only panel row; fail closed on missing or stale sections. No activation control.

#### Run 13 (P2) — Operator runbook truth pass (N47)

Add a short branch-scope note to `README.md` and `README_FA.md` that live entrypoints are
disabled on this branch.

#### Blocked — not schedulable by an agent

- **G4/G6/G7:** no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost.
- **G10:** the historical 40-item list must come from owner records.
- **N49 rollback/post-mortem:** needs an owner-defined version namespace and retention
  policy.
- **Promotion criteria:** owner policy decision, not agent-inventable.
- **Scheduling (N24):** the 12-hour coding cadence still needs an owner-authorized
  automation or a default-branch copy of a workflow; this branch's `schedule:` entries
  are inert.

## 6. Non-claims

- This pass changed documentation only; no capability moves to Done and Run 9b is not
  started.
- 3057 green tests show that the tested paths behave as their tests assert. They do not
  show that any candidate is paper-eligible, that forecast governance has predictive
  value, that simulated fills are realistic, or that live trading would be safe.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer or paid service was used or contacted. Public read-only data only; the
  repository is public, so no GitHub Actions minutes were purchased.
