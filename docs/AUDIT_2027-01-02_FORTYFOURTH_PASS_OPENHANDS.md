# OpenHands read-only audit — 2027-01-02 (forty-fourth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `7f003bbdbeac266e94e18c210fd735102b52b392`.

Scope: **read-only**. No source, test, workflow, or configuration file was edited. The standard
library suite was run on the checked-out tree; every product probe ran from `tempfile`
directories; GitHub API reads were used only for invariant and CI checks. No request went to
Bitpin, an exchange, a news feed, or a paid service.

## 0. What happened during this session

This session opened at head `924754e` (pass 43). While it was auditing, a **concurrent run**
pushed `7f003bb`, which delivered the P1 capability that pass 43's plan named. This pass
therefore did two things:

1. reconciled with the concurrent commit by fast-forward only — no force-push, no history
   rewrite, no overwrite;
2. **verified the concurrent delivery against pass 42/43's eight acceptance criteria** instead of
   trusting its commit message, then re-measured the baseline at the new head.

Pass 43's own audit document was authored by that concurrent run; this file is the record for
`7f003bb` and supersedes pass 43's "next task" section.

## 1. Safety invariants verified at the audit head

| Check | Evidence (this session) | Result |
|---|---|---|
| Policy files read first | `AGENTS.md`, `docs/OPENHANDS_INTEGRATION_FA.md` read before any other repository read | PASS |
| Checked-out branch is the permitted one | `git branch --show-current` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=7f003bb` = `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Concurrent change reconciled, not overwritten | Local tree held one untracked file that the remote commit also added; the draft was moved aside and `git merge --ff-only 7f003bb` was used | PASS |
| No force-push, no history rewrite | `git log --oneline` shows a linear fast-forward from `924754e` | PASS |
| CI green at the audit head | `GET /commits/7f003bb/check-runs` → 5 of 5 code checks `completed`/`success`; 1 research job `in_progress` | PASS |
| No workflow grants write authority | `grep -rn "pull_request_target\|contents: write" .github/workflows/` → no match (exit 1) | PASS |
| No credential, secret, or paid service needed | Local probes plus GitHub API reads only | PASS |

CI at the audit head:

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53264004361/job/164949197458 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53264004361/job/164949197148 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53264004424/job/164949197220 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53264004359/job/164949196962 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164949858710 |
| `Public market and RSS research` (public read-only job, not a code check) | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53264000695/job/164949185600 |

## 2. Baseline measured at `7f003bb`

```
python3 -m unittest discover -s tests
  →  Ran 3357 tests in 133.030s
  →  OK (skipped=21)                                    [exit 0]
```

- Unique test ids = **3357**; executions = **3357**; duplicates = **0**.
- **3336 passed, 21 skipped, 0 failed, 0 errors.** `3336 + 21 = 3357`, consistent.
- The head added **21** tests over the `924754e` baseline of 3336: `+11` in
  `tests/test_paper_intent_journal.py`, `+10` in `tests/test_paper_fill_sim_cli.py`. Measured by
  `grep -c "def test_"`:

| Module | before | at `7f003bb` |
|---|---|---|
| `tests/test_paper_intent_journal.py` | 12 | **23** |
| `tests/test_paper_fill_sim_cli.py` | 45 | **55** |
| `tests/test_paper_fill_simulation.py` | 41 | 41 |
| `tests/test_paper_ledger_report.py` | 50 | 50 |

Targeted runs: `tests.test_paper_intent_journal` → 23 tests OK;
`tests.test_paper_fill_sim_cli` → 55 tests OK.

Skip categories and the interpreter caveat are unchanged from pass 42/43: 21 skips, of which
only 11 are paper-first/live-disable safety skips (6 + 2 + 3); the rest are 8 root-only
transaction integration, 1 Windows junction, 1 deploy staging-scope. Local interpreter is
**Python 3.13.15**; the CI links above are the evidence for 3.11 and 3.12.

## 3. The P1 delivery, verified criterion by criterion

Each row was measured by an independent probe in this session, not read from the commit
message.

