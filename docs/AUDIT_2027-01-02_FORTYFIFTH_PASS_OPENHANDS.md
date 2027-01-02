# OpenHands read-only audit — 2027-01-02 (forty-fifth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `caec7d84d9d244f6dc67332a9cf8e8a0fe4034b5`.

Scope: **read-only**. No source, test, workflow, or configuration file was edited. The
standard-library suite was run on the checked-out tree; the N101 probe ran in a `tempfile`
directory; GitHub API reads were used only for invariant and CI checks. No request went to
Bitpin, an exchange, a news feed, or a paid service.

This pass is an independent re-audit. It does not trust the previous pass's numbers: every
figure below was measured in this session.

## 1. Safety invariants verified at the audit head

| Check | Evidence (this session) | Result |
|---|---|---|
| Policy files read first | `AGENTS.md`, `docs/OPENHANDS_INTEGRATION_FA.md` read before any other repository read | PASS |
| Checked-out branch is the permitted one | `git branch --show-current` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=caec7d8…` = `git rev-parse HEAD` = `caec7d8…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before audit | `git status --short` → empty | PASS |
| No workflow grants write authority | workflows carry `permissions: contents: read`; no `pull_request_target` | PASS |
| No credential, secret, or paid service needed | Local standard-library probes plus GitHub API reads only | PASS |

CI at the audit head — 5 of 5 code checks `completed`/`success`:

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53264734669/job/164951501736 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53264734669/job/164951501969 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53264734590/job/164951501401 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53264734583/job/164951501356 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164952069126 |

## 2. Baseline measured at `caec7d8`

```
python3 -m unittest discover -s tests
  →  Ran 3357 tests in 136.051s
  →  OK (skipped=21)                                    [exit 0]
```

- Unique test ids = **3357**; executions = **3357**; duplicates = **0**.
- **3336 passed, 21 skipped, 0 failed, 0 errors.** `3336 + 21 = 3357`, consistent.
- `grep -cE "^(FAIL|ERROR):"` on the captured log → **0**.
- Local interpreter **Python 3.13.15**; the 3.11/3.12 evidence is the CI links in §1.

The 21 skips, measured by skip reason in a verbose run:

| Reason group | Count |
|---|---|
| Paper-first / live-disable safety skips (live confirmation ×9, legacy live-order ×2) | 11 |
| `Linux root-only transaction integration` | 8 |
| `Windows junction regression` | 1 |
| Deploy staging-scope (offline v3 studies) | 1 |

No skip was added or removed by this pass; the total matches pass 44 exactly.

## 3. Independently confirmed findings

### N101 — concurrent writers can permanently corrupt the journal (reproduced)

`IntentOutcomeJournal.append` (`bitpin/paper_intent_journal.py:168-184`) reads the cached
`known_attempt_ids()` **before** opening the file and holds no lock between the check and the
write. Two writers that both preload the cache each append the same logical attempt:

```
A preload: frozenset()   B preload: frozenset()
A append: {... 'status': 'appended'}
B append: {... same attempt_id ..., 'status': 'appended'}
lines on disk: 2
READ REFUSED PERMANENTLY -> refused_journal_duplicate_or_invalid_id:2
```

`read_intent_journal` refuses a duplicate `attempt_id` (`bitpin/paper_intent_journal.py:223-225`),
so the merged file is **unaggregatable forever** and the only user remedy is deleting recorded
evidence. This is a durability defect in the surface the previous pass delivered, not a
hypothetical: this repository's own operating model runs concurrent agents, and
`docs/AUDIT_2027-01-02_FORTYFOURTH_PASS_OPENHANDS.md` §0 records two sessions colliding within
one hour.

### N100 — the aggregate has no user-reachable surface

`grep -rn "report_from_path\|aggregate_intent_outcomes" --include=*.py .` outside `tests/` returns
**only the definitions themselves** (`bitpin/paper_intent_journal.py:231`, `:272`). There is no
`scripts/` entry point for it: `ls scripts | grep -i intent` → empty. The fill and refusal rates
are computed and unrenderable.

### N97 — no path from a research report to `--intents`

`scripts/paper_fill_sim.py` requires `--intents PATH` (a hand-written JSONL of paper-only order
intents). `bitpin/portfolio_replay.py:61 build_paper_buy_decisions` produces paper buy decisions,
but nothing projects them onto `INTENT_FIELDS` (`bitpin/paper_fill_simulation.py:67`). The
research→paper link stays manual, which is why traceability row 39 still reads «اتصال به paper
runner کامل نیست».

### Boundary check for the planned change

`grep -rn "paper_intent_journal" --include=*.py .` outside `tests/` finds exactly one consumer:
`scripts/paper_fill_sim.py` (import at line 104). A locking change is therefore bounded to one
module and one existing caller. A portable lock pattern already exists in this tree at
`scripts/flow_shadow.py:52-70` (`msvcrt.locking` on Windows, `fcntl.flock` elsewhere), so the
work needs no new dependency.

