# OpenHands implementation pass — 2027-01-02 (forty-third pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Head before this pass: `924754e61f468ff441ad99d3b9b16771b76f4d31`.

Scope: one bounded product capability, as directed by P1 in
`docs/AUDIT_2027-01-02_FORTYSECOND_PASS_OPENHANDS.md`. **N92** (journal
reachability), **N94** (unstable attempt identity) and **N98** (status-vocabulary
gap) are delivered. No other finding was touched. Nothing in this pass contacts an
exchange, a credential, a paid service, or a live order path.

## 1. Invariants verified before any edit

| Check | Evidence (this session) | Result |
|---|---|---|
| Policy files read first | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` read before any other repository file | PASS |
| Checked-out branch | `git branch --show-current` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/…/pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head | `head.sha=924754e61f468ff441ad99d3b9b16771b76f4d31` = `git rev-parse HEAD` | PASS |
| Working tree clean before the edit | `git status --short` → empty | PASS |
| Cost | Python standard library plus free local scanners only | zero |
| Credentials | none requested, read, printed, or stored | none used |

`main` was never checked out and never written.

## 2. What changed (5 files)

| File | Change |
|---|---|
| `bitpin/paper_intent_journal.py` | N94 identity fix, N98 status family and refusal stage, schema version 2 |
| `scripts/paper_fill_sim.py` | N92 `--intent-journal PATH` wiring, projection, block, exit code 4 |
| `tests/test_paper_intent_journal.py` | +11 focused module tests |
| `tests/test_paper_fill_sim_cli.py` | +10 focused CLI tests |
| `docs/AUDIT_2027-01-02_FORTYTHIRD_PASS_OPENHANDS.md` | this note |

`bitpin/paper_fill_simulation.py`, `bitpin/portfolio_replay.py`,
`bitpin/paper_first.py`, `INTENT_FIELDS`, `gate_intent`,
`refused_unknown_intent_field`, every workflow, and every other file are
unchanged. `git diff --stat` names only the four code/test files above.

### N94 — one logical attempt, one identity

`attempt_id` is now hashed over the validated row **without** `recorded_at`
(`bitpin/paper_intent_journal.py`), matching the in-repo convention already used
by `bitpin/paper_fill_simulation._IDENTITY_FIELDS` and
`bitpin/research_forecast_journal` (N95). `recorded_at` stays in the row and
inside `content_sha256`, so it remains journal metadata.

`IntentOutcomeJournal.append` loads the attempt ids already on disk and returns
`{"attempt_id", "recorded_at", "status"}` where `status` is `appended` or
`duplicate`. A duplicate writes nothing, so replaying the same inputs cannot
inflate the attempted-intent denominator. An existing journal that cannot be read
(symlink, multi-link, truncated, bad schema, tampered hash) raises instead of
being appended to, because appending would make the file unaggregatable.

### N98 — the snapshot-refusal family, additively

The three simulator statuses that had no journal vocabulary are now declared once
in `bitpin/paper_intent_journal.py` (`STATUS_REFUSED_NO_RECORDED_SNAPSHOT`,
`STATUS_REFUSED_SNAPSHOT_WITHOUT_LEVELS`, `STATUS_REFUSED_SNAPSHOT_UNUSABLE_RECORD`,
set `SNAPSHOT_REFUSAL_STATUSES`) and imported by the CLI instead of being
re-declared there. The journal accepts `FILL_STATUSES | REFUSED_STATUSES |
SNAPSHOT_REFUSAL_STATUSES` and reports all three in `refused_by_status`.

The refusal-cause gap is closed inside the journal, not by editing the
simulator: a snapshot-family refusal records `refusal_stage="snapshot"`
(`STAGE_SNAPSHOT`), because the simulator places a book-availability refusal in
its `latency` stage and has no snapshot stage. Ordinary refusals keep deriving
their stage from the result's `refused` stage row, and a stage outside
`REFUSAL_STAGES` now refuses with `refused_intent_unknown_refusal_stage` instead
of being recorded untested. `SCHEMA_VERSION` is 2; version 1 rows keep the same
field set and hash rule and are still readable (`READABLE_SCHEMA_VERSIONS`).

Explicit non-goals honoured: `refused_unknown_intent_field` is untouched, no
snapshot refusal is mapped onto `refused_invalid_snapshot`, and no risk gate,
freshness check, contract-verification rule or paper/live boundary was relaxed.

### N92 — reachability

`scripts/paper_fill_sim.py` gains `--intent-journal PATH`. Every gate-passing
result — fill **and** refusal — is projected onto the journal's seven allowed
fields (`_intent_journal_record`) and appended. The projection is a whitelist: it
drops `reason`, `filled_base`, `spent_quote`, `snapshot_observed_at` and every
other simulator-only field, and it passes the result's own `execution_mode` and
`order_authorized` through so the journal's paper-only check still fires.

A gate refusal is counted in `intent_journal.not_journalable` and is not written:
the gate refuses before the symbol and decision time are validated, so journaling
it would require inventing the identity the journal keys on. Nothing is dropped
silently — a row that cannot be journaled is a named `write_errors` entry.

The payload gains an `intent_journal` block (`enabled`, `status`, `appended`,
`duplicates`, `not_journalable`, `write_errors`, `execution_mode`,
`order_authorized`) **only** when the flag is supplied. Failures are fail-closed:
`write_failed` for a destination that cannot be journaled at all,
`partial_write_failure` for a per-row refusal, stderr lines, and the new
`EXIT_INTENT_JOURNAL_FAILED = 4`, distinct from `EXIT_INVALID_INPUT`.

## 3. Acceptance criteria and measured result

| # | Criterion (P1, §7 of the forty-second pass) | Evidence | Result |
|---|---|---|---|
| 1 | Every simulated result, fill and refusal, is appended; projection is a whitelist; gate not relaxed | `tests/test_paper_fill_sim_cli.py::IntentJournalCliTests::test_fill_and_refusal_share_one_attempted_population`, `…test_every_journaled_row_carries_exactly_the_journal_fields`, `…test_the_projection_never_relaxes_the_paper_only_gate` | PASS |
| 2 | Each of the three simulator refusal statuses is journaled verbatim, with a `snapshot` refusal stage, never collapsed | `…test_each_snapshot_refusal_reaches_the_journal_with_its_own_status` (3 subtests), `tests/test_paper_intent_journal.py::SnapshotRefusalVocabularyTests` (4 tests) | PASS |
| 3 | One logical intent, differing only in `recorded_at`, keeps one `attempt_id`; the second append reports a duplicate, adds no row, and `attempted` stays 1 | `AttemptIdentityTests` (5 tests), `…test_replaying_the_same_inputs_appends_nothing_and_keeps_the_denominator` | PASS |
| 4 | A journal write failure is named, non-zero, distinct from `EXIT_INVALID_INPUT`, and the payload makes no partial-rate claim | `…test_an_unreadable_journal_destination_fails_closed` (`code=4`, `error=refused_journal_path_type`), `…test_a_failed_append_is_named_and_never_silently_dropped` (`code=4`, `refused_journal_open:FileNotFoundError`) | PASS |
| 5 | Flagless output is byte-identical | `…test_flagless_output_is_byte_identical_to_the_recorded_baseline` pins the SHA-256 of the flagless JSON and text output for a fixed fixture; both digests were measured on the pre-change tree (`git archive HEAD`) and match this tree | PASS |
| 6 | `INTENT_FIELDS`, `bitpin/paper_fill_simulation.py`, `bitpin/portfolio_replay.py`, `bitpin/paper_first.py` unchanged; every record stays `paper_only` / `order_authorized=false` | `git diff --stat` names four code/test files; every journal row assertion checks both fields | PASS |
| 7 | N93 respected — the ledger report's absence assertions are untouched | `tests/test_paper_ledger_report.py` passes unchanged; the new rates live in `intent_journal`, never in the ledger report | PASS |
| 8 | Full suite green; no new skip; no workflow change | §4 below | PASS locally; CI reported after the push |

Byte-identity evidence, measured on both trees:

```
pre-change  (git archive HEAD)  json 679cd4e6ce41b95f27cc341b16078a7967fa18e26b59eddb33cc3f80a78255b7
this tree                       json 679cd4e6ce41b95f27cc341b16078a7967fa18e26b59eddb33cc3f80a78255b7
pre-change                      text e94f7b133c4e7956728fd09a2fccdd358cf772776d0164ae42e62ca65d0b0afe
this tree                       text e94f7b133c4e7956728fd09a2fccdd358cf772776d0164ae42e62ca65d0b0afe
```

## 4. Test results (exact)

```
python3 -m unittest tests.test_paper_intent_journal tests.test_paper_fill_sim_cli
  → Ran 78 tests … OK                                        [exit 0]

