# OpenHands read-only audit — 2027-01-01 (thirty-fifth pass, first run of a new session)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `dba06fa4ffe42b8ab8d37dbf3eb76f5b87cdc1ed`.

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service. Every probe ran offline: the full
standard-library test suite on the checked-out tree, plus `grep`/`sed` reads of the
repository, plus GitHub API reads used only for the branch/PR/CI invariant checks.

This is the first pass of a new operating session, so nothing is carried over as assumed:
the safety invariants, the test baseline, every finding below, and the priority order were
re-measured here from the checked-out code and from the live PR/CI state.

## 1. Safety invariants verified before any read of product code

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=dba06fa…` = local `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /branches/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/dba06fa…/check-runs` → `total_count=5`, 5 of 5 `completed`/`success` | PASS |
| Mandated policy files read first | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` both read on the branch before any other read | PASS |
| No credential, secret, or paid service needed | Local probes plus GitHub API reads only | PASS |

The sandbox opened on an `openhands-workspace-*` branch that tracked `main`. Because this is
a shallow clone (`git rev-parse --is-shallow-repository` → `true`), the permitted branch was
materialised explicitly with `git fetch origin feature/memecoin-intelligence-paper-first
--depth=1` and `git checkout -B feature/memecoin-intelligence-paper-first FETCH_HEAD`. No
work was performed while any other branch was checked out, and `main` was never checked out
for writing.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53136659108/job/164544934017 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53136659108/job/164544934326 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53136659154/job/164544934226 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53136659177/job/164544934167 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164545506927 |

Five workflows exist at head and none was modified: `python-tests.yml`, `codeql.yml`,
`free-security-scans.yml`, `memecoin-research-manual.yml`,
`autonomous-development-supervisor.yml`.

## 2. Baseline measured in this session

Measured on the checked-out tree at `dba06fa`, not inferred from an earlier record:

```
python3 -m unittest discover -s tests
  →  Ran 3324 tests in 132.543s
  →  OK (skipped=21)                                    [exit 0]
```

- Unique test ids (loader walk) = **3324**; total executions = **3324** (no `subTest`
  inflation), so no double-counting is claimed.
- **3303 passed, 21 skipped, 0 failed, 0 errors.**
- The 21 skips are the pre-existing platform/optional set (Linux-only owner transaction
  tests, integration CLI tests, and the per-module skips already named in earlier records).
  No new skip was introduced by this pass, because this pass changed nothing executable.

## 3. Findings re-verified against the code in this pass

| ID | Finding | Evidence measured here | Severity |
|---|---|---|---|
| **N92** | **The attempted-intent population is computed and then discarded.** | `scripts/paper_fill_sim.py:441` `simulate_intents` classifies every attempt into `summary_counts` (`:495`) and returns `intents`, `filled`, `partial_fill`, `refused`, `intent_gate_refusals`, `status_counts`. `_append_to_ledger` (`:519`) skips every result whose status is not in `FILL_STATUSES` (`:523`), and the ledger writer would refuse it anyway: `_record_from_result` (`bitpin/paper_fill_simulation.py:470`) raises `"only filled or partial fill results can be journaled"` (`:474`). Repo-wide grep for `intent_outcome`/`fill_rate`/`refusal_rate` returns only modules that **declare the metric unavailable** (`bitpin/paper_ledger_report.py:66-71`, the two Persian docs, and the tests asserting the declaration) — no producer exists. | **High** — blocks roadmap §F (`نرخ پرشدن` / `نرخ رد`) and the only remaining Row 24 criterion closable from data the simulation already produces |
| **N53** | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure." This session is such a runtime, and the branch carries 35 passes of agent commits. | Doc read | Medium — the document understates the real operating model |
| **N47** | `README.md` documents live `confirm-live` / `I ACCEPT THE RISK` flows (`:191`, `:222`, `:245`, `:281`, `:304`) with no note that this branch and mission are paper-only and never invoke them. `grep -in "permitted branch|branch-scope|paper-only scope" README.md` → no match. | Grep | Medium — a reader can mistake mission scope for product scope |
| **N91** | `docs/OPENHANDS_INTEGRATION_FA.md` records no concurrent-run re-fetch/reconcile rule, although `AGENTS.md` requires "Do not overwrite concurrent changes; re-fetch and reconcile." Read in full this session; the rule is absent. | Doc read | Low |
| **N24** | The 12-hour schedule is inert: `schedule` triggers only fire from the default branch, and `autonomous-development-supervisor.yml` exists only on the feature branch. | Workflow read | Owner-only — no agent may create a default-branch copy |
| **G4/G6/G7** | No proven free public 24h quote-turnover field; no auditable zero-cost asset→network→contract mapping. `contract_risk_status` therefore stays `unknown` and `bitpin/memecoin_policy.py` correctly refuses eligibility. | Not contradicted by anything found here | Owner/data blocker |
| **G10** | The historical "40 selected customizations" list is unrecoverable from available sources. | Matrix header records it as `بازیابی‌نشده` | Owner records required |
| **N49** | Rollback namespace and retention policy absent. | Carried forward | Owner policy required |