| # | Criterion (pass 42/43 plan) | My measurement | Result |
|---|---|---|---|
| 1 | Snapshot refusals accepted and attributed to the real cause | All three statuses append successfully, `refusal_stage="snapshot"`, and each appears in `refused_by_status`. `{FILL_STATUSES} ∪ {simulator refusals} ∪ {three snapshot statuses} − journal STATUSES` = **none**. | PASS |
| 2 | No lossy collapse; gates intact | A snapshot refusal keeps its own status and is **not** recorded as `refused_invalid_snapshot`; `refused_intent_unknown_status` still fires for an unknown status; `refused_intent_unknown_field` still fires for an unknown field; a stage outside `REFUSAL_STAGES` is refused as `refused_intent_unknown_refusal_stage`. | PASS |
| 3 | Stable identity | Two appends of one logical intent differing only in `recorded_at` → ids **equal**, second status `duplicate`, **1** row on disk, `attempted == 1`; `recorded_at` still in the row; `schema_version=2`. | PASS |
| 4 | Reachability and fail-closed writes | `--intent-journal` appends the partial fill **and** the missing-snapshot refusal (`appended 2`, `not_journalable 1`), exit `0`. Second identical run reports `appended 0, duplicates 2` with the denominator unchanged. An unusable destination yields `status="write_failed"`, `error="refused_journal_path_type"`, a stderr line, and **exit 4** (`EXIT_INTENT_JOURNAL_FAILED`), distinct from `EXIT_INVALID_INPUT=2`. | PASS |
| 5 | Byte identity without the flag | Flagless payload contains no `intent_journal` key; `test_flagless_output_is_byte_identical_to_the_recorded_baseline` pins sha256 for both JSON and text output and asserts the directory gains no file. | PASS |
| 6 | Boundaries unchanged | `git diff --name-only 924754e 7f003bb` touches only `bitpin/paper_intent_journal.py`, `scripts/paper_fill_sim.py` and the two test modules. `bitpin/paper_fill_simulation.py`, `bitpin/portfolio_replay.py`, `bitpin/paper_first.py`, `STAGE_NAMES`, `INTENT_FIELDS` are untouched. Every journaled row carries `execution_mode="paper_only"` and `order_authorized=false`. | PASS |
| 7 | N93 respected | `tests/test_paper_ledger_report.py` is not in the diff; its `'"fill_rate"'`/`'"refusal_rate"'`/`'"win_rate_over_intents"'` absence assertions and the AST allowlist still pass in the green suite. | PASS |
| 8 | Suite and CI | 3357 tests, 0 failures, 21 skips, unchanged skip count; CI 5/5 green on 3.11, 3.12, analysis, scanners, CodeQL; no workflow change. | PASS |

**Documented deviations, accepted as safe:**

1. **Gate refusals are not journaled.** A result refused by `gate_intent` has no validated
   symbol or decision time, so journaling it would require inventing the identity the journal
   keys on. The CLI counts these as `intent_journal.not_journalable` and prints the count, so
   they are visible rather than hidden. Correct direction of error: the excluded population is
   input-validation failure, not a market attempt.
2. **Two internal signatures changed.** `IntentOutcomeJournal.append` now returns
   `{"attempt_id", "recorded_at", "status"}` instead of a bare id, and `build_payload` returns a
   3-tuple instead of a 2-tuple. Both are internal to this repository, both are covered by the
   updated tests, and neither reaches a broker, runner or order path.

## 4. Findings status at `7f003bb`

| ID | Finding | Status | Basis |
|---|---|---|---|
| **N92** | Attempted-intent population discarded before disk | **CLOSED** | 2 rows written by the CLI; live intent counted as `not_journalable` |
| **N94** | Unstable attempt identity inflates the denominator | **CLOSED** | identical ids, duplicate reported, `attempted == 1` |
| **N98** | Simulator refusal statuses outside the journal vocabulary | **CLOSED** | 3 of 3 accepted, attributed to `snapshot` |
| **N99** | The snapshot stage cannot live in the simulator's `STAGE_NAMES` | **CLOSED as designed** | the delivery placed `STAGE_SNAPSHOT` in the journal; the four pinned stage-shape assertions still pass and still assert the same four names (`tests/test_paper_fill_simulation.py:66,200`, `tests/test_paper_fill_sim_cli.py:115,644`) |
| **N96 / N93** | Flagless payload identity; ledger-report absence assertions | **HELD** | §3 rows 5 and 7 |
| **N97** | `build_paper_buy_decisions` output cannot be consumed by `gate_intent` | **OPEN** | unchanged as measured in pass 43 |
| **N53** | Governance doc claims no coding runtime is connected | **OPEN** | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` unchanged |
| **N91** | Integration doc has no concurrent-run rule | **OPEN** — and this session produced a live example of why it matters | §0 |
| **N24** | 12-hour schedule inert from this branch | **Owner-only** | `main` carries no `.github` tree |
| PR #1 body | Describes an older head | **OPEN — stale** | body cites `03a9d8a2`; head is `7f003bb` |

## 5. NEW — N100: the journal is now written but not readable by a user

The delivery makes the attempted-intent population reachable on disk, but the aggregate report
that turns it into rates still has **no non-test caller**:

```
grep -rn "report_from_path\|aggregate_intent_outcomes" --include=*.py . \
  | grep -v __pycache__ | grep -v '^./tests/'
  → bitpin/paper_intent_journal.py:231  (definition)
  → bitpin/paper_intent_journal.py:272  (definition)
  → bitpin/paper_intent_journal.py:275  (internal call)
