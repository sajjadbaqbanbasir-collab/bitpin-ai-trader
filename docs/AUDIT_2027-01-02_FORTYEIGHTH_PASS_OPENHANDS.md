# Audit pass 48 — OpenHands read-only first-run audit

> Written by an AI agent (OpenHands) on behalf of the repository owner.
> This pass is **read-only**. No source, test, workflow, or configuration file was
> edited. The only file added is this audit.
> Audited head: `08afce5b829ee81c54832cb3224edb8dc0d6b3ed` on
> `feature/memecoin-intelligence-paper-first`.

## 1. Policy and invariants verified before any read

| Check | Evidence | Result |
|---|---|---|
| Policy files read first | `AGENTS.md`, `docs/OPENHANDS_INTEGRATION_FA.md` | PASS |
| Checked-out branch | `git rev-parse --abbrev-ref HEAD` = `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 open + Draft | `GET /pulls/1` -> `state=open`, `draft=true` | PASS |
| PR #1 base / head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `08afce5` = `git rev-parse HEAD` = `head.sha` | PASS |
| Only one PR exists | `GET /pulls?state=all` -> count `1` | PASS |
| `main` untouched | `origin/main` = `fe41db4`; no commit made to `main` in this session | PASS |
| No workflow grants write authority | `grep -rn "pull_request_target\|contents: write\|write-all" .github/workflows/` -> no match | PASS |
| Zero cost, no credential | Local test run + unauthenticated GitHub reads only | PASS |
| No live/order path touched | This pass changed no code | PASS |

`PR #1 mergeable=true`, `mergeable_state=unstable`. The `unstable` flag comes from
the manually triggered `Public market and RSS research` workflow, which is
`cancelled`; it is not a code check. All five code checks are green (§3).

## 2. Baseline measured in this session

Interpreter: `Python 3.13.15`.

```
python3 -m unittest discover -s tests
  -> Ran 3366 tests in 133.105s
  -> OK (skipped=21)                                  [exit 0]
```

Test ids loaded and de-duplicated with the standard loader: **3366 unique ids,
3366 executions, 0 duplicates** -> **3345 passed, 21 skipped, 0 failed, 0 errors**.

The 21 skips are the documented environment skips (8 root-only transaction
integration, 11 paper-first safety skips, 1 Windows junction, 1 deploy
staging-scope split across modules). The previous recorded baseline in the PR
body was 3357 at `7f003bb`; the head commit `08afce5` added 9 tests for N101, so
3366 is consistent, not a regression.

## 3. CI at the audited head

`GET /commits/08afce5/check-runs`:

| Check | Conclusion | Link |
|---|---|---|
| unittest (3.11) | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53289290920/job/165029799684 |
| unittest (3.12) | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53289290920/job/165029799361 |
| Analyze Python code | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53289290877/job/165029799416 |
| Free security scanners | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53289290946/job/165029799257 |
| CodeQL | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/165030411819 |
| Public market and RSS research | cancelled | manual workflow, not a code check |

## 4. What the product already contains

The repository is a mature codebase: 100 modules under `bitpin/`, 136 test
modules under `tests/`, 58,941 module LOC and 57,841 test LOC, on a branch with
859 commits. `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` maps 40 capability areas.
Most areas have working research components and tests; the rows that still carry
concrete, named gaps are the ones below.

| Area (matrix row) | State | Evidence |
|---|---|---|
| Paper fill simulation (22) | Working + tested | `bitpin/paper_fill_simulation.py`, `scripts/paper_fill_sim.py`, `tests/test_paper_fill_simulation.py` |
| Paper ledger aggregation (24) | Partial — `return_ratios` done (N90) | `bitpin/paper_ledger_report.py`, `scripts/paper_ledger_report.py`, `docs/PAPER_LEDGER_REPORT_FA.md` |
| Intent outcome journal (24) | Writable, durable, concurrent-safe (N101 closed) | `bitpin/paper_intent_journal.py` |
| Intent outcome reporting (24) | **Not reachable by a user (N100)** | §5 |
| Research report -> paper intents (39) | **No adapter (N97)** | §6 |
| Market regime detection (10) | Classifier + out-of-sample eval done; pipeline wiring is an owner decision | `bitpin/market_regime*.py` |

`N101` is confirmed closed by reading the code: `IntentOutcomeJournal.append`
takes an exclusive portable advisory lock (`fcntl.flock` / `msvcrt.locking`)
before the id check and holds it across the write, and `known_attempt_ids`
re-validates the cache against `(dev, inode, size, mtime)`.

## 5. N100 — the intent journal is written but no command can read it

**Confirmed.** `report_from_path` and `aggregate_intent_outcomes` in
`bitpin/paper_intent_journal.py` have no caller outside `tests/`:

