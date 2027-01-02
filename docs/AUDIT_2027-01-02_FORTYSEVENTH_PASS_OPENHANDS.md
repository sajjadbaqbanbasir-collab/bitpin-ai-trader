# OpenHands pass — 2027-01-02 (forty-seventh pass, implementation run)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Start head: `c475f86f67cb19a80615fd980776d06e27baaa3b`.

Scope: **one bounded capability**. The forty-sixth pass defined P1 and left it
unimplemented. This pass implements exactly that: closing N101, the concurrent
writer race in the paper intent-outcome journal. No gate, workflow, credential, or
paid service is involved.

The verbose-suite and probe evidence below was produced in this session on the
checked-out tree. Numbers from earlier passes were re-measured, not trusted.

## 1. Safety invariants verified before editing

| Check | Evidence (this session) | Result |
|---|---|---|
| Policy files read first | `AGENTS.md`, `docs/OPENHANDS_INTEGRATION_FA.md` read before any other repository read | PASS |
| Checked-out branch is the permitted one | `git branch --show-current` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=c475f86f…` = `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db42…`, equal to local `origin/main` | PASS |
| Working tree clean before editing | `git status --short` → empty | PASS |
| No credential, secret, or paid service needed | Local standard-library work only | PASS |

## 2. N101 reproduced before the fix

Probe: two real `fork` processes, `multiprocessing.Barrier(2)`, both calling
`known_attempt_ids()` before either appends the same attempt.

```
before: append statuses: ['appended', 'appended']   lines on disk: 2
        READ REFUSED PERMANENTLY -> refused_journal_duplicate_or_invalid_id:2
after : append statuses: ['appended', 'duplicate']  lines on disk: 1
        aggregate attempted: 1
```

The defect is a check-then-act race: `append` read the cached ids, then wrote,
holding nothing across the two steps. Because `read_intent_journal` refuses
duplicate `attempt_id`s, the merged file became unaggregatable forever and the only
remedy was deleting recorded evidence.

## 3. What changed

`bitpin/paper_intent_journal.py`

1. `_exclusive_journal_lock` — portable advisory lock (`fcntl.flock LOCK_EX|LOCK_NB`
   on POSIX, `msvcrt.locking LK_NBLCK` on Windows) opened with `O_NOFOLLOW` and mode
   `0o600`, taken **before** the id check and held across the write.
2. The lock file is created once and **never unlinked**. Removing it would let two
   writers hold locks on different inodes and restore the race.
3. Bounded wait: `LOCK_TIMEOUT_SECONDS` default 10 s, 10 ms poll. Exhausting it
   raises the named `IntentJournalLockError` (subclass of `IntentJournalError`); a
   live writer's lock is never stolen and recorded rows are never deleted.
4. `known_attempt_ids()` now re-reads when the journal's `(st_dev, st_ino, st_size,
   st_mtime_ns)` changed, so a cache preloaded before another writer's row cannot
   hide it. Unchanged files keep the O(1) cached path.
5. A lock file left by a crashed writer is harmless: the lock belongs to the file
   descriptor, so the OS releases it. A test proves a leftover lock file never
   blocks an append.
6. Preserved unchanged: duplicate detection, refusal of symlink / multi-link /
   oversized paths, `schema_version=2` and the v1 read path, the exact `FIELDS` set,
   the content-hash rule, `aggregate_intent_outcomes`, and the
   `refused_journal_open:` / `refused_journal_write:` / `refused_journal_read:`
   refusal names.

`scripts/paper_fill_sim.py`

7. `--journal-lock-timeout SECONDS` (0.05–60, default 10) threads the bound from the
   CLI to the journal. Out-of-range values are `invalid_input` / exit `2`.
8. A lock timeout is a **run-level** failure, not a per-row write error: it
   propagates so the journal block reports `status="write_failed"` and the run exits
   `4` (`EXIT_INTENT_JOURNAL_FAILED`). Waiting out the same bound once per remaining
   row would have multiplied the stall by the row count.

No other file changed. No workflow, permission, secret, or gate was touched.

## 4. Tests added (9, all real code paths, no mocks)

`tests/test_paper_intent_journal.py` — `ConcurrentWriterSafetyTests` (7)

| Test | What it pins |
|---|---|
| `test_two_writers_that_both_preload_cannot_double_an_attempt` | two **real processes**, both preloaded, one attempt → `['appended','duplicate']`, one row, `attempted=1` |
| `test_concurrent_writers_appending_distinct_attempts_keep_every_row` | 4 real processes appending distinct attempts lose no row |
| `test_a_preloaded_journal_is_revalidated_before_it_writes` | stale cache refused; second writer reports `duplicate` |
| `test_a_live_writer_holding_the_lock_is_reported_not_stolen` | timeout is named, writes no row, and the lock works again after release |
| `test_a_lock_file_left_by_a_crashed_writer_never_blocks_an_append` | leftover lock file is not an obstacle |
| `test_the_lock_file_is_never_deleted_so_writers_share_one_inode` | inode stable across appends; mode `0o600` |
| `test_a_symlinked_lock_file_is_refused_rather_than_followed` | `O_NOFOLLOW` on the lock path |

`tests/test_paper_fill_sim_cli.py` — `IntentJournalCliTests` (2)

| Test | What it pins |
|---|---|
| `test_a_concurrent_writer_holding_the_journal_lock_fails_the_run_closed` | `status="write_failed"`, `error="refused_journal_lock_timeout:<lock path>"`, exit `4`, no journal file created |
| `test_a_journal_lock_timeout_outside_the_allowed_range_is_invalid_input` | `0`, `0.01`, `61`, `-1` → `invalid_input`, exit `2` |

### 4.1 The new tests fail without the fix

The locking and the cache revalidation were temporarily reverted in place, the two
race tests were run, and the file was restored:

```
FAIL: test_two_writers_that_both_preload_cannot_double_an_attempt
- ['appended', 'appended']      + ['appended', 'duplicate']
FAIL: test_a_preloaded_journal_is_revalidated_before_it_writes
- 'appended'                    + 'duplicate'
Ran 2 tests   FAILED (failures=2)
```

Restored, both pass. The tests measure the defect rather than describing it.

## 5. Test baseline after the change

```
python3 -m unittest discover -s tests -v
  →  Ran 3366 tests in 133.388s
  →  OK (skipped=21)                                   [exit 0]
