# OpenHands audit — 2027-01-02 (forty-sixth pass, first autonomous run)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `9d15dabfbdc3c6ec81bfc86fe8fa7ebae9b3d61a`.

Scope: **read-only on code**. No source, test, workflow, or configuration file was edited.
This document is the only file added. The standard-library suite ran on the checked-out
tree; the N101 probe ran in a `tempfile` directory; GitHub API reads were used only for
invariant and CI checks. No request went to Bitpin, an exchange, a news feed, or a paid
service.

This pass re-measures the previous pass's numbers instead of trusting them. Two of its three
headline findings reproduce; one was reproduced only after fixing the probe itself (§3.1).

## 1. Safety invariants verified at the audit head

| Check | Evidence (this session) | Result |
|---|---|---|
| Policy files read first | `AGENTS.md`, `docs/OPENHANDS_INTEGRATION_FA.md` read before any other repository read | PASS |
| Checked-out branch is the permitted one | `git branch --show-current` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=9d15dab…` = `git rev-parse HEAD` = `9d15dab…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db42…` = local `origin/main` | PASS |
| Working tree clean before audit | `git status --short` → empty | PASS |
| No workflow grants write authority | 5 workflows, each `permissions: contents: read`; no `pull_request_target` | PASS |
| No credential, secret, or paid service needed | Local standard-library probes plus GitHub API reads only | PASS |

CI at the audit head — 5 of 5 code checks `completed`/`success`:

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53270213242/job/164968837814 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53270213242/job/164968837410 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53270213146/job/164968837561 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53270213118/job/164968837274 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164969312420 |

## 2. Baseline measured at `9d15dab`

```
python3 -m unittest discover -s tests -v
  →  Ran 3357 tests in 131.398s
  →  OK (skipped=21)                                    [exit 0]
```

- Unique test ids parsed from the verbose log = **3357**; executions = **3357**; duplicates = **0**.
- **3336 passed, 21 skipped, 0 failed, 0 errors.** `3336 + 21 = 3357`, consistent.
- Local interpreter **Python 3.13.15**; 3.11/3.12 evidence is the CI table in §1.

Skips by reason, measured in this session:

| Reason | Count |
|---|---|
| `Linux root-only transaction integration` | 8 |
| `Legacy live confirmation behavior is disabled in this paper-first branch` | 6 |
| `Live confirmation is intentionally unavailable in this paper-first branch` | 3 |
| `Legacy live-order integration is intentionally disabled in this paper-first branch` | 2 |
| `Windows junction regression` | 1 |
| `research/ is not copied to the server (deploy/lib.sh stage_code)` | 1 |

11 of the 21 are deliberate paper-first/live-disable safety skips. No skip was added by this pass.

## 3. Findings re-verified independently

### 3.1 N101 — concurrent writers can permanently corrupt the journal (reproduced)

`IntentOutcomeJournal.append` (`bitpin/paper_intent_journal.py:168-184`) reads the cached
`known_attempt_ids()` before opening the file and holds no lock across check-and-write.

Probe (`/tmp/n101/probe2.py`, two real `fork` processes, `multiprocessing.Barrier(2)` so both
preload before either appends):

```
append statuses: ['appended', 'appended']
lines on disk: 2
READ REFUSED PERMANENTLY -> refused_journal_duplicate_or_invalid_id:2
```

**Correction to the previous pass.** My first probe synchronized only on an `Event` and
produced `['duplicate', 'appended']` with 1 row — the *correct* outcome. The defect is a
check-then-act race, so it needs both writers to preload before either writes; an `Event`
after `start()` does not guarantee that. The barrier version does, and it reproduces every
run. The defect is real; the previous pass's "two in-process writers" demonstration
understated that it is timing-dependent.

Consequence: `read_intent_journal` refuses duplicate `attempt_id`s
(`bitpin/paper_intent_journal.py:223-225`), so the merged file is unaggregatable forever and
the only remedy is deleting recorded evidence.

### 3.2 N100 — the aggregate has no user-reachable surface (confirmed)

```
grep -rn "report_from_path\|aggregate_intent_outcomes" --include=*.py . | grep -v ^./tests/
  → only the definitions at bitpin/paper_intent_journal.py:231 and :272
ls scripts | grep -i intent  → empty
```

The fill and refusal rates are computed and unrenderable.

### 3.3 N97 — no path from a research report to `--intents` (confirmed)

`scripts/paper_fill_sim.py:803` requires `--intents PATH`, a hand-written JSONL.
`INTENT_FIELDS` is `{symbol, notional_quote, decision_at, side, execution_mode,
order_authorized}` (`bitpin/paper_fill_simulation.py:67`).
`bitpin/portfolio_replay.py:61 build_paper_buy_decisions` produces paper buy decisions
(`budget_quote`, `decision_id`, `quantity`, `reference_ask`) but nothing projects them onto
`INTENT_FIELDS`. Row 39 still reads «اتصال به paper runner کامل نیست» and that is accurate.

### 3.4 Boundary check for the planned change

`grep -rn "paper_intent_journal" --include=*.py .` outside `tests/` finds one consumer:
`scripts/paper_fill_sim.py:104`. A locking change is bounded to one module and one caller.
A portable lock pattern already exists at `scripts/flow_shadow.py:47-70`
(`msvcrt.locking` on Windows, `fcntl.flock` otherwise) — no new dependency.

Existing failure surface to preserve: `scripts/paper_fill_sim.py:668-690` already catches
`IntentJournalError` and reports `status="write_failed"`, which `main` maps to
`EXIT_INTENT_JOURNAL_FAILED = 4`.

## 4. Product-capability map, measured

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` carries 40 rows. No overall completion percentage is
calculable and none is claimed.

