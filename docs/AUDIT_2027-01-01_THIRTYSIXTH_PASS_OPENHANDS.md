# OpenHands read-only audit — 2027-01-01 (thirty-sixth pass, run 24)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `3e1e3dd787d711b0b8e71bbca5c3c5c3b1312b6a`.

Scope: **read-only audit only**, as the mission requires for a first run. No source, test,
workflow, or configuration file was edited. No product capability was implemented. No
request was made to Bitpin, an exchange, a news feed, or any paid service. Every probe was
local: the full standard-library suite on the checked-out tree, `grep`/`sed`/`python3` reads
of the repository, and GitHub API reads used only for invariant and CI checks.

Nothing is carried over as assumed from the thirty-five prior records. The invariants, the
test baseline, every finding below, and the priority order were re-measured here against the
checked-out code and the live PR state.

## 1. Safety invariants verified before any product code was read

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=3e1e3dd…` = local `git rev-parse HEAD` = `origin` feature ref | PASS |
| Only one PR exists | `GET /pulls?state=all&per_page=20` → count `1` | PASS |
| `main` untouched | `GET /branches/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --short` → empty | PASS |
| CI green at the audit head | `GET /commits/3e1e3dd…/check-runs` → `total_count=5`, 5 of 5 `completed`/`success` | PASS |
| Mandated policy files read first | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` read before any other read | PASS |
| No credential, secret, or paid service needed | Local probes plus GitHub API reads only | PASS |

The sandbox opened on an `openhands-workspace-*` branch tracking `main`. Because this clone
is shallow, the permitted branch was materialised explicitly with
`git fetch origin feature/memecoin-intelligence-paper-first:refs/remotes/origin/feature/…`
followed by `git checkout -B feature/memecoin-intelligence-paper-first origin/feature/…`.
`main` was never checked out for writing, and no work was performed on any other branch.

Five workflows exist at head and none was modified: `python-tests.yml`, `codeql.yml`,
`free-security-scans.yml`, `memecoin-research-manual.yml`,
`autonomous-development-supervisor.yml`. The supervisor manifest is
`permissions: contents: read` + `pull-requests: read`, and no workflow at head contains
`pull_request_target` or `contents: write`.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53149477745/job/164585165974 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53149477745/job/164585165783 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53149477785/job/164585165600 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53149477751/job/164585165633 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164585851012 |

## 2. Baseline measured in this session

Measured on the checked-out tree at `3e1e3dd`, not inferred from an earlier record:

```
python3 -m unittest discover -s tests
  →  Ran 3324 tests in 133.611s
  →  OK (skipped=21)                                    [exit 0]
```

- Unique test ids (loader walk) = **3324**; duplicates = **0**; total executions = **3324**,
  so no `subTest` inflation is claimed or possible.
- **3303 passed, 21 skipped, 0 failed, 0 errors.**
- The 21 skips are the pre-existing platform/optional set. This pass changed nothing
  executable, so it introduced no skip.

