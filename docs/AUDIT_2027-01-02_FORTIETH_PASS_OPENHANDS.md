# OpenHands read-only audit — 2027-01-02 (fortieth pass, run 28)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `240c4f2dcf1c7d7b392943482ffdb3cb02a84130`.

Scope: **read-only audit only**, as the mission requires for the first run of this agent
session. No source, test, workflow, or configuration file was edited. No product capability
was implemented. No request was made to Bitpin, an exchange, a news feed, or any paid
service. Every probe was local — the full standard-library suite on the checked-out tree and
`grep`/`sed`/`python3` reads of the repository — plus GitHub API reads used only for
invariant and CI checks.

Every number and finding below was re-measured in this session against the checked-out code
and the live PR state. Nothing is copied from the thirty-nine prior records. Where my
re-measurement disagrees with the thirty-ninth pass I say so and show the measurement. This
pass also records **one new finding (N95) that changes the status of a blocker**: N94 is not
an owner-gated policy decision, because the repository already settled the rule elsewhere and
tested it.

## 1. Safety invariants verified before any product code was read

| Check | Evidence (this session) | Result |
|---|---|---|
| Policy files read first | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` read before any other repository read | PASS |
| Checked-out branch is the permitted one | `git branch --show-current` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=240c4f2dcf1c7d7b392943482ffdb3cb02a84130` = `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all&per_page=100` → count `1` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --short` → 0 changed | PASS |
| CI green at the audit head | `GET /commits/240c4f2d…/check-runs` → `total_count=5`, 5 of 5 `completed`/`success` | PASS |
| No credential, secret, or paid service needed | Local probes plus GitHub API reads only | PASS |

The sandbox opened on an `openhands-workspace-*` branch. Because this clone is shallow, the
permitted branch was materialised with
`git fetch origin feature/memecoin-intelligence-paper-first --depth=50` followed by
`git checkout -B feature/memecoin-intelligence-paper-first FETCH_HEAD`. `main` was never
checked out for writing; no work was performed on any other branch.

Five workflows exist at head and none was modified: `python-tests.yml`, `codeql.yml`,
`free-security-scans.yml`, `memecoin-research-manual.yml`,
`autonomous-development-supervisor.yml`. A scan for `pull_request_target` and
`contents: write` across `.github/workflows/` returned **no match** (grep exit 1). Every
workflow declares `contents: read` or narrower.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53227367075/job/164832075879 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53227367075/job/164832076243 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53227367059/job/164832075717 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53227367077/job/164832075766 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164832494255 |

## 2. Baseline measured in this session

Measured on the checked-out tree at `240c4f2`, not inferred from an earlier record:

```
python3 -m unittest discover -s tests
  →  Ran 3336 tests in 134.154s
  →  OK (skipped=21)                                    [exit 0]
```

- Unique test ids (loader walk) = **3336**; total executions = **3336**; duplicates = **0**;
  no `subTest` ids present, so no count inflation is claimed or possible.
- **3315 passed, 21 skipped, 0 failed, 0 errors.**
- The count is unchanged from the thirty-ninth pass (3336), as expected: `240c4f2` is a
  documentation-only commit on top of `7a8b1c4`.

All 21 skips were inspected by reason and every one is a deliberate paper-first safety skip,
not a masked failure: 12 are `'Legacy live confirmation behavior is disabled in this
paper-first branch'`, 3 are `'Legacy live-order integration is intentionally disabled in this
paper-first branch'`, and 6 are `'Linux root-only transaction integration'`
(`test_owner_transaction`). No skip was added or removed by this pass.

**Interpreter caveat, measured:** the local sandbox runs **Python 3.13.15**, while CI runs
3.11 and 3.12. The local green result therefore covers a *third* interpreter, not the two CI
uses. The CI links in §1 are the evidence for 3.11/3.12.

Targeted runs this session:

```
python3 -m unittest tests.test_paper_intent_journal -v   → Ran 12 tests ... OK
python3 -m unittest tests.test_paper_fill_sim_cli tests.test_paper_ledger_report -v
                                                          → Ran 95 tests ... OK
```

Per-module sizes: `test_paper_fill_sim_cli` 45, `test_paper_ledger_report` 50,
`test_paper_intent_journal` 12.

