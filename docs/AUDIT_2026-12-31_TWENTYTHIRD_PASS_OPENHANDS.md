# OpenHands read-only audit — 2026-12-31 (twenty-third pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `93224ec2d709edf2452a41bc73bdc68d037be8ce` ("feat(paper): name every
dropped snapshot record (Run 16)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe below ran
offline against hand-written `/tmp/audit23` fixtures.

This is the first pass of a new operating session. It re-establishes the safety
invariants from scratch, re-measures the baseline, verifies Run 16 independently, and
reports two findings — one of them safety-relevant — that the previous passes did not
cover.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=93224ec2…` = local `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /commits/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/93224ec2…/check-runs` → 6 of 6 `success` | PASS |

CI at the audit head (6 checks, all `completed`/`success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52962107146/job/163977203614 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52962107146/job/163977203162 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52962107193/job/163977202832 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52962107174/job/163977203311 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163978125515 |
| `Public market and RSS research` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52962097633/job/163977174916 |

Six checks, not five: Run 16 touched `scripts/paper_fill_sim.py`, which is inside the
`memecoin-research-manual.yml` `push.paths` allowlist
(`.github/workflows/memecoin-research-manual.yml:32`). This resolves the trigger-count
question recorded as N64 for this commit and confirms the earlier N64 note was a
path-allowlist effect, not a missing workflow.

## 2. Baseline re-measured in this session

```
python3 --version
→ Python 3.13.15

python3 -m unittest discover -s tests -v
→ Ran 3235 tests in 130.906s
→ OK (skipped=21)
```