## 4. New finding this pass — N93: two existing tests constrain where N92 may be built

The P1 design written in the thirty-fourth pass (criterion 5 and criterion 9) names
`bitpin/paper_ledger_report.py` as the home of the new fill-rate/refusal-rate aggregate, and
criterion 4 requires existing tests to pass **unmodified**. Those two requirements conflict
at this head, and the conflict is exact:

1. `tests/test_paper_ledger_report.py:232` `test_partial_fill_is_counted_without_claiming_a_fill_rate`
   renders `build_report()` output and asserts that the strings `"fill_rate"`,
   `"refusal_rate"`, and `"win_rate_over_intents"` are **absent** from it (`:246-247`). Any
   rate key added to that report's payload without a journal present fails this test.
2. `tests/test_paper_ledger_report.py:568` `ImportIsolationTests` allows exactly `decimal`
   and `json` from the standard library (`:575`) and exactly one package-relative import,
   `paper_fill_simulation` (`:576`, enforced at `:597`). `paper_ledger_report.py` therefore
   cannot import a new intent-journal module at all without editing those allowlists — which
   criterion 4 forbids.

**Resolution that satisfies both criteria without weakening either test** (this is the
binding design decision for the next run):

- Put the writer, the reader, and the aggregate in a **new isolated module**
  `bitpin/paper_intent_journal.py`, importing only the standard library plus
  `bitpin.paper_fill_simulation` for the status vocabulary, so the status sets keep exactly
  one definition.
- Put the read-only CLI in a **new** `scripts/paper_intent_report.py`; do not extend
  `bitpin/paper_ledger_report.py`.
- Satisfy criterion 9 (`intent_outcome_coverage` moves to `available_from_intent_journal`
  only when a journal is supplied and clean) at the **script layer**:
  `scripts/paper_ledger_report.py` gains an optional `--intent-journal PATH`, and when it is
  supplied and clean the CLI merges an `intent_outcomes` block and replaces
  `intent_outcome_coverage`/`intent_outcome_reason` in the emitted payload, after
  `build_report()` has returned. `bitpin/paper_ledger_report.py` and its two constraining
  tests are then untouched, and the flagless CLI path stays byte-identical.

This is recorded now because discovering it during implementation would look exactly like a
test failure a later agent might be tempted to "fix" by relaxing the two allowlists — which
`AGENTS.md` forbids.

## 5. Row 24 (Performance Analytics) — precise remaining gap

Three of the four remaining Row 24 criteria need data the fill ledger structurally does not
hold; the fourth does not:

| Criterion | Needs | Closable by code alone? |
|---|---|---|
| **Fill rate / refusal rate** | An attempted-intent population (N92) | **Yes** — `simulate_intents` already classifies every attempt into a named status; only persistence plus a read-only aggregate are missing |
| Benchmark-relative return | A versioned, free reference price series recorded as separate evidence | No — needs a new recorded data source (P5) |
| Return on capital | An equity series or a declared starting balance | No — the ledger holds no wallet balance; a declared CLI starting equity would be an operator input, not a measurement |
| Portfolio risk (exposure, concentration, loss cap) | Wallet and portfolio data | No — Row 25 dependency |

Reporting any of the last three without their data would be fabrication, so
`intent_outcome_coverage="unavailable_from_ledger"` and
`benchmark_coverage="unavailable_from_ledger"` are correct today and must stay correct
until a real producer exists.

## 6. Prioritized implementation plan with acceptance criteria

One bounded capability per run, in priority order. Every item is Python standard library over
local files and offline fixtures, and needs no credential and no paid service.

### P1 — next run: N92, the paper intent-outcome journal (closes Row 24's fill/refusal rate)

**Why first:** it is the only remaining Row 24 criterion closable from the simulation's own
output, and the denominator already exists in memory at `scripts/paper_fill_sim.py:495`. It
turns a declared-unavailable metric into a measured one without inventing data.

**Acceptance criteria**