- **Row 5 `Memecoin Intelligence`** — base implementation exists; paper eligibility limited.
- **Row 6 `Market Opportunity Scanner`** — limited research scanner; full IRT/USDT coverage open.
- **Row 21 `Paper Trading`** — paper path exists; bounded by the paper CLI guard.
- **Row 39 `Memecoin Research Module`** — partially built; the missing link is exactly N97.
- **Row 24 `Performance Analytics`** — return ratios delivered (N90); fill/refusal rate computed
  but unreachable (**N100**); benchmark, capital return and portfolio risk need ledger data
  that does not exist.

CLI reachability verified offline: `memecoin_research.py --help`, `paper_fill_sim.py --help`,
`paper_ledger_report.py --help` all exit 0.

## 5. Prioritized implementation plan with acceptance criteria

One bounded capability per run.

### P1 (next) — close N101: make journal appends safe under concurrent writers

Standard library only; no network, no credential, no gate change.

1. The check-and-write is serialized by an exclusive portable lock (POSIX `fcntl.flock`;
   `msvcrt.locking` on Windows) taken **before** the id check and held across the write, with a
   bounded wait.
2. `known_attempt_ids()` is re-validated under the lock, so a stale preloaded cache cannot write
   a second row for one attempt. A test spawns two real processes that both preload, then append
   the same attempt, and asserts exactly one row on disk and `attempted == 1`.
3. A lock that cannot be acquired inside the bound raises a named `IntentJournalError`; the CLI
   reports `status="write_failed"` and exits `4` (`EXIT_INTENT_JOURNAL_FAILED`). A live writer's
   lock is never stolen.
4. A lock left by a crashed writer is reported, not silently ignored, and the documented remedy
   does not require deleting recorded rows.
5. Existing behaviour preserved: duplicate detection, `schema_version=2` and the v1 read path,
   the exact `FIELDS` set, the content-hash rule, and refusal of symlink / multi-link /
   oversized paths. No safety check relaxed to make a test pass.
6. Full suite green with 0 new skips; CI green on 3.11 and 3.12; no workflow file touched.

### P2 — close N100: render the intent-journal aggregate

`scripts/paper_intent_report.py` over `report_from_path`, `--format json|text`, non-zero exit
for an absent or unreadable journal.

1. Output carries `attempted`, `filled`, `partial_fill`, `refused`, `refused_by_status`, the
   three rates with `denominator` and `unavailable_reason`, `basis`, `execution_mode="paper_only"`,
   `order_authorized=false`, `profitability_claim=false`.
2. A zero-attempt journal renders `null` rates with `unavailable_reason`, never `0`.
3. A truncated, tampered, duplicate-id or oversized journal produces a named error and a non-zero
   exit, and prints no partial rate.
4. Deterministic output for identical input bytes.
5. The ledger report's absence assertions (`tests/test_paper_ledger_report.py`) are untouched: the
   rates live in the intent-journal report, not the ledger report.

### P3 — close N97: research report → paper intents adapter

Pure function plus CLI projecting `build_paper_buy_decisions` onto `INTENT_FIELDS`
(`budget_quote → notional_quote`, `decision_received_at → decision_at`, dropping `decision_id`,
`quantity`, `reference_ask`). This is the link the branch name promises.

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
the feature branch under `AGENTS.md`; the Actions supervisor stays read-only, generates no code,
and its name is not a claim that it develops anything.

### P5 — N91 concurrent-run rule

Add re-fetch-before-edit and reconcile-don't-force-push to `docs/OPENHANDS_INTEGRATION_FA.md`,
citing §3.1 of this pass as a first-hand example that timing decides whether a race shows up.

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
  `guard_paper_runner` governs only the paper CLI `Runner`. It does not disable every live CLI or
  LiveBroker entrypoint, and this pass does not claim that it does.
- **Security posture: unchanged.** Nothing was weakened and no gate was relaxed.
- **Workflows:** unmodified; no permission, secret, or trigger changed.

## 7. Blockers requiring owner action

1. **N24 scheduling** — cannot be activated from this branch.
2. **G4/G6/G7** — no proven free turnover field and no auditable zero-cost
   asset→network→contract mapping; `contract_risk_status` stays `unknown`.
3. **G10** — the historical 40-item list must come from owner records.
4. **N49** — rollback namespace and retention need an owner policy.
5. **Promotion criteria and numeric risk limits** — owner decisions.
6. **Row 24 benchmark / capital return / portfolio risk** — blocked on data the ledger lacks.
7. **Overlapping scheduled runs** — cannot be coordinated from inside the branch. P1 bounds the
   damage an overlap causes; it does not schedule the runs.

## 8. Non-claims

- 3357 passing tests is not product completeness. All 40 matrix rows remain partial and no
  percentage is calculable.
- N101 is demonstrated with two real processes synchronized by a barrier, which forces the exact
  check-then-act window. It is not a measurement of how often a real file-system interleaving
  occurs; without the barrier it did not occur.
- N100 says the rates are unreachable by a user; it does not say the computed rates are wrong.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or created.
- This pass edited no code. It added this document only.

## 9. Next task

**P1 in §5 — close N101.** It needs no secret, no paid service and no live path; it is bounded to
`bitpin/paper_intent_journal.py` plus its one caller; and it protects the evidence file before
more scheduled runs write to it concurrently.