```

So `fill_rate` / `refusal_rate` — the Row 24 capability the journal exists to provide — cannot
be produced by any command. A user must import the module and write Python. The capability is
reachable in the write direction and unreachable in the read direction, so Row 24's "fill rate"
cell cannot honestly be marked met yet.

| ID | Finding | Severity |
|---|---|---|
| **N100** | No CLI surface renders the intent-journal aggregate, so the metric the journal computes is not obtainable by a user. | **Product-reachability gap** |

## 6. NEW — N101: a concurrent append writes a row that makes the journal permanently unreadable

`IntentOutcomeJournal.append` dedupes against a cached id set, and
`scripts/paper_fill_sim.py::_append_to_intent_journal` deliberately preloads that cache **once
before its loop**. Two runs sharing one journal path therefore both preload, and both append the
same attempt. Reproduced:

```
A: appended
B: appended            # stale cache, no lock
lines on disk: 2
READ REFUSED: refused_journal_duplicate_or_invalid_id:2
```

Consequences, measured from the code:

- `read_intent_journal` refuses the whole file (`bitpin/paper_intent_journal.py:225`), so `report_from_path` yields no
  metrics at all — fail-closed, and no wrong rate is reported.
- The journal is **append-only by design**, so the duplicate cannot be removed without
  destroying recorded evidence. The only remedy a user has is to delete the file.

This is not hypothetical here: this repository's own operating model runs concurrent agents
(§0 shows two sessions colliding inside one hour), and both would write the same journal path
if scheduled together.

| ID | Finding | Severity |
|---|---|---|
| **N101** | Two writers that preload the id cache can each append one attempt, after which the append-only journal can never be aggregated again. | **Durability defect in the delivered surface** |

## 7. Product-capability map, measured

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` still carries 40 rows (`grep -c "^| [0-9]\+ "` → 40).
No overall completion percentage is calculable and none is claimed.

- **Row 39 (`Memecoin Research Module`)** — still «اتصال به paper runner کامل نیست». With P1
  delivered, the remaining link is exactly N97: a report has no path into `--intents`.
- **Row 24 (`Performance Analytics`)** — `بازده: برآورده‌شده (N90)` stands. The fill/refusal rate
  is now computed but blocked from users by N100; benchmark, capital return and portfolio risk
  still need a data series the ledger does not hold.
- All other rows still need owner decisions, a free data source that does not exist, or are
  unrecoverable (G10).

## 8. Prioritized implementation plan with acceptance criteria

One bounded capability per run.

### P1 (next) — close N101: make the journal safe under concurrent writers

Smallest change that protects the evidence file the last run delivered. Standard library only;
no network, no credential.

1. Appends are serialized through an exclusive, portable lock (POSIX `fcntl.flock`; a
   `msvcrt.locking` or `O_CREAT|O_EXCL` fallback on Windows), taken **before** the id check and
   held across the append, with a bounded wait.
2. The id cache is re-validated under the lock, so a stale cache can never write a second row
   for one attempt. A test spawns two real processes that both preload then append the same
   attempt, and asserts exactly one row and `attempted == 1`.
3. A lock that cannot be acquired within the bound raises a named `IntentJournalError`, the CLI
   reports `status="write_failed"` and exits `4`. No lock is ever stolen from a live writer.
4. A stale lock file left by a crashed process is reported, not silently ignored, and the
   documented remedy does not require deleting recorded rows.
5. Existing behaviour kept: duplicate detection, `schema_version=2`, field set, hash rule,
   rejection of symlinks/multi-link/shared-file paths. No safety check weakened.
6. Full suite green; CI green on 3.11 and 3.12; no new skip; no workflow change.

### P2 — close N100: render the intent-journal aggregate

A `scripts/paper_intent_report.py` CLI over `report_from_path` with `--format json|text` and a
non-zero exit for an unreadable/absent journal.