```
grep -rn "report_from_path\|aggregate_intent_outcomes" --include=*.py . | grep -v ^./tests/
  -> only definitions inside bitpin/paper_intent_journal.py
ls scripts/paper_intent_report.py  -> No such file or directory
```

Effect: the fill, partial-fill, and refusal rates that
`aggregate_intent_outcomes` already computes cannot be produced by any command.
Matrix row 24's "fill rate / refusal rate" cell stays open. This matters because
the paper chain now records intent outcomes; without a reader the evidence is
write-only.

## 6. N97 — research shortlist cannot feed `--intents`

**Confirmed.** Two mismatches, both measured in code:

1. `scripts/paper_fill_sim.py` declares `--intents` with `required=True` and its
   help text says "JSONL of explicit paper-only order intents". The file must be
   hand-authored; no script generates it.
2. `bitpin/portfolio_replay.py:build_paper_buy_decisions` emits decisions with
   the shape `{decision_received_at, symbol, side, quantity, decision_id,
   budget_quote, reference_ask, execution_mode, order_authorized}`. The intent
   gate accepts only `INTENT_FIELDS = {symbol, notional_quote, decision_at, side,
   execution_mode, order_authorized}` and refuses any extra key as
   `refused_unknown_intent_field`. `quantity`/`budget_quote` do not map to
   `notional_quote`, and `decision_received_at` does not map to `decision_at`.

Effect: matrix row 39 ("connection to the real paper runner is incomplete")
stays open. The mapping is a pure, safe projection — no order path, no
credential.

## 7. Remaining open findings carried forward

| ID | Area | State |
|---|---|---|
| N97 | research report -> `--intents` adapter | open, confirmed §6 |
| N100 | intent-journal report CLI | open, confirmed §5 |
| N53 | governance accuracy (documentation) | open, carried forward |
| N91 | concurrent-run rule in the integration doc | open, carried forward |

No open finding requires a secret, a paid service, or a live/order path.

## 8. Prioritized implementation plan with acceptance criteria

Each task is one bounded capability, safe with public data and paper-only output.
Priority order is by product value per unit risk.

### P2 — close N100: `scripts/paper_intent_report.py`

New read-only CLI over `report_from_path`. Acceptance criteria:

1. Output carries `attempted`, `filled`, `partial_fill`, `refused`,
   `refused_by_status`, and the three rates (`fill_rate`, `refusal_rate`,
   `partial_fill_rate`) each with `denominator` and `unavailable_reason`;
   plus `basis="attempted_intents"`, `execution_mode="paper_only"`,
   `order_authorized=false`, `profitability_claim=false`.
2. `--format json|text`; JSON is deterministic byte-for-byte for identical input.
3. A zero-attempt journal renders `null` rates with `unavailable_reason`, never `0`.
4. A missing, unreadable, truncated, tampered, duplicate-id, or oversized journal
   exits non-zero with a named error and prints no partial rate.
5. The ledger report's absence invariants (`tests/test_paper_ledger_report.py`)
   are untouched and still pass.
6. New tests in `tests/test_paper_intent_report_cli.py`; full suite green.

### P3 — close N97: research report -> paper intents adapter

Pure function plus a CLI that projects `build_paper_buy_decisions` onto
`INTENT_FIELDS`. Acceptance criteria:

1. `notional_quote` comes from an explicit budget, never invented;
   `decision_at` comes from the report's real timestamp, never fabricated.
2. Only rows that pass the existing paper eligibility and `order_authorized is
   False` gates are emitted; every emitted row is `paper_only` and
   `order_authorized=false`.
3. `refused_unknown_intent_field` is **not** relaxed: emitted rows carry exactly
   `INTENT_FIELDS`.
4. Byte-identical output for identical input; a report with a missing timestamp or
   non-positive budget refuses with a named error.
5. New tests plus an end-to-end test that the emitted intents run through
   `paper_fill_sim`; full suite green.

### P4 — N53 governance accuracy (documentation)
Correct the governance statements that the matrix and integration doc flag as
inaccurate. Documentation only; no behavior change.

### P5 — N91 concurrent-run rule (documentation)
Add the concurrent-run reconciliation rule to `docs/OPENHANDS_INTEGRATION_FA.md`:
re-fetch, fast-forward only, never overwrite a concurrent commit.

### P6 — PR #1 body freshness
Refresh the PR body to the current head. No new PR, no merge, stays Draft.

## 9. Blockers

None that require a secret or a paid service. One operational constraint:

- **Overlapping automated runs.** This repository is driven by scheduled agents.
  Concurrent runs must reconcile by fetch + fast-forward only, never force-push.
  A second run can land a commit mid-audit; the next run must re-verify the
  branch HEAD equals the PR head before editing.

## 10. Next task

Implement **P2 — N100**: `scripts/paper_intent_report.py`, so the fill and
refusal rates the journal already computes become reachable by a user. Then P3
(N97).
