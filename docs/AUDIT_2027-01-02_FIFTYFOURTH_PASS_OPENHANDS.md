# Audit pass 54 — read-only first-run audit of this OpenHands session

Date: 2027-01-02. Branch: `feature/memecoin-intelligence-paper-first`.
Scope of this pass: **read-only**. No source, test, workflow or configuration file was edited.

## 1. Preflight — required policy files and safety invariants

| Check | Evidence | Result |
|---|---|---|
| `AGENTS.md` read before any action | 42 lines, present on the feature branch only | PASS |
| `docs/OPENHANDS_INTEGRATION_FA.md` read before any action | 43 lines | PASS |
| Checked-out branch | `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` -> `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `58bdd7fa767b32de25147d10f221756a95905243` on both | PASS |
| Only one PR exists | `GET /pulls?state=all` -> 1 entry (`#1`) | PASS |
| `main` untouched | `fe41db420f1d95ffd14de9c38930e99591db5dd7`, unprotected, not moved by this pass | PASS |
| No workflow grants write authority | `grep -rn "pull_request_target\|contents: write\|write-all\|permissions: write" .github/workflows/` -> no match; `python-tests.yml` is `contents: read`, supervisor is `contents: read` + `pull-requests: read` | PASS |
| Zero cost, no credentials | local stdlib test run, `git`/`gh` read-only API calls, no payment, no key | PASS |
| No live/order path touched | this pass changed no code; the only write is this document | PASS |

## 2. Measured baseline at the audited head `58bdd7f`

Local interpreter: CPython 3.13.15. Command:

```
python3 -m unittest discover -s tests -p 'test_*.py'
  -> Ran 3429 tests in 135.000s
  -> FAILED (failures=1, skipped=21)
```

Unique test ids: 3429; total executions: 3429; duplicates: 0 (suite walked
programmatically with `unittest.defaultTestLoader`).
=> **3407 passed, 1 failed, 21 skipped, 0 errors.**

The same shape is reported by CI on this exact head:

| Workflow | Run | Conclusion |
|---|---|---|
| Python tests (3.11 + 3.12) | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53329745419 | **failure** (`Ran 3429 tests`, `failures=1, skipped=21`) |
| CodeQL security analysis | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53329745154 | success |
| free-security-scans | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53329745146 | success |

## 3. N105 — the PR head is red (new, blocking, P0)

`tests/test_research_paper_intents.py::ResearchPaperIntentTests::
test_emitted_intent_passes_paper_fill_cli` fails deterministically, locally and in
CI: `AssertionError: 0 != 1` on `payload["summary"]["filled"]`.

Root cause, measured by replaying the CLI chain by hand (no repository edit):

```
$ python3 scripts/research_report_to_paper_intents.py report.json \
    --quote-asset USDT --quote-cash 1000 --output intents.jsonl
{"decision_at":1700000000.25,...,"notional_quote":"100.0",...}

$ python3 scripts/paper_fill_sim.py --snapshots snap.jsonl --intents intents.jsonl \
    --latency-seconds 0 --queue-ahead-ratio 0 --max-snapshot-age-seconds 120
status=refused_cost_model
reason="cost model status unknown_price: snapshot mid_price is missing or not a positive finite str/Decimal"
```

The fixture snapshot carries `bid_levels`/`ask_levels` but no `mid_price`.
`bitpin/execution_feasibility.py:289` refuses a snapshot without an explicit
positive `mid_price` (`STATUS_UNKNOWN_PRICE`) on purpose: the fill cost model never
estimates a mid silently. Every other `--snapshots` fixture in the repository
declares one (`tests/test_paper_fill_sim_cli.py:36`,
`tests/test_paper_intent_projection.py:72`).