1. New append-only writer `IntentOutcomeJournal` in a new module
   `bitpin/paper_intent_journal.py`, recording **every** attempt of a run — including every
   refusal — with: deterministic attempt id, `recorded_at`, `symbol`, `decision_at`,
   `fill_attempt_at`, `status`, the refusal stage (from `stages`), and a content hash.
2. Fail-closed naming: a non-paper `execution_mode`, an `order_authorized` other than
   `False`, an unknown status, an unknown field, a record over the size limit, a truncated
   final line, and a symlinked or multi-link journal path are each **refused by name**;
   nothing is silently dropped.
3. Refusals are recorded as observations and never converted into a fill, a zero, or a
   success: a refused intent keeps `filled=0` and contributes no economic amount.
4. `scripts/paper_fill_sim.py` gains an optional `--intent-journal PATH` (distinct from the
   existing snapshot `--journal`); omitting it preserves today's payload byte-for-byte and
   every existing test passes **unmodified**. A new `intent_journal` block in the payload
   mirrors the existing `ledger` block (`enabled`/`status`/`appended`/`duplicates`/
   `write_errors`/`execution_mode`/`order_authorized`).
5. Aggregate (in the new module; see N93 in §4 for why not in `paper_ledger_report.py`):
   `attempted`, `filled`, `partial_fill`, `refused`, `refused_by_status`,
   `fill_rate`/`refusal_rate` with an explicit `basis="attempted_intents"` and the count
   stated in the payload, `partial_fill_rate`, and a declared treatment note saying whether
   `partial_fill` counts as filled.
6. `0/n` (measured zero) is distinguished from `n=0` (no measurement): every rate is `None`,
   never `0`/`inf`/`NaN`, on a zero denominator, and each carries a stated
   `unavailable_reason`.
7. Corrupt, truncated, or duplicate-id journal → `refused_corrupt_journal` naming the exact
   reason, every rate `None`; records are never partially averaged.
8. Read-only and deterministic: the report never mutates the journal, identical bytes give
   byte-identical JSON (`sort_keys=True`), and file order cannot change any aggregate.
9. `execution_mode="paper_only"`, `order_authorized=False`, `profitability_claim=False` on
   every status; `intent_outcome_coverage` becomes `available_from_intent_journal` only when
   a journal is supplied **and** clean, and stays `unavailable_from_ledger` otherwise —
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

### P2 — N93 follow-through is inside P1; then N53 + N47 (governance accuracy of two documents)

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

After every run that lands a commit, refresh the PR #1 body to the real head. A stale body
is a repeat of N88, not a new finding. This pass refreshes it; no new PR, no merge, no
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

## 7. Cost, credential, and safety analysis

- **Cost: zero.** Every planned item is the Python standard library over local files and
  offline fixtures. No API key, subscription, model provider, or quota-bearing service is
  involved. Kimi/OpenRouter remain optional and disabled.
- **Credentials: none.** No Bitpin authentication, exchange key, Telegram token, or model
  key is requested, read, printed, or stored. The only network reads in this pass were
  GitHub API reads for the invariant checks.
- **Execution routes: none.** The planned journal is written beside, not inside,
  broker/Runner state. `guard_paper_runner` continues to govern only the paper CLI `Runner`;
  nothing here claims it disables every live CLI or `LiveBroker` entrypoint.
- **Security posture: unchanged.** No fail-closed check, risk gate, freshness check,
  contract-verification rule, or paper/live separation is weakened, and N93 exists precisely
  to prevent a future run from weakening one to make tests pass.

## 8. Blockers requiring owner action

1. **N24 scheduling:** the 12-hour cadence cannot be activated from this branch; a
   default-branch copy of the workflow would be required, which no agent may create.
2. **G4/G6/G7:** no proven free public 24h quote-turnover field and no auditable zero-cost
   asset→network→contract mapping, so `contract_risk_status` stays `unknown`.
3. **G10:** the historical 40-item list must come from owner records.
4. **N49:** rollback namespace and retention need an owner policy.
5. **Promotion criteria and numeric risk limits:** owner decisions.
6. **Row 24 benchmark / capital return / portfolio risk:** blocked on data the ledger does
   not hold and that cannot be invented.

## 9. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  the cost model matches real fills, that replay matches real microstructure, or that any
  candidate is paper-eligible.
- 3324 passing tests is not evidence of product completeness. The matrix carries no weights,
  so no overall progress percentage is calculable from it, and most rows remain partial.
- No candidate can become paper-eligible from this pass: `contract_risk_status` stays
  `unknown` because no free verifier exists.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or created.
- This pass changed documentation only. It implements no product capability; that work is P1
  in §6, deferred by the mission's read-only-audit-first instruction.
