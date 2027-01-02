# OpenHands read-only audit — 2027-01-02 (thirty-ninth pass, run 27)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `7a8b1c4977e314986259c8c9b7af8701e9f060fa`.

Scope: **read-only audit only**, as the mission requires for the first run of this agent
session. No source, test, workflow, or configuration file was edited. No product capability
was implemented. No request was made to Bitpin, an exchange, a news feed, or any paid
service. Every probe was local — the full standard-library suite on the checked-out tree,
`grep`/`sed`/`python3` reads of the repository — plus GitHub API reads used only for
invariant and CI checks.

Every number, invariant, and finding below was re-measured in this session against the
checked-out code and the live PR state. Nothing is copied from the thirty-eight prior
records, and where my re-measurement disagrees with the thirty-eighth pass I say so and
show the measurement.

## 1. Safety invariants verified before any product code was read

| Check | Evidence (this session) | Result |
|---|---|---|
| Policy files read first | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` read before any other repository read | PASS |
| Checked-out branch is the permitted one | `git branch --show-current` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=7a8b1c49…` = local `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all&per_page=100` → count `1` | PASS |
| `main` untouched | `GET /branches/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` (unchanged since the thirty-eighth pass) | PASS |
| Working tree clean before the audit | `git status --short` → empty | PASS |
| CI green at the audit head | `GET /commits/7a8b1c49…/check-runs` → `total_count=5`, 5 of 5 `completed`/`success` | PASS |
| No credential, secret, or paid service needed | Local probes plus GitHub API reads only | PASS |

The sandbox opened on an `openhands-workspace-*` branch tracking `main`. Because this clone
is shallow, the permitted branch was materialised explicitly with
`git fetch origin feature/memecoin-intelligence-paper-first:refs/remotes/origin/feature/memecoin-intelligence-paper-first`
followed by `git checkout -B feature/memecoin-intelligence-paper-first origin/feature/memecoin-intelligence-paper-first`.
`main` was never checked out for writing; no work was performed on any other branch.

Five workflows exist at head and none was modified: `python-tests.yml`, `codeql.yml`,
`free-security-scans.yml`, `memecoin-research-manual.yml`,
`autonomous-development-supervisor.yml`. A scan for `pull_request_target` and
`contents: write` across `.github/workflows/` returned **no match** (grep exit 1).

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53220634141/job/164810158677 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53220634141/job/164810158333 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53220634147/job/164810158503 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53220634190/job/164810158081 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164810762426 |

## 2. Baseline measured in this session

Measured on the checked-out tree at `7a8b1c4`, not inferred from an earlier record:

```
python3 -m unittest discover -s tests
  →  Ran 3336 tests in 134.386s
  →  OK (skipped=21)                                    [exit 0]
```

- Unique test ids (loader walk) = **3336**; total executions = **3336**; duplicates = **0**;
  no `subTest` ids present, so no count inflation is claimed or possible.
- **3315 passed, 21 skipped, 0 failed, 0 errors.**
- The count is unchanged from the thirty-eighth pass (3336), as expected: `7a8b1c4` is a
  documentation-only commit on top of `bb753bc`.

**Interpreter caveat, measured:** the local sandbox runs **Python 3.13.15**, while CI runs
3.11 and 3.12. The local green result therefore covers a *third* interpreter, not the two CI
uses. That strengthens confidence rather than replacing it, but a local-only green run is
not evidence about 3.11/3.12 — the CI links in §1 are the evidence for those.

Targeted re-run: `python3 -m unittest tests.test_paper_intent_journal -v` → `Ran 12 tests`,
`OK`. The `ResourceWarning`s reported by the thirty-eighth pass are **confirmed still
present** in this session at `tests/test_paper_intent_journal.py:65, 69, 80, 116, 118` (bare
`open(...)` without a context manager). They do not fail the suite and are cosmetic.

## 3. What `bb753bc` actually delivered, measured against the thirty-seventh pass plan

`bb753bc` added two files and nothing else: `bitpin/paper_intent_journal.py` (+216) and
`tests/test_paper_intent_journal.py` (+122). The thirty-seventh pass defined P1/N92 as a
14-criterion capability. Re-measured here, criterion by criterion:

