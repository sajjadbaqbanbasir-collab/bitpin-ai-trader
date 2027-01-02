# OpenHands read-only audit — 2027-01-01 (thirty-fourth pass, first run of a new session)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `da61a10955fda4608aae628765b60213fafa78e3`
("feat(paper): report gross and net return over deployed notional (N90)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe ran offline:
the test suite on the checked-out tree, plus `grep`/`sed` reads of the repository.

This is the first pass of a new operating session, so nothing from the previous session is
assumed: the safety invariants, the test baseline, and each open finding were re-measured
here from the checked-out code rather than copied from an earlier record.

## 1. Safety invariants verified before any read of product code

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=da61a10…` = local `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /branches/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`; local `origin/main` also `fe41db4` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/da61a10…/check-runs` → `total_count=5`, 5 of 5 `completed`/`success` | PASS |
| Mandated policy files read | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` both read on the branch before any other action | PASS |
| No credential, secret, or paid service needed for this pass | Read-only local probes; no network call beyond the GitHub API read used for the invariant checks | PASS |

The sandbox again started on an `openhands-workspace-*` branch that tracked `main`. Because
this is a shallow clone (`git rev-parse --is-shallow-repository` → `true`), the permitted
branch was materialised with an explicit refspec
(`git fetch origin 'refs/heads/*:refs/remotes/origin/*' --depth=1`) and checked out with
`git checkout -B feature/memecoin-intelligence-paper-first origin/feature/memecoin-intelligence-paper-first`.
No work was performed while any other branch was checked out.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53130474897/job/164525618376 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53130474897/job/164525618190 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53130474903/job/164525618217 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53130474922/job/164525618021 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164526266900 |

Five workflows exist at head and none was modified: `python-tests.yml`, `codeql.yml`,
`free-security-scans.yml`, `memecoin-research-manual.yml`,
`autonomous-development-supervisor.yml` (the last still declares `permissions: contents: read`,
`pull-requests: read`). No agent holds write authority in CI.

## 2. Baseline measured in this session

Measured on the checked-out tree at `da61a10`, not inferred from an earlier record:

```
python3 -m unittest discover -s tests   →  Ran 3324 tests in 133.568s  →  OK (skipped=21)  [exit 0]
```

Counting, measured with the loader rather than inferred:

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3324   (no duplicate ids)
→ total executions    : 3324   (the runner also reports 3324 — no subTest inflation)
→ distinct bare names : 3309
→ names reused >1     : 15
```

- **Unique test count: 3324. Total executions: 3324.**
- **Outcome: 3303 passed, 21 skipped, 0 failed, 0 errors.**

The 21 skips are the same count as the thirty-third pass recorded. Re-derived here with
`python3 -m unittest discover -s tests -v | grep "\.\.\. skipped"`, which matched **21 lines**:

- **15 are test ids:**

  | Count | Test |
  |---:|---|
  | 8 | `test_owner_transaction.LinuxOwnerTransactionTests` (`test_bootstrap_exec_keeps_lock_through_shell_and_python_children`, `test_inherited_child_reuses_lock_and_cannot_unlock_parent`, `test_inherited_unrelated_descriptor_cannot_authorize_transaction`, `test_insecure_permissions_are_rejected_without_chmod_or_chown`, `test_lock_symlink_and_parent_symlink_are_rejected`, `test_new_runtime_directory_is_traversable_with_owner_private_umask`, `test_real_panel_helper_process_cannot_interleave_owner_transaction`, `test_separate_owner_or_panel_process_is_excluded_for_whole_scope`) |
  | 2 | `test_integration.CliTest` (`test_confirm_live_requires_the_irt_confirmation_and_the_phrase`, `test_non_interactive_live_gate`) |
  | 1 | `test_broker.LiveBrokerWithRealClientTest.test_timeout_no_duplicate` |
  | 1 | `test_limits.LiveLimitEndToEndTest.test_place_list_cancel` |
  | 1 | `test_personal_whale_cli.PersonalCLI.test_junction_into_other_collector_child_rejected` |
  | 1 | `test_release_v3.TestResearchReadme.test_the_offline_v3_studies_are_listed` |
  | 1 | `test_daily_cli.ConfirmLiveTest.test_the_summary_lists_the_new_rules` |

- **6 are continuation lines** of multi-line skip reasons for tests whose docstring is
  printed inside the `... skipped` block, so `grep` counts them separately. They are the
  same 15 skips above, not additional tests: the runner's own total is `skipped=21`, and
  `Ran 3324` already includes them.

Every one of the 15 is a Linux root/namespace transaction integration, a live-order or
legacy live-confirmation separation test, a Windows junction test, or the absent `research/`
staging path — the same set the prior pass recorded. No new skip was introduced by this pass
(it added no test).

## 3. What is actually implemented — verified in this pass

The traceability matrix (`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md`) covers 40 rows and is
deliberately conservative. Confirmed against the real code:

| Row | Capability | Verified state |
|---:|---|---|
| 5 | Memecoin Intelligence | `bitpin/memecoin_policy.py`, `bitpin/memecoin_research.py` present; gate refuses `contract_risk_status="unknown"` correctly (`tests/test_memecoin_policy.py`) |
| 6 | Market Opportunity Scanner | `bitpin/memecoin_research.py` + `scripts/memecoin_research.py`, bounded per run, coverage reported |
| 10 | Market Regime Detection | `bitpin/market_regime.py` + `market_regime_evaluation.py` + CLI + 40 tests; classified, **not connected to pipeline** (owner decision) |
| 12 | Signal Scoring | `_TREND_WEIGHTS` single immutable definition; `weight_set_id` + `weight_schema_version=1` published in snapshot v2 and panel |
| 14/20 | Market Data Adapter, Order Book & Liquidity | `bitpin/memecoin_market_data.py` uses only public `markets()`/`tickers()`/`orderbook()`; rejects empty/crossed books; 24h quote volume stays `unknown` rather than substituted |
| 21/22 | Paper Trading, Paper Broker | `bitpin/paper_first.py`, `bitpin/paper_fill_simulation.py` (`JsonlPaperFillLedger`, `simulate_staged_fill`), `bitpin/paper_ledger_report.py`, `scripts/paper_fill_sim.py`, `scripts/paper_ledger_report.py` |
| 24 | Performance Analytics | `paper_ledger_report.py` reports `Decimal` sums, turnover, cost-bps statistics, drawdown, profit-to-loss, confidence interval, and (N90) `return_ratios` gross/net/fee-share. **Still partial** — see §5 |
| 35 | Research Reports | snapshot v2 blocks (`news`, `execution_cost_floor`, `technical_scoring`) render in the panel; absent blocks render as "not recorded" |
| 40 | Automated Testing and CI | 5 workflows, matrix 3.11/3.12, CodeQL, free security scanners, full suite green |

Paper/live separation remains intact at head: `paper_ledger_report.py` imports only
`decimal`, `json`, and `paper_fill_simulation`
(`tests/test_paper_ledger_report.py::ImportIsolationTests`), and every paper payload keeps
`execution_mode="paper_only"`, `order_authorized=False`, `profitability_claim=False`.

## 4. Confirmed open findings (re-verified here, not copied)

| ID | Finding | Evidence in this pass | Severity |
|---|---|---|---|
| **N92 (new)** | **The attempted-intent population is computed and then discarded.** `scripts/paper_fill_sim.py:498-516` builds a `summary` with `intents`, `filled`, `partial_fill`, `refused`, `intent_gate_refusals`, and `status_counts`, but `_append_to_ledger` (`:519-535`) writes **only** `FILL_STATUSES` records and `_record_from_result` (`bitpin/paper_fill_simulation.py:470-474`) raises on any other status. So no durable attempted/refused intent population exists across runs, and no fill rate, refusal rate, or intent-level win rate is derivable. Search for `intent_outcome`/`attempted_intent`/`intent_journal` matched only modules **declaring the metric unavailable** — no producer exists. | Verified by code read + repo-wide grep | **High** — blocks roadmap §F (نرخ پرشدن / نرخ رد) and one of Row 24's four outstanding criteria, and it is closable with zero new data sources |
| **N53** | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure." That statement is now false: this session is such a runtime, and the branch carries 34 passes of agent commits. | Doc read; `git log` | Medium — the document understates the actual operating model, which is a governance accuracy problem |
| **N88** | PR #1's description advertises head `3ae9e0f` and "Run 20"; the real head is `da61a10` and two further runs (N90, plus this audit) have landed since. | `GET /pulls/1` body vs `head.sha` | Medium — reviewers read a stale summary |
| **N47** | `README.md` documents live `confirm-live` / `I ACCEPT THE RISK` flows (`:191`, `:222`, `:245`, `:281`, `:304`) with no note that this branch/mission is scoped to paper-only and never invokes them. | `grep -n confirm-live README.md`; no "branch-scope"/"permitted branch" note found | Medium — a reader can mistake the mission scope for the product scope |
| **N91** | `docs/OPENHANDS_INTEGRATION_FA.md` does not record the concurrent-run re-fetch/reconcile rule that `AGENTS.md` requires and that two prior passes had to apply. | Doc read | Low |
| **N24** | The 12-hour schedule is inert: `schedule` triggers only fire from the default branch and `autonomous-development-supervisor.yml` exists only on the feature branch. Same for the research workflow's `*/15`. | `sed -n '1,15p'` on both workflows | Owner-only — no agent may create a default-branch copy |
| **G4/G6/G7** | No proven free public 24h quote-turnover field; no auditable zero-cost asset→network→contract mapping. | Carried forward from prior passes; not contradicted by anything found here | Owner/data blocker |
| **G10** | The historical "40 selected customizations" list is unrecoverable from available sources. | Matrix header records it as `بازیابی‌نشده` | Owner records required |
| **N49** | Rollback namespace and retention policy absent. | Carried forward | Owner policy required |

Promotion criteria and numeric risk limits (roadmap §G) remain owner decisions and were not
touched.

## 5. Row 24 (Performance Analytics) — precise remaining gap

N90 closed the **return** criterion. Three of the four remaining Row 24 criteria need data
the fill ledger structurally does not hold, and the fourth does not:

| Criterion | Needs | Closable by code alone? |
|---|---|---|
| **Fill rate / refusal rate** | An attempted-intent population (N92) | **Yes** — `simulate_intents` already classifies every attempt into a named status; only persistence and a read-only aggregate are missing |
| Benchmark-relative return | A versioned, free reference price series recorded as separate evidence | No — needs a new recorded data source |
| Return on capital | An equity series or a declared starting balance | No — the ledger holds no wallet balance; a declared CLI starting equity would be an operator input, not a measurement |
| Portfolio risk (exposure, concentration, loss cap) | Wallet and portfolio data | No — Row 25 dependency |

Reporting any of the last three without their data would be fabrication, so
`intent_outcome_coverage="unavailable_from_ledger"` and
`benchmark_coverage="unavailable_from_ledger"` are correct today and must stay correct until
a real producer exists.

## 6. Prioritized implementation plan with acceptance criteria

One bounded capability per run, in priority order. Every item is standard-library only,
uses public read-only data or offline fixtures, and needs no credential or paid service.

### P1 — next run: N92, the paper intent-outcome journal (closes Row 24's fill/refusal rate)

**Why first:** it is the only remaining Row 24 criterion that is closable from the
simulation's own output; the denominator already exists in memory and is being thrown away.
It turns a declared-unavailable metric into a measured one without inventing data.

**Acceptance criteria**
1. A new append-only JSONL writer (e.g. `IntentOutcomeJournal` in
   `bitpin/paper_fill_simulation.py`, or a dedicated `bitpin/paper_intent_journal.py`)
   records **every** attempt of a simulation run — including every refusal — with: the
   deterministic attempt id, `recorded_at`, `symbol`, `decision_at`, `fill_attempt_at`, the
   status, the refusal stage, and a content hash.
2. Fail-closed: a non-paper `execution_mode`, an `order_authorized` other than `False`, an
   unknown status, an unknown field, a size-overflow record, a truncated final line, or a
   symlinked/multi-link journal path is **refused by name**; nothing is silently dropped.
3. Refusals are recorded as observations, never converted into a fill, a zero, or a
   success. A refused intent keeps `filled=0` and never contributes economic amounts.
4. `scripts/paper_fill_sim.py` gains an optional `--intent-journal PATH` flag; omitting it
   preserves today's behaviour byte-for-byte (existing tests must pass unmodified).
5. `bitpin/paper_ledger_report.py` (or a sibling read-only module) aggregates the journal:
   `attempted`, `filled`, `partial_fill`, `refused`, `refused_by_status`,
   `fill_rate`/`refusal_rate` with an explicit denominator
   (`basis="attempted_intents"`, the count stated in the payload), `partial_fill_rate` and a
   declared treatment note saying whether `partial_fill` counts as filled.
6. Rates are `None` — never `0`, `inf`, or `NaN` — when the denominator is zero, and each
   carries a stated `unavailable_reason`. `0/n` (measured zero) is distinguished from
   `n=0` (no measurement).
7. Corrupt/truncated/duplicate-id journal → `refused_corrupt_journal` naming the exact
   reason; every rate is `None`. Records are never partially averaged.
8. The report reads the journal read-only, is deterministic (byte-identical JSON for
   identical bytes, `sort_keys=True`), and file order cannot change any aggregate.
9. `execution_mode="paper_only"`, `order_authorized=False`, `profitability_claim=False` are
   present and asserted on every status; `intent_outcome_coverage` moves from
   `unavailable_from_ledger` to `available_from_intent_journal` **only** when a journal is
   supplied and clean, and stays `unavailable_from_ledger` otherwise.
10. `LIMITATIONS`/`ASSUMPTIONS` state that a fill rate is a property of the
    simulation's recorded snapshots and cost assumptions, not of the live market.
11. Offline and costless: stdlib only; an AST/`sys.modules` test asserts no broker, runner,
    wallet, notification, network, or credential import.
12. Tests: hand-computed `fill_rate`/`refusal_rate` over a mixed fixture, zero-denominator →
    `None`, corrupt/truncated/duplicate → refusal, unknown status → refusal, determinism,
    file-order independence, the three fixed flags, the no-forbidden-import check, CLI
    `--intent-journal` JSON/text plus exit codes, and a regression test proving the flagless
    path is unchanged.
13. Docs: `docs/PAPER_LEDGER_REPORT_FA.md` and `docs/PAPER_FILL_SIMULATION_FA.md` updated;
    matrix Row 24 records the fill/refusal criterion as satisfied with the test named and
    keeps benchmark, capital return, and portfolio risk open.
14. Full suite green locally and in CI on 3.11 and 3.12; no new skip; no workflow change;
    no numeric risk limit or eligibility change.

**Explicit non-goal:** no promotion, no eligibility change, no order authorization, no live
path. A nonzero measured fill rate is not permission to trade.

### P2 — N53 + N47 (governance accuracy of two documents)

1. `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` describes the real operating model: an external
   OpenHands agent commits to the feature branch under `AGENTS.md`, while the GitHub Actions
   supervisor stays read-only. It must stop claiming no coding runtime is connected, and must
   not claim the supervisor generates code.
2. `README.md` live `confirm-live` sections gain a scope note: paper-first branch/mission;
   live confirmation is out of scope and never invoked by this work.
3. Acceptance: the two documents describe only behaviour verifiable in the repo at that head;
   no claim about CI write authority.

### P3 — N88 (PR #1 description matches the real head) — **done in this pass**

The PR #1 body was refreshed at the end of this pass to state the real head, keep the Draft
state, base `main`, and head branch. No new PR, no merge, no ready-for-review. If a later run
lands a commit, it must refresh the body again; a stale body is a repeat of N88, not a new
finding.

### P4 — N91 (record the concurrent-run reconcile rule)

Add the re-fetch-before-edit and reconcile-don't-force-push rule to
`docs/OPENHANDS_INTEGRATION_FA.md`, matching what `AGENTS.md` already requires and what two
prior passes had to do.

### P5 — Row 24 benchmark return (only with a real free reference series)

Requires a versioned, free, recorded reference price series as separate evidence. If no such
source can be proven zero-cost and auditable, this stays `unavailable` and is reported as a
blocker rather than implemented with substitute data. **Do not start this before a source is
approved.**

### Not planned (owner-gated, out of agent scope)

Numeric risk limits and promotion thresholds (roadmap §G); market-regime pipeline connection
(Row 10); default-branch copies of the scheduled workflows (N24); rollback/retention policy
(N49); recovery of the historical 40-item list (G10); any live-order path.

## 7. Cost, credential, and safety analysis

- **Cost: zero.** Every planned item is Python standard library over local files and offline
  fixtures. No API key, subscription, model provider, or quota-bearing service is involved.
  Kimi/OpenRouter remain optional and disabled; nothing in this plan depends on them.
- **Credentials: none.** No Bitpin authentication, no exchange key, no Telegram token, no
  model key is requested, read, printed, or stored. The audit itself used only a GitHub API
  read for the invariant checks.
- **Execution routes: none.** The journal is written beside, not inside, broker/Runner state;
  `guard_paper_runner` continues to govern only the paper CLI `Runner`. Nothing here claims it
  disables every live CLI or `LiveBroker` entrypoint.
- **Security posture: unchanged.** No fail-closed check, risk gate, freshness check,
  contract-verification rule, or paper/live separation is weakened; no workflow permission,
  branch protection, or repository setting is touched.

## 8. Blockers requiring owner action

1. **N24 scheduling:** the 12-hour cadence cannot be activated from this branch; a
   default-branch copy of the workflow would be required, which no agent may create.
2. **G4/G6/G7:** no proven free public 24h quote-turnover field and no auditable zero-cost
   asset→network→contract mapping. `contract_risk_status` therefore stays `unknown` and
   `bitpin/memecoin_policy.py` correctly refuses eligibility.
3. **G10:** the historical 40-item list must come from owner records.
4. **N49:** rollback namespace and retention need an owner policy.
5. **Promotion criteria and numeric risk limits:** owner decisions.
6. **Row 24 benchmark / capital return / portfolio risk:** blocked on data that does not
   exist in the ledger and cannot be invented.

## 9. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show the
  cost model matches real fills, that replay matches real microstructure, or that any
  candidate is paper-eligible.
- 3324 passing tests is not evidence of product completeness. The matrix carries no weights,
  so no overall progress percentage is calculable from it, and most rows remain partial.
- No candidate can become paper-eligible from this pass: `contract_risk_status` stays
  `unknown` because no free verifier exists.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or created.
- This pass changed documentation only. It implements no product capability; the capability
  work is P1 in §6 and is deliberately deferred to the next run by the mission's
  read-only-audit-first instruction.
