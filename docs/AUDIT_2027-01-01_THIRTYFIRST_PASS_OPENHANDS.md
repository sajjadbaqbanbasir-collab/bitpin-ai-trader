# OpenHands read-only audit — 2027-01-01 (thirty-first pass, first run of a new session)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `0f9f4194d4fb153029744ab9ad8c0972ee9e6cbd`
("docs: record thirtieth-pass read-only audit (N80/N81/N85/N86/N77 closed; N87 new)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe ran offline
against hand-written fixtures under `/tmp/audit31`.

This is the first pass of a new operating session. Nothing from the previous session is
assumed: the safety invariants, the test baseline, and each closed/open finding were
re-measured here from the checked-out code. The pass re-confirms the previously recorded
closures (N80, N81, N85, N86, N77), re-confirms N87 as the top product gap, and adds one
new finding (**N89**): the
thirtieth pass's Run 20 scope is narrower than the roadmap and matrix rows it claims to
satisfy.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main` (sha `9724059…`), `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=0f9f419…` = local `git rev-parse HEAD` = `git ls-remote` branch head = `0f9f419…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /git/ref/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`; local `main` also `fe41db4` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/0f9f419…/check-runs` → `total_count=5`, 5 of 5 `completed`/`success` | PASS |
| Mandated policy files read | `AGENTS.md` (42 lines) and `docs/OPENHANDS_INTEGRATION_FA.md` (43 lines) both read on the branch before any action | PASS |

Note on the initial workspace state: the sandbox started on
`openhands-workspace-2O261k2UHxapH2zyBRU93w`, which tracked `main`. Because this is a
shallow clone, `git fetch origin <branch>` wrote `FETCH_HEAD` but created no
`origin/<branch>` remote-tracking ref, so `git checkout <branch>` failed with
"pathspec … did not match". The permitted branch was therefore created from `FETCH_HEAD`
(`git checkout -b feature/memecoin-intelligence-paper-first FETCH_HEAD`) before any other
action. No work was performed while `main` was checked out and no commit touched `main`.
`AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` do not exist on `main`; they exist only
on the permitted branch, which is why they had to be read after the checkout.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53111078559/job/164464942137 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53111078559/job/164464942351 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53111078759/job/164464942025 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53111078752/job/164464942463 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164465416337 |

Workflows re-read at head and unchanged: 5 active workflows. No workflow was modified and
no agent granted itself write authority. `autonomous-development-supervisor.yml` still
declares `permissions: contents: read`.

## 2. Baseline re-measured in this session

Two independent full runs, both started in this session:

```
python3 -m unittest discover -s tests
→ Ran 3274 tests in 133.809s
→ OK (skipped=21)
→ EXIT=0

python3 -m unittest discover -s tests -v
→ Ran 3274 tests in 132.894s
→ OK (skipped=21)
→ EXIT=0
```

Counting, measured with the loader rather than inferred:

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3274
→ total executions    : 3274
→ distinct bare names : 3260
→ names reused >1     : 14
```

- **Unique test IDs (module + class + method): 3274.** Equals the runner's `Ran 3274`.
- **Total executions: 3274.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3260**, because 14 names are reused across different
  `TestCase` classes.
- **Outcome: 3253 passed, 21 skipped, 0 failed, 0 errors** (3253 = 3274 − 21).
- Delta against the thirtieth pass (which audited `ae4d31f`, also 3274): **0**. The only
  commit since then, `0f9f419`, changes documentation only, and the measured count agrees.

The 21 skips, by exact reason as printed by the runner under `-v` (counts sum to 21):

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

`grep -rn "TODO\|FIXME" --include='*.py' bitpin/ scripts/` → no match. The nine
`NotImplementedError` occurrences are abstract base-class methods: `bitpin/broker.py` (7),
`bitpin/backtest.py` (1) and `bitpin/strategies/trend.py` (1). Abstract contracts, not
unfinished product code. No unfinished-implementation marker exists in product code.

## 3. Previously closed findings re-verified independently

Each claim was re-tested against fresh fixtures rather than trusted from the commit
message.

### 3.1 N81/N85 — refusal symbol is bound only after validation (still closed)

`grep -n "refusal_symbol" bitpin/journal_staged_fill.py` shows the binding, and the
measured refusal shape (`now=1000.0`, book-derived mid policy) is:

| Record | `status` | `symbol` |
|---|---|---|
| crossed book, valid symbol | `refused_journal_crossed_book` | `DOGE_USDT` |
| empty ask side, valid symbol | `refused_journal_empty_side` | `DOGE_USDT` |
| credential key + **valid** symbol | `refused_journal_credential_field` | `None` |
| credential key + **invalid** symbol | `refused_journal_credential_field` | `None` |
| invalid symbol only (`../../etc/passwd`) | `refused_journal_symbol_mismatch` | `None` |
| unknown field + valid symbol | `refused_journal_unknown_field` | `None` |

The credential guard fires before symbol validation, so a credential-bearing record
reports `symbol: None` whether or not its symbol would have been valid. No unvalidated
field is echoed. N81 and N85 stay closed.

### 3.2 N80 — a refused record is no longer reported as a missing one (still closed)

`load_journal_snapshots` on a one-line journal holding a crossed book returns:

```
keys             : ['index', 'invalid_records', 'journal_records', 'journal_refusals',
                    'loaded', 'mid_price_policy', 'refusals', 'refused_at', 'symbols',
                    'unusable_record_symbols']
refused_at       : {'DOGE_USDT': [995.0]}
unusable symbols : []
refusals         : [{'line': 1, 'symbol': 'DOGE_USDT',
                     'status': 'refused_journal_crossed_book'}]
loaded snapshots : 0
```

The refused record is attributed to its cause and to its validated symbol, while a symbol
with no record at all keeps `refused_no_recorded_snapshot`. Fail-closed behaviour is
unchanged: no fill is invented. N80 stays closed.

### 3.3 N86/N77 — the documented vocabulary matches per-route behaviour (still closed)

`scripts/paper_fill_sim.py` module help distinguishes the closed
`SNAPSHOT_REFUSAL_STATUSES` set used by `--snapshots`/`--report` from the adapter's
`refused_journal_*` vocabulary passed through by `--journal`, and reserves
`refused_no_recorded_snapshot` for symbols with no record at all. This matches the
behaviour measured in §3.2. N86 and N77 stay closed.

## 4. N87 re-confirmed (P1): the staged paper-fill ledger is write-only evidence

Re-measured end to end this session with three real `simulate_staged_fill` records
(`DOGE_USDT` ×2, `BTC_USDT` ×1) appended through `JsonlPaperFillLedger`:

```
state['status']        : clean
len(state['records'])  : 3
inspect() output keys  : ['corrupt_lines', 'execution_mode', 'order_authorized',
                          'records', 'status', 'truncated_final_line']
'totals' in state      : False
'symbols' in state     : False
net_quote per record   : [-4.5081509900990095, -1.214240099009901, -4.5081509900990095]
cost bps per record    : [300.543399339934, 202.3733498349835, 300.543399339934]
```

Record fields available per fill (25): `content_hash, decision_at, entry_fee_quote,
entry_vwap, execution_mode, exit_fee_quote, exit_sold_base, fill_attempt_at, fill_id,
filled_base, latency_seconds, model_version, net_quote, order_authorized, partial_fill,
queue_ahead_ratio, received_quote, recorded_at, schema_version, snapshot_observed_at,
spent_quote, status, symbol, target_notional_quote, total_round_trip_cost_bps`.

Every economic quantity a performance report needs is present per record, yet `inspect()`
returns an unaggregated list with no aggregate keys at all. Static confirmation that no
consumer exists:

```
grep -rn "JsonlPaperFillLedger|\.inspect()" --include='*.py' bitpin/ scripts/ tests/
```

finds the class itself (`bitpin/paper_fill_simulation.py:567`, with its own internal
`self.inspect()` at `:653`), the writer call `JsonlPaperFillLedger(ledger_path)` at
`scripts/paper_fill_sim.py:520`, an unrelated journal
(`bitpin/research_forecast_journal.py:174`,
`scripts/memecoin_research.py:669,779`), and read/write mechanics assertions in
`tests/test_paper_fill_simulation.py:330-409`. No product route aggregates the ledger.

`bitpin/performance.py`, `bitpin/portfolio_replay.py`, `bitpin/strategy_report.py` and
`bitpin/runner.py` are not substitutes: the first reads legacy runner logs, the second is
a sequential multi-asset replay from journal events, and `runner.py` computes
`turnover_7d_irt`/drawdown from its own wallet and fill accounting — none of them reads
the staged paper-fill ledger.

Two honesty constraints must be designed in rather than discovered later:

1. `_record_from_result` raises `PaperFillLedgerError("only filled or partial fill
   results can be journaled")` and `_validate_record` requires `status in FILL_STATUSES`,
   so **the ledger records only `filled` and `partial_fill` and cannot express a
   refusal**. Measured this session: `ledger.append({"status":
   "refused_no_queue_access", …})` raises `PaperFillLedgerError`. A fill rate over intents
   is therefore not derivable from the ledger and must not be inferred or invented.
2. `inspect()` excludes corrupt lines from `records` while only listing them in
   `corrupt_lines`, and sets `status="corrupt"` when `corrupt_lines` is non-empty or
   `truncated_final_line` is true. An aggregator that ignores that status would silently
   report metrics over an incomplete ledger.

Good news confirmed in passing: the CLI already fails closed on ledger write failure.
`_append_to_ledger` collects `write_errors`; `build_payload` maps them to
`status="partial_write_failure"` (or `write_failed`) and sets `failed=True`; `main()`
returns `EXIT_LEDGER_FAILED = 3` rather than `EXIT_OK = 0`, and prints the errors to
stderr. So the *write* path does not lose evidence silently. The gap is purely that no
*read* consumer exists.

## 5. New finding N89 (P1): the Run 20 scope is narrower than the rows it serves

The thirtieth pass scoped Run 20 to `spent_quote`, `received_quote`, `entry_fee_quote`,
`exit_fee_quote`, `net_quote` sums plus `total_round_trip_cost_bps` min/median/max/mean.
Re-reading the two documents it claims to satisfy shows that scope is incomplete:

- `docs/MEMECOIN_INTELLIGENCE_ROADMAP_FA.md:62` (§F) requires a separate report for
  **gross/net return, drawdown, turnover, fill rate, profit-to-loss, sample count and
  confidence interval**.
- `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` Row 24 acceptance is
  "بازده، benchmark، drawdown و ریسک از ledger واقعی Paper" — return, benchmark,
  **drawdown** and risk from the real Paper ledger.

Against that requirement the thirtieth-pass scope omits turnover (gross traded notional,
derivable as `Σ spent_quote + Σ received_quote`), drawdown (derivable as the maximum peak-
to-trough decline of the cumulative realized `net_quote` curve ordered by
`(recorded_at, fill_id)`), profit-to-loss (win/loss counts and the ratio over `net_quote`
signs), and the confidence interval (a declared, deterministic interval over the
per-record `net_quote` sample). Fill rate and benchmark are *not* omitted by oversight —
fill rate is unexpressible per §4 constraint 1, and no benchmark price series exists in
the ledger — so they must be reported as explicit, reasoned unavailability rather than
silently dropped.

Naming this now matters because it changes the module's contract and its tests, not its
description: a report that emits only sums would be marked Done against Row 24 while
leaving the row's named `drawdown` requirement unimplemented. The amended scope is folded
into the Run 20 acceptance criteria below as items (2a)–(2d).

Reused-vs-new is worth stating to avoid double-counting: `bitpin/risk.py` has
`peek_drawdown` and `bitpin/portfolio_replay.py` has its own equity/win-rate logic, but
both operate on different inputs (wallet equity, journal events). The ledger report must
compute its own realized curve from ledger records; importing those modules would couple a
paper evidence reader to live-risk or replay internals, which criterion (7) forbids anyway.

## 6. Product capability state (unchanged by this pass)

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` still carries **no weights**, so an overall
completion percentage is not calculable from it and **no capability moves to Done** in
this pass. The matrix's own update policy requires a real file/function reference, a test,
and CI output before any status changes; a read-only audit produces none of those.

Row 23 (Trade Replay) remains correct on both counts the twenty-ninth pass raised (Run 18
`--as-of` replay route, Run 19b refused-record reporting). Row 24 (Performance Analytics)
is the row this session's P1 serves. Row 22 → Row 24 remains **disconnected**: the paper
broker writes a ledger and nothing reads it. Row 39 (Memecoin Research → Paper bridge)
stays blocked by G4/G6/G7.

## 7. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 20 (N87 + N89)**: turn the staged paper-fill ledger into a deterministic, paper-only aggregate evidence summary. | (1) A new module `bitpin/paper_ledger_report.py` reads a ledger path through `JsonlPaperFillLedger.inspect()` and returns one mapping with `schema_version`, `status`, `records`, `symbols`, `totals`, `cost_bps_unit`, `intent_outcome_coverage`, `limitations`, `execution_mode="paper_only"`, `order_authorized=False`, `profitability_claim=False`. (2) Aggregates per symbol and in total over exactly the ledger's economic fields — `spent_quote`, `received_quote`, `entry_fee_quote`, `exit_fee_quote`, `net_quote` sums — using `Decimal` built from `Decimal(str(record_value))` (records are stored as floats; plain float addition is not acceptable), serialized as strings. (2a) **turnover**: `gross_traded_quote = Σ spent_quote + Σ received_quote`, per symbol and total. (2b) **drawdown**: maximum peak-to-trough decline of the cumulative realized `net_quote` curve, in quote units and as a ratio, plus the `fill_id`s of the peak and trough. (2c) **profit-to-loss**: count of `net_quote > 0`, `== 0`, `< 0`, the win ratio, and `gross_profit / gross_loss` with `gross_loss == 0` reported as `None` (never `inf`). (2d) **confidence interval**: a declared, deterministic interval (mean ± z·s/√n) over per-record `net_quote` with `z` and the method named in the output, and `None` whenever `n < min_records`. (3) `status` is one of `ok`, `empty`, `insufficient_sample`, `refused_corrupt_ledger`; `refused_corrupt_ledger` is returned whenever `inspect()["status"] == "corrupt"` or `truncated_final_line` is set, and in that case **every** numeric aggregate is `None` — corrupt lines are never silently dropped from a reported average. (4) `empty` and `insufficient_sample` report `None`, never `0`, and no aggregate is presented as a measurement when the sample is below a declared `min_records`. (5) `intent_outcome_coverage="unavailable_from_ledger"` with a stated reason covering **both** unexpressible metrics: the ledger stores only `filled`/`partial_fill`, so no fill rate, refusal rate or win rate **over intents** is claimed, and no benchmark excess return is claimed because the ledger holds no benchmark series. (6) Determinism: identical ledger bytes produce byte-identical JSON with `sort_keys=True`; aggregation order is `(recorded_at, fill_id)` so file order cannot change any aggregate, including the drawdown curve; the ledger is opened read-only and never mutated. (7) Offline and costless: stdlib only plus `bitpin.paper_fill_simulation`; an AST/sys.modules test asserts the module imports no broker, runner, wallet, notification, network, or credential module, mirroring `tests/test_journal_staged_fill.py:518-567`. (8) A read-only CLI `scripts/paper_ledger_report.py` with `--format json\|text` and documented, distinct exit codes for `ok` (0), `insufficient_sample`/`empty`, and `refused_corrupt_ledger`/unreadable. (9) Tests (≥18): hand-computed `Decimal` aggregation, determinism, file-order independence, empty ledger, single corrupt line, truncated final line, insufficient sample, per-symbol grouping, cost-bps statistics, turnover, drawdown on a hand-computed multi-step curve, profit-to-loss with zero-loss case, confidence interval and its `None`-when-small case, `None`-not-zero on refusal, the three fixed output flags, the no-forbidden-import check, and CLI JSON/text/exit codes. (10) A short `docs/PAPER_LEDGER_REPORT_FA.md` naming the unexpressible metrics. (11) Full suite green in CI on 3.11 and 3.12. (12) No numeric risk limit, promotion threshold, or paper-eligibility change is introduced: those stay owner policy. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` with observed provenance | Re-verified this pass: the file still states "This phase is NOT a code-generation or code-editing agent… No verified, free-to-run coding agent runtime is currently connected", which the branch's OpenHands-authored audit and code commits contradict. Record that OpenHands sessions produced audit records and code commits on the permitted branch, that the supervisor workflow remains `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only, no code change. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections (`README.md:191,222,245,281,304`). No change to the live code path. |
| P3 | **N88**: refresh PR #1's description to the real head | The body's top block still cites an older pass. Replace it with `0f9f419` / this pass and 3274 tests, and label older validation blocks historical. Description-only edit; PR #1 stays open and Draft. |
| P3 | **N65/N66/N84**: correct the audit trail's reporting notes | Cite the compare/PR API for head reporting, keep the two test-count definitions separate, and grep `--include='*.py'` to avoid `__pycache__` false matches. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. `bitpin/memecoin_policy.py` appends
  `contract_risk_unknown` for `unknown`/`unavailable` and ends with `eligible = not
  reasons`, so `eligible_for_paper` stays `False` by construction. Correct fail-closed
  behaviour, not a bug to route around.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): owner policy decisions.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: classifier and out-of-sample evaluation exist; wiring
  into scoring is an owner decision after review.
- **Scheduling (N24)**: re-verified this pass with harder evidence.
  `.github/workflows/autonomous-development-supervisor.yml` does declare
  `cron: "17 */12 * * *"`, but the file does not exist on `main`
  (`git show origin/main:.github/workflows/…` is empty) and GitHub runs `schedule`
  triggers from the default branch only. The workflow's 5 recorded runs are **all**
  `event=push` (`2026-12-27` ×3, `2026-12-29`, `2026-12-30`) and **zero** are
  `event=schedule`, so the 12-hour cadence is inert. Creating a real 12-hour coding-agent
  automation would require write access to `main` or an OpenHands Cloud automation, which
  this session has no authority to create. No automation was created, so runs do not
  overlap; each run must re-verify §1 before touching code. **Owner action required** to
  satisfy the requested cadence.

## 8. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that replay is validated against real market microstructure, that the cost model reflects
  real fills, or that any candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit31`. No Bitpin endpoint, news
  feed, or on-chain source was contacted by this audit; no live market claim is made. The
  `filled` outcomes in §4 are validated recorded books over hand-written levels, not real
  depth.
- The negative `net_quote` values in §4 come from the simulation's conservative cost model
  on synthetic levels. They are not evidence about profitability and must not be quoted as
  such.
- No candidate can become paper-eligible from this audit: `contract_risk_status` remains
  `unknown` because no free verifier exists, and the policy rejects that correctly.
- The traceability matrix still carries no weights, so an overall progress percentage is
  not calculable from it. No capability moves to Done.
- `guard_paper_runner` governs only the paper CLI `Runner`; nothing here claims it disables
  every live CLI or `LiveBroker` entrypoint.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 9. Next task

Implement **Run 20 (N87 + N89)** per §7 in one bounded commit: a deterministic, offline,
paper-only aggregate summary of the staged paper-fill ledger, computing turnover, drawdown,
profit-to-loss and a confidence interval in addition to the sums, with
`refused_corrupt_ledger` refusing to report any average over a partially valid ledger and
`intent_outcome_coverage="unavailable_from_ledger"` preventing any invented fill rate or
benchmark excess. Then, only if `main` and PR #1 invariants still hold, pick up the P2
documentation alignments (N53, N47) and the P3 PR-description refresh (N88).
