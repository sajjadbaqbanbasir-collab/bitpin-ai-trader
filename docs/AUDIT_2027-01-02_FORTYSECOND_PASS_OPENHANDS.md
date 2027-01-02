# OpenHands read-only audit — 2027-01-02 (forty-second pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `03a9d8a26bf55c933b54a038e5c3e5ac864007b1`.

Scope: **read-only audit only**, as the mission requires for the first run of this agent
session. No source, test, workflow, or configuration file was edited. No product capability
was implemented. No request was made to Bitpin, an exchange, a news feed, or any paid
service. Every probe was local — the full standard-library suite on the checked-out tree plus
`grep`/`sed`/`python3` reads of the repository — with GitHub API reads used only for
invariant and CI checks. Hand-written probe scripts lived in `/tmp` and were deleted.

This pass adds **one new finding, N98**, which invalidates part of the P1 plan published by
the forty-first pass: projecting the simulator result onto the journal's *field* set is
necessary but **not sufficient**, because the two components also disagree on the *status*
vocabulary. All numbers below were measured in this session at `03a9d8a`.

## 1. Safety invariants verified before any product code was read

| Check | Evidence (this session) | Result |
|---|---|---|
| Policy files read first | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` read before any other repository read | PASS |
| Checked-out branch is the permitted one | `git branch --show-current` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=03a9d8a26bf55c933b54a038e5c3e5ac864007b1` = `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all&per_page=100` → count `1` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status` → "nothing to commit, working tree clean" | PASS |
| CI green at the audit head | `GET /commits/03a9d8a2…/check-runs` → `total_count=5`, 5 of 5 `completed`/`success` | PASS |
| No workflow grants write authority | `grep -rn "pull_request_target\|contents: write" .github/workflows/` → no match (exit 1) | PASS |
| No credential, secret, or paid service needed | Local probes plus GitHub API reads only | PASS |

The sandbox opened on `openhands-workspace-1agF4PieFNGnpnWSyLXXfy`. The permitted branch was
materialised with
`git fetch origin feature/memecoin-intelligence-paper-first:refs/remotes/origin/feature/memecoin-intelligence-paper-first --depth=50`
and `git checkout -B feature/memecoin-intelligence-paper-first origin/feature/memecoin-intelligence-paper-first`.
`main` was never checked out for writing on this branch, and no work was performed on any
other branch.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53252361310/job/164912356720 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53252361310/job/164912356388 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53252361350/job/164912356489 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53252361352/job/164912356626 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164912884952 |

## 2. Baseline measured in this session

Measured on the checked-out tree at `03a9d8a`, not inferred from an earlier record:

```
python3 -m unittest discover -s tests
  →  Ran 3336 tests in 131.774s
  →  OK (skipped=21)                                    [exit 0]
```

- Unique test ids (loader walk) = **3336**; total executions = **3336**; duplicates = **0**;
  no `subTest` ids present, so no count inflation is claimed or possible.
- **3315 passed, 21 skipped, 0 failed, 0 errors.**

Skip categories, measured with
`python3 -m unittest discover -s tests -v | grep -oE "skipped '[^']*'" | sort | uniq -c`:

```
      6 skipped 'Legacy live confirmation behavior is disabled in this paper-first branch'
      2 skipped 'Legacy live-order integration is intentionally disabled in this paper-first branch'
      8 skipped 'Linux root-only transaction integration'
      3 skipped 'Live confirmation is intentionally unavailable in this paper-first branch'
      1 skipped 'Windows junction regression'
      1 skipped 'research/ is not copied to the server (deploy/lib.sh stage_code): update.sh runs the tests there'
