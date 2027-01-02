# Audit pass 50 — OpenHands read-only first-run audit

> Written by an AI agent (OpenHands) on behalf of the repository owner.
> This pass is **read-only**. No source, test, workflow, or configuration file
> was edited. The only file added is this audit record.
> Audited head: `bf6ff6008a3484ae2b9e229b743425877412d70b` on
> `feature/memecoin-intelligence-paper-first`.

## 1. Policy and invariants verified before any read

| Check | Evidence | Result |
|---|---|---|
| Policy files read first | `AGENTS.md`, `docs/OPENHANDS_INTEGRATION_FA.md` on the feature branch | PASS |
| Checked-out branch | `git rev-parse --abbrev-ref HEAD` = `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 open + Draft | `GET /pulls/1` -> `state=open`, `draft=true` | PASS |
| PR #1 base / head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `bf6ff60` = `git rev-parse HEAD` = `head.sha` | PASS |
| Only one PR exists | `GET /pulls?state=all` -> count `1` | PASS |
| `main` untouched | `origin/main` = `fe41db420f1d95ffd14de9c38930e99591db5dd7`; no commit to `main` in this pass | PASS |
| No workflow grants write authority | `grep -rn "pull_request_target\|contents: write\|write-all\|permissions: write" .github/workflows/` -> no match | PASS |
| Zero cost, no credential | local `unittest` run plus authenticated GitHub reads only; no exchange or paid API call | PASS |
| No live/order path touched | this pass changed no code | PASS |

`mergeable=true`, `mergeable_state=clean`.

## 2. Baseline measured in this session

Interpreter: `Python 3.13.15`. Working tree clean at `bf6ff60`.

```
python3 -m unittest discover -s tests
  -> Ran 3388 tests in 132.490s
  -> OK (skipped=21)                                  [exit 0]
```

Test ids loaded with the standard loader and de-duplicated: **3388 unique ids,
3388 executions, 0 duplicates** -> **3367 passed, 21 skipped, 0 failed,
0 errors**. This matches the count recorded at pass 49, so there is no drift
between the recorded baseline and the code at this head.

## 3. CI at the audited head

`GET /commits/bf6ff60/check-runs` — 5/5 code checks `success`:

| Check | Link |
|---|---|
| unittest (3.11) | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53302082049/job/165069954478 |
| unittest (3.12) | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53302082049/job/165069954726 |
| Analyze Python code | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53302082056/job/165069954134 |
| Free security scanners | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53302082048/job/165069954367 |
| CodeQL | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/165070617294 |

## 4. What the product already contains

100 modules under `bitpin/`, 137 test modules under `tests/`, 58,941 module LOC
and 58,162 test LOC, 908 commits on the branch. `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md`
maps 40 capability areas; the rows carrying a concrete, named gap are below.

| Area (matrix row) | State | Evidence |
|---|---|---|
| Paper fill simulation (22) | working + tested | `bitpin/paper_fill_simulation.py`, `scripts/paper_fill_sim.py`, `tests/test_paper_fill_simulation.py` |
| Intent outcome journal (24) | writable, durable, concurrency-safe (N101) | `bitpin/paper_intent_journal.py` |
| Intent outcome reporting (24) | reachable CLI (N100) | `scripts/paper_intent_report.py`, `tests/test_paper_intent_report_cli.py` |
| Paper ledger aggregation (24) | partial — `return_ratios` done (N90) | `bitpin/paper_ledger_report.py`, `scripts/paper_ledger_report.py` |
| Research report -> paper intents (39) | **no adapter (N97)** | §5 |
| Market regime detection (10) | classifier + out-of-sample eval done; pipeline wiring is an owner decision | `bitpin/market_regime*.py` |

The paper chain is therefore one link short of end to end:

```
memecoin research report  ->  intents JSONL  ->  paper_fill_sim  ->  ledger + intent journal
                            ^^^^^^^^^^^^^^                       ->  paper_ledger_report / paper_intent_report
                            MISSING (N97)