## 3. Capability inventory

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` holds 40 rows. Read in full this pass and sampled
against code. The matrix states no weights, so **no overall completion percentage is
calculable**, and row labels such as `اجزای موجود` (components exist) are explicitly defined
as *not* completion. Only Row 24 carries a criterion recorded as satisfied (N90 return
ratios), and even Row 24 remains `بخشی` (partial) overall.

Rows with code present but criteria still unproven are the majority. This audit does not
re-classify them: the matrix's own rule is that a status changes only with a file/function
reference, a named test, and CI output.

## 4. Findings re-verified against the code in this pass

| ID | Finding | Evidence measured here | Severity |
|---|---|---|---|
| **N92** | **The attempted-intent population is computed and then discarded.** | `scripts/paper_fill_sim.py:441` `simulate_intents` builds `results` for every attempt and a `summary_counts` tally (`:495`). `_append_to_ledger` (`:519`) then does `if result.get("status") not in FILL_STATUSES: continue` (`:523`), so every refusal is dropped. The ledger writer would refuse it anyway: `bitpin/paper_fill_simulation.py:470` `_record_from_result` raises `"only filled or partial fill results can be journaled"` (`:474`). `FILL_STATUSES` is `{filled, partial_fill}` (`:53`) while `REFUSED_STATUSES` names seven refusal statuses (`:55-59`). A grep for `fill_rate`/`refusal_rate` returns only `bitpin/paper_ledger_report.py:357-358`, which **declare the metric unavailable**. No producer exists, and `bitpin/paper_intent_journal.py` does not exist. | **High** — blocks roadmap §F (`نرخ پرشدن` / `نرخ رد`) and is the only remaining Row 24 criterion closable from output the simulation already produces |
| **N93** | Two existing tests constrain where N92 may be built. | `tests/test_paper_ledger_report.py:232` `test_partial_fill_is_counted_without_claiming_a_fill_rate` renders the report and asserts `"fill_rate"`, `"refusal_rate"`, `"win_rate_over_intents"` are **absent** (`:246-247`). `ImportIsolationTests` (`:568`) allows `STDLIB_ALLOWED = {decimal, json}` (`:571`) and `PACKAGE_ALLOWED = {paper_fill_simulation}` (`:572`), enforced at `:597`. So `paper_ledger_report.py` cannot gain a rate key or a new package import without editing those allowlists. | **High (design constraint)** — prevents a future run from weakening a test to make a feature fit |
| **N53** | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure." | Doc read at `:18`; this session is such a runtime and the branch carries 36 passes of agent commits. | Medium — document understates the real operating model |
| **N47** | `README.md` documents live `confirm-live` / `I ACCEPT THE RISK` flows with no note that this branch and mission are paper-only. | `grep -in "permitted branch\|branch-scope\|paper-only scope" README.md` → no match. | Medium — a reader can mistake mission scope for product scope |
| **N91** | `docs/OPENHANDS_INTEGRATION_FA.md` records no concurrent-run re-fetch/reconcile rule, although `AGENTS.md` requires "Do not overwrite concurrent changes; re-fetch and reconcile." | Read in full; `grep -in "re-fetch\|refetch\|reconcile"` → no match. | Low |
| **N24** | The 12-hour schedule is inert: `schedule` triggers only fire from the default branch, and `autonomous-development-supervisor.yml` exists only on the feature branch. | Workflow read | Owner-only — no agent may create a default-branch copy |
| **G4/G6/G7** | No proven free public 24h quote-turnover field; no auditable zero-cost asset→network→contract mapping. `contract_risk_status` therefore stays `unknown` and `bitpin/memecoin_policy.py` correctly refuses eligibility. | Not contradicted by anything found here | Owner/data blocker |
| **G10** | The historical "40 selected customizations" list is unrecoverable from available sources. | Matrix header records it as `بازیابی‌نشده` | Owner records required |
| **N49** | Rollback namespace and retention policy absent. | Carried forward; nothing found this pass changes it | Owner policy required |

## 5. Binding design decision for the next run (from N93)

The resolution is unchanged and re-confirmed against the code at this head:

- Put the writer, the reader, and the aggregate in a **new isolated module**
  `bitpin/paper_intent_journal.py`, importing only the standard library plus
  `bitpin.paper_fill_simulation` for the status vocabulary, so the status sets keep exactly
  one definition (`FILL_STATUSES`/`REFUSED_STATUSES`, `:53-64`).
- Put the read-only CLI in a **new** `scripts/paper_intent_report.py`; do not extend
  `bitpin/paper_ledger_report.py`.
- Satisfy `intent_outcome_coverage = available_from_intent_journal` at the **script layer**:
  `scripts/paper_ledger_report.py` gains an optional `--intent-journal PATH`; when supplied
  and clean it merges an `intent_outcomes` block and replaces
  `intent_outcome_coverage`/`intent_outcome_reason` **after** `build_report()` returns.
  `bitpin/paper_ledger_report.py` and its two constraining tests stay untouched, and the
  flagless CLI path stays byte-identical.

CLI surface confirmed this pass, so the new flag must not collide: `scripts/paper_fill_sim.py`
already has `--journal` (`:704`) for the **snapshot** journal, and `--ledger` (`:708`) for the
fill ledger. The new flag is therefore `--intent-journal`, a third, distinct path.

## 6. Row 24 — precise remaining gap

| Criterion | Needs | Closable by code alone? |
|---|---|---|
| **Fill rate / refusal rate** | An attempted-intent population (N92) | **Yes** — `simulate_intents` already classifies every attempt; only persistence plus a read-only aggregate are missing |
| Benchmark-relative return | A versioned, free reference price series recorded as separate evidence | No — needs a new recorded data source (P5) |
| Return on capital | An equity series or a declared starting balance | No — the ledger holds no wallet balance; a declared CLI starting equity would be an operator input, not a measurement |
| Portfolio risk (exposure, concentration, loss cap) | Wallet and portfolio data | No — Row 25 dependency |

Reporting any of the last three today would be fabrication, so
`intent_outcome_coverage="unavailable_from_ledger"` and
`benchmark_coverage="unavailable_from_ledger"` are correct now and must stay correct until a
real producer exists.

## 7. Prioritized implementation plan with acceptance criteria

One bounded capability per run. Every item is Python standard library over local files and
offline fixtures: no credential, no paid service, no network.

### P1 — next run: N92, the paper intent-outcome journal (closes Row 24 fill/refusal rate)

**Why first:** it is the only remaining Row 24 criterion closable from the simulation's own
output. The denominator already exists in memory; persisting it turns a declared-unavailable
metric into a measured one without inventing data.

**Acceptance criteria**

1. New append-only writer `IntentOutcomeJournal` in a new module
   `bitpin/paper_intent_journal.py`, recording **every** attempt of a run, including every
   refusal, with: deterministic attempt id, `recorded_at`, `symbol`, `decision_at`,
   `fill_attempt_at`, `status`, the refusal stage (from `stages`), and a content hash.
2. Fail-closed naming: a non-paper `execution_mode`, an `order_authorized` other than
   `False`, an unknown status, an unknown field, a record over the size limit, a truncated
   final line, and a symlinked or multi-link journal path are each **refused by name**;
   nothing is silently dropped.
3. Refusals are recorded as observations and never converted into a fill, a zero, or a
   success: a refused intent keeps `filled=0` and contributes no economic amount.
4. `scripts/paper_fill_sim.py` gains an optional `--intent-journal PATH` (distinct from the
   snapshot `--journal` at `:704`); omitting it preserves today's payload byte-for-byte and
   all 45 `test_paper_fill_sim_cli.py` tests pass **unmodified**. A new `intent_journal`
   block mirrors the existing ledger block
   (`enabled`/`status`/`appended`/`duplicates`/`write_errors`/`execution_mode`/`order_authorized`).
5. Aggregate in the new module (not in `paper_ledger_report.py`, per §5):
   `attempted`, `filled`, `partial_fill`, `refused`, `refused_by_status`, `fill_rate` /
   `refusal_rate` with explicit `basis="attempted_intents"` and the count stated in the
   payload, `partial_fill_rate`, and a declared note on whether `partial_fill` counts as
   filled.
6. `0/n` (measured zero) is distinguished from `n=0` (no measurement): every rate is `None`,
   never `0`/`inf`/`NaN`, on a zero denominator, each carrying a stated `unavailable_reason`.
7. Corrupt, truncated, or duplicate-id journal → `refused_corrupt_journal` naming the exact
   reason, every rate `None`; records are never partially averaged.
8. Read-only and deterministic: the report never mutates the journal, identical bytes give
   byte-identical JSON (`sort_keys=True`), and file order cannot change any aggregate.
9. `execution_mode="paper_only"`, `order_authorized=False`, `profitability_claim=False` on
   every status; `intent_outcome_coverage` becomes `available_from_intent_journal` only when
   a journal is supplied **and** clean, otherwise stays `unavailable_from_ledger`,
   implemented at the script layer per §5.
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

### P4 — PR #1 description freshness (N88 pattern)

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

## 8. Cost, credential, and safety analysis

- **Cost: zero.** Every planned item is the Python standard library over local files and
  offline fixtures. No API key, subscription, model provider, or quota-bearing service is
  involved. Kimi/OpenRouter remain optional and disabled.
- **Credentials: none.** No Bitpin authentication, exchange key, Telegram token, or model key
  is requested, read, printed, or stored. The only network reads this pass were GitHub API
  reads for the invariant checks. A repo-wide pattern scan for embedded secrets returned only
  synthetic test fixtures that already carry `gitleaks:allow` annotations or obviously fake
  values; no production credential is present.
- **Execution routes: none.** The planned journal is written beside, not inside, broker/Runner
  state. `guard_paper_runner` (`bitpin/paper_first.py:34`, used at `scripts/run_bot.py:903`)
  continues to govern only the paper CLI `Runner`; nothing here claims it disables every live
  CLI or `LiveBroker` entrypoint.
- **Security posture: unchanged.** No fail-closed check, risk gate, freshness check,
  contract-verification rule, or paper/live separation is weakened. N93 exists precisely to
  prevent a future run from weakening one to make tests pass.

## 9. Blockers requiring owner action

1. **N24 scheduling:** the 12-hour cadence cannot be activated from this branch; a
   default-branch copy of the workflow would be required, which no agent may create.
2. **G4/G6/G7:** no proven free public 24h quote-turnover field and no auditable zero-cost
   asset→network→contract mapping, so `contract_risk_status` stays `unknown`.
3. **G10:** the historical 40-item list must come from owner records.
4. **N49:** rollback namespace and retention need an owner policy.
5. **Promotion criteria and numeric risk limits:** owner decisions.
6. **Row 24 benchmark / capital return / portfolio risk:** blocked on data the ledger does
   not hold and that cannot be invented.

## 10. Non-claims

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
  in §7, deferred by the mission's read-only-audit-first instruction.