The `ResourceWarning`s reported by the thirty-eighth and thirty-ninth passes are **confirmed
still present**: bare `open(...)` without a context manager at
`tests/test_paper_intent_journal.py:65, 69, 80, 108, 116, 118`. They do not fail the suite.

## 3. Re-verification of the carried-forward findings

Each row below was re-measured at `240c4f2`, not copied.

| ID | Claim from the thirty-ninth pass | My measurement this pass | Verdict |
|---|---|---|---|
| **N92** | Attempted-intent population is computed then discarded on the way to disk. | `scripts/paper_fill_sim.py:523` still reads `if result.get("status") not in FILL_STATUSES: continue` inside `_append_to_ledger`, so all seven `REFUSED_STATUSES` are dropped before disk. A repo-wide grep for `paper_intent_journal\|intent_journal` across `*.py`, `*.yml`, `*.json`, excluding the module and its test, returns **no match** (exit 1). The module is unreachable dead code. | **CONFIRMED — open** |
| **N93** | Two tests constrain where N92 may be built. | `tests/test_paper_ledger_report.py:246` still asserts `'"fill_rate"'`, `'"refusal_rate"'`, `'"win_rate_over_intents"'` are absent from `render_json(build_report(...))`. `ImportIsolationTests` still sets `STDLIB_ALLOWED = frozenset(("decimal", "json"))` at `:575` and `PACKAGE_ALLOWED = frozenset(("paper_fill_simulation",))` at `:576`, enforced by an AST walk. | **CONFIRMED — binding** |
| **N94** | The attempt identity is not stable; a re-run silently inflates the denominator. | Reproduced independently, see §4. | **CONFIRMED — open** |
| **N53** | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` claims no verified free coding runtime is connected. | `:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure." The branch carries 40 passes of agent commits, so the sentence is false as written. | **CONFIRMED — open** |
| **N91** | `docs/OPENHANDS_INTEGRATION_FA.md` records no concurrent-run rule. | `grep -in "re-fetch\|refetch\|reconcile"` matches `AGENTS.md:11` only; the integration doc has no match. | **CONFIRMED — open** |
| **N24** | The 12-hour schedule is inert from this branch. | `schedule` triggers only fire from the default branch; the supervisor workflow exists only on the feature branch. | **Owner-only** |
| **Row 24 gaps** | Five named gaps remain. | Matrix row 24 is still `بخشی`; its acceptance cell records `بازده: برآورده‌شده (N90)` and keeps benchmark, capital return, fill rate and risk open. | **Fill/refusal rate closable now; others blocked on data** |
| **N47** | README live `confirm-live` flows lack a paper-only scope note. | `README.md:6` carries the scope note. | **Closed** |

Additional detail supporting acceptance criterion 1 of P1, re-measured:
`_result_row` (`scripts/paper_fill_sim.py:422-438`) emits `reason`, `snapshot_observed_at`,
`filled_base`, `spent_quote`, `net_quote`, `total_round_trip_cost_bps` and `partial_fill`,
none of which are in the journal's allowed input set
`{symbol, decision_at, fill_attempt_at, status, stages, execution_mode, order_authorized}`
(`bitpin/paper_intent_journal.py:60-63`). The integration must therefore **project** each
result onto the allowed set; passing it through would raise
`refused_intent_unknown_field` for every record. `build_payload`
(`scripts/paper_fill_sim.py:539-540`) takes no intent-journal parameter and emits only a
`ledger` block (`:574-576`); the CLI flag list at `:700-722` has no `--intent-journal`.

## 4. N94 re-verified by local reproduction

Probe (`/tmp/n94_probe.py`, outside the repository, deleted after use) appended the **same**
logical intent twice through `IntentOutcomeJournal` with a valid refusal status:

```
attempt_id #1: 05218ad9ef92f6e28b53a9f14f5c5eac4fb888e5e8b4d4db13771ddef9e8e0ee
attempt_id #2: 76f6e8a00e28091c916449c2b8eb18f026b22bc53e44a3822fba76a52d71d643
ids equal? False
rows on disk: 2
aggregate: {"attempted": 2, "basis": "attempted_intents", "filled": 0, "refused": 2,
            "fill_rate": {"denominator": 2, "value": 0.0},
            "refusal_rate": {"denominator": 2, "value": 1.0},
            "refused_by_status": {"refused_stale_at_fill": 2}}
```