```

- Unique test ids from the loader = **3366**; executions = **3366**; duplicate ids
  = **0** (measured with `unittest.defaultTestLoader.discover`, not by parsing log
  text).
- **3345 passed, 21 skipped, 0 failed, 0 errors.** `3345 + 21 = 3366`.
- Baseline at `c475f86` was 3357; `3357 + 9 = 3366`. **New skips: 0.**
- Skip reasons unchanged and identical to the forty-sixth pass: 8 Linux root-only
  transaction integration, 6 legacy live confirmation disabled, 3 live confirmation
  unavailable, 2 legacy live-order disabled, 1 Windows junction regression, 1
  `research/` not copied to the server.
- Local interpreter Python 3.13.15.
- `ruff check --ignore E731,E701,E702 --select E4,E7,E9,E722,F811,F821,F822,F823,F841`
  over the four changed files → `All checks passed!`. The CI Ruff gate only covers
  the memecoin-core file list and does not include these files; the repo-wide
  `--exit-zero` informational baseline is untouched.

## 6. Product-capability map, unchanged

Row 24 of `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` (Performance Analytics) records
the intent journal's rates. This pass protects the evidence the rates are computed
from; it does not make the rates reachable by a user, which is N100, and it does not
connect a research report to `--intents`, which is N97. Row 24 stays «بخشی».

## 7. Prioritized plan after this pass

### P2 (next) — close N100: render the intent-journal aggregate

`scripts/paper_intent_report.py` over `report_from_path`, `--format json|text`,
non-zero exit for an absent or unreadable journal.

1. Output carries `attempted`, `filled`, `partial_fill`, `refused`,
   `refused_by_status`, the three rates with `denominator` and
   `unavailable_reason`, `basis`, `execution_mode="paper_only"`,
   `order_authorized=false`, `profitability_claim=false`.
2. A zero-attempt journal renders `null` rates with `unavailable_reason`, never `0`.
3. A truncated, tampered, duplicate-id or oversized journal produces a named error
   and a non-zero exit, and prints no partial rate.
4. Deterministic output for identical input bytes.
5. The ledger report's absence assertions (`tests/test_paper_ledger_report.py`) are
   untouched.

### P3 — close N97: research report → paper intents adapter

Pure function plus CLI projecting `build_paper_buy_decisions` onto `INTENT_FIELDS`.
No fabricated `decision_at` or `budget_quote`; every row `paper_only` with
`order_authorized=false`; byte-identical output for identical input;
`refused_unknown_intent_field` not relaxed.

### P4 — N53 governance accuracy, P5 — N91 concurrent-run rule in the integration doc.

### P6 — PR #1 body freshness: refresh to the audit head. No new PR, no merge.

### P7 — blocked on owner input, reported not implemented

Row 24 benchmark / capital return / portfolio risk; G4/G6/G7 contract verification;
N24 scheduling; N49 rollback/retention; numeric risk limits and promotion
thresholds; G10 historical list. None may be implemented with substitute or
invented data.

## 8. Cost, credential, and safety analysis

- **Cost: zero.** Standard library over local files only. No paid API,
  subscription, or metered service was called.
- **Credentials: none.** No Bitpin authentication, exchange key, Telegram token, or
  model key was requested, read, printed, or stored.
- **Execution routes: none.** The journal remains beside, not inside, broker/Runner
  state. `guard_paper_runner` governs only the paper CLI `Runner`; this pass does not
  claim it disables every live CLI or LiveBroker entrypoint.
- **Security posture: strengthened, nothing relaxed.** The change adds a
  serialization primitive and one `O_NOFOLLOW` open. No fail-closed check, freshness
  check, contract verification, or paper/live separation was weakened.
- **Workflows:** unmodified; no permission, secret, or trigger changed.

## 9. Blockers requiring owner action

Unchanged from the forty-sixth pass: N24 scheduling, G4/G6/G7 contract verification,
G10 historical list, N49 rollback/retention policy, promotion criteria and numeric
risk limits, row 24 benchmark/capital-return/portfolio-risk data, and overlapping
scheduled runs (P1 bounds the damage an overlap causes; it does not schedule runs).

## 10. Non-claims

- 3366 passing tests is not product completeness. The traceability matrix rows remain
  partial and no completion percentage is calculable.
- The two-process test forces the check-then-act window with an explicit start
  marker. It proves the window is closed, not that a real file-system interleaving
  would have hit it at any particular rate.
- No secret, credential, wallet, authenticated endpoint, order path, deposit,
  withdrawal, transfer, or paid service was used or created.
- This pass edited three source/test files, one traceability doc, and added this
  document. It did not touch `main`, any workflow, or PR #1 metadata.

## 11. Next task

**P2 in §7 — close N100**, so the fill and refusal rates the journal already computes
become reachable by a user without inventing data.
