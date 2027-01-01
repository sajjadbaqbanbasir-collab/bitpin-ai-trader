# OpenHands read-only audit — 2027-01-01 (thirty-seventh pass, run 25)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `9cfda8e6fcf37ee0113911f7e85612bee038d99e`.

Scope: **read-only audit only**, as the mission requires for the first run of this
agent session. No source, test, workflow, or configuration file was edited. No product
capability was implemented. No request was made to Bitpin, an exchange, a news feed, or any
paid service. Every probe was local — the full standard-library suite on the checked-out
tree, `grep`/`sed`/`python3` reads of the repository — plus GitHub API reads used only for
invariant and CI checks.

Nothing below is copied from the thirty-six prior records. The invariants, the test
baseline, every finding, and the priority order were re-measured here against the
checked-out code and the live PR state.

## 1. Safety invariants verified before any product code was read

| Check | Evidence (this session) | Result |
|---|---|---|
| Policy files read first | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` read before any other repository read | PASS |
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=9cfda8e…` = local `git rev-parse HEAD` = `origin` feature ref | PASS |
| Only one PR exists | `GET /pulls?state=all&per_page=20` → count `1` | PASS |
| `main` untouched | `GET /branches/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --short` → empty | PASS |
| CI green at the audit head | `GET /commits/9cfda8e…/check-runs` → `total_count=5`, 5 of 5 `completed`/`success` | PASS |
| No credential, secret, or paid service needed | Local probes plus GitHub API reads only | PASS |

The sandbox opened on an `openhands-workspace-*` branch tracking `main`. Because this clone
is shallow, the permitted branch was materialised explicitly with
`git fetch origin feature/memecoin-intelligence-paper-first` followed by
`git branch -f feature/memecoin-intelligence-paper-first FETCH_HEAD` and checkout. `main`
was never checked out for writing; no work was performed on any other branch.

Five workflows exist at head and none was modified: `python-tests.yml`, `codeql.yml`,
`free-security-scans.yml`, `memecoin-research-manual.yml`,
`autonomous-development-supervisor.yml`. A scan for `pull_request_target` and
`contents: write` across `.github/workflows/` returned **no match**. The supervisor manifest
is `permissions: contents: read` + `pull-requests: read`.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53156216524/job/164606290259 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53156216524/job/164606290772 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53156216518/job/164606290331 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53156216531/job/164606290029 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164606890761 |

## 2. Baseline measured in this session

Measured on the checked-out tree at `9cfda8e`, not inferred from an earlier record:

```
python3 -m unittest discover -s tests
  →  Ran 3324 tests in 129.506s
  →  OK (skipped=21)                                    [exit 0]
```

- Unique test ids (loader walk) = **3324**; total = **3324**; duplicates = **0**, so no
  `subTest` inflation is claimed or possible.
- **3303 passed, 21 skipped, 0 failed, 0 errors.**
- The 21 skips are the pre-existing platform/optional set. This pass changed nothing
  executable, so it introduced no skip.

## 3. Findings re-verified against the code in this pass