```

`6+2+8+3+1+1 = 21`. Only **11** of the 21 (6 + 2 + 3) are paper-first/live-disable safety
skips; 8 are root-only transaction integration (host capability), 1 is a Windows junction
regression (platform), and 1 is a deploy staging-scope check. The forty-first pass corrected
this characterisation and this pass reproduces its correction independently.

**Interpreter caveat, measured:** the local sandbox runs **Python 3.13.15**, while CI runs
3.11 and 3.12. The local green result therefore covers a *third* interpreter; the CI links in
§1 are the evidence for 3.11/3.12.

Per-module test counts measured with `grep -c "def test_"`:

| Module | Tests |
|---|---|
| `tests/test_paper_ledger_report.py` | 50 |
| `tests/test_paper_fill_sim_cli.py` | 45 |
| `tests/test_paper_fill_simulation.py` | 41 |
| `tests/test_paper_intent_journal.py` | 12 |

## 3. Re-verification of the carried-forward findings

Each row was re-measured at `03a9d8a`, not copied.

| ID | Claim | My measurement this pass | Verdict |
|---|---|---|---|
| **N92** | Attempted-intent population is computed then discarded on the way to disk. | `scripts/paper_fill_sim.py:523` still reads `if result.get("status") not in FILL_STATUSES: continue` inside `_append_to_ledger`, so every refused status is dropped before disk. A repo-wide `grep -rn "paper_intent_journal\|intent_journal\|IntentOutcomeJournal"` over `*.py`, `*.yml`, `*.json`, `*.md`, excluding the module, its test, and the `docs/AUDIT_*` records, returns **no match**. `grep -rn '"intents"' --include=*.py .` matches only `scripts/paper_fill_sim.py:499` (a summary counter) and two test assertions — nothing writes the `--intents` file. | **CONFIRMED — open** |
| **N93** | Two test constraints bound where N92 may be built. | `tests/test_paper_ledger_report.py:246` still asserts `'"fill_rate"'`, `'"refusal_rate"'`, `'"win_rate_over_intents"'` are absent from `render_json(build_report(...))`. `STDLIB_ALLOWED = frozenset(("decimal", "json"))` at `:575` and `PACKAGE_ALLOWED = frozenset(("paper_fill_simulation",))` at `:576`, enforced by an AST walk. | **CONFIRMED — binding** |
| **N94** | The attempt identity is not stable; a re-run silently inflates the denominator. | Reproduced independently, see §4. | **CONFIRMED — open** |
| **N95** | N94 is not an owner-gated decision: the in-repo convention already excludes `recorded_at` from identity. | `bitpin/paper_fill_simulation.py:110-113` `_IDENTITY_FIELDS` contains no `recorded_at`; `bitpin/research_forecast_journal.py:179-183` states "recorded_at is journal metadata, not forecast identity". | **CONFIRMED — accepts the framing** |
| **N96** | P1 criteria 2 and 3 are mutually exclusive as written. | `build_payload` still emits `"ledger": {...}` unconditionally at `scripts/paper_fill_sim.py:574-576`, and `config.replay_reference_time` is still added conditionally at `:580-581`. The stated resolution (emit `intent_journal` only when `--intent-journal` is supplied) remains the only shape that satisfies both. | **CONFIRMED — resolution holds** |
| **N97** | `build_paper_buy_decisions` output cannot be consumed by `gate_intent`. | `bitpin/portfolio_replay.py:124-135` still emits `{budget_quote, decision_id, decision_received_at, execution_mode, order_authorized, quantity, reference_ask, side, symbol}`; `INTENT_FIELDS` at `bitpin/paper_fill_simulation.py:67-70` is still `{decision_at, execution_mode, notional_quote, order_authorized, side, symbol}`. `scripts/run_portfolio_replay.py:31` still requires a hand-authored `decisions` JSON array. | **CONFIRMED — open** |
| **N53** | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` claims no coding runtime is connected. | The "Explicit capability boundary" section still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure." The branch carries 42 passes of agent commits, so the sentence is false as written. | **CONFIRMED — open** |
| **N91** | `docs/OPENHANDS_INTEGRATION_FA.md` records no concurrent-run rule. | `grep -in "re-fetch\|refetch\|reconcile\|force-push"` on the integration doc → no match (exit 1). `AGENTS.md:11` is the only place the rule appears. | **CONFIRMED — open** |
| **N24** | The 12-hour schedule is inert from this branch. | `autonomous-development-supervisor.yml:6` declares `cron: "17 */12 * * *"` and `memecoin-research-manual.yml:6` declares `cron: "*/15 * * * *"`. `main`'s tree (`git ls-tree --name-only origin/main`) contains **no `.github` entry**, and `schedule` triggers only fire from the default branch, so both are inert. | **Owner-only** |
| **PR #1 body freshness** | The body describes an older head. | The body's heading reads "Run 28 (pass 40) … head `2199ba0`" while the actual head is `03a9d8a`. The body also still says "All 21 skips are deliberate paper-first safety skips", which pass 41 disproved and §2 above disproves again. | **CONFIRMED — stale** |