python3 -m unittest discover -s tests
  → Ran 3357 tests in 131.529s
  → OK (skipped=21)                                          [exit 0]
```

- Unique test ids (loader walk) = **3357**; total executions = **3357**;
  duplicates = **0**; `subTest` ids = 0, so no count is inflated.
- **3336 passed, 21 skipped, 0 failed, 0 errors.**
- Baseline measured on the same head before the edit (`git archive HEAD` in
  `/tmp/base`): `Ran 3336 tests … OK (skipped=21)`. Delta = **+21 tests**, which
  is exactly the 11 module tests and 10 CLI tests added here.
- Skip categories are unchanged and still 21:
  `6+2+3` paper-first/live-disable skips, `8` root-only transaction integration,
  `1` Windows junction, `1` deploy staging scope.
- Interpreter caveat: local Python is 3.13.15, CI runs 3.11 and 3.12.

Static checks, all local and free:

```
python3 -m compileall -q bitpin scripts tests            → OK
bandit -r bitpin scripts -lll -f txt                     → High: 0 (gate passes)
ruff check --ignore E731 --select E4,E7,E9,E722,F811,F821,F822,F823,F841 \
  <the four changed files>                               → All checks passed
semgrep scan --metrics=off --config p/python --quiet <the four changed files>
                                                          → no findings
