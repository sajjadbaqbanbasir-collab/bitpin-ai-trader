# Audit pass 51 — OpenHands read-only audit, then N97 closed

> Written by an AI agent (OpenHands) on behalf of the repository owner.
> The audit phase of this pass was **read-only**. The only code written
> afterwards implements the pre-planned P1 item (N97) on
> `feature/memecoin-intelligence-paper-first`. No workflow, credential, exchange,
> or `main` change was made.
> Audited base head: `e5f7504a3d5c3e744568d55b3517c8809099708f` on
> `feature/memecoin-intelligence-paper-first`.

## 1. Policy and invariants verified before any read

| Check | Evidence | Result |
|---|---|---|
| Policy files read first | `AGENTS.md`, `docs/OPENHANDS_INTEGRATION_FA.md` (fetched from the feature branch; absent on `main`) | PASS |
| Checked-out branch | `git rev-parse --abbrev-ref HEAD` = `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 open + Draft | `GET /pulls/1` -> `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base / head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `e5f7504` = `git rev-parse HEAD` = `head.sha` | PASS |
| `main` untouched | this pass made no commit to `main`; `origin/main` = `fe41db4` | PASS |
| Zero cost, no credential | local `unittest` runs plus authenticated GitHub reads only | PASS |
| No live/order path | the projection imports no broker, runner, exchange, wallet, or network module (asserted in tests) | PASS |

`mergeable=true`, `mergeable_state=clean`.

## 2. Baseline measured in this session

Interpreter: `Python 3.13.15`. Working tree clean at `e5f7504`.

```
python3 -m unittest discover -s tests
  -> Ran 3388 tests in 136.025s
  -> OK (skipped=21)                                  [exit 0]
```

Test ids loaded through the standard loader and de-duplicated: **3388 unique ids,
3388 executions, 0 duplicates** -> 3367 passed, 21 skipped, 0 failed, 0 errors.
Identical to the count recorded at pass 50, so no drift existed at this head.

## 3. N97 re-confirmed independently in this pass

1. `grep -rn '\-\-intents' --include=*.py .` shows the flag only in
   `scripts/paper_fill_sim.py:819` (`required=True`) and in test files. No
   product command produced that file.
2. `grep -rn "INTENT_FIELDS" --include=*.py .` shows one definition
   (`bitpin/paper_fill_simulation.py:67`) and one consumer
   (`paper_fill_simulation.py:243`, the `refused_unknown_intent_field` guard).
   Nothing mapped a research report onto it.
3. `bitpin/portfolio_replay.py:61 build_paper_buy_decisions` emits
   `quantity`/`budget_quote`/`decision_received_at`, none of which is an
   `INTENT_FIELDS` key, so a builder decision was not a simulator intent.

Effect: matrix row 39 stayed open and a user had to hand-author JSONL to exercise
the paper fill simulator.

## 4. What was implemented

**P1 / N97 — research report -> paper intents projection.**

| File | Role |
|---|---|
| `bitpin/paper_intent_projection.py` | pure, offline `project_paper_intents` + `intents_to_jsonl` |
| `scripts/paper_intent_project.py` | reachable CLI that writes the `--intents` file |
| `tests/test_paper_intent_projection.py` | 26 tests, including an end-to-end run through `scripts/paper_fill_sim.py` |
| `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` | N97 and row 39 flipped to closed with evidence |

The chain now has no missing link:

```
memecoin research report  ->  paper_intent_project.py  ->  intents JSONL
                          ->  paper_fill_sim --intents   ->  ledger / intent journal
                                                          ->  paper_ledger_report / paper_intent_report
```

How each acceptance criterion from pass 50 is met:

1. `notional_quote` is the decision's own `budget_quote`, truncated (not rounded)
   to eight decimal places, so a projection can never exceed the named budget.
   `decision_at` is the report's real `generated_at`. Both are asserted.
2. Only rows that pass the report shortlist *and* their screening gate with
   `order_authorized is False` reach the output; the builder is reused, not
   re-implemented. Every emitted row is `paper_only` / `order_authorized=false`.
3. Emitted rows carry exactly `INTENT_FIELDS`; `_intent_row` raises
   `PaperIntentProjectionError` otherwise, and a test proves the simulator still
   answers `refused_unknown_intent_field` to a row with an extra key. Neither
   `INTENT_FIELDS` nor the gate was touched.