Counting, measured with the loader rather than inferred:

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3235
→ total executions    : 3235
→ distinct bare names : 3221
→ names reused >1     : 14
```

- **Unique test IDs (module + class + method): 3235.** Equals the runner's `Ran 3235`.
- **Total executions: 3235.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3221**, because 14 names are reused across different
  `TestCase` classes. The 3221 figure is the unique-name count, not the unique test count.
- **Outcome: 3214 passed, 21 skipped, 0 failed, 0 errors** (3214 = 3235 − 21).
- Delta against the twenty-second pass (`21c30d4`, 3225): **+10**, all from Run 16's
  `tests/test_paper_fill_sim_cli.py` additions plus one
  `tests/test_journal_staged_fill.py` invariant test.

The 21 skips, by exact reason as printed by the runner:

| Reason | Count |
|---|---|
| `Linux root-only transaction integration` | 8 |
| `Legacy live confirmation behavior is disabled in this paper-first branch` | 6 |
| `Live confirmation is intentionally unavailable in this paper-first branch` | 3 |
| `Legacy live-order integration is intentionally disabled in this paper-first branch` | 2 |
| `research/ is not copied to the server (deploy/lib.sh stage_code): update.sh runs the tests there` | 1 |
| `Windows junction regression` | 1 |

The live-confirmation and legacy live-order families (11) remain the deliberate
paper-first separation, not gaps.

Repository size at head: 90 modules matching `bitpin/*.py`, 8 strategy modules, 134 files
matching `tests/*.py`, 26 scripts, 5 workflows in `.github/workflows/`, 79 markdown files
in `docs/` including 25 audit records.

## 3. Inherited Run 16 plan verified independently at runtime

The twenty-second pass left Run 16 (N76) as its next task. It landed in `93224ec`, so
this pass re-probed each acceptance criterion instead of repeating the plan.

| Criterion | Probe | Observed at `93224ec` |
|---|---|---|
| (1)+(2) every dropped record named once, five-member closed set | six-record fixture: usable book, `"not-a-mapping"`, empty symbol, bad `observed_at`, book-less, malformed levels | `loaded 6`, `invalid 5`, `len(refusals) 5`, invariant `True`, statuses exactly `not_a_mapping`/`unusable_symbol`/`unusable_observed_at`/`missing_levels`/`malformed_levels` |
| (3) `symbol` echoed only when already usable | bad-symbol record (`""`) | `symbol: null`; no payload value echoed |
| (4) intent-level `refused_snapshot_unusable_record` + `summary.no_usable_record` | intent for `BONK_USDT` whose only record has a bad timestamp | `refused_snapshot_unusable_record`, `no_usable_record 1`, `no_recorded_snapshot 0` |
| (4) `refused_snapshot_without_levels` keeps its meaning | intent for `PEPE_USDT` (book-less record) | `refused_snapshot_without_levels`, `no_usable_book 2` (book-less and malformed) |
| (4) `refused_no_recorded_snapshot` reserved for no record at all | intent for `SHIB_USDT` | `refused_no_recorded_snapshot`, `no_recorded_snapshot 1` |
| (5) paper invariants on new paths | every result row | `execution_mode=paper_only` for all six, `order_authorized=False` for all six |
| (6) indexed-record behaviour unchanged | intent for `DOGE_USDT` | `partial_fill` with `spent_quote 100.0`, mean round-trip `169.65` bps |
| (7) `--journal` route keeps the invariant | 5-line journal: valid, stale, crossed, wrong schema, non-JSON | `invalid_records 4`, `len(refusals) 4`, invariant `True` |
| (7) `--report` route keeps the invariant | producer-shaped report: book-less `DOGE_USDT`, bad-time `PEPE_USDT` | `invalid 2`, `len(refusals) 2`, invariant `True`, `report_snapshots_without_levels 1` |

All ten criteria hold at `93224ec`, and the fail-closed direction is preserved: a
level-less or identity-broken record is still refused rather than priced. **N76 is
closed.**

## 4. New findings

### N78 (P1) — the paper-first intent gate is evaluated *after* snapshot selection, so a live intent is reported as a data-availability refusal

`simulate_intents` (`scripts/paper_fill_sim.py:377-401`) selects a snapshot **before**
the intent gate runs:

```
snapshot = select_snapshot(snapshots["index"], symbol, decision_at)
if snapshot is None:
    ... refused_snapshot_without_levels / refused_snapshot_unusable_record /
        refused_no_recorded_snapshot
else:
    result = simulate_staged_fill(...)   # the only place the intent gate lives
```

`_intent_gate` (`bitpin/paper_fill_simulation.py:229-275`) is reachable only through
`simulate_staged_fill`, and `scripts/paper_fill_sim.py` never pre-validates an intent
(`load_intents` only parses and bounds the record count). Consequences, probed with
`simulate_intents` directly and through the CLI:

| Intent | With a usable snapshot | With no usable snapshot |
|---|---|---|
| `execution_mode="live"`, `order_authorized=true` | `refused_non_paper_intent` | **`refused_no_recorded_snapshot`** |
| unknown field `api_key` | `refused_unknown_intent_field` | **`refused_no_recorded_snapshot`** |
| `notional_quote="-5"` | `refused_invalid_intent` | **`refused_no_recorded_snapshot`** |
| `side="sell"` | `refused_invalid_intent` | **`refused_no_recorded_snapshot`** |
| `decision_at="not-a-time"` | `refused_no_recorded_snapshot` | **`refused_no_recorded_snapshot`** |
| record is not a mapping | `refused_no_recorded_snapshot` | **`refused_no_recorded_snapshot`** |

CLI reproduction with a single live intent and a single identity-broken record:

```
python3 scripts/paper_fill_sim.py --snapshots /tmp/audit23/snap_none.jsonl \
    --intents /tmp/audit23/intent_live.jsonl --format text
→ Snapshots loaded: 1 (unusable records skipped: 1)
→ Snapshot refusals: 1 (named in inputs.snapshot_refusals)
→ Intents: 1; filled: 0; partial: 0; refused: 1
→ Refusal counts: refused_snapshot_unusable_record=1
```

Why this matters, in the order of severity:

1. **The paper/live separation loses its own evidence.** `refused_non_paper_intent` is
   the status the paper-first mission depends on: it is how an operator learns that an
   intent declaring `execution_mode="live"` reached the paper simulator. When the
   symbol has no usable record, that intent is indistinguishable from a data gap, and
   the report says nothing about a gate violation.
2. **The documented stage order is inverted.** `docs/PAPER_FILL_SIMULATION_FA.md:22-24`
   lists `intent` as the first stage and states that later stages become `not_reached`
   after a refusal. Here the snapshot/latency family is decided before `intent` is
   examined, so the report's `stages` list cannot be read in the documented order.
3. **Three documented statuses are unreachable in the no-snapshot case.**
   `refused_non_paper_intent`, `refused_unknown_intent_field` and `refused_invalid_intent`
   exist in the closed set but cannot occur for any intent whose symbol lacks a usable
   record — including the `--report` route, where no record can ever carry a book.

This is an evidence-integrity defect, not a live-trading hole: every probe keeps
`execution_mode="paper_only"` and `order_authorized=false`, no order path is imported,
and no fill is invented. It is reported as P1 because it hides the one refusal that
proves the paper-only gate is working.

### N77 (P2) — the journal route's refusal vocabulary is not the documented five-member closed set

`load_journal_snapshots` (`scripts/paper_fill_sim.py:263-296`) copies the journal
adapter's refusals into `inputs.snapshot_refusals` in the snapshot-input *shape*
(`line`, `symbol`, `status`), but the `status` values are the adapter's own
`refused_journal_*` vocabulary. Probe over five journal lines:

```
→ loaded 1, invalid_records 4, len(refusals) 4, invariant True
→ statuses: refused_journal_stale_evidence, refused_journal_crossed_book,
            refused_journal_missing_field, refused_journal_line_not_json
→ intersection with SNAPSHOT_REFUSAL_STATUSES: {} (empty)
```

Two written claims are inaccurate for this route:

- `scripts/paper_fill_sim.py:216-225` (the `load_snapshots` docstring) says each entry
  carries "a status from `SNAPSHOT_REFUSAL_STATUSES`", and the module docstring at
  `scripts/paper_fill_sim.py:29-34` states the closed set is those five members;
- `docs/PAPER_FILL_SIMULATION_FA.md:217-226` presents the five-member set as the
  vocabulary for all three routes and says the journal route "repeats the same refusals
  in this same format".

The count invariant that Run 16 established (`invalid_records == len(refusals)`) **does**
hold on all three routes — that part is verified above. The defect is the vocabulary
claim: a consumer that validates `status in SNAPSHOT_REFUSAL_STATUSES` would silently
drop every journal refusal, and an operator reading the docstring cannot tell which
namespace a given entry belongs to. `SNAPSHOT_REFUSAL_STATUSES` is currently referenced
only by the docstring, its test import, and two assertions in
`tests/test_paper_fill_sim_cli.py` (`grep -rn SNAPSHOT_REFUSAL_STATUSES` → no production
consumer), so the defect is documentation and contract precision today, not a live
failure.

## 5. Carried findings re-verified at head

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while the branch carries 25 `AUDIT_*.md` records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `grep -c "confirm-live\|I ACCEPT THE RISK" README.md` → `5` | **OPEN** |
| **Row 10** market regime is implemented and evaluated but not wired into research | `grep -c regime bitpin/memecoin_research.py` → `0`; `market_regime` is imported only by `scripts/market_regime_eval.py` and its two test modules. The matrix records the classifier and its out-of-sample evaluation as implemented; wiring remains an owner decision | OPEN, deliberately deferred |
| **N64 (P3)** CI triggering depends on the research workflow's path allowlist | `93224ec` ran 6 checks because `scripts/paper_fill_sim.py` is allowlisted (`.github/workflows/memecoin-research-manual.yml:32`); `21c30d4` ran 5 because it touched no allowlisted path | **RESOLVED as explained** (path-allowlist effect, re-confirmed) |
| **N65/N66 (P3)** `behind_by` / merge-base reporting | `git rev-parse --is-shallow-repository` → `true`; this pass read PR head/base from the API instead of trusting local merge-base output | CARRIED |

`grep -rn "TODO\|FIXME\|NotImplementedError" bitpin/ scripts/` returns only the abstract
base-class raises in `bitpin/broker.py`, `bitpin/backtest.py`, and
`bitpin/strategies/trend.py`. No unfinished-implementation marker exists in the product
code.

## 6. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 17 (N78)**: make the paper-first intent gate authoritative and independent of snapshot availability | (1) `bitpin/paper_fill_simulation.py` exposes one public helper (for example `refuse_intent(...)`) that builds the intent-stage refusal from `_base_result` + `_intent_gate`; `simulate_staged_fill` and `scripts/paper_fill_sim.py` both call it, so the validation rules exist exactly once and no rule is duplicated or reordered. (2) `simulate_intents` calls that helper **before** `select_snapshot`; when it refuses, the emitted result is that named status (`refused_non_paper_intent`, `refused_unknown_intent_field`, `refused_invalid_intent`) with stage `intent` = `refused`, later stages `not_reached`, `execution_mode="paper_only"`, `order_authorized=false`. (3) `refused_no_recorded_snapshot`, `refused_snapshot_without_levels` and `refused_snapshot_unusable_record` are produced only for intents that pass the gate. (4) `summary` gains a named counter for intents refused at the gate (for example `intent_refusals`) and the text renderer prints it, so a gate violation is visible without parsing `status_counts`; the three snapshot-family counters keep their current meaning. (5) Gate-passing intents are unchanged: on a fixture with one usable snapshot and one paper-only intent, `filled`/`partial_fill`, `spent_quote`, `net_quote` and `total_round_trip_cost_bps` are byte-identical to `93224ec`. (6) Tests: one per gate status with **no** usable snapshot (`live` → `refused_non_paper_intent`, unknown field → `refused_unknown_intent_field`, non-mapping → `refused_invalid_intent`, negative notional → `refused_invalid_intent`, unreadable `decision_at` → `refused_invalid_intent`); one regression keeping a valid intent's `refused_no_recorded_snapshot`; one proving an unknown-field *value* is never echoed; one covering the `--journal` route and one the `--report` route, so the ordering cannot be route-dependent; one asserting a live intent never reaches the ledger. (7) `docs/PAPER_FILL_SIMULATION_FA.md` states that the `intent` stage is evaluated first and independently of snapshot availability, and documents the new summary counter. (8) No change to `_intent_gate`'s rules, to the snapshot validation contract in `bitpin/paper_fill_simulation.py`, to `bitpin/journal_staged_fill.py`, or to `bitpin/memecoin_research.py`'s stripping rule; no new dependency, no network, no credential, no workflow permission change. (9) Full suite green with zero failures; report the unique-ID count and the `set`-based name count separately, per §2. |
| P2 | **N77**: make the refusal vocabulary claim true per route | Either (a) document that `--journal` passes the adapter's `refused_journal_*` statuses through unchanged and that `SNAPSHOT_REFUSAL_STATUSES` governs `--snapshots`/`--report` only, correcting `scripts/paper_fill_sim.py:29-34` and `:216-225` and `docs/PAPER_FILL_SIMULATION_FA.md:217-226`; or (b) map adapter statuses onto the five-member set. Either way add one test asserting every status emitted by the journal route comes from a single declared set, so the two vocabularies cannot drift silently again. No behaviour change to validation. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Records that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow itself stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only; no workflow permission change. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path itself. |
| P3 | **N65/N66**: correct the audit trail's reporting notes | Cite the compare/PR API, explain `behind_by` through the paired add/revert commits, and state the two test-count definitions separately per §2. No code or workflow change. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. Paper eligibility therefore stays
  unreachable by construction, which is the correct fail-closed behaviour and also means
  `paper_candidate_shortlist` (`bitpin/memecoin_research.py:90-129`) is empty in practice.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): both are owner policy
  decisions. An agent must not invent a daily-loss cap or a drawdown cap.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: the classifier and its out-of-sample evaluation
  exist; wiring it into scoring remains an owner decision after review of the evaluation.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is read-only by design and cannot commit.

## 7. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that drift metrics are calibrated, that the cost model reflects real fills, or that any
  candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit23`. No Bitpin endpoint,
  news feed, or on-chain source was contacted; no live market claim is made.
- The `partial_fill` outcome in §3 reflects an assumed `queue_ahead_ratio` over a
  hand-written book, not real depth.
- The `--journal` probe used a synthetic journal whose timestamps were generated at run
  time; it exercises the adapter contract, not recorded market data.
- The capability matrix still carries no weights, so an overall progress percentage is not
  calculable from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 8. Next task

Implement **Run 17** per §6 in one bounded commit: extract the intent gate into one public
helper, evaluate it before snapshot selection in `scripts/paper_fill_sim.py`, surface the
gate count in the summary and text output, and cover every gate status on the
`--snapshots`, `--report` and `--journal` routes — with no change to the gate's rules, the
snapshot validation contract, the producer's stripping rule, or any workflow permission.