Cause, read from the code: `_validate_result` builds `base` including `recorded_at`
(`bitpin/paper_intent_journal.py:91`), hashes `base` into `attempt_id` (`:100-101`), and
`append()` defaults `recorded_at` to `time.time()` (`:115-116`). Two appends of one logical
intent therefore produce two identities and a doubled denominator.

## 5. NEW — N95: the identity rule is already settled in this repository

The thirty-ninth pass recorded N94 as a decision the owner must make, offering three mutually
exclusive options (a)/(b)/(c) and declining to pick. **My measurement contradicts that
framing.** The repository already contains an explicit, commented, tested rule for exactly
this problem, applied in two sibling journals. The intent journal is the outlier.

Evidence 1 — the fill ledger's identity is defined as wall-clock independent:

```
bitpin/paper_fill_simulation.py:449-452
    def fill_id(result):
        """Deterministic identity of one simulated fill, independent of wall-clock time."""
        values = {field: _normalized(result.get(field)) for field in _IDENTITY_FIELDS}
        return hashlib.sha256(_canonical(values).encode("utf-8")).hexdigest()[:32]
```

`_IDENTITY_FIELDS` (`:110-113`) is
`model_version, symbol, decision_at, fill_attempt_at, target_notional_quote,
queue_ahead_ratio, latency_seconds` — **no `recorded_at`**.

Evidence 2 — the fill ledger refuses to append a repeat and reports it:

```
bitpin/paper_fill_simulation.py:657-666
    if prior["fill_id"] == record["fill_id"]:
        prior_identity.pop("recorded_at", None)
        record_identity.pop("recorded_at", None)
        if _canonical(prior_identity) == _canonical(record_identity):
            return {"status": "duplicate", ...}
        raise PaperFillLedgerError("fill identity conflicts with an existing ledger record")
```

Evidence 3 — the rule is written down as a comment in the research forecast journal:

```
bitpin/research_forecast_journal.py:179-183
    # recorded_at is journal metadata, not forecast identity. A retry
    # of the same forecast naturally arrives at a later clock time.
```

Evidence 4 — both behaviours are pinned by tests:
`tests/test_paper_fill_simulation.py:350` (`second["status"] == "duplicate"`),
`tests/test_research_forecast_journal.py:41` (`duplicate["status"] == "duplicate"`) and
`:42-43` (record count stays 1 after a retry).

| ID | Finding | Severity |
|---|---|---|
| **N95** | **N94 is not an owner-gated policy question.** The repository's own convention — `recorded_at` is journal metadata, excluded from identity; a repeat returns `duplicate` and does not append — is already implemented and tested in `paper_fill_simulation.py` and `research_forecast_journal.py`. `paper_intent_journal.py` deviates from it. The fix is to apply the existing convention, not to invent a new one. | **Removes the P1 blocker** |

This is not a reinterpretation of owner authority: no threshold, limit, promotion rule or risk
policy changes. It is a defect in one module measured against a documented rule that two other
modules in the same package already follow. Adopting the established convention is the
smallest change that makes the three journals consistent, and it requires no new decision.

I also verified that no existing test encodes the defect, so the fix needs no test weakened:
`test_deterministic_attempt_id_and_bytes` (`tests/test_paper_intent_journal.py:63-69`) passes
an explicit `recorded_at=2000` to both journals, so it stays green whether or not
`recorded_at` is part of the identity. `test_refuses_duplicate_attempt_id` (`:87-95`)
hand-appends a raw line and asserts the *reader* refuses a duplicate id — that test constrains
the reader, not the writer, and is unaffected.

## 6. Prioritized implementation plan with acceptance criteria

One bounded capability per run. Every item is the Python standard library over local files and
offline fixtures: no credential, no paid service, no network.

### P1 — next run: wire the intent-outcome journal end to end (closes N92, N94)

**Why first:** it is the only remaining Row 24 criterion closable from the simulation's own
output, and the module meant to deliver it is already written but unreachable. Finishing the
wiring converts dead code into a measured metric without inventing data. N95 removes the
blocker that deferred this work in the last two passes.

