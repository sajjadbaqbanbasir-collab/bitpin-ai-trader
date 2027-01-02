# OpenHands read-only audit — 2027-01-02 (thirty-eighth pass, run 26)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `bb753bc3e62cf59b2201e7e39aa70dfa5b7c07e7`.

Scope: **read-only audit only**, as the mission requires for the first run of this
agent session. No source, test, workflow, or configuration file was edited. No product
capability was implemented. No request was made to Bitpin, an exchange, a news feed, or any
paid service. Every probe was local — the full standard-library suite on the checked-out
tree, `grep`/`sed`/`python3` reads of the repository — plus GitHub API reads used only for
invariant and CI checks.

Nothing below is copied from the thirty-seven prior records. The invariants, the test
baseline, every finding, and the priority order were re-measured here against the
checked-out code and the live PR state.

## 1. Safety invariants verified before any product code was read

| Check | Evidence (this session) | Result |
|---|---|---|
| Policy files read first | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` read before any other repository read | PASS |
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=bb753bc3e62cf59b2201e7e39aa70dfa5b7c07e7` = local `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all&per_page=100` → count `1` | PASS |
| `main` untouched | `GET /branches/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --short` → empty | PASS |
| CI green at the audit head | `GET /commits/bb753bc…/check-runs` → `total_count=5`, 5 of 5 `completed`/`success` | PASS |
| No credential, secret, or paid service needed | Local probes plus GitHub API reads only | PASS |

The sandbox opened on an `openhands-workspace-*` branch tracking `main`. Because this clone
is shallow, the permitted branch was materialised explicitly with
`git fetch origin refs/heads/feature/memecoin-intelligence-paper-first:refs/remotes/origin/feature/memecoin-intelligence-paper-first`
followed by `git checkout -B feature/memecoin-intelligence-paper-first origin/feature/memecoin-intelligence-paper-first`.
`main` was never checked out for writing; no work was performed on any other branch.

Five workflows exist at head and none was modified: `python-tests.yml`, `codeql.yml`,
`free-security-scans.yml`, `memecoin-research-manual.yml`,
`autonomous-development-supervisor.yml`. A scan for `pull_request_target` and
`contents: write` across `.github/workflows/` returned **no match**.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53186154081/job/164700775257 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53186154081/job/164700775033 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53186154033/job/164700774908 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53186154137/job/164700774897 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164701508612 |

## 2. Baseline measured in this session

Measured on the checked-out tree at `bb753bc`, not inferred from an earlier record:

```
python3 -m unittest discover -s tests
  →  Ran 3336 tests in 132.885s
  →  OK (skipped=21)                                    [exit 0]
```

- Unique test ids (loader walk) = **3336**; total = **3336**; duplicates = **0**; no
  `subTest` ids present, so no count inflation is claimed or possible.
- **3315 passed, 21 skipped, 0 failed, 0 errors.**
- 3336 − 3324 (thirty-seventh pass) = **12**, exactly the 12 tests added by
  `tests/test_paper_intent_journal.py` at `bb753bc`. No other test moved, and the 21 skips
  are the pre-existing platform/optional set.

Targeted re-run: `python3 -m unittest tests.test_paper_intent_journal -v` → `Ran 12 tests`,
`OK`. Two `ResourceWarning`s appear from unclosed file handles inside that new test file
(lines 65, 69, 80, 116 and 118 use bare `open(...)` without a context manager). They do not fail the suite and are cosmetic,
but they are new noise introduced at `bb753bc`.

## 3. What `bb753bc` actually delivered, measured against the thirty-seventh pass plan

`bb753bc` added two files and nothing else: `bitpin/paper_intent_journal.py` (+216) and
`tests/test_paper_intent_journal.py` (+122). The thirty-seventh pass defined P1/N92 as a
14-criterion capability. Measured here, criterion by criterion:

