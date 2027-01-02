# Audit pass 49 — OpenHands implementation run: N100 closed

> Written by an AI agent (OpenHands) on behalf of the repository owner.
> This pass performed the read-only invariant audit first, then implemented one
> bounded product capability. No `main` commit, no PR state change, no
> credential, no live path, no paid service.
> Branch: `feature/memecoin-intelligence-paper-first`.
> Base head at the start of the pass: `efe68116241c7f1902ffc18306cbea7da8c0f8cb`.

## 1. Invariants verified before any write

| Check | Evidence | Result |
|---|---|---|
| Policy files read first | `AGENTS.md`, `docs/OPENHANDS_INTEGRATION_FA.md` on the feature branch | PASS |
| Checked-out branch | `git rev-parse --abbrev-ref HEAD` = `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 open + Draft | `GET /repos/.../pulls/1` -> `state=open`, `draft=true` | PASS |
| PR #1 base / head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `efe6811` = `git rev-parse HEAD` = `head.sha` | PASS |
| `mergeable` | `true`, `mergeable_state=clean` | PASS |
| `main` untouched | `origin/main` = `fe41db4`; nothing committed to `main` in this pass | PASS |
| Zero cost | local Python + unauthenticated GitHub reads only | PASS |
| No credential, no order path | new code reads one local journal file and prints a report | PASS |

## 2. Baseline measured before editing

Interpreter `Python 3.13.15`, command `python3 -m unittest discover -s tests`:

```
Ran 3366 tests in 131.278s
OK (skipped=21)                                      [exit 0]
```

3366 unique ids = 3366 executions, 0 duplicates: 3345 passed, 21 skipped,
0 failed, 0 errors. Identical to the baseline recorded at pass 48, so no drift.

## 3. Capability implemented: N100 — read-only intent-outcome report CLI

**Finding (pass 48).** `bitpin/paper_intent_journal.py` computed fill,
partial-fill and refusal rates over the attempted-intent denominator, but
`report_from_path` and `aggregate_intent_outcomes` had no caller outside
`tests/`. The paper chain recorded intent outcomes into a write-only file, so
product traceability matrix row 24 could not produce a fill or refusal rate.

**Change.** `scripts/paper_intent_report.py` is a new offline, read-only CLI over
`report_from_path`:

```
python scripts/paper_intent_report.py --journal PATH [--format json|text]
```

It reports `attempted`, `filled`, `partial_fill`, `refused`,
`refused_by_status`, and `fill_rate` / `refusal_rate` / `partial_fill_rate`, each
with `denominator` and `unavailable_reason`. Every output keeps
`basis="attempted_intents"`, `execution_mode="paper_only"`,
`order_authorized=false`, `profitability_claim=false`.

Behavior locked by tests:

- An existing journal with zero rows reports `null` rates with
  `unavailable_reason="no_attempted_intents"` and exit code 4 — never `0`, which
  would claim a measurement that was never made.
- A missing, unopenable, non-regular, multi-link, or oversized journal is
  `refused_unreadable_journal`; a truncated, tampered, schema-mismatched, or
  duplicate-id journal is `refused_corrupt_journal`. Both exit 5, print the
  reader's exact `refused_journal_*` name, and print no count and no rate.
- JSON output is byte-identical across runs for identical input, the source
  journal's size/mtime/content are unchanged, and the CLI reuses the package
  reader instead of reimplementing it, so the journal module has a real caller.

Nothing in the change touches an exchange client, broker, runner, wallet,
credential, network, or order path; an import-isolation test asserts that.

### Evidence

```
python3 scripts/paper_intent_report.py --journal /tmp/smoke/intents.jsonl
  status=ok attempted=3 filled=1 partial_fill=1 refused=1
  fill_rate=0.6666666666666666 refusal_rate=0.3333333333333333
  partial_fill_rate=0.3333333333333333                       [exit 0]

python3 scripts/paper_intent_report.py --journal /tmp/smoke/nope.jsonl
  status=refused_unreadable_journal
  error=refused_journal_read:FileNotFoundError                [exit 5]
```

## 4. Tests and full-suite result after the change

```
python3 -m unittest tests.test_paper_intent_report_cli
  Ran 22 tests in 0.401s -> OK

python3 -m unittest discover -s tests
  Ran 3388 tests in 131.650s
  OK (skipped=21)                                            [exit 0]
```

Unique ids 3388 = executions 3388, 0 duplicates: 3367 passed, 21 skipped,
0 failed, 0 errors. The delta from the baseline is exactly the 22 new tests.

The pre-existing `tests/test_paper_ledger_report.py` invariants (including the
`intent_outcome_coverage="unavailable_from_ledger"` and
`benchmark_coverage="unavailable_from_ledger"` assertions) still pass unchanged,
so the ledger report's absence claims were not weakened.

## 5. Files changed

| File | Change |
|---|---|
| `scripts/paper_intent_report.py` | new read-only CLI (N100) |
| `tests/test_paper_intent_report_cli.py` | new: 22 tests |
| `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` | N100 marked closed with evidence; row 24 references the new CLI |

## 6. Remaining open findings

| ID | Area | State |
|---|---|---|
| N97 | research report -> `--intents` adapter | open, confirmed at pass 48 |
| N53 | governance accuracy (documentation) | open, carried forward |
| N91 | concurrent-run rule in the integration doc | open, carried forward |
| P6 | PR #1 body freshness | open |

No open finding requires a secret, a paid service, or a live/order path.

## 7. Next task

Implement **P3 — N97**: a pure function plus CLI that projects
`bitpin.portfolio_replay.build_paper_buy_decisions` onto the closed
`INTENT_FIELDS` set of `bitpin.paper_fill_simulation`, so a research shortlist can
feed `scripts/paper_fill_sim.py --intents` without hand-authored JSONL.
Acceptance criteria stay as written in
`docs/AUDIT_2027-01-02_FORTYEIGHTH_PASS_OPENHANDS.md` §8 (explicit budget, real
timestamp, `order_authorized=false` rows only, no relaxation of
`refused_unknown_intent_field`, byte-identical determinism, end-to-end run
through `paper_fill_sim`).