| # | Criterion | Measured state | Verdict |
|---:|---|---|---|
| 1 | Writer records every attempt, incl. every refusal | `IntentOutcomeJournal.append` accepts all nine statuses (`STATUSES = FILL_STATUSES \| REFUSED_STATUSES`), but **nothing calls it**: a repo-wide grep for `paper_intent_journal\|intent_journal` across `*.py`, `*.md`, `*.yml`, excluding the module, its test and the audit records, returns **no match**. `scripts/paper_fill_sim.py:_append_to_ledger` still does `if result.get("status") not in FILL_STATUSES: continue`, so every refusal is dropped before disk. | **Not done at capability level** (module-level support exists, unreachable) |
| 2 | Fail-closed naming for each refusal cause | `_validate_result` names `refused_intent_not_mapping`, `refused_intent_unknown_field`, `refused_intent_non_paper`, `refused_intent_order_authorized`, `refused_intent_unknown_status`, `refused_intent_invalid_symbol`, `refused_intent_invalid_decision_time`, `refused_intent_invalid_fill_time`, `refused_intent_invalid_stages`, `refused_intent_record_too_large`; `_safe_regular_file` names `refused_journal_open:*`, `refused_journal_not_regular`, `refused_journal_multiple_links`, `refused_journal_size_limit`; `read_intent_journal` names `refused_journal_read:*`, `refused_journal_path_type`, `refused_journal_truncated_or_oversize`, `refused_journal_invalid_json_line`, `refused_journal_schema_mismatch`, `refused_journal_schema_version`, `refused_journal_execution_boundary`, `refused_journal_unknown_status`, `refused_journal_hash_mismatch`, `refused_journal_duplicate_or_invalid_id`. The symlink, multi-link, record-size, journal-size and read-time unknown-status refusals have **no test**. | **Partial** |
| 3 | Refusals recorded as observations, never a fill or a zero | Records carry `status` and `refusal_stage` only; `FIELDS` holds no economic field, so a refusal cannot contribute an amount. `refusal_stage` is taken from the first `stages` entry with `status == "refused"`. | **Done** |
| 4 | `scripts/paper_fill_sim.py --intent-journal PATH` + `intent_journal` payload block | The full flag list is `--snapshots --report --journal --intents --ledger --latency-seconds --queue-ahead-ratio --max-snapshot-age-seconds --taker-fee-rate --max-intents --as-of --format`. There is **no `--intent-journal`**; `build_payload` has no such parameter; the payload has only the `ledger` block. | **Not done** |
| 5 | Aggregate with stated basis and denominator | `aggregate_intent_outcomes` returns `attempted`, `filled`, `partial_fill`, `refused`, `refused_by_status`, `fill_rate`, `refusal_rate`, `partial_fill_rate`, `basis="attempted_intents"`, `partial_fill_counts_as_filled`, each rate carrying `denominator`. | **Done (module level)** |
| 6 | `0/n` distinguished from `n=0`; never `0`/`inf`/`NaN` | `rate()` returns `{"value": None, "denominator": 0, "unavailable_reason": "no_attempted_intents"}` on a zero denominator; tested by `test_zero_denominator_is_unavailable_not_zero` and `test_empty_file_is_a_valid_zero_attempt_journal`. | **Done** |
| 7 | Corrupt/truncated/duplicate → `refused_corrupt_journal`, no partial averaging | The reader raises `IntentJournalError` with a named reason and returns no rows, so no partial average is possible. But the required **status token** `refused_corrupt_journal` does not exist anywhere in the tree; there is no reader CLI to emit it. | **Partial** |
| 8 | Read-only, deterministic, file-order independent | `read_intent_journal` never writes; ids and hashes are `sort_keys=True` canonical JSON. Determinism of ids is tested. **File-order independence is not tested**, and no test pins the aggregate against a shuffled journal. | **Partial** |
| 9 | `intent_outcome_coverage=available_from_intent_journal` at the script layer | `bitpin/paper_ledger_report.py:66` still hardcodes `INTENT_OUTCOME_COVERAGE = "unavailable_from_ledger"`, consumed at `:357` and rendered at `:479-480`; `scripts/paper_ledger_report.py` has no `--intent-journal` flag (its flags are `--ledger --format --min-records --confidence-z`). | **Not done** |
| 10 | `LIMITATIONS`/`ASSUMPTIONS` stating the rates are simulator properties | A two-element `limitations` list lives inside the aggregate return value; there is no module-level constant and no doc. | **Partial** |
| 11 | Import-isolation test (AST / `sys.modules`) | No such test exists for the new module. Measured by hand: `bitpin/paper_intent_journal.py` imports only `hashlib`, `json`, `os`, `stat`, `time` and `.paper_fill_simulation` — the constraint is met by the code but **unpinned by a test**. | **Not done** |
| 12 | Test list (CLI, isolation, order independence, flagless regression) | 12 tests exist, all module-level. CLI tests, isolation test, order-independence test, and the flagless-path regression test do not exist. | **Partial (12 of ~20)** |
| 13 | Docs + matrix Row 24 update | `grep -rn "intent_journal" docs/` → no match outside audit records. `docs/PAPER_LEDGER_REPORT_FA.md:79` still states `intent_outcome_coverage` is always `unavailable_from_ledger`. Matrix Row 24 still lists fill/refusal rate as open. | **Not done** |
| 14 | Full suite green locally and in CI on 3.11 and 3.12 | Measured in §2 and §1. | **Done** |