## 4. N94 re-verified by local reproduction

A `/tmp` probe appended the **same** logical intent twice through `IntentOutcomeJournal` with a
valid refusal status (each of `refused_no_recorded_snapshot`, `refused_snapshot_without_levels`
and `refused_snapshot_unusable_record` is *not* a valid status — see N98 — so a
`paper_fill_simulation` refusal status was used):

```
ids equal? False 667e137916ce 33df5c90f0d2
rows on disk: 2 | attempted: 2
```

Cause, read from the code: `_validate_result` builds `base` including `recorded_at`
(`bitpin/paper_intent_journal.py:91`), hashes `base` into `attempt_id` (`:100-101`), and
`append()` defaults `recorded_at` to `time.time()` (`:115-116`). Two appends of one logical
intent therefore produce two identities and a doubled denominator. `read_intent_journal`'s
duplicate guard (`:164-167`) cannot help, because the two rows genuinely differ.

## 5. NEW — N98: field projection alone cannot connect the simulator to the journal

The forty-first pass's P1 criterion 1 requires the integration to "project each result onto the
allowed set". Measured at `03a9d8a`, that is necessary but **not sufficient**: the two
components also disagree on the status vocabulary.

```
FILL_STATUSES    = {filled, partial_fill}
REFUSED_STATUSES = {refused_cost_model, refused_invalid_intent, refused_invalid_snapshot,
                    refused_no_queue_access, refused_non_paper_intent, refused_stale_at_fill,
                    refused_unknown_intent_field}
```

The journal accepts exactly `FILL_STATUSES | REFUSED_STATUSES`. The simulator CLI additionally
emits three statuses that appear in **neither** set:

```
CLI refused_no_recorded_snapshot     = refused_no_recorded_snapshot      in journal STATUSES? False
CLI snapshot_without_levels          = refused_snapshot_without_levels   in journal STATUSES? False
CLI snapshot_unusable_record         = refused_snapshot_unusable_record  in journal STATUSES? False
```

Probe: a real `simulate_intents` result for an eligible intent with no recorded snapshot,
projected onto the journal's allowed **fields**,

```
CLI result status : refused_no_recorded_snapshot
projected keys    : ['decision_at','execution_mode','fill_attempt_at','order_authorized','stages','status','symbol']
journal append    : REFUSED -> refused_intent_unknown_status
```

Two consequences:

1. **The wiring needs a status decision, not just a field decision.** Naively collapsing the
   three snapshot refusals onto an existing member (e.g. `refused_invalid_snapshot`) would
   mislabel a *missing* recorded book as an *invalid* one, and the journal's own
   `refusal_stage` would not rescue the distinction: `_snapshot_refusal`
   (`scripts/paper_fill_sim.py:412-416`) calls `refuse_staged_fill`, whose default stage is
   `STAGE_LATENCY` (`bitpin/paper_fill_simulation.py:306`). The measured `stages` list for a
   no-snapshot refusal is

   ```
   [{"stage":"intent","status":"passed"},
    {"stage":"latency","status":"refused","detail":"no recorded snapshot exists at or before the decision time"},
    {"stage":"participation","status":"not_reached"},
    {"stage":"cost_model","status":"not_reached"}]
   ```

   so the journal would record `refusal_stage="latency"` for a book-availability cause, and
   `STAGE_NAMES` (`bitpin/paper_fill_simulation.py:76`) has no snapshot stage to record it
   honestly.