```

## 5. N97 — the research shortlist still cannot feed `--intents`

**Confirmed independently in this pass**, three measurements:

1. `scripts/paper_fill_sim.py:819` declares `--intents` with `required=True`;
   no script in `scripts/` or `bitpin/` writes such a file. The only occurrences
   of the string `--intents` outside the parser are the module docstring usage
   lines.
2. `bitpin/portfolio_replay.py:61 build_paper_buy_decisions` emits
   `{decision_received_at, symbol, side, quantity, decision_id, budget_quote,
   reference_ask, execution_mode, order_authorized}`.
   `bitpin/paper_fill_simulation.py:67 INTENT_FIELDS` accepts exactly
   `{symbol, notional_quote, decision_at, side, execution_mode,
   order_authorized}` and `paper_fill_simulation.py:243` refuses any extra key as
   `refused_unknown_intent_field`. `quantity`/`budget_quote` are not
   `notional_quote`; `decision_received_at` is not `decision_at`.
3. The inputs the projection needs already exist in the report:
   `bitpin/memecoin_research.py` carries `generated_at` (line 27, set at line
   611) and `paper_candidate_shortlist` (line 53, built at line 654), and
   `scripts/memecoin_research.py:1076` serialises the report with
   `asdict(report)`, so a saved report file contains both keys.

Effect: matrix row 39 ("connection to the real paper runner is incomplete") stays
open, and a user must hand-author JSONL to exercise the paper fill simulator.

## 6. Remaining open findings carried forward

| ID | Area | State in this pass |
|---|---|---|
| N97 | research report -> `--intents` adapter | open, re-confirmed §5 |
| N53 | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while 52 OpenHands audit records and their commits exist on this branch | open, re-confirmed |
| N91 | `docs/OPENHANDS_INTEGRATION_FA.md` has no concurrent-run reconciliation rule (`grep -i "concurrent\|reconcile\|fast-forward\|force-push"` -> no match) | open, re-confirmed |
| P6 | PR #1 body describes head `efe6811` / audited `08afce5`, but the branch head is `bf6ff60` | open, re-confirmed |

No open finding requires a secret, a paid service, or a live/order path.

## 7. Prioritized implementation plan with acceptance criteria

Priority is product value per unit of risk. Each item is one bounded capability,
safe with public data and paper-only output.

### P1 — close N97: research report -> paper intents adapter

Pure function plus an offline CLI that projects `build_paper_buy_decisions` onto
exactly `INTENT_FIELDS`. Acceptance criteria:

1. `notional_quote` comes from an explicit budget argument, never invented;
   `decision_at` comes from the report's real `generated_at`, never fabricated.
2. Only rows that pass the existing paper eligibility and `order_authorized is
   False` gates are emitted; every emitted row is `paper_only` and
   `order_authorized=false`.
3. `refused_unknown_intent_field` is **not** relaxed: emitted rows carry exactly
   `INTENT_FIELDS` and nothing else.
4. Byte-identical output for identical input; a report with a missing timestamp
   or a non-positive budget refuses with a named error and writes no file.
5. An end-to-end test runs the emitted intents through `scripts/paper_fill_sim.py`
   and asserts the paper-only gate accepts them.
6. The adapter imports no broker, runner, exchange client, wallet, or network
   module — asserted by an import-isolation test.
7. New tests in `tests/`, full suite green, no change to
   `INTENT_FIELDS` or to the gate in `bitpin/paper_fill_simulation.py`.

### P2 — N53 governance accuracy (documentation only)

Correct the engine-status statement so it matches observed provenance: OpenHands
runs produced audit records and commits on the permitted branch, the supervisor
workflow stays `contents: read`, and Phase 2 criteria are tracked per run. No
workflow permission change, no behaviour change.

### P3 — N91 concurrent-run rule (documentation only)

Add the reconciliation rule to `docs/OPENHANDS_INTEGRATION_FA.md`: re-fetch
before editing, fast-forward only, never force-push, never overwrite a concurrent
commit, and re-verify branch HEAD equals PR head SHA before the first write.

### P4 — P6 PR #1 body freshness

Refresh the body to the current head. No new PR, no merge, stays Draft.

## 8. Blockers

None that require a secret or a paid service. Two operational constraints:

- **Overlapping scheduled runs.** This repository is driven by scheduled agents.
  A second run can land a commit mid-audit. The next run must re-fetch and
  re-verify branch HEAD equals PR head SHA before editing, and must fast-forward
  only. This is the substance of N91.
- **Evidence limits that cannot be filled by code.** Benchmark series, return on
  capital, and portfolio risk metrics for matrix row 24 need wallet/equity data
  that the paper ledger does not contain; they stay declared unavailable rather
  than invented. Independent contract-risk verification is likewise not
  available, so `unknown` must stay fail-closed.

## 9. Next task

Implement **P1 — N97**: the research-report -> paper-intents adapter, so a saved
`scripts/memecoin_research.py --format json` report can drive
`scripts/paper_fill_sim.py --intents` without hand-authored JSONL. Then P2/P3/P4.