| # | Criterion | Measured state | Verdict |
|---:|---|---|---|
| 1 | Writer records every attempt, incl. every refusal | `IntentOutcomeJournal.append` exists and accepts all nine statuses (`STATUSES = FILL_STATUSES \| REFUSED_STATUSES`), but **nothing calls it**: repo-wide grep for `paper_intent_journal` outside its own module and test returns **no match**. `scripts/paper_fill_sim.py:523` still does `if result.get("status") not in FILL_STATUSES: continue`, so every refusal is still dropped before disk. | **Partial — module unwired (N92 open)** |
| 2 | Fail-closed naming for each refusal cause | `_validate_result` names `refused_intent_non_paper`, `refused_intent_order_authorized`, `refused_intent_unknown_status`, `refused_intent_unknown_field`, `refused_intent_record_too_large`; `_safe_regular_file` names `refused_journal_open:*`, `refused_journal_not_regular`, `refused_journal_multiple_links`, `refused_journal_size_limit`; `read_intent_journal` names `refused_journal_truncated_or_oversize`. Only non-paper, order-authorized, unknown field and unknown status are exercised by a test. The symlink, multi-link, record-size and journal-size refusals have **no test**. | **Partial** |
| 3 | Refusals recorded as observations, never a fill or a zero | Records carry `status` and `refusal_stage` only — no economic field exists on a journal row, so a refusal cannot contribute an amount. `refusal_stage` is taken from the first `stages` entry with `status == "refused"`. | **Done** |
| 4 | `scripts/paper_fill_sim.py --intent-journal PATH` + `intent_journal` payload block | `grep -n "intent-journal" scripts/` → **no match**. `build_payload` has no such parameter; the payload has only the `ledger` block. `--journal` (snapshot journal, `:704`) and `--ledger` (`:708`) remain the only two file flags. | **Not done** |
| 5 | Aggregate with stated basis and denominator | `aggregate_intent_outcomes` returns `attempted`, `filled`, `partial_fill`, `refused`, `refused_by_status`, `fill_rate`, `refusal_rate`, `partial_fill_rate`, `basis="attempted_intents"`, `partial_fill_counts_as_filled`, each rate carrying `denominator`. | **Done (module level)** |
| 6 | `0/n` distinguished from `n=0`; never `0`/`inf`/`NaN` | `rate()` returns `{"value": None, "denominator": 0, "unavailable_reason": "no_attempted_intents"}` on a zero denominator; tested by `test_zero_denominator_is_unavailable_not_zero` and `test_empty_file_is_a_valid_zero_attempt_journal`. | **Done** |
| 7 | Corrupt/truncated/duplicate → `refused_corrupt_journal`, no partial averaging | The reader raises `IntentJournalError` with a named reason and no rows are returned, so no partial average is possible. But the required **status token** `refused_corrupt_journal` does not exist anywhere in the tree; there is no reader CLI to emit it. | **Partial** |
| 8 | Read-only, deterministic, file-order independent | `read_intent_journal` never writes; ids and hashes are `sort_keys=True` canonical JSON. Determinism of ids is tested. **File-order independence is not tested**, and cannot hold today for `refused_by_status` insertion order beyond the `sorted()` key — the aggregate is order-independent by construction, but no test pins it. | **Partial** |
| 9 | `intent_outcome_coverage=available_from_intent_journal` at the script layer | `bitpin/paper_ledger_report.py:357` still hardcodes `INTENT_OUTCOME_COVERAGE`; `scripts/paper_ledger_report.py` has no `--intent-journal` flag. | **Not done** |
| 10 | `LIMITATIONS`/`ASSUMPTIONS` stating the rates are simulator properties | A two-line `limitations` list lives inside the aggregate return value; there is no module-level constant and no doc. | **Partial** |
| 11 | Import-isolation test (AST / `sys.modules`) | No such test exists for the new module. Measured by hand: `bitpin/paper_intent_journal.py` imports only `hashlib`, `json`, `os`, `stat`, `time`, and `.paper_fill_simulation` — the constraint is met by the code but **unpinned by a test**. | **Not done** |
| 12 | Test list (CLI, isolation, order independence, flagless regression) | 12 tests exist, all module-level. CLI tests, isolation test, order-independence test, and the flagless-path regression test do not exist. | **Partial (12 of ~20)** |
| 13 | Docs + matrix Row 24 update | `grep -rn "intent_journal" docs/` → no match outside audit records. `docs/PAPER_LEDGER_REPORT_FA.md:79` still states `intent_outcome_coverage` is always `unavailable_from_ledger`. Matrix Row 24 still lists fill/refusal rate as open. | **Not done** |
| 14 | Full suite green locally and in CI on 3.11 and 3.12 | Measured in §2 and §1. | **Done** |