## 4. Product-capability map, measured

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` still carries 40 rows. No overall completion percentage
is calculable and none is claimed.

- **Row 39 (`Memecoin Research Module`)** — partially built; the missing link is exactly N97.
- **Row 24 (`Performance Analytics`)** — return ratios delivered (N90). The fill/refusal rate is
  computed but unreachable (**N100**). Benchmark, capital return and portfolio risk still need
  data series the ledger does not hold.
- All other rows need an owner decision, a free data source that does not exist, or are
  unrecoverable (G10).

## 5. Prioritized implementation plan with acceptance criteria

One bounded capability per run.

### P1 (next) — close N101: make the journal safe under concurrent writers

Standard library only; no network, no credential, no change to any gate.

1. The append is serialized by an exclusive, portable lock (POSIX `fcntl.flock`; `msvcrt.locking`
   or an `O_CREAT|O_EXCL` fallback on Windows) taken **before** the id check and held across the
   write, with a bounded wait.
2. `known_attempt_ids()` is re-validated under the lock, so a preloaded stale cache can never
   write a second row for one attempt. A test spawns two real processes that both preload and
   then append the same attempt, and asserts exactly one row on disk and `attempted == 1`.
3. A lock that cannot be acquired inside the bound raises a named `IntentJournalError`; the CLI
   reports `status="write_failed"` and exits `4` (`EXIT_INTENT_JOURNAL_FAILED`). No lock is ever
   stolen from a live writer.
4. A stale lock left by a crashed writer is reported, not silently ignored, and the documented
   remedy does not require deleting recorded rows.
5. Existing behaviour preserved: duplicate detection, `schema_version=2` and the v1 read path,
   the exact `FIELDS` set, the content-hash rule, and the refusal of symlink / multi-link /
   oversized paths. No safety check is weakened to make a test pass.
6. Full suite green with 0 new skips; CI green on 3.11 and 3.12; no workflow file touched.

### P2 — close N100: render the intent-journal aggregate

`scripts/paper_intent_report.py` over `report_from_path`, `--format json|text`, non-zero exit for
an absent or unreadable journal.

1. Output carries `attempted`, `filled`, `partial_fill`, `refused`, `refused_by_status`, the three
   rates with `denominator` and `unavailable_reason`, `basis`, `execution_mode="paper_only"`,
   `order_authorized=false`, `profitability_claim=false`.
2. A zero-attempt journal renders `null` rates with `unavailable_reason`, never `0`.
3. A truncated, tampered, duplicate-id or oversized journal produces a named error and a non-zero
   exit, and prints no partial rate.
4. Deterministic output for identical input bytes.
5. The ledger report's absence assertions (`tests/test_paper_ledger_report.py`) are untouched: the
   rates live in the intent-journal report, not in the ledger report.

### P3 — close N97: research report → paper intents adapter

Pure function plus CLI projecting `build_paper_buy_decisions` onto `INTENT_FIELDS`
(`budget_quote → notional_quote`, `decision_received_at → decision_at`, dropping `decision_id`,
`quantity`, `reference_ask`).

1. No fabricated value: a missing or non-finite `decision_at` / `budget_quote` drops the row into
   a named `dropped` breakdown.
2. Every row is `paper_only`, `order_authorized=false`, `side="buy"`, exactly `INTENT_FIELDS`; a
   round-trip test asserts `gate_intent(row)` refuses nothing, and a hand-mutated row is refused.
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
`docs/OPENHANDS_INTEGRATION_FA.md`, citing the pass-44 collision as a first-hand example.

### P6 — PR #1 body freshness

Refresh the body to the audit head. No new PR, no merge, no ready-for-review.

### P7 — blocked, reported not implemented

Row 24 benchmark / capital return / portfolio risk; G4/G6/G7 contract verification; N24
scheduling; N49 rollback/retention; numeric risk limits and promotion thresholds; G10 historical
list. None may be implemented with substitute or invented data.

## 6. Cost, credential, and safety analysis

- **Cost: zero.** Standard library over local files, plus GitHub API reads. No paid API,
  subscription, or metered service was called.
- **Credentials: none.** No Bitpin authentication, exchange key, Telegram token, or model key was
  requested, read, printed, or stored.
- **Execution routes: none.** The journal remains beside, not inside, broker/Runner state.
  `guard_paper_runner` governs only the paper CLI `Runner`.
- **Security posture: unchanged.** Nothing was weakened. The one behaviour that could have been
  "fixed" by relaxing a gate in a later pass — mapping snapshot refusals onto
  `refused_invalid_snapshot` — is avoided and pinned by a test.
- **Workflows:** unmodified; no permission, secret, or trigger changed.

## 7. Blockers requiring owner action

1. **N24 scheduling** — cannot be activated from this branch.
2. **G4/G6/G7** — no proven free turnover field and no auditable zero-cost
   asset→network→contract mapping; `contract_risk_status` stays `unknown`.
3. **G10** — the historical 40-item list must come from owner records.
4. **N49** — rollback namespace and retention need an owner policy.
5. **Promotion criteria and numeric risk limits** — owner decisions.
6. **Row 24 benchmark / capital return / portfolio risk** — blocked on data the ledger lacks.
7. **Overlapping scheduled runs** — cannot be coordinated from inside the branch; N101 reduces
   the damage the overlap causes, it does not schedule the runs.

## 8. Non-claims

- 3357 passing tests is not product completeness. All 40 matrix rows remain partial and no
  percentage is calculable.
- N101 is demonstrated with two in-process writers that share no lock, which is the exact defect;
  it is not a measurement of how often a real file-system interleaving occurs.
- N100 says the rates are unreachable by a user; it does not say the computed rates are wrong.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or created.
- This pass changed documentation only. It edited no code.

## 9. Next task

**P1 in §5 — close N101.** It needs no secret, no paid service and no live path, it is bounded to
`bitpin/paper_intent_journal.py` plus its one caller, and it protects the evidence file the
previous pass delivered before more scheduled runs write to it.
