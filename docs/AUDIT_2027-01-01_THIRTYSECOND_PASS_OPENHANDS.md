# OpenHands read-only audit — 2027-01-01 (thirty-second pass, first run of a new session)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `3ae9e0f0137b4007138379d8274f955184d0463b`
("feat(paper): aggregate the paper fill ledger into a read-only report (N87/N89)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited, and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe ran offline
against hand-written fixtures under `/tmp/audit32`.

This is the first pass of a new operating session, so nothing from the previous session is
assumed: the safety invariants, the test baseline, and each closed/open finding were
re-measured here from the checked-out code.

**The branch moved during this audit.** The audit started at `d77b432` (the head the
thirty-first pass recorded) and a concurrent run pushed `3ae9e0f` while §1–§4 were being
measured. Per `AGENTS.md` ("Do not overwrite concurrent changes; re-fetch and reconcile")
nothing was force-pushed or reverted: the local branch was fast-forwarded to `3ae9e0f`, the
baseline was re-measured there, and every finding below is stated against `3ae9e0f`.
Result: **N87 and N89 are closed by `3ae9e0f`**, verified independently here, and one new
finding (**N90**) remains open.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `mergeable_state=clean` | PASS |
| PR #1 base/head refs | `base.ref=main` (sha `9724059…`), `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | at audit start `head.sha=d77b432…` = local HEAD = `git ls-remote`; after reconciliation `head.sha=3ae9e0f…` = local HEAD = `git ls-remote` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /git/ref/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`; local `origin/main` also `fe41db4` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/3ae9e0f…/check-runs` → `total_count=5`, 5 of 5 `completed`/`success` | PASS |
| Mandated policy files read | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` both read on the branch before any other action | PASS |

The sandbox again started on an `openhands-workspace-*` branch that tracked `main`. Because
this is a shallow clone, `git fetch origin <branch>` wrote `FETCH_HEAD` but created no
`origin/<branch>` remote-tracking ref, so the permitted branch was materialised with an
explicit refspec (`git fetch origin feature/…:refs/remotes/origin/feature/…`) and checked out
with `git checkout -B feature/memecoin-intelligence-paper-first origin/feature/…`. No work
was performed while any other branch was checked out and no commit touched `main`.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53123571978/job/164504093902 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53123571978/job/164504093549 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53123571992/job/164504094014 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53123571971/job/164504093364 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164504538312 |

Five active workflows were re-read at head and are unchanged. No workflow was modified and no
agent granted itself write authority; `autonomous-development-supervisor.yml` still declares
`permissions: contents: read`.

## 2. Baseline re-measured in this session

Three full runs were measured. The first two belong to the pre-move head `d77b432`; the third
is the current baseline at `3ae9e0f`.

```
# at d77b432 (superseded by the concurrent commit)
python3 -m unittest discover -s tests      → Ran 3274 tests in 133.260s → OK (skipped=21), EXIT=0
python3 -m unittest discover -s tests -v   → Ran 3274 tests in 131.846s → OK (skipped=21), EXIT=0

# at 3ae9e0f (current baseline, this pass's authoritative number)
python3 -m unittest discover -s tests      → Ran 3310 tests in 133.160s → OK (skipped=21), EXIT=0
python3 -m unittest tests.test_paper_ledger_report → Ran 36 tests in 0.495s → OK
```

Counting, measured with the loader rather than inferred (at `3ae9e0f`):

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3310
→ total executions    : 3310
→ distinct bare names : 3295
→ names reused >1     : 15
```

- **Unique test IDs (module + class + method): 3310.** Equals the runner's `Ran 3310`.
- **Total executions: 3310.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3295**, because 15 names are reused across different
  `TestCase` classes.
- **Outcome: 3289 passed, 21 skipped, 0 failed, 0 errors** (3289 = 3310 − 21).
- Delta against the thirty-first pass (3274 at `0f9f419`): **+36**, exactly the 36 cases in
  the new `tests/test_paper_ledger_report.py`, re-measured above as its own run.

The 21 skips, by exact reason as printed by the runner under `-v` (counts sum to 21):

| Reason | Count |
|---|---|
| `Linux root-only transaction integration` | 8 |
| `Legacy live confirmation behavior is disabled in this paper-first branch` | 6 |
| `Live confirmation is intentionally unavailable in this paper-first branch` | 3 |
| `Legacy live-order integration is intentionally disabled in this paper-first branch` | 2 |
| `research/ is not copied to the server (deploy/lib.sh stage_code): update.sh runs the tests there` | 1 |
| `Windows junction regression` | 1 |

The live-confirmation and legacy live-order families (11) remain the deliberate paper-first
separation, not gaps.

`grep -rn "TODO\|FIXME" --include='*.py' bitpin/ scripts/ tests/` → no match. The nine
`NotImplementedError` occurrences are abstract base-class methods: `bitpin/broker.py` (7),
`bitpin/backtest.py` (1) and `bitpin/strategies/trend.py` (1). Abstract contracts, not
unfinished product code.

## 3. Previously closed findings re-verified independently

`3ae9e0f` touched exactly five files (`bitpin/paper_ledger_report.py`,
`docs/PAPER_LEDGER_REPORT_FA.md`, `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md`,
`scripts/paper_ledger_report.py`, `tests/test_paper_ledger_report.py`), so
`bitpin/journal_staged_fill.py` and `scripts/paper_fill_sim.py` are unchanged from the head
the following measurements were taken on.

### 3.1 N81/N85 — refusal symbol is bound only after validation (still closed)

Measured with `bitpin.journal_staged_fill.read_journal` over a six-line journal of otherwise
valid `rest_initial_order_book` envelope records (`now=1005.0`,
`mid_price_policy=MID_POLICY_ALLOW_BOOK_DERIVED`):

| Case | `status` | `symbol` | `observed_at` |
|---|---|---|---|
| crossed book, valid symbol | `refused_journal_crossed_book` | `DOGE_USDT` | `1000.0` |
| empty ask side, valid symbol | `refused_journal_empty_side` | `DOGE_USDT` | `1000.0` |
| credential key + **valid** symbol | `refused_journal_credential_field` | `None` | `None` |
| credential key + **invalid** symbol | `refused_journal_credential_field` | `None` | `None` |
| invalid symbol only (`../../etc/passwd`) | `refused_journal_symbol_mismatch` | `None` | `None` |
| unknown field + valid symbol | `refused_journal_unknown_field` | `None` | `None` |

The credential guard fires before symbol validation, so a credential-bearing record reports
`symbol: None` whether or not its symbol would have been valid, and no unvalidated field is
echoed. N81 and N85 stay closed. A first probe attempt using guessed field names was rejected
wholesale as `refused_journal_unknown_field`, which is the fail-closed behaviour the finding
claims: the adapter does not accept an invented schema.

### 3.2 N80 — the refused-record attribution input is intact (still closed)

The two `refused_journal_*` book-level statuses above carry a validated `symbol` **and** a
recorded `observed_at`. That is exactly the pair `scripts/paper_fill_sim.py:301`
`load_journal_snapshots` needs to place a refusal in `refused_at[symbol]` rather than leave
the symbol looking unrecorded: `:334` skips a refusal only when it has no symbol, `:337`
places it in `refused_at` when its status is in `JOURNAL_BOOK_REFUSAL_STATUSES` and
`observed_at` is set, and `:341` falls back to `unusable_record_symbols` otherwise. A symbol
with no record at all therefore still reaches `refused_no_recorded_snapshot`, while a symbol
whose only record was refused is told its book was unusable. Fail-closed behaviour is
unchanged: no fill is invented. N80 stays closed.

### 3.3 N86/N77 — the documented vocabulary matches per-route behaviour (still closed)

`scripts/paper_fill_sim.py` module help still separates the closed
`SNAPSHOT_REFUSAL_STATUSES` set used by `--snapshots`/`--report` from the adapter's
`refused_journal_*` vocabulary passed through by `--journal`, and still reserves
`refused_no_recorded_snapshot` for symbols with no record at all. This matches the behaviour
measured in §3.1 and §3.2. N86 and N77 stay closed.

## 4. N87 and N89 verified closed by `3ae9e0f`

Both were open at the start of this pass. They are not taken on trust from the commit
message: each claim was re-measured against a six-record ledger built here from real
`simulate_staged_fill` results (`DOGE_USDT`, `notional_quote="150"`, decisions 10 s apart,
`min_records=5`).

| Claim from `3ae9e0f` | Independent measurement (this session) | Result |
|---|---|---|
| A read consumer now exists | `bitpin.paper_ledger_report.build_report` returns a 25-key mapping (`status, totals, symbols, records, config, limits, flags, …`) instead of a flat list | CONFIRMED |
| Aggregates use `Decimal`, not float sums | `sums = {spent_quote: 900, received_quote: 879.17821782178212, entry_fee_quote: 3.15, exit_fee_quote: 3.0771237623762376, net_quote: −27.048905940594057}`, all decimal strings | CONFIRMED |
| Turnover is `Σspent + Σreceived` | `gross_traded_quote = 1779.17821782178212` = 900 + 879.17821782178212 | CONFIRMED |
| Drawdown is peak-to-trough of the cumulative realized curve | `max_drawdown_quote = 27.048905940594`, `trough_fill_id = 85617e95…`, `peak_fill_id = null`, `max_drawdown_ratio = null` — correct for a curve that starts at zero and never rises (no positive peak, so no ratio denominator) | CONFIRMED |
| Profit-to-loss counts signs and refuses an infinite ratio | `positive_count=0, zero_count=0, negative_count=6, win_ratio=0, gross_profit=0, gross_loss=27.048905940594, profit_to_loss_ratio=0` (a zero numerator is 0, not `None`; only `gross_loss == 0` gives `None`) | CONFIRMED |
| Confidence interval is declared and `None` below `min_records` | present for n=6 ≥ 5 with `method`, `z`, `sample_size`, `mean`, `sample_std`, `lower`, `upper` | CONFIRMED |
| Determinism | two `render_json` calls over the same bytes are byte-identical (8851 bytes) | CONFIRMED |
| Corrupt ledger refuses every aggregate | after appending one malformed line: `status=refused_corrupt_ledger`, `totals=None`, `symbols=None` | CONFIRMED |
| Fill rate and benchmark are declared unavailable | `intent_outcome_coverage="unavailable_from_ledger"`, `benchmark_coverage="unavailable_from_ledger"`, both with stated reasons | CONFIRMED |
| Fixed flags | `execution_mode="paper_only"`, `order_authorized=False`, `profitability_claim=False` | CONFIRMED |
| Import isolation | importing the module loads none of `bitpin.broker, .runner, .notify, .paper_first, .llm, .api, .markets, .risk, .data, .wallet_context, .news` | CONFIRMED |
| CLI is read-only with distinct exit codes | `EXIT_OK=0`, `EXIT_INVALID_INPUT=2`, `EXIT_NOT_MEASURED=4` (empty/insufficient), `EXIT_REFUSED=5` (corrupt/unreadable) | CONFIRMED |
| Row 24 is kept at "partial" | the matrix row now records the computed evidence and lists five remaining items; it does **not** claim completion | CONFIRMED (honest) |

The underlying ledger constraints measured last pass still hold and are unchanged by
`3ae9e0f`: `_record_from_result` rejects any status outside `FILL_STATUSES` (so
`{"status": "refused_no_queue_access"}` raises), and `inspect()` excludes corrupt lines from
`records` while flagging them. The new module's `refused_corrupt_ledger` branch is the correct
response to both.

## 5. New finding N90 (P1): gross/net percentage return is derivable but not emitted

`docs/MEMECOIN_INTELLIGENCE_ROADMAP_FA.md` §F requires a separate report for **"بازده
ناخالص/خالص"** (gross/net return), drawdown, turnover, fill rate, profit-to-loss, sample
count and confidence interval. `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` Row 24 acceptance
names **"بازده"** (return) first, before benchmark, drawdown and risk.

At `3ae9e0f` the report computes drawdown, turnover, profit-to-loss, sample counts and a
confidence interval, but it emits only absolute quote amounts for return.
`docs/PAPER_LEDGER_REPORT_FA.md:74` states this directly — "بازده ناخالص/خالص بهصورت
درصدی: فقط مبالغ مطلق quote گزارش میشوند" — and the remaining-items list at
`docs/PAPER_LEDGER_REPORT_FA.md:165` folds return into "بازده روی سرمایه", deferred because
the ledger holds no wallet equity.

That deferral is correct for **return on capital** but does not cover the metric §F names.
Both quantities are fully derivable from fields the ledger already stores:

```
gross_return = (Σ received_quote − Σ spent_quote) / Σ spent_quote
net_return   = Σ net_quote / Σ spent_quote
```

Measured on this pass's six-record ledger: `spent=900`, `received=879.17821782178212`,
`net=−27.048905940594057`, so `gross_return = −0.02313…` (−2.313 %) and
`net_return = −0.03005…` (−3.005 %). The difference between the two is exactly the modeled
fee total (`3.15 + 3.0771… = 6.2271…`), which is what makes the gross/net distinction
meaningful rather than decorative. `bitpin/execution_feasibility.py:323` fixes the identity
`net_quote = received_quote − exit_fee_quote − spent_quote − entry_fee_quote`, so the pair is
well defined by the existing cost model and needs no new market data.

Two honesty guards belong in the same change:

1. `_validate_record` requires positivity only for `target_notional_quote`; `spent_quote` is
   validated as finite but **not** positive. A return ratio therefore needs an explicit
   `Σ spent_quote <= 0` guard that reports `None`, never `inf`/`NaN` and never a
   `ZeroDivisionError` — the same discipline `_ratio` already applies to `profit_to_loss`.
2. A return ratio over deployed notional is not a portfolio return and must be labeled as
   such: it says nothing about capital not deployed, unrealized positions, or benchmark
   performance. This belongs in the existing `limitations` tuple, not in a new promise.

This is a scope amendment to a delivered capability, not a rewrite: no behavior that
`3ae9e0f` locked with tests may change, `refused_corrupt_ledger` semantics stay identical,
and Row 24 must stay "partial" — the return line and the benchmark line are different
requirements and only the first is closable from the ledger.

## 6. Product capability state (unchanged by this pass)

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` still carries **no weights**, so an overall
completion percentage is not calculable from it and **no capability moves to Done** in this
pass. The matrix's own update policy requires a real file/function reference, a test, and CI
output before any status changes; a read-only audit produces none of those.

Row 22 → Row 24 is no longer disconnected: `JsonlPaperFillLedger` now has a read consumer.
Row 24 correctly remains **partial**, with benchmark, capital return, fill/refusal rate, and
portfolio risk metrics named as outstanding. Row 23 (Trade Replay) remains correct on both
counts earlier passes raised (Run 18 `--as-of` replay route, Run 19b refused-record
reporting). Row 39 (Memecoin Research → Paper bridge) stays blocked by G4/G6/G7.

## 7. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **N90**: emit gross and net percentage return over deployed notional in `bitpin/paper_ledger_report.py`, per symbol and in total. | (1) `sums` keeps its current shape and gains `gross_return_ratio` and `net_return_ratio` in each symbol block and in `totals`, computed as `(Σreceived − Σspent)/Σspent` and `Σnet_quote/Σspent` in `Decimal` under the existing 60-digit local context, rendered by the existing `_text`/`_ratio` helpers. (2) Both are `None`, never `inf`/`NaN`/`0`, when `Σ spent_quote <= 0`, with the reason stated in `status_reason` or `limitations`. (3) The fee differential is visible: `gross_return_ratio − net_return_ratio` is documented as the modeled fee share of deployed notional, and no field implies return on capital, equity, or benchmark. (4) A new `limitations` entry states that a return over deployed notional is not a portfolio return, ignores undeployed capital and unrealized positions, and is not benchmark-relative. (5) `render_text` prints both ratios for totals and for each symbol. (6) `scripts/paper_ledger_report.py` needs no new flag and no new exit code; its `--help` text names the two ratios. (7) No previously locked behaviour changes: `refused_corrupt_ledger`/`empty`/`insufficient_sample`/`refused_unreadable_ledger` still null every aggregate, determinism and file-order independence still hold, and the three fixed flags are untouched. (8) Tests (≥8 new, all in `tests/test_paper_ledger_report.py`): hand-computed gross and net ratio on a mixed win/loss ledger, per-symbol ratios, `None`-not-`inf` on a zero `spent_quote` total, ratio consistency with the fee sum, presence in both JSON and text renderings, and no regression in the corruption/empty/insufficient paths. (9) `docs/PAPER_LEDGER_REPORT_FA.md` moves the return line from "not reported" to reported, keeps benchmark/capital-return/fill-rate as outstanding, and Row 24 in the matrix stays **partial** with the return criterion marked satisfied and its test named. (10) Full suite green in CI on 3.11 and 3.12 with the new count recorded. (11) No numeric risk limit, promotion threshold, or paper-eligibility change is introduced. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` with observed provenance | The file still states "This phase is NOT a code-generation or code-editing agent… No verified, free-to-run coding agent runtime is currently connected", which the branch's OpenHands-authored audit and code commits contradict. Record that OpenHands sessions produced audit records and code commits on the permitted branch, that the supervisor workflow remains `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only, no code change. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections (`README.md:191,222,245,281,304`). No change to the live code path. |
| P3 | **N88**: refresh PR #1's description to the real head | The body's top block still cites an older pass. Replace it with `3ae9e0f` and the current 3310-test baseline, and label older validation blocks historical. Description-only edit; PR #1 stays open and Draft. |
| P3 | **N91 (new)**: record the concurrent-run hazard in the audit convention | Two runs of this session produced overlapping work on this branch (`d77b432` → `3ae9e0f` landed while this audit was measuring). `docs/OPENHANDS_INTEGRATION_FA.md` should state that each run must re-fetch and compare PR head before committing, and that a fast-forward plus reconcile is the required response. Documentation only. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. `bitpin/memecoin_policy.py` appends
  `contract_risk_unknown` for `unknown`/`unavailable` and ends with `eligible = not reasons`,
  so `eligible_for_paper` stays `False` by construction. Correct fail-closed behaviour, not a
  bug to route around.
- **Row 24 benchmark, capital return, fill/refusal rate, portfolio risk**: each needs data
  the ledger does not hold (a versioned benchmark price series, wallet equity, an
  attempted-intent log, portfolio exposure). Correctly reported as unavailable rather than
  invented; none is closable by an agent from this ledger.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): owner policy decisions.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: classifier and out-of-sample evaluation exist; wiring
  into scoring is an owner decision after review.