2. **The choice is unconstrained by tests.** No test pins the journal's `STATUSES` literal or
   the simulator's status literals:

   ```
   grep -rn "INTENT_FIELDS" tests/                                    → no match
   grep -n "STATUSES\|^FIELDS\|schema_version" tests/test_paper_intent_journal.py → no match
   ```

   `tests/test_paper_intent_journal.py` imports only three concrete statuses (`STATUS_FILLED`,
   `STATUS_PARTIAL_FILL`, `STATUS_REFUSED_STALE_AT_FILL`) and its `result()` helper hard-codes
   `"stages": [{"stage": "latency", "status": "refused"}]`, so the stage mislabelling above is
   invisible to the current suite.

| ID | Finding | Severity |
|---|---|---|
| **N98** | The simulator's three snapshot-refusal statuses are outside the journal's accepted vocabulary, and the journal would record their cause under the wrong stage. P1 as published ("project onto the allowed set") would have failed at `refused_intent_unknown_status` on its first no-snapshot case, or been "fixed" by collapsing three distinct causes into one — losing the refusal attribution the journal exists to provide. | **Plan defect — must be resolved before P1's wiring is implemented** |

**Resolution adopted for the wiring:** the journal gains an explicit, additive snapshot-refusal
family rather than a lossy collapse. Concretely: export the three CLI statuses from a shared
location, add them to the journal's accepted `STATUSES` and to `refused_by_status`, add a
`snapshot` member to the refusal-stage vocabulary so the cause is recorded where it happened,
and bump `SCHEMA_VERSION`. This is additive — every existing row shape stays readable — and it
does not touch `INTENT_FIELDS`, `gate_intent`, `refused_unknown_intent_field`, or any risk gate.
**Explicit non-goal:** the resolution must **not** be achieved by relaxing
`refused_unknown_intent_field` or by mapping a snapshot refusal onto an unrelated status.

