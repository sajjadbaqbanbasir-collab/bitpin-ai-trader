# Audit pass 52 — OpenHands read-only audit

> Written by an AI agent (OpenHands) on behalf of the repository owner.
> This pass was **read-only**: no code, test, workflow, credential, exchange, or
> `main` change was made. The only file written is this audit record.
> Audited head: `cf1d8db3e552c08b3690efed4d395dc28837da81` on
> `feature/memecoin-intelligence-paper-first`.

## 1. Policy and invariants verified before any read

| Check | Evidence | Result |
|---|---|---|
| Policy files read first | `AGENTS.md`, `docs/OPENHANDS_INTEGRATION_FA.md` from the feature branch (both absent on `main`) | PASS |
| Checked-out branch | `git rev-parse --abbrev-ref HEAD` = `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 open + Draft | `gh pr view 1` -> `state=OPEN`, `isDraft=true` | PASS |
| PR #1 base / head | `baseRefName=main`, `headRefName=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `cf1d8db` = `git rev-parse HEAD` = `headRefOid` | PASS |
| `main` untouched | this pass made no commit to `main`; `origin/main` = `fe41db4` | PASS |
| Zero cost, no credential | local `unittest` runs, local CLI runs over `/tmp` fixtures, authenticated GitHub reads only | PASS |
| No live/order path | every command exercised was `paper_only`; no broker, runner, wallet, or exchange call | PASS |

## 2. Baseline measured in this session

Interpreter `Python 3.13.15`, clean working tree at `cf1d8db`.

```
python3 -m unittest discover -s tests
  -> Ran 3414 tests in 136.011s
  -> OK (skipped=21)                                   [exit 0]
```

Test ids loaded through the standard loader and de-duplicated: **3414 unique ids,
3414 executions, 0 duplicates** -> 3393 passed, 21 skipped, 0 failed, 0 errors.
This matches the count recorded at pass 51, so no drift exists at this head.

CI on this head is green: `Python tests` (run 53315901045), `CodeQL security
analysis` (53315901044), `free-security-scans` (53315901058).

## 3. Independent reachability audit of the paper-first chain

The product story is "public data -> research report -> paper intent -> simulated
fill -> ledger/intent journal -> report". Each arrow was checked by looking for a
product (non-test) caller, then exercised by running the command.

| Link | Product command | Reachable | Evidence |
|---|---|---|---|
| public market read | `scripts/memecoin_research.py` | yes | `create_public_market_client()` wraps `BitpinClient` unauthenticated |
| report -> paper intents | `scripts/paper_intent_project.py` | yes | N97, pass 51 |
| **recorded book evidence** | **none** | **NO** | see §4 |
| intents + recorded book -> fill | `scripts/paper_fill_sim.py` | yes, but starved of input | §4 |
| ledger -> aggregates | `scripts/paper_ledger_report.py` | yes | verified in §5 |
| intent journal -> rates | `scripts/paper_intent_report.py` | yes | verified in §5 |

## 4. New finding N102 — no product command records public book evidence

`scripts/paper_fill_sim.py` accepts exactly one recorded book source. Two of the
three routes cannot produce a fill from public data:

1. `--report` is refused **by safety design**. `bitpin/memecoin_research.py:445`
   strips `bid_levels`, `ask_levels`, `recent_trades`, `candles_by_timeframe`
   before writing a candidate, so the report route has no book to price against.
   Measured:

   ```
   $ python3 scripts/paper_fill_sim.py --report report.json --intents intents.jsonl --latency-seconds 0
   Intents: 1; filled: 0; partial: 0; refused: 1
   Refusal counts: refused_snapshot_without_levels=1
   Report snapshots without levels: 1 (--report carries no book by safety design; --journal is the recorded-book replay route)
   ```

2. `--snapshots` requires a hand-authored JSONL. The only end-to-end `filled`
   evidence in the suite is `tests/test_paper_intent_projection.py:73`, which
   builds its snapshot literals by hand. No product command writes that file.

3. `--journal` is the documented recorded-book route and it works, but nothing in
   the product writes a market journal. Measured:

   ```
   $ grep -rn "JsonlMarketJournal(\|make_journal_sink(\|make_async_journal_sink(" --include=*.py bitpin scripts
   bitpin/market_journal.py:604:def make_journal_sink(journal, symbol):
   bitpin/market_journal.py:763:def make_async_journal_sink(journal, symbol, max_queue=1000):
   ```

   Two hits, both definitions. Zero construction sites outside `tests/`.
   `bitpin/websocket_research.py` emits the right event kinds
   (`rest_initial_order_book`, `websocket_order_book_snapshot`,
   `rest_resync_order_book`) through an `event_sink`, but no product script
   constructs that collector either, and no product script connects the sink to
   `JsonlMarketJournal`.

The downstream half is not theoretical. A journal record written through
`JsonlMarketJournal` does produce a real paper fill:

```
$ python3 scripts/paper_fill_sim.py --journal book.jsonl --intents intents3.jsonl \
      --latency-seconds 0 --as-of 1700000002.5 --format text \
      --ledger ledger.jsonl --intent-journal ij.jsonl
Intents: 1; filled: 1; partial: 0; refused: 0
Refusal counts: filled=1
Simulated spent quote: 100.00000000; net quote: -0.89910089910089910089910090
Ledger: ok (appended 1, duplicates 0)
Intent journal: ok (appended 1, duplicates 0, not journalable 0)
```

Effect: matrix rows 22, 23 and 39 keep "evidence exists but is only produced by
test fixtures" status. A user cannot run the paper-first product end to end with
a product command chain; the paper fill simulator has never consumed a book that
a product command recorded.

Neither `--report` nor `--snapshots` should be "fixed" to accept level-less
data. The missing piece is a producer, not a relaxation of the reader.