gitleaks detect --source . --no-git --redact              → no leaks found
```

The full-repository semgrep baseline is unchanged by this pass: `semgrep scan
--metrics=off --config p/python .` reports 20 findings in 9 files both on the
pre-change tree (`git archive HEAD`) and on this tree, and none of the 9 files is
one this pass touched. A first gitleaks run flagged
`tests/__pycache__/test_panel_e2e.cpython-313.pyc`, a bytecode artifact of this
session's own `compileall` (a test fixture string, and `__pycache__/` is
gitignored); after removing the generated caches the filesystem scan is clean and
no bytecode is committed.

## 5. Non-claims

- The intent journal is now reachable from the paper CLI. That makes N92's
  "computed then discarded" defect closed for the CLI route; it does **not** give
  the metric an automatic data source. N97 (research report → `--intents`
  projection) is still open, so a run still needs a hand-authored intent file.
- Rates in `aggregate_intent_outcomes` remain descriptions of recorded simulator
  outcomes under recorded snapshot and cost assumptions. They are not live fill
  rates, not a profit estimate, and not an order authorization.
- 3357 passing tests is not product completeness. The traceability matrix still
  carries 40 partial rows and no weights, so no completion percentage is claimed.
- No candidate becomes paper-eligible: `contract_risk_status` stays `unknown`.
- `guard_paper_runner` still governs only the paper CLI `Runner`; nothing here
  claims it disables every live CLI or `LiveBroker` entrypoint.
- No secret, credential, wallet, authenticated endpoint, order, deposit,
  withdrawal, transfer, or paid service was used or created. PR #1 stays open and
  Draft, untargeted by this pass.

## 6. Next task

**N97 (P2) in the forty-second pass** — the pure-report → `--intents` projection
adapter, which is the missing automatic source now that the journal is reachable.