1. JSON output carries `attempted`, `filled`, `partial_fill`, `refused`, `refused_by_status`,
   the three rates with their `denominator` and `unavailable_reason`, `basis`,
   `execution_mode="paper_only"`, `order_authorized=false`, `profitability_claim=false`.
2. A zero-attempt journal renders `null` rates with `unavailable_reason`, never `0`.
3. A truncated, tampered, duplicate-id or oversized journal produces a named error and a
   non-zero exit, and prints no partial rate.
4. Deterministic output for identical input bytes.
5. The ledger report's absence assertions (`tests/test_paper_ledger_report.py:245-247`) are not
   touched: the rates live in the intent-journal report, not in the ledger report.

### P3 — close N97: research report → paper intents adapter

Pure function plus CLI projecting `build_paper_buy_decisions` onto `INTENT_FIELDS`
(`budget_quote → notional_quote`, `decision_received_at → decision_at`, dropping
`decision_id`/`quantity`/`reference_ask`).

1. No fabricated value: a missing or non-finite `decision_at`/`budget_quote` drops the row into a
   named `dropped` breakdown.
2. Every row is `paper_only`, `order_authorized=false`, `side="buy"`, exactly `INTENT_FIELDS`;
   round-trip test asserts `gate_intent(row)[1] is not None`; a hand-mutated row is refused.
3. Byte-identical output for identical input.
4. Covers ineligible candidate, crossed book, missing snapshot, and zero eligible rows
   (`status="empty"`).
5. `refused_unknown_intent_field` is not relaxed.

### P4 — N53 governance accuracy

`docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` describes the real model: an external agent commits to
the feature branch under `AGENTS.md`; the Actions supervisor stays read-only and generates no
code.

### P5 — N91 concurrent-run rule

Add re-fetch-before-edit and reconcile-don't-force-push to
`docs/OPENHANDS_INTEGRATION_FA.md`, citing this session's first-hand example.

### P6 — PR #1 body freshness

Refresh the body to `7f003bb` and to this record. No new PR, no merge, no ready-for-review.

### P7 — blocked, reported not implemented

Row 24 benchmark/capital return/portfolio risk; G4/G6/G7 contract verification; N24 scheduling;
N49 rollback/retention; numeric risk limits and promotion thresholds; G10 historical list. None
may be implemented with substitute or invented data.

## 9. Cost, credential, and safety analysis

- **Cost: zero.** All probes were the standard library over local files. No paid API,
  subscription, or metered service was called.
- **Credentials: none.** No Bitpin authentication, exchange key, Telegram token, or model key
  was requested, read, printed, or stored. Network reads were GitHub API reads only.
- **Execution routes: none.** The journal remains beside, not inside, broker/Runner state.
  `guard_paper_runner` governs only the paper CLI `Runner`.
- **Security posture: unchanged.** Nothing was weakened, and the one behaviour that could have
  been "fixed" by relaxing a gate — mapping snapshot refusals onto `refused_invalid_snapshot` —
  was explicitly avoided and is now pinned by a test.
- **Workflows:** unmodified; no permission, secret, or trigger changed.

## 10. Blockers requiring owner action

1. **N24 scheduling** — cannot be activated from this branch; `main` has no `.github` tree.
2. **G4/G6/G7** — no proven free turnover field and no auditable zero-cost
   asset→network→contract mapping; `contract_risk_status` stays `unknown`.
3. **G10** — the historical 40-item list must come from owner records.
4. **N49** — rollback namespace and retention need an owner policy.
5. **Promotion criteria and numeric risk limits** — owner decisions.
6. **Row 24 benchmark / capital return / portfolio risk** — blocked on data the ledger lacks.
7. **Overlapping scheduled runs** — this session observed two agent runs colliding in one hour;
   the cadence cannot be coordinated from inside the branch. N101 reduces the damage; it does
   not schedule the runs.

## 11. Non-claims

- P1's criteria pass because I exercised them; that is not evidence the cost model matches real
  fills, that replay matches microstructure, or that any candidate is paper-eligible.
- 3357 passing tests is not product completeness. All 40 matrix rows remain partial and no
  percentage is calculable.
- The fill/refusal rate exists as a library function only; N100 is why Row 24's rate cell stays
  open.
- `not_journalable` means gate-refused intents are outside the denominator; the journal's rates
  describe post-gate attempts only, and no output here says otherwise.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or created.
- This pass changed documentation only.

## 12. Next task

**P1 in §8 — close N101.** It needs no secret, no paid service and no live path, and it protects
the evidence file P1 delivered before more runs write to it.