**Net: 4 done, 5 partial, 5 not done.** The thirty-eighth pass recorded "4 of 14 done, 7
partial, 3 not started". My re-measurement differs in one place and I state why: I score
criterion 1 as *not done* rather than *partial*, because the capability under test is
"the writer records every attempt" and no production path can reach the writer at all.
Scoring it partial would credit a module the product cannot invoke. The module is correct in
isolation but is **dead code**: no user-visible capability changed at `bb753bc`. Claiming N92
closed on the strength of `bb753bc` would be false.

## 4. N94 re-verified by local reproduction

The thirty-eighth pass raised N94 (unstable attempt identity) as a decision that must be
settled before the writer is wired. I reproduced it here rather than trusting the record.

Probe (`/tmp/n94_probe.py`, outside the repository, deleted after use) appended the **same**
logical intent twice through `IntentOutcomeJournal`:

```
attempt_id #1: c8e279a3b15cea1c3c50445112642b20921113f5ce8f0b9dbbbcf1569fb263ff
attempt_id #2: e17853ac23aa2eba6b6f79e57a987d648cf7a2f53476443f4347b500f8ca0a89
ids equal? False
rows on disk: 2
aggregate: {"attempted": 2, "basis": "attempted_intents",
            "fill_rate": {"denominator": 2, "unavailable_reason": null, "value": 0.0},
            "filled": 0,
            "refusal_rate": {"denominator": 2, "unavailable_reason": null, "value": 1.0},
            "refused": 2}
```

Cause, read from the code: `_validate_result` builds the identity from a `base` dict that
**includes `recorded_at`**, and `append()` defaults `recorded_at` to `time.time()`. The
reader cannot distinguish a duplicate run from a genuine second attempt. The fill ledger, by
contrast, reports `duplicates`. There is no `run_id`, no duplicate counter, and no
idempotency rule.

| ID | Finding | Severity |
|---|---|---|
| **N94** | **The attempt identity is not stable, so a re-run silently inflates the denominator.** Journal rows are permanent once written and every later rate inherits the inflation. | **High — must be decided before the writer is wired** |

The three ways out remain mutually exclusive and one must be chosen explicitly: (a) exclude
`recorded_at` from the identity so a re-run dedupes; (b) keep wall-clock identity and add a
`run_id` plus a `duplicates` counter and a declared aggregation rule; (c) keep both and make
`aggregate_intent_outcomes` refuse a journal containing ids that differ only by
`recorded_at`. Option (a) loses *when* an attempt was observed; option (b) is the least lossy
and matches the fill ledger. **This audit recommends (b) but does not decide it
unilaterally** — picking it silently inside an implementation run is how a rate becomes
unreproducible.

## 5. Findings carried forward and re-verified