| ID | Finding | Evidence measured here | Severity |
|---|---|---|---|
| **N92** | **The attempted-intent population is computed and then discarded.** | `scripts/paper_fill_sim.py:441` `simulate_intents` builds `results` for every attempt and tallies `summary_counts`; its returned `summary` already reports `intents`, `filled`, `partial_fill`, `refused`, `intent_gate_refusals`. `_append_to_ledger` (`:519`) then does `if result.get("status") not in FILL_STATUSES: continue` (`:523`), so every refusal is dropped on the way to disk. The ledger writer would refuse those records anyway: `bitpin/paper_fill_simulation.py:470` `_record_from_result` raises `"only filled or partial fill results can be journaled"`. `FILL_STATUSES` is `{filled, partial_fill}` while `REFUSED_STATUSES` names seven refusal statuses (`:55-63`). Repo-wide grep for `fill_rate`/`refusal_rate` matches only `tests/test_paper_ledger_report.py` (assertions that the metric is **absent**); `bitpin/paper_intent_journal.py` and `scripts/paper_intent_report.py` do not exist. | **High** — blocks roadmap §F (`نرخ پرشدن` / `نرخ رد`) and is the only remaining Row 24 criterion closable from output the simulation already produces |
| **N93** | Two existing tests constrain where N92 may be built. | `tests/test_paper_ledger_report.py:232` `test_partial_fill_is_counted_without_claiming_a_fill_rate` renders the report and asserts `"fill_rate"`, `"refusal_rate"`, `"win_rate_over_intents"` are **absent** (`:246-247`), and asserts `intent_outcome_coverage` stays `INTENT_OUTCOME_COVERAGE`. `ImportIsolationTests` (`:568`) allows `STDLIB_ALLOWED = {decimal, json}` (`:571`) and `PACKAGE_ALLOWED = {paper_fill_simulation}` (`:572`), enforced by AST walk. So `bitpin/paper_ledger_report.py` cannot gain a rate key or a new package import without editing those allowlists. | **High (design constraint)** — prevents a future run from weakening a test to make a feature fit |
| **Row 24 gap** | Three of four remaining criteria need data the ledger does not hold. | `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md:45` and `:95-109` list benchmark, return on capital, fill/refusal rate, portfolio risk. The ledger holds no reference price series, no wallet balance, and no portfolio state. | Benchmark / capital return / risk: **blocked on data**; fill/refusal rate: **closable now** |
| **N53** | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` still states no verified free coding runtime is connected. | Doc states the claim; this session is such a runtime and the branch carries 37 passes of agent commits. | Medium — document understates the operating model |
| **N47** | `README.md` documents live `confirm-live` / `I ACCEPT THE RISK` flows with no note that this branch and mission are paper-only. | `grep -in "permitted branch\|branch-scope\|paper-only scope" README.md` → no match. | Medium — a reader can mistake mission scope for product scope |
| **N91** | `docs/OPENHANDS_INTEGRATION_FA.md` records no concurrent-run re-fetch/reconcile rule, although `AGENTS.md` requires it. | Read in full; `grep -in "re-fetch\|refetch\|reconcile"` → no match. | Low |
| **N24** | The 12-hour schedule is inert from this branch: `schedule` triggers only fire from the default branch, and `autonomous-development-supervisor.yml` exists only on the feature branch. | Workflow read (`on: schedule: - cron: "17 */12 * * *"` present at head) | Owner-only — no agent may create a default-branch copy |
| **G4/G6/G7** | No proven free public 24h quote-turnover field; no auditable zero-cost asset→network→contract mapping. `contract_risk_status` stays `unknown` and `bitpin/memecoin_policy.py` correctly refuses eligibility. | Not contradicted by anything found here | Owner/data blocker |
| **G10** | The historical "40 selected customizations" list is unrecoverable from available sources. | Matrix header records it as `بازیابی‌نشده` | Owner records required |
| **N49** | Rollback namespace and retention policy absent. | Carried forward; nothing found this pass changes it | Owner policy required |

## 4. Binding design decision carried into P1 (from N93)

Re-confirmed against the code at this head:

- Put the writer, the reader, and the aggregate in a **new isolated module**
  `bitpin/paper_intent_journal.py`, importing only the standard library plus
  `bitpin.paper_fill_simulation` for the status vocabulary, so `FILL_STATUSES` /
  `REFUSED_STATUSES` keep exactly one definition.
- Put the read-only CLI in a **new** `scripts/paper_intent_report.py`; do **not** extend
  `bitpin/paper_ledger_report.py`.
- Satisfy `intent_outcome_coverage = available_from_intent_journal` at the **script layer**:
  `scripts/paper_ledger_report.py` gains an optional `--intent-journal PATH`; when supplied
  and clean it merges an `intent_outcomes` block and replaces
  `intent_outcome_coverage`/`intent_outcome_reason` **after** `build_report()` returns.
  `bitpin/paper_ledger_report.py` and its two constraining tests stay untouched, and the
  flagless CLI path stays byte-identical.
- CLI surface confirmed this pass: `scripts/paper_fill_sim.py` already uses `--journal`
  (snapshot journal, `:704`) and `--ledger` (fill ledger, `:708`). The new flag is therefore
  `--intent-journal`, a third, distinct path.

## 5. Prioritized implementation plan with acceptance criteria

One bounded capability per run. Every item is Python standard library over local files and
offline fixtures: no credential, no paid service, no network.

### P1 — next run: N92, the paper intent-outcome journal (closes the Row 24 fill/refusal criterion)

**Why first:** it is the only remaining Row 24 criterion closable from the simulation's own
output. The attempted-intent denominator already exists in memory in `simulate_intents`;
persisting it turns a declared-unavailable metric into a measured one without inventing data.

**Acceptance criteria**

1. New append-only writer `IntentOutcomeJournal` in a new module
   `bitpin/paper_intent_journal.py`, recording **every** attempt of a run including every
   refusal, with: deterministic attempt id, `recorded_at`, `symbol`, `decision_at`,
   `fill_attempt_at`, `status`, the refusal stage drawn from the result's `stages`, and a
   content hash.
2. Fail-closed naming: a non-paper `execution_mode`, an `order_authorized` other than
   `False`, an unknown status, an unknown field, an over-limit record, a truncated final
   line, and a symlinked or multi-link journal path are each **refused by name**; nothing is
   silently dropped.
3. Refusals are recorded as observations and never converted into a fill, a zero, or a
   success: a refused intent keeps `filled=0` and contributes no economic amount.
4. `scripts/paper_fill_sim.py` gains an optional `--intent-journal PATH` (distinct from the
   snapshot `--journal`); omitting it preserves today's payload byte-for-byte and all 45
   `tests/test_paper_fill_sim_cli.py` tests pass **unmodified**. A new `intent_journal` block
   mirrors the existing ledger block
   (`enabled`/`status`/`appended`/`duplicates`/`write_errors`/`execution_mode`/`order_authorized`).
5. Aggregate in the new module: `attempted`, `filled`, `partial_fill`, `refused`,
   `refused_by_status`, `fill_rate` / `refusal_rate` with explicit
   `basis="attempted_intents"` and the denominator count stated in the payload,
   `partial_fill_rate`, and a declared note on whether `partial_fill` counts as filled.
6. `0/n` (measured zero) is distinguished from `n=0` (no measurement): every rate is `None`,
   never `0`/`inf`/`NaN`, on a zero denominator, each carrying a stated
   `unavailable_reason`.
7. Corrupt, truncated, or duplicate-id journal → `refused_corrupt_journal` naming the exact
   reason, every rate `None`; records are never partially averaged.
8. Read-only and deterministic: the report never mutates the journal, identical bytes give
   byte-identical JSON (`sort_keys=True`), and file order cannot change any aggregate.
9. `execution_mode="paper_only"`, `order_authorized=False`, `profitability_claim=False` on
   every status; `intent_outcome_coverage` becomes `available_from_intent_journal` only when
   a journal is supplied **and** clean, otherwise stays `unavailable_from_ledger`,
   implemented at the script layer per §4.
10. `LIMITATIONS`/`ASSUMPTIONS` state that a fill rate is a property of the simulation's
    recorded snapshots and cost assumptions, not of the live market.
11. Offline and costless: stdlib only; an AST/`sys.modules` test asserts no broker, runner,
    wallet, notification, network, or credential import, mirroring
    `tests/test_paper_ledger_report.py::ImportIsolationTests`.
12. Tests: hand-computed `fill_rate`/`refusal_rate` over a mixed fixture; zero denominator →
    `None`; corrupt/truncated/duplicate → refusal; unknown status → refusal; determinism;
    file-order independence; the three fixed flags; the no-forbidden-import check; CLI
    `--intent-journal` JSON/text plus exit codes; and a regression test proving the flagless
    path is unchanged.
13. Docs: `docs/PAPER_LEDGER_REPORT_FA.md` and `docs/PAPER_FILL_SIMULATION_FA.md` updated;
    matrix Row 24 records the fill/refusal criterion as satisfied with its test named, and
    keeps benchmark, capital return, and portfolio risk open.
14. Full suite green locally and in CI on 3.11 and 3.12; no new skip; no workflow change; no
    numeric risk limit and no eligibility change.

**Explicit non-goal:** no promotion, no eligibility change, no order authorization, no live
path. A nonzero measured fill rate is not permission to trade.

### P2 — N53 + N47 (governance accuracy of two documents)

1. `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` describes the real operating model: an external
   OpenHands agent commits to the feature branch under `AGENTS.md`, while the Actions
   supervisor stays read-only. It must stop claiming no coding runtime is connected, and
   must not claim the supervisor generates code.
2. `README.md` live `confirm-live` sections gain a scope note: paper-first branch and
   mission; live confirmation is out of scope and never invoked by this work.
3. Acceptance: both documents describe only behaviour verifiable in the repo at that head.

### P3 — N91 (record the concurrent-run reconcile rule)

Add the re-fetch-before-edit and reconcile-don't-force-push rule to
`docs/OPENHANDS_INTEGRATION_FA.md`, matching what `AGENTS.md` already requires.

### P4 — PR #1 description freshness

After every run that lands a commit, refresh the PR #1 body to the real head. A stale body is
a repeat of N88, not a new finding. This pass refreshes it; no new PR, no merge, no
ready-for-review.

### P5 — Row 24 benchmark return (only with a real free reference series)

Requires a versioned, free, recorded reference price series as separate evidence. If no such
source can be proven zero-cost and auditable, this stays `unavailable` and is reported as a
blocker rather than implemented with substitute data. **Do not start before a source is
approved.**

### Not planned (owner-gated, out of agent scope)

Numeric risk limits and promotion thresholds (roadmap §G); market-regime pipeline connection
(Row 10); default-branch copies of the scheduled workflows (N24); rollback/retention policy
(N49); recovery of the historical 40-item list (G10); any live-order path.

## 6. Cost, credential, and safety analysis

- **Cost: zero.** Every planned item is the Python standard library over local files and
  offline fixtures. No API key, subscription, model provider, or quota-bearing service is
  involved. Kimi/OpenRouter remain optional and disabled.
- **Credentials: none.** No Bitpin authentication, exchange key, Telegram token, or model key
  was requested, read, printed, or stored. The only network reads this pass were GitHub API
  reads for the invariant checks. A heuristic repo-wide scan for embedded secrets returned
  only synthetic test fixtures (a wrong-password assertion and a sample TOTP secret in a
  test); no production credential is present.
- **Execution routes: none.** The planned journal is written beside, not inside,
  broker/Runner state. `guard_paper_runner` (`bitpin/paper_first.py:34`, used at
  `scripts/run_bot.py:903`) continues to govern only the paper CLI `Runner`; nothing here
  claims it disables every live CLI or `LiveBroker` entrypoint.
- **Security posture: unchanged.** No fail-closed check, risk gate, freshness check,
  contract-verification rule, or paper/live separation is weakened. N93 exists precisely to
  prevent a future run from weakening one to make tests pass.

## 7. Blockers requiring owner action

1. **N24 scheduling:** the 12-hour cadence cannot be activated from this branch; a
   default-branch copy of the workflow would be required, which no agent may create.
2. **G4/G6/G7:** no proven free public 24h quote-turnover field and no auditable zero-cost
   asset→network→contract mapping, so `contract_risk_status` stays `unknown`.
3. **G10:** the historical 40-item list must come from owner records.
4. **N49:** rollback namespace and retention need an owner policy.
5. **Promotion criteria and numeric risk limits:** owner decisions.
6. **Row 24 benchmark / capital return / portfolio risk:** blocked on data the ledger does
   not hold and that cannot be invented.

## 8. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show the
  cost model matches real fills, that replay matches real microstructure, or that any
  candidate is paper-eligible.
- 3324 passing tests is not evidence of product completeness. The matrix carries no weights,
  so no overall progress percentage is calculable from it, and most rows remain partial.
- No candidate can become paper-eligible from this pass: `contract_risk_status` stays
  `unknown` because no free verifier exists.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or created.
- This pass changed documentation only. It implements no product capability; that work is P1
  in §5, deferred by the mission's read-only-audit-first instruction.