- **Scheduling (N24)**: re-verified this pass with harder evidence. The workflow declares
  `cron: "17 */12 * * *"`, but
  `git cat-file -e origin/main:.github/workflows/autonomous-development-supervisor.yml`
  reports the path is **absent on `main`**, and GitHub runs `schedule` triggers from the
  default branch only. The workflow's 5 recorded runs are **all** `event=push`
  (2026-12-27 ×3, 2026-12-29, 2026-12-30) and **zero** are `event=schedule`, so the 12-hour
  cadence is inert. A real 12-hour coding-agent automation would require write access to
  `main` or an OpenHands Cloud automation, which this session has no authority to create.
  **Owner action required** to satisfy the requested cadence. The concurrency event recorded in the preamble is
  direct evidence that unsynchronised runs do overlap on this branch.

## 8. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that replay is validated against real market microstructure, that the cost model reflects
  real fills, or that any candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit32`. No Bitpin endpoint, news
  feed, or on-chain source was contacted by this audit; no live market claim is made. The
  fills in §4 are validated simulated results over hand-written levels, not real depth.
- The negative `net_quote` and negative `gross_return`/`net_return` figures in §4 and §5 come
  from the simulation's conservative cost model on synthetic levels. They are not evidence
  about profitability and must not be quoted as such.
- No candidate can become paper-eligible from this audit: `contract_risk_status` remains
  `unknown` because no free verifier exists, and the policy rejects that correctly.
- The traceability matrix still carries no weights, so an overall progress percentage is not
  calculable from it. No capability moves to Done.
- `guard_paper_runner` governs only the paper CLI `Runner`; nothing here claims it disables
  every live CLI or `LiveBroker` entrypoint.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, force-push, or history rewrite
  occurred; the only local git movement was a fast-forward to the remote branch head.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 9. Next task

Implement **N90** per §7 in one bounded commit: add gross and net percentage return over
deployed notional to `bitpin/paper_ledger_report.py` with a zero-denominator guard, a
`limitations` entry that keeps it distinct from capital or benchmark return, per-symbol and
total rendering in JSON and text, at least eight new hand-computed tests, and a documentation
update that keeps Row 24 at "partial". Then, only if `main` and PR #1 invariants still hold,
pick up the P2 documentation alignments (N53, N47) and the P3 refresh (N88, N91).