| ID | Finding | Evidence measured here | Severity |
|---|---|---|---|
| **N92** | Attempted-intent population is computed then discarded on the way to disk. | `simulate_intents` tallies every status in `summary_counts`; `_append_to_ledger` skips non-fill statuses; `bitpin/paper_fill_simulation.py` refuses to journal a refusal. | **High — still open** |
| **N93** | Two tests constrain where N92 may be built. | `tests/test_paper_ledger_report.py` asserts `'"fill_rate"'`, `'"refusal_rate"'`, `'"win_rate_over_intents"'` are absent from `render_json(build_report(...))`. `ImportIsolationTests` sets `STDLIB_ALLOWED = frozenset(("decimal", "json"))` and `PACKAGE_ALLOWED = frozenset(("paper_fill_simulation",))` for `bitpin/paper_ledger_report.py`. Both unchanged at this head. | **High (design constraint) — still binding** |
| **N47** | README live `confirm-live` flows lack a paper-only scope note. | `README.md:6` carries the scope note. | **Closed** |
| **N53** | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` still claims no verified free coding runtime is connected. | The branch carries 39 passes of agent commits, so the sentence is false as written. | Medium |
| **N91** | `docs/OPENHANDS_INTEGRATION_FA.md` records no concurrent-run re-fetch/reconcile rule. | `grep -in "re-fetch\|refetch\|reconcile"` matches `AGENTS.md:11` only. | Low |
| **N24** | The 12-hour schedule is inert from this branch. | `schedule` triggers only fire from the default branch; the supervisor workflow exists only on the feature branch. | Owner-only |
| **Row 24 gaps** | Five named gaps remain in the matrix. | Matrix Row 24 is still `بخشی`. Of the five, only the fill/refusal rate is closable from the simulation's own output; benchmark, capital return and portfolio risk need data the ledger does not hold (no reference price series, no wallet equity, no portfolio state). | Fill/refusal rate: **closable now**; others **blocked on data** |
| **G4/G6/G7** | No proven free public 24h quote-turnover field; no auditable zero-cost asset→network→contract mapping. | Nothing found this pass contradicts it; `contract_risk_status` correctly stays `unknown`. | Owner/data blocker |
| **G10** | The historical "40 selected customizations" list is unrecoverable from available sources. | Matrix header still records it as `بازیابی‌نشده`. | Owner records required |
| **N49** | Rollback namespace and retention policy absent. | Carried forward; nothing this pass changes it. | Owner policy required |

Additional measured detail supporting acceptance criterion 1 of P1: `_result_row`
(`scripts/paper_fill_sim.py:422-438`) emits `reason`, `snapshot_observed_at`,
`filled_base`, `spent_quote`, `net_quote`, `total_round_trip_cost_bps` and `partial_fill`,
none of which are in the journal's allowed input set
`{symbol, decision_at, fill_attempt_at, status, stages, execution_mode, order_authorized}`.
The integration must therefore **project** each result onto the allowed set, not pass it
through — passing it through would raise `refused_intent_unknown_field` for every record.

## 6. Prioritized implementation plan with acceptance criteria

One bounded capability per run. Every item is Python standard library over local files and
offline fixtures: no credential, no paid service, no network.

### P1 — next run: wire the intent-outcome journal end to end (closes N92)

**Why first:** it is the only remaining Row 24 criterion closable from the simulation's own
output, and the module meant to deliver it is already written but unreachable. Finishing the
wiring converts dead code into a measured metric without inventing data.

**Step 0, before any wiring: settle N94.** Pick one of options (a)/(b)/(c) in §4, record the
choice in the module docstring, and pin it with a test. Recommended: (b). A journal whose
denominator changes meaning between runs is worse than no journal.

**Acceptance criteria**

1. `scripts/paper_fill_sim.py` gains `--intent-journal PATH`, distinct from `--journal`
   (snapshot) and `--ledger` (fills). It writes **every** result of the run, fills and all
   seven refusal statuses, **projecting** each result onto the journal's allowed field set
   (per §5, `_result_row` carries keys the writer refuses).
2. Omitting the flag preserves today's payload **byte-for-byte**; the existing
   `tests/test_paper_fill_sim_cli.py` tests pass unmodified. A regression test pins this.
3. The payload gains an `intent_journal` block mirroring `ledger`
   (`enabled`/`status`/`appended`/`duplicates`/`write_errors`/`execution_mode`/`order_authorized`),
   and a write failure sets the same non-zero exit path the ledger uses.
4. A refusal recorded in the journal is never converted into a fill, a zero, or a success;
   its row carries `status` and `refusal_stage` and no economic amount.
5. New read-only CLI `scripts/paper_intent_report.py` (`--journal PATH`,
   `--format json|text`) emits the aggregate with `basis="attempted_intents"`, the
   denominator, and `status` in `{ok, empty, refused_corrupt_journal}`; a corrupt,
   truncated, duplicate-id, tampered-hash or symlinked journal is `refused_corrupt_journal`
   naming the exact reason with **every** rate `None`, never a partial average.
6. `0/n` and `n=0` stay distinguishable: zero denominator yields `None` plus
   `unavailable_reason`, never `0`/`inf`/`NaN`.
7. `scripts/paper_ledger_report.py` gains an optional `--intent-journal PATH` that merges an
   `intent_outcomes` block and replaces `intent_outcome_coverage`/`intent_outcome_reason`
   **after** `build_report()` returns. `bitpin/paper_ledger_report.py` and the N93 tests stay
   untouched; the flagless path stays byte-identical.
8. Determinism: identical journal bytes produce byte-identical JSON (`sort_keys=True`); file
   order cannot change any aggregate (pinned by a shuffled-input test).
9. Every output keeps `execution_mode="paper_only"`, `order_authorized=false`,
   `profitability_claim=false`; a module-level `LIMITATIONS` states that a fill rate is a
   property of the recorded snapshots and cost assumptions, not of the live market.
10. An AST/`sys.modules` isolation test pins the module's imports to the standard library
    plus `bitpin.paper_fill_simulation`, mirroring `ImportIsolationTests`.
11. Refusal-cause coverage for the causes that currently have no test: symlinked path,
    multi-link path, oversized record, oversized journal, unknown status on read.
12. Docs: `docs/PAPER_FILL_SIMULATION_FA.md` and `docs/PAPER_LEDGER_REPORT_FA.md` updated;
    matrix Row 24 records the fill/refusal criterion as satisfied with its test named, and
    keeps benchmark, capital return and portfolio risk open.
13. Full suite green locally and in CI on 3.11 and 3.12; no new skip; no workflow change; no
    numeric risk limit and no eligibility change.
14. The five `ResourceWarning`s at `tests/test_paper_intent_journal.py:65, 69, 80, 116, 118`
    are fixed with context managers while that file is being extended.

**Explicit non-goal:** no promotion, no eligibility change, no order authorization, no live
path. A nonzero measured fill rate is not permission to trade.

### P2 — N53 (governance accuracy)

`docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` must describe the real operating model — an external
OpenHands agent commits to the feature branch under `AGENTS.md`, while the Actions supervisor
stays read-only — and must stop claiming no coding runtime is connected, without claiming the
supervisor generates code. Acceptance: every sentence is verifiable in the repo at that head.

### P3 — N91 (concurrent-run rule)

Add the re-fetch-before-edit and reconcile-don't-force-push rule to
`docs/OPENHANDS_INTEGRATION_FA.md`, matching `AGENTS.md:11`.

### P4 — PR #1 body freshness

Refresh the PR #1 body to the real head after every run that lands a commit. No new PR, no
merge, no ready-for-review.

### P5 — Row 24 benchmark return (blocked)

Requires a versioned, free, recorded reference price series as separate evidence. Without a
provably zero-cost, auditable source this stays `unavailable` and is reported as a blocker,
never implemented with substitute data.

### Not planned (owner-gated, out of agent scope)

Numeric risk limits and promotion thresholds; market-regime pipeline connection (Row 10);
default-branch copies of the scheduled workflows (N24); rollback/retention policy (N49);
recovery of the historical 40-item list (G10); any live-order path.

## 7. Cost, credential, and safety analysis

- **Cost: zero.** Every planned item is the Python standard library over local files and
  offline fixtures. Kimi/OpenRouter remain optional and disabled; no key was touched.
- **Credentials: none.** No Bitpin authentication, exchange key, Telegram token, or model key
  was requested, read, printed, or stored. The only network reads this pass were GitHub API
  reads for the invariant checks. No credential-bearing file was copied, moved, or exposed.
- **Execution routes: none.** The journal is written beside, not inside, broker/Runner state.
  `guard_paper_runner` (`bitpin/paper_first.py`) continues to govern only the paper CLI
  `Runner`, exactly as `AGENTS.md` requires; nothing here claims it disables every live CLI
  or `LiveBroker` entrypoint.
- **Security posture: unchanged.** No fail-closed check, risk gate, freshness check,
  contract-verification rule, or paper/live separation was weakened. N93 exists precisely to
  prevent a future run from weakening one to make tests pass, and N94 is recorded before any
  writer is wired so that no future run can quietly redefine a published rate.

## 8. Blockers requiring owner action

1. **N94 decision:** the attempt-identity rule (§4) must be chosen before the writer is
   wired. This audit recommends (b) but does not decide it unilaterally.
2. **N24 scheduling:** the 12-hour cadence cannot be activated from this branch; a
   default-branch copy of the workflow would be required, which no agent may create.
3. **G4/G6/G7:** no proven free public 24h quote-turnover field and no auditable zero-cost
   asset→network→contract mapping, so `contract_risk_status` stays `unknown`.
4. **G10:** the historical 40-item list must come from owner records.
5. **N49:** rollback namespace and retention need an owner policy.
6. **Promotion criteria and numeric risk limits:** owner decisions.
7. **Row 24 benchmark / capital return / portfolio risk:** blocked on data the ledger does
   not hold and that cannot be invented.

## 9. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show the
  cost model matches real fills, that replay matches real microstructure, or that any
  candidate is paper-eligible.
- 3336 passing tests is not evidence of product completeness. The matrix carries no weights,
  so no overall progress percentage is calculable from it, and most rows remain partial.
- `bb753bc` added a correct-in-isolation module that no production path can reach. Its 12
  tests pass, but they test the module, not a capability the product exposes. N92 remains
  open until P1 is delivered.
- No candidate can become paper-eligible from this pass: `contract_risk_status` stays
  `unknown` because no free verifier exists.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or created.
- This pass changed documentation only. It implements no product capability; that work is P1
  in §6, deferred by the mission's read-only-audit-first instruction.