Net: **4 of 14 criteria done, 7 partial, 3 not started.** The module is correct in isolation
but is **dead code**: no production path can reach it, so no user-visible capability changed
at `bb753bc`. Claiming N92 closed on the strength of `bb753bc` would be false.

## 4. New finding measured this pass

| ID | Finding | Evidence measured here | Severity |
|---|---|---|---|
| **N94** | **The attempt identity is not stable, so a re-run silently inflates the denominator.** | `_validate_result` builds the id from a `base` dict that **includes `recorded_at`** (`bitpin/paper_intent_journal.py:89-100`), and `append()` defaults `recorded_at` to `time.time()`. Reproduced locally: appending the *same* simulated intent twice to one journal yields **two different** `attempt_id`s and `attempted=2`, `fill_rate=1.0` — the reader cannot tell a duplicate run from a genuine second attempt. The fill ledger, by contrast, reports `duplicates` (`scripts/paper_fill_sim.py:519-537`). There is no `run_id`, no duplicate counter, and no idempotency rule. | **High — must be decided before the writer is wired**, because journal rows are permanent once written and every later rate inherits the inflation |

The three ways out are mutually exclusive and one must be chosen explicitly: (a) exclude
`recorded_at` from the identity so a re-run of the same intent dedupes; (b) keep wall-clock
identity and add a `run_id` plus a `duplicates` counter and a declared aggregation rule
(latest run only, or all runs); (c) keep both and make `aggregate_intent_outcomes` refuse a
journal that contains ids which differ only by `recorded_at`. Option (a) loses the record of
*when* an attempt was observed; option (b) is the least lossy and matches how the fill
ledger already behaves. This audit does not pick one — it records the constraint, because
picking it silently inside an implementation run is how a rate becomes unreproducible.

## 5. Findings carried forward and re-verified