## 6. Product-capability map, measured

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` carries 40 rows (verified by counting lines matching
`^| [0-9]+ ` → 40). The status column is free prose, so **no overall completion percentage is
calculable and none is claimed**; the header itself says «اجزای موجود» به معنی تکمیل نیست.

Rows with a gap closable by free local work:

- **Row 39 (`Memecoin Research Module`)** — status cell: «ماژول مستقل read-only موجود؛ اتصال
  به paper runner کامل نیست». The remaining gap is exactly N97 plus the wiring: a research
  report has no path into the fill simulator and no path into the intent journal.
- **Row 24 (`Performance Analytics`)** — status cell records `بازده: برآورده‌شده (N90)` and
  keeps benchmark, capital return, fill rate and risk open. Fill/refusal rate is closable now
  by the wiring (it is a rate over attempted intents, which the journal computes); benchmark,
  capital return and portfolio risk need a data series the ledger does not hold.

All other rows either need owner decisions (numeric risk limits, promotion thresholds,
rollback/retention policy) or a free data source that does not exist (G4/G6/G7 contract
verification, Row 24 benchmark), or are unrecoverable (the historical 40-item list, G10).

## 7. Prioritized implementation plan with acceptance criteria

Ordered by dependency and by what unblocks a measurable product capability. One capability per
run, as the mission requires.

### P1 — close N92 + N94 + N98: make the intent-outcome journal reachable and trustworthy

**Why these three ship together:** N92 alone makes the journal reachable but its denominator
inflates on the first re-run (N94), and it cannot accept the simulator's own refusals (N98). A
capability that is reachable, wrong on re-run, and blind to two thirds of the refusal causes is
not a delivery. All three defects live in one small surface: `bitpin/paper_intent_journal.py`
plus `scripts/paper_fill_sim.py`. Scope stays bounded to those two modules and their tests.

**Acceptance criteria**

1. **N98 — status vocabulary.** The three snapshot-refusal statuses are accepted by the journal,
   appear in `refused_by_status`, and are recorded under a stage name that states the real
   cause (book availability), not `latency`. A test asserts every status the simulator can emit
   is accepted by `IntentOutcomeJournal`, derived from the simulator's own status sets rather
   than a hand-copied list.
2. **N98 — no unrelated collapse.** A test asserts a snapshot refusal is *not* recorded as
   `refused_invalid_snapshot` and that `refused_intent_unknown_status` still fires for a status
   in no family. `refused_unknown_intent_field` still fires for an unknown field.
3. **N94 — stable identity.** Two `append()` calls with the same logical intent (differing only
   in `recorded_at`) produce the **same** `attempt_id`; the second reports a duplicate and does
   **not** add a row. `aggregate_intent_outcomes` over the resulting file reports
   `attempted == 1`. `recorded_at` stays in the row and in `content_sha256` as journal metadata.
4. **N92 — reachability.** `scripts/paper_fill_sim.py` gains `--intent-journal PATH`; every
   simulated result, fill **and** refusal, is appended; the payload gains an `intent_journal`
   block only when the flag is supplied (per N96), reporting `enabled`, `status`, `appended`,
   `duplicates`, and `write_errors`. A journal write failure is fail-closed: a named error, a
   non-zero exit distinct from `EXIT_INVALID_INPUT`, and no partial-rate claim in the payload.
5. **N96 — byte identity preserved.** A regression test compares the flagless payload for a
   fixed fixture against a stored expected string, so omitting `--intent-journal` changes
   nothing.
6. **Boundaries unchanged.** `INTENT_FIELDS`, `bitpin/paper_fill_simulation.py`,
   `bitpin/portfolio_replay.py` and `bitpin/paper_first.py` are unchanged, pinned by tests.
   Every emitted record keeps `execution_mode="paper_only"` and `order_authorized=false`.
7. **N93 respected.** `tests/test_paper_ledger_report.py:246`'s absence assertions for
   `"fill_rate"`/`"refusal_rate"`/`"win_rate_over_intents"` in `render_json(build_report(...))`
   stay passing and are **not** edited. The new rates live in the intent-journal block, not in
   the ledger report.
8. Full suite green locally; CI green on 3.11 and 3.12; no new skip; no workflow change.

### P2 — close N97: research report → paper intents projection adapter

A pure function plus a CLI that projects `build_paper_buy_decisions` output onto
`INTENT_FIELDS` — `budget_quote → notional_quote`, `decision_received_at → decision_at`,
dropping `decision_id`/`quantity`/`reference_ask` — and writes the `--intents` JSONL, so a
recorded research report reaches `scripts/paper_fill_sim.py` end to end and then the journal.

**Acceptance criteria**

1. The adapter never fabricates a value: if `decision_at` or `budget_quote` is missing or
   non-finite, that row is dropped and counted in a named `dropped` breakdown, never defaulted.
2. Every emitted intent is `execution_mode="paper_only"`, `order_authorized=false`, `side="buy"`,
   and carries exactly `INTENT_FIELDS`; a round-trip test asserts `gate_intent(row)[1] is not
   None` for every emitted row, and that a hand-mutated row is refused.
3. Determinism: identical report bytes produce byte-identical intent JSONL.
4. Tests cover an ineligible candidate (not emitted), a crossed book, a missing snapshot, and a
   report with zero eligible rows (empty output, `status="empty"`).
5. **Explicit non-goal:** `refused_unknown_intent_field` is not relaxed to make the two schemas
   meet; the adapter adapts, the gate does not bend.

### P3 — N53 (governance accuracy)

`docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` must describe the real operating model — an external
OpenHands agent commits to the feature branch under `AGENTS.md`, while the Actions supervisor
stays read-only — and must stop claiming no coding runtime is connected, without claiming the
supervisor generates code. Acceptance: every sentence is verifiable in the repo at that head.

### P4 — N91 (concurrent-run rule)

Add the re-fetch-before-edit and reconcile-don't-force-push rule to
`docs/OPENHANDS_INTEGRATION_FA.md`, matching `AGENTS.md:11`.

### P5 — PR #1 body freshness

Refresh the PR #1 body to the real head after every run that lands a commit, including the skip
characterisation in §2. No new PR, no merge, no ready-for-review.

### P6 — blocked, reported not implemented

Row 24 benchmark return / capital return / portfolio risk (no versioned free reference price
series in the ledger); G4/G6/G7 contract verification (no proven free turnover field and no
auditable zero-cost asset→network→contract mapping); N24 scheduling (needs a default-branch
workflow); N49 rollback/retention; numeric risk limits and promotion thresholds; G10 historical
40-item list. None may be implemented with substitute or invented data.

## 8. Cost, credential, and safety analysis

- **Cost: zero.** Every planned item is the Python standard library over local files and
  offline fixtures. Kimi/OpenRouter remain optional and disabled; no key was touched or
  requested. No paid API, subscription or metered service was called.
- **Credentials: none.** No Bitpin authentication, exchange key, Telegram token, or model key
  was requested, read, printed, or stored. The only network reads this pass were GitHub API
  reads for the invariant and CI checks.
- **Execution routes: none.** The journal is written beside, not inside, broker/Runner state.
  `guard_paper_runner` (`bitpin/paper_first.py`) continues to govern only the paper CLI
  `Runner`, exactly as `AGENTS.md` requires; nothing here claims it disables every live CLI or
  `LiveBroker` entrypoint.
- **Security posture: unchanged.** No fail-closed check, risk gate, freshness check,
  contract-verification rule, or paper/live separation was weakened. N93 and criterion 5 of P1
  exist precisely to stop a future run from weakening one to make tests pass, and N98's
  resolution forbids relaxing `refused_unknown_intent_field`.
- **Workflows:** unmodified this pass; no permission, secret, or trigger was changed.

## 9. Blockers requiring owner action

1. **N24 scheduling:** the 12-hour cadence cannot be activated from this branch. `main` carries
   no `.github` directory at all, so a default-branch copy of the workflow would be required,
   which no agent may create. The same applies to `memecoin-research-manual.yml`'s `*/15`
   schedule.
2. **G4/G6/G7:** no proven free public 24h quote-turnover field and no auditable zero-cost
   asset→network→contract mapping, so `contract_risk_status` stays `unknown`.
3. **G10:** the historical 40-item list must come from owner records.
4. **N49:** rollback namespace and retention need an owner policy.
5. **Promotion criteria and numeric risk limits:** owner decisions.
6. **Row 24 benchmark / capital return / portfolio risk:** blocked on data the ledger does not
   hold and that cannot be invented.

No blocker is removed and none is added by this pass. N92/N94/N97/N98 and N53/N91 are defects
inside agent scope, not owner decisions, and are scheduled in §7.

## 10. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show the
  cost model matches real fills, that replay matches real microstructure, or that any candidate
  is paper-eligible.
- 3336 passing tests is not evidence of product completeness. The matrix carries no weights, so
  no overall progress percentage is calculable from it, and all 40 rows remain partial.
- `bitpin/paper_intent_journal.py` is correct in isolation but reachable by no production path.
  Its 12 tests pass; they test the module, not a capability the product exposes. N92 stays open
  until P1 is delivered, and N97/N98 show that even after P1 the metric has no automatic data
  source and no honest refusal vocabulary until P2 and criterion 1 of P1 exist.
- No candidate can become paper-eligible from this pass: `contract_risk_status` stays `unknown`
  because no free verifier exists.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or created.
- This pass changed documentation only. It implements no product capability; that work is P1 in
  §7, deferred by the mission's read-only-audit-first instruction.

## 11. Next task

**P1 in §7** — one bounded run delivering the intent-outcome wiring with the N94 identity fix
and the N98 refusal vocabulary, with the eight acceptance criteria listed there. It needs no
secret, no paid service, and no live path.