## 5. Downstream links verified working (no change needed)

Both report CLIs read the outputs of the run above without modification:

```
$ python3 scripts/paper_ledger_report.py --ledger ledger.jsonl --format text
paper ledger report: status=insufficient_sample
reason: 1 record(s) is below min_records=5 ...
records=1 filled=1 partial_fill=0 min_records=5

$ python3 scripts/paper_intent_report.py --journal ij.jsonl --format text
paper intent journal report: status=ok
attempted=1 filled=1 partial_fill=0 refused=0
fill_rate=1.000000 (n=1)
```

The fail-closed sample floor (`insufficient_sample` at 1 record) is correct
behaviour and was not weakened.

## 6. Open findings carried forward

| ID | Area | State |
|---|---|---|
| N102 | no product command records public book evidence, so the paper chain cannot be exercised end to end from public data | **new**, P1 below |
| N103 | `bitpin/panel_research.py` renders the research snapshot but not the paper ledger/intent reports, so paper outcomes have no panel view | **new**, P2 below |
| N53 | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still claims no coding-agent runtime is connected while 52 audit records exist on this branch | open, carried |
| N91 | `docs/OPENHANDS_INTEGRATION_FA.md` has no concurrent-run reconciliation rule (`grep -i "reconcile\|fast-forward\|force-push"` returns nothing) | open, carried |
| P6 | PR #1 body describes an older head than the branch head | open, carried |

None of them needs a secret, a paid service, or a live/order path.

## 7. Prioritized plan for the next runs

### P1 — N102 public book recorder (code capability)

Add the missing producer. Smallest complete shape:

| Piece | Role |
|---|---|
| `bitpin/public_book_record.py` | pure, injected-client recorder: turn one public REST order-book response into journal records through `make_journal_sink(JsonlMarketJournal(...), symbol)` |
| `scripts/paper_book_record.py` | reachable CLI: `--symbols`, `--journal`, `--depth-levels`, `--max-symbols`, `--format json\|text` |
| `tests/test_public_book_record.py` | focused tests, including one end-to-end run into `scripts/paper_fill_sim.py --journal` |

Acceptance criteria:

1. Recording N usable symbols writes exactly N journal records of kind
   `rest_initial_order_book`, each with `schema_version=1`,
   `source=bitpin_public_market`, `status=recorded`, and `received_at >=
   source_timestamp`.
2. End to end: a recorder-produced journal fed to `scripts/paper_fill_sim.py
   --journal` with an aligned decision time yields `filled`, a ledger row, and an
   intent-journal row. This is the first `filled` evidence in the repository that
   originates from a product command rather than a test fixture.
3. Fail-closed refusals, each named and asserted: one-sided or empty book,
   order-book fetch raising, unknown/inactive market, malformed level rows,
   non-monotonic clock. A refused symbol writes no journal record and does not
   abort the other symbols.
4. Unauthenticated only: the recorder never sends credentials and never reads a
   token; a credential-shaped key in an upstream payload is not persisted
   (`JsonlMarketJournal._SECRET_PARTS` already enforces this, and the test
   asserts it).
5. Read-only isolation: an AST import test asserts the new module and CLI import
   no broker, runner, wallet, LLM, notification, or network-credential module. The
   CLI is not an order entrypoint and is not described as one.
6. Output carries `execution_mode="paper_only"`, `order_authorized=false`,
   `profitability_claim=false`; exit 0 when every symbol recorded, non-zero when
   nothing was recorded.
7. Determinism: with a fixed clock and fixed client, two runs differ only in
   `event_id`, which the journal generates per record.
8. No test reads the network: the client is injected as an in-memory double, so
   the real code path runs without I/O.
9. Matrix rows 22, 23 and 39 updated with the new evidence, and the full suite
   green.

### P2 — N103 paper outcomes in the panel (code capability)

Render the paper ledger report and intent report in `bitpin/panel_research.py`
with the same fail-closed rules the CLIs use: `null`-not-zero aggregates, named
refusal statuses, no secret echo. Acceptance: a panel test renders a healthy
report, a missing file, and a corrupt file, and asserts the panel never turns an
unavailable aggregate into `0`.

### P3 — N53 engine-status accuracy (documentation only)

Correct the claim at `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` so it matches
observed provenance. No workflow permission change, no behaviour change.

### P4 — N91 concurrent-run rule (documentation only)

Add the reconciliation rule to `docs/OPENHANDS_INTEGRATION_FA.md`: re-fetch
before editing, fast-forward only, never force-push, re-verify branch HEAD equals
PR head SHA before the first write.

### P5 — P6 PR #1 body freshness

Refresh the body to the current head. No new PR, no merge, stays Draft.

### P6 — matrix row 10 regime wiring (owner decision)

Market regime detection has a classifier and an out-of-sample evaluation, but
wiring it into the paper pipeline changes product behaviour, so it needs an
explicit owner decision rather than an agent choice.

## 8. Blockers

None that require a secret or a paid service. Two standing limits:

- **Network reachability for live evidence.** The recorder can be fully tested
  offline with an injected client, but producing one real recorded journal
  requires outbound access to Bitpin's public REST endpoints. If the runner
  sandbox has no egress, the capability ships verified against an injected
  client and the live evidence stays unavailable rather than simulated and
  presented as real.
- **Evidence limits that cannot be filled by code.** Benchmark series, return on
  capital, and portfolio risk metrics for matrix row 24 need wallet/equity data
  the paper ledger does not hold, so they stay declared unavailable.

## 9. Next task

Implement **P1 — N102**: `bitpin/public_book_record.py` plus
`scripts/paper_book_record.py`, with `tests/test_public_book_record.py`
including the recorder-to-simulator end-to-end test.