4. Output is byte-identical for identical input (sorted keys, truncation instead
   of float formatting). A report with no usable timestamp, a non-positive or
   float budget, or an invalid quote asset is refused by name and `--out` is not
   written -- the writer uses a temporary file plus `os.replace`, so a refusal
   leaves nothing behind (asserted by directory listing).
5. An end-to-end test feeds the emitted file to `scripts/paper_fill_sim.py` and
   asserts `filled` with the intent stage `passed`; a thin-book variant asserts
   `partial_fill`, so the adapter is shown not to inflate depth.
6. An AST import-isolation test asserts neither new file imports any broker,
   runner, exchange, wallet, LLM, notification, or network module. A runtime
   check after `import bitpin.paper_intent_projection` shows no such module in
   `sys.modules`.
7. All new tests live in `tests/`; the full suite is green (§5).

Manual evidence, run as a shell command rather than through the tests:

```
$ python3 scripts/paper_intent_project.py --report /tmp/report_demo.json \
      --quote-asset USDT --budget-quote 1000 --out /tmp/demo_intents.jsonl --format text
paper intent projection: status=projected
intent: DOGE_USDT notional_quote=100.00000000
execution_mode=paper_only order_authorized=False profitability_claim=False

$ cat /tmp/demo_intents.jsonl
{"decision_at": 1234.0, "execution_mode": "paper_only", "notional_quote": "100.00000000",
 "order_authorized": false, "side": "buy", "symbol": "DOGE_USDT"}

$ python3 scripts/paper_fill_sim.py --snapshots /tmp/demo_snap.jsonl \
      --intents /tmp/demo_intents.jsonl --latency-seconds 0
status completed | 1 intent | stage0 passed
```

## 5. Post-change baseline

```
python3 -m unittest discover -s tests
  -> Ran 3414 tests in 136.547s
  -> OK (skipped=21)                                  [exit 0]
```

**3414 unique ids, 3414 executions, 0 duplicates** -> 3393 passed, 21 skipped,
0 failed, 0 errors. Baseline 3388 + 26 new tests = 3414, so nothing else moved.

## 6. Remaining open findings

| ID | Area | State in this pass |
|---|---|---|
| N53 | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` still states that no verified, free-to-run coding agent runtime is connected, while 51 OpenHands audit records and their commits exist on this branch | open, carried forward |
| N91 | `docs/OPENHANDS_INTEGRATION_FA.md` has no concurrent-run reconciliation rule | open, carried forward |
| P6 | PR #1 body describes an older head than the branch head | open, carried forward |

None of them needs a secret, a paid service, or a live/order path.

## 7. Prioritized plan for the next runs

### P2 — N53 governance accuracy (documentation only)

Correct the engine-status statement so it matches observed provenance: OpenHands
runs produced audit records and commits on the permitted branch, the supervisor
workflow stays `contents: read`, and Phase 2 criteria are tracked per run. No
workflow permission change, no behaviour change. Acceptance: the document states
no capability it cannot evidence, and `grep` for the old "no runtime is
connected" claim returns nothing.

### P3 — N91 concurrent-run rule (documentation only)

Add the reconciliation rule to `docs/OPENHANDS_INTEGRATION_FA.md`: re-fetch
before editing, fast-forward only, never force-push, never overwrite a concurrent
commit, and re-verify branch HEAD equals PR head SHA before the first write.
Acceptance: `grep -i "reconcile\|fast-forward\|force-push"` matches, and the rule
names the exact invariant this repository relies on.

### P4 — P6 PR #1 body freshness

Refresh the body to the current head. No new PR, no merge, stays Draft.

### Then — matrix row 10 pipeline wiring (owner decision)

Market regime detection has a classifier and an out-of-sample evaluation, but
wiring it into the paper pipeline changes product behaviour, so it needs an
explicit owner decision rather than an agent choice.

## 8. Blockers

None that require a secret or a paid service. Two standing operational limits:

- **Overlapping scheduled runs.** A second run can land a commit mid-audit. This
  run re-fetched and re-verified that branch HEAD equals PR head SHA before the
  first write, and fast-forwarded only.
- **Evidence limits that cannot be filled by code.** Benchmark series, return on
  capital, and portfolio risk metrics for matrix row 24 need wallet/equity data
  the paper ledger does not hold, so they stay declared unavailable rather than
  invented. Independent contract-risk verification is likewise unavailable, so
  `unknown` stays fail-closed.

## 9. Next task

Implement **P2 — N53**: correct the engine-status statement in
`docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md`, then P3 and P4.