| ID | Finding | Evidence measured here | Severity |
|---|---|---|---|
| **N92** | Attempted-intent population is computed then discarded on the way to disk. | `scripts/paper_fill_sim.py:441` tallies every status in `summary_counts`; `:523` skips non-fill statuses; `bitpin/paper_fill_simulation.py:474` refuses to journal a refusal. | **High — still open; the module at `bb753bc` does not close it** |
| **N93** | Two tests constrain where N92 may be built. | `tests/test_paper_ledger_report.py:232-247` asserts `fill_rate`/`refusal_rate`/`win_rate_over_intents` are absent from that report; `ImportIsolationTests` (`:568`, allowlists `:575-576`) allows only `{decimal, json}` and `{paper_fill_simulation}`. Unchanged at this head. | **High (design constraint) — still binding** |
| **N47** | README live `confirm-live` flows lack a paper-only scope note. | `README.md:6` now carries the scope note: "Those live installation, credential, confirmation, and service commands are **not instructions for this paper-first branch**." | **Closed** — drop from the plan |
| **N53** | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` still says no verified free coding runtime is connected. | `:18` — "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure." The branch carries 38 passes of agent commits, so the sentence is false as written. | Medium |
| **N91** | `docs/OPENHANDS_INTEGRATION_FA.md` records no concurrent-run re-fetch/reconcile rule. | `grep -in "re-fetch\|refetch\|reconcile"` matches `AGENTS.md:11` only; the integration doc has no match. | Low |
| **N24** | The 12-hour schedule is inert from this branch. | `schedule` triggers only fire from the default branch; the supervisor workflow exists only on the feature branch. | Owner-only |
| **Row 24 gap** | Three of four remaining criteria need data the ledger does not hold. | Matrix `:95-109`. The ledger holds no reference price series, no wallet equity, no portfolio state. | Benchmark / capital return / risk: **blocked on data**; fill/refusal rate: **closable now** |
| **G4/G6/G7** | No proven free public 24h quote-turnover field; no auditable zero-cost asset→network→contract mapping. | Nothing found this pass contradicts it; `contract_risk_status` correctly stays `unknown`. | Owner/data blocker |
| **G10** | The historical "40 selected customizations" list is unrecoverable from available sources. | Matrix header still records it as `بازیابی‌نشده`. | Owner records required |
| **N49** | Rollback namespace and retention policy absent. | Carried forward; nothing this pass changes it. | Owner policy required |

## 6. Prioritized implementation plan with acceptance criteria

One bounded capability per run. Every item is Python standard library over local files and
offline fixtures: no credential, no paid service, no network.

### P1 — next run: wire the intent-outcome journal end to end (closes N92)

**Why first:** it is the only remaining Row 24 criterion closable from the simulation's own
output, and the module that was supposed to deliver it is already written but unreachable.
Finishing the wiring converts dead code into a measured metric without inventing data.

**Step 0, before any wiring: settle N94.** Pick one of options (a)/(b)/(c) in §4, record the
choice in the module docstring, and pin it with a test. Recommended: (b) — add `run_id`,
keep `recorded_at` in the identity, and have the aggregate refuse or explicitly separate
runs. A journal whose denominator changes meaning between runs is worse than no journal.

**Acceptance criteria**

1. `scripts/paper_fill_sim.py` gains `--intent-journal PATH`, distinct from `--journal`
   (snapshot) and `--ledger` (fills). It writes **every** result of the run, fills and all
   seven refusal statuses, projecting each result onto the journal's allowed field set
   (`_result_row` carries extra keys the writer refuses, so the integration must project,
   not pass through).
2. Omitting the flag preserves today's payload **byte-for-byte**; the 45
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
   **after** `build_report()` returns. `bitpin/paper_ledger_report.py` and the two tests that
   constrain it stay untouched; the flagless path stays byte-identical.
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
merge, no ready-for-review. This pass refreshes it.

### P5 — Row 24 benchmark return (blocked)

Requires a versioned, free, recorded reference price series as separate evidence. Without a
provably zero-cost, auditable source this stays `unavailable` and is reported as a blocker,
never implemented with substitute data.

### Not planned (owner-gated, out of agent scope)

Numeric risk limits and promotion thresholds (roadmap §G); market-regime pipeline connection
(Row 10); default-branch copies of the scheduled workflows (N24); rollback/retention policy
(N49); recovery of the historical 40-item list (G10); any live-order path.

## 7. Cost, credential, and safety analysis

- **Cost: zero.** Every planned item is the Python standard library over local files and
  offline fixtures. Kimi/OpenRouter remain optional and disabled; no key was touched.
- **Credentials: none.** No Bitpin authentication, exchange key, Telegram token, or model key
  was requested, read, printed, or stored. The only network reads this pass were GitHub API
  reads for the invariant checks. A heuristic repo-wide scan for embedded secrets returned
  only synthetic test fixtures (`tests/test_vpn.py:479`, `tests/test_panel_helper.py:483`,
  `tests/test_panel_web.py:1308` and `:1768`, `tests/test_review_fixes.py:222`, the last
  already carrying a `gitleaks:allow` comment); no production credential is present.
- **Execution routes: none.** The journal is written beside, not inside, broker/Runner state.
  `guard_paper_runner` (`bitpin/paper_first.py:34`) continues to govern only the paper CLI
  `Runner`; nothing here claims it disables every live CLI or `LiveBroker` entrypoint.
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