**The production code is correct; the fixture is defective.** Adding
`"mid_price": "10.0"` to the fixture and keeping `observed_at=1699999999.9`
reproduces `filled=1` (verified in a temporary directory). With the *original*
`observed_at=1700000001.0` the simulator answers
`refused_no_recorded_snapshot` ("no recorded snapshot exists at or before the
decision time"), so the timestamp correction in `58bdd7f` was right and only the
`mid_price` field is still missing.

Consequence to record honestly: commit `58bdd7f` was pushed with a red test, and
the pass-53 report's claim of local validation did not hold. N102 stays
**Implemented, not Accepted** until this head is green.

## 4. N104 — two divergent research-to-intent projections (new, P1)

The repository now contains two parallel implementations of the same product
capability, and only one of them is documented:

| Path | Module | CLI contract | Refusals | Documented |
|---|---|---|---|---|
| N97 path | `bitpin/paper_intent_projection.py` (`project_paper_intents`, status envelope, notional truncated to 8 dp) | `scripts/paper_intent_project.py`: `--report`, `--quote-asset`, `--budget-quote`, `--out`, `--max-positions`, `--allocation-pct`, `--format`, exits 0/2/4/5 | named `refused_*` statuses in an envelope | yes (matrix, audit pass 51) |
| Duplicate | `bitpin/research_paper_intents.py` (`build_research_paper_intents`, raises, no truncation, no status envelope) | `scripts/research_report_to_paper_intents.py`: positional report, `--quote-cash`, `--output`, `--fee` | exceptions | **no reference in any doc** |

`grep -rn "paper_intent_projection\|research_paper_intents" --include=*.py --include=*.md .`
shows the duplicate is referenced only by its own CLI and its own test. The
matrix statement that `project_paper_intents` is "the only mapping" is therefore
no longer true, and the failing test in section 3 lives on the duplicate path,
so the duplicate is also the path with the weaker guarantees and the worse
fixture discipline.

## 5. Carried findings re-confirmed

| ID | Evidence measured this pass | State |
|---|---|---|
| N103 | `grep -rn "paper_ledger_report\|paper_intent_report" bitpin/ scripts/` returns no consumer outside the two report modules and their CLIs; `bitpin/panel_research.py` renders the research snapshot only | open (row 24/29 gap) |
| N53 | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still says "No verified, free-to-run coding agent runtime is currently connected", while 56 `docs/AUDIT_*OPENHANDS.md` records and their commits exist on this branch | open |
| N91 | `grep -in "reconcil\|fast-forward\|force-push\|concurrent" docs/OPENHANDS_INTEGRATION_FA.md` -> no match | open |
| P6 | PR #1 body describes head `e5f7504`; the branch head is `58bdd7f` | open |
| N102 | `tests/test_public_book_record.py:123` recorder -> journal -> `paper_fill_sim --journal` yields `filled`, and it passes in the full suite; the recorder output carries `bids`/`asks`, and the journal adapter derives the mid under `MID_POLICY_ALLOW_BOOK_DERIVED` | implemented, not accepted until CI is green |

## 6. Prioritized plan with acceptance criteria

### P0 — N105 restore a green head (test-only, smallest possible change)

Add the missing `mid_price` to the one fixture in
`tests/test_research_paper_intents.py`; do not touch `bitpin/execution_feasibility.py`
or any fail-closed rule.

Acceptance criteria:

1. `python3 -m unittest tests.test_research_paper_intents` -> exit 0.
2. Full suite: 3429 tests, 0 failures, 0 errors, 21 skipped, on 3.13 locally.
3. CI `Python tests` green on both 3.11 and 3.12 for the new head.
4. `git diff` for the commit touches only `tests/test_research_paper_intents.py`.
5. No production module, workflow, or permission changes in the diff.

### P1 — N104 one projection, one contract

Make the duplicate CLI a thin compatibility wrapper over
`bitpin.paper_intent_projection.project_paper_intents`, keeping its published
flags and mapping the documented `refused_*` statuses onto the same non-zero exit
codes; delete the duplicate mapping logic from `bitpin/research_paper_intents.py`
(or reduce it to documented re-exports).

Acceptance criteria:

1. Exactly one call site of `build_paper_buy_decisions` outside
   `bitpin/portfolio_replay.py` itself, proven by `grep`.
2. Wrapper and direct CLI agree byte-for-byte on intents for identical input.
3. Refusal behaviour preserved and named: unsafe report (`execution_mode != paper_only`,
   `order_authorized != false`), missing `generated_at`, non-positive budget.
4. `tests/test_research_paper_intents.py` keeps covering the wrapper contract,
   with the corrected `mid_price` fixture proven to reach `filled=1`.
5. Matrix N97 row corrected so it no longer claims a single caller when two CLIs exist.
6. Full suite green; no safety rule weakened.

### P2 — N103 paper outcomes in the panel (code capability, rows 24 and 29)

Render `bitpin/paper_ledger_report.py` and `bitpin/paper_intent_journal.py`
aggregates in `bitpin/panel_research.py` through a versioned snapshot block, with
the same fail-closed rules the CLIs use.

Acceptance criteria:

1. A healthy ledger renders totals; a missing file renders a named
   `unavailable` status; a corrupt/truncated ledger renders `refused_*`.
2. Unavailable aggregates are `null`, never `0`; no `fill_rate` is invented when
   `attempted_intents == 0`.
3. The panel block always carries `execution_mode="paper_only"`,
   `order_authorized=false`, `profitability_claim=false`.
4. No credential-shaped value is echoed; the snapshot rejects non-paper input.
5. Focused panel tests for healthy/missing/corrupt plus a redaction test.

### P3 — N53 engine-status accuracy (documentation only)

Correct `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` so it states the observed
provenance: a supervised OpenHands agent session commits to this feature branch,
and the Actions supervisor remains a read-only validator. No permission change.

### P4 — N91 concurrent-run rule (documentation only)

Add to `docs/OPENHANDS_INTEGRATION_FA.md`: re-fetch before the first write,
fast-forward only, never force-push, re-verify branch HEAD equals PR head SHA,
and abandon the run instead of merging conflicting history.

### P5 — P6 PR #1 body freshness

Refresh the body to the current head after the next implementation commit.
PR #1 stays open, Draft, base `main`, never merged.

### P6 — N102 acceptance record

Once CI is green, update the matrix rows 22, 23 and 39 from "implemented" to
"accepted", citing the recorder test and the CI URL. Wording must keep
"evidence of function is not evidence of profitability".

### Owner decision, not an agent choice

- Matrix row 10 (market regime wired into the paper pipeline) changes product
  behaviour and needs an explicit owner decision.

## 7. Blockers

None that need a secret, a paid service, or a live/order path.

- **Network-dependent live evidence** stays unavailable in this sandbox by
  design; the recorder is validated offline with an injected client, and the
  report must not claim a real public-market recording until one actually runs.
- **Duplicate projection (N104)** must not be "fixed" by relaxing either module's
  fail-closed gates.

## 8. Answer to "are all planned product capabilities implemented?"

No. Verified this pass: rows 24, 29 (paper outcome visibility), 22/23/39 (N102
acceptance), plus documentation truthfulness (N53, N91, P6) and the new
duplicate-path defect (N104). The PR head is red (N105), which blocks any
"tested/accepted" claim for the most recent capability.