**Step 0 — apply the existing identity convention (settles N94 by N95).** Exclude
`recorded_at` from the hashed identity in `_validate_result`, keep `recorded_at` as a stored
metadata field, and make `append()` return the existing row with `status="duplicate"` instead
of writing a second line when the identity matches and the content matches ignoring
`recorded_at`; raise `refused_intent_identity_conflict` when the identity matches but the
content differs. Cite `paper_fill_simulation.py:449-452, 657-666` and
`research_forecast_journal.py:179-183` in the module docstring as the rule being followed.

**Acceptance criteria**

1. `scripts/paper_fill_sim.py` gains `--intent-journal PATH`, distinct from `--journal`
   (snapshot) and `--ledger` (fills). It writes **every** result of the run, fills and all
   seven refusal statuses, **projecting** each result onto the journal's allowed field set
   (per §3, `_result_row` carries keys the writer refuses).
2. Omitting the flag preserves today's payload **byte-for-byte**; the existing
   `tests/test_paper_fill_sim_cli.py` tests pass unmodified. A regression test pins this.
3. The payload gains an `intent_journal` block mirroring `ledger`
   (`enabled`/`status`/`appended`/`duplicates`/`write_errors`/`execution_mode`/
   `order_authorized`), and a write failure sets the same non-zero exit path the ledger uses
   (`EXIT_LEDGER_FAILED`).
4. A refusal recorded in the journal is never converted into a fill, a zero, or a success;
   its row carries `status` and `refusal_stage` and no economic amount.
5. New read-only CLI `scripts/paper_intent_report.py` (`--journal PATH`,
   `--format json|text`) emits the aggregate with `basis="attempted_intents"`, the
   denominator, and `status` in `{ok, empty, refused_corrupt_journal}`; a corrupt, truncated,
   duplicate-id, tampered-hash or symlinked journal is `refused_corrupt_journal` naming the
   exact reason with **every** rate `None`, never a partial average.
6. `0/n` and `n=0` stay distinguishable: zero denominator yields `None` plus
   `unavailable_reason`, never `0`/`inf`/`NaN`.
7. `scripts/paper_ledger_report.py` gains an optional `--intent-journal PATH` that merges an
   `intent_outcomes` block and replaces `intent_outcome_coverage`/`intent_outcome_reason`
   **after** `build_report()` returns. `bitpin/paper_ledger_report.py` (whose
   `INTENT_OUTCOME_COVERAGE` is hardcoded at `:66` and consumed at `:357`, `:479-480`) and
   the N93 tests stay untouched; the flagless path stays byte-identical.
8. Determinism: identical journal bytes produce byte-identical JSON (`sort_keys=True`); file
   order cannot change any aggregate (pinned by a shuffled-input test); a re-run of the same
   intents yields `duplicates=n` and `attempted` unchanged.
9. Every output keeps `execution_mode="paper_only"`, `order_authorized=false`,
   `profitability_claim=false`; a module-level `LIMITATIONS` states that a fill rate is a
   property of the recorded snapshots and cost assumptions, not of the live market.
10. An AST/`sys.modules` isolation test pins the module's imports to the standard library plus
    `bitpin.paper_fill_simulation`, mirroring `ImportIsolationTests`
    (`tests/test_paper_ledger_report.py:568-600`).
11. Refusal-cause coverage for the causes that currently have no test: symlinked path,
    multi-link path, oversized record, oversized journal, unknown status on read.
12. Docs: `docs/PAPER_FILL_SIMULATION_FA.md` and `docs/PAPER_LEDGER_REPORT_FA.md` updated —
    in particular the sentence at `docs/PAPER_LEDGER_REPORT_FA.md` that states
    `intent_outcome_coverage` is *always* `"unavailable_from_ledger"` must be corrected once
    the flag exists. Matrix Row 24 records the fill/refusal criterion as satisfied with its
    test named, and keeps benchmark, capital return and portfolio risk open.
13. Full suite green locally and in CI on 3.11 and 3.12; no new skip; no workflow change; no
    numeric risk limit and no eligibility change.
14. The six bare `open(...)` calls at `tests/test_paper_intent_journal.py:65, 69, 80, 108,
    116, 118` are fixed with context managers while that file is being extended.

**Explicit non-goal:** no promotion, no eligibility change, no order authorization, no live
path. A nonzero measured fill rate is not permission to trade.

### P2 — N53 (governance accuracy)

`docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` must describe the real operating model — an
external OpenHands agent commits to the feature branch under `AGENTS.md`, while the Actions
supervisor stays read-only — and must stop claiming no coding runtime is connected, without
claiming the supervisor generates code. Acceptance: every sentence is verifiable in the repo
at that head.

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

## 7. Product-capability map, measured

The matrix carries 40 rows (`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md`, verified by counting
lines matching `^\| [0-9]` → 40). The status column is free prose, so **no overall completion
percentage is calculable and none is claimed**. Classifying all 40 status cells by hand this
pass:

- **0 rows are recorded as complete.** Every one of the 40 status cells names work that
  remains. 34 contain an explicit remaining-work marker (`نیازمند`, `تأییدنشده`, `محدود`,
  `انجام نشده`, `بخشی`, `کامل نیست`, `باز است`); the other 6 (Rows 11, 12, 19, 20, 36, 37)
  contain no such token but state a limitation in prose — for example Row 12
  «امتیاز سیگنال قابل معامله اثبات نشده» and Row 20 «turnover 24h نامعلوم در بعضی feeds».
- **1 row carries a measured, closed sub-criterion**: Row 24 (`بخشی`), whose acceptance cell
  records `بازده: برآورده‌شده (N90)` — return ratios implemented and tested — while benchmark,
  capital return, fill rate and risk remain open.
- **The matrix header forbids reading "components exist" as completion**: «اجزای موجود» به
  معنی تکمیل نیست.
- **1 item is unrecoverable**: the historical 40-item list (`بازیابی‌نشده`), owner records
  required.

The only capability with a concrete, testable gap that this agent can close with free local
data is Row 24's fill/refusal rate, which is exactly P1. Every other row needs either an
owner decision, data the repository does not hold, or an authenticated route this branch is
forbidden to use.

## 8. Cost, credential, and safety analysis

- **Cost: zero.** Every planned item is the Python standard library over local files and
  offline fixtures. Kimi/OpenRouter remain optional and disabled; no key was touched.
- **Credentials: none.** No Bitpin authentication, exchange key, Telegram token, or model key
  was requested, read, printed, or stored. The only network reads this pass were GitHub API
  reads for the invariant checks. No credential-bearing file was copied, moved, or exposed.
- **Execution routes: none.** The journal is written beside, not inside, broker/Runner state.
  `guard_paper_runner` (`bitpin/paper_first.py:34`) continues to govern only the paper CLI
  `Runner`, exactly as `AGENTS.md` requires; nothing here claims it disables every live CLI or
  `LiveBroker` entrypoint.
- **Security posture: unchanged.** No fail-closed check, risk gate, freshness check,
  contract-verification rule, or paper/live separation was weakened. N93 exists precisely to
  prevent a future run from weakening one to make tests pass; N95 resolves N94 without
  touching any allowlist or assertion.

## 9. Blockers requiring owner action

1. **N24 scheduling:** the 12-hour cadence cannot be activated from this branch; a
   default-branch copy of the workflow would be required, which no agent may create.
2. **G4/G6/G7:** no proven free public 24h quote-turnover field and no auditable zero-cost
   asset→network→contract mapping, so `contract_risk_status` stays `unknown`.
3. **G10:** the historical 40-item list must come from owner records.
4. **N49:** rollback namespace and retention need an owner policy.
5. **Promotion criteria and numeric risk limits:** owner decisions.
6. **Row 24 benchmark / capital return / portfolio risk:** blocked on data the ledger does not
   hold and that cannot be invented.

**Removed from this list:** N94. Per N95 (§5) it is a defect against an existing, documented,
tested in-repo convention, not an open policy question, so it no longer blocks P1.

## 10. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show the
  cost model matches real fills, that replay matches real microstructure, or that any
  candidate is paper-eligible.
- 3336 passing tests is not evidence of product completeness. The matrix carries no weights,
  so no overall progress percentage is calculable from it, and most rows remain partial.
- `bb753bc` added a correct-in-isolation module that no production path can reach. Its 12
  tests pass, but they test the module, not a capability the product exposes. N92 remains open
  until P1 is delivered.
- No candidate can become paper-eligible from this pass: `contract_risk_status` stays
  `unknown` because no free verifier exists.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or created.
- This pass changed documentation only. It implements no product capability; that work is P1
  in §6, deferred by the mission's read-only-audit-first instruction.
