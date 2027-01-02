# OpenHands audit + implementation — 2027-01-01 (thirty-third pass, first run of a new session)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Pass start head: `1eae025834a6a98a09ac17faf6d2edb9883a005b`
("docs: record thirty-second-pass read-only audit (N87/N89 closed by 3ae9e0f; N90 new)").

Scope: this pass first re-verified every safety invariant and the test baseline live, then
implemented **one bounded capability, N90** — the gross and net percentage return over
deployed notional in the paper ledger report. No request was made to Bitpin, an exchange, a
news feed, or any paid service; no credential, authenticated endpoint, order path, deposit,
withdrawal, or transfer was used. Every probe ran offline against hand-written fixtures.

This is the first run of a new operating session, so nothing from the previous session was
assumed: the invariants, the baseline, and the N90 finding were re-measured here from the
checked-out code before any edit.

Why this pass implemented instead of producing a thirty-third read-only audit record: the
thirty-second pass already produced a prioritized plan and named N90 as **P1 — next run**
with eleven acceptance criteria. `AGENTS.md` requires the smallest complete *product*
capability per run and explicitly discourages substituting documentation-only work for a
requested code feature, so the audit work here is the verification in §1–§3 and the
deliverable is the code in §4–§5.

## 1. Safety invariants verified before any edit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `mergeable_state=clean` | PASS |
| PR #1 base/head refs | `base.ref=main` (sha `9724059…`), `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=1eae025…` = local `git rev-parse HEAD` = `git ls-remote` branch head | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /git/ref/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`; local `origin/main` also `fe41db4` | PASS |
| Working tree clean before any edit | `git status --porcelain` → empty | PASS |
| Mandated policy files read | `AGENTS.md` and `docs/OPENHANDS_INTEGRATION_FA.md` both read on the branch before any other action | PASS |
| No credential or paid service required | N90 is derivable from fields the ledger already stores; the plan needs no new data source | PASS |

The sandbox again started on an `openhands-workspace-*` branch that tracked `main`. Because
this is a shallow clone, `git fetch origin feature/…` wrote `FETCH_HEAD` but created no
`origin/feature/…` remote-tracking ref, so the branch was materialised with an explicit
refspec (`git fetch origin feature/…:refs/remotes/origin/feature/…`) and checked out with
`git checkout -B feature/memecoin-intelligence-paper-first origin/feature/…`. No work was
performed while any other branch was checked out.

## 2. Baseline re-measured before the edit

Measured in a pristine detached worktree at the pass-start head, so the baseline is not
inferred from an earlier record:

```
git worktree add /tmp/baseline-1eae025 HEAD
cd /tmp/baseline-1eae025 && python3 -m unittest discover -s tests
  → Ran 3310 tests in 135.878s → OK (skipped=21)   [exit 0]
```

That equals the number the thirty-second pass recorded at `3ae9e0f`, so no concurrent commit
landed between the passes.

## 3. N90 confirmed real (not taken from the previous pass)

`grep -rn "return_ratio\|gross_return\|net_return" bitpin/ scripts/ tests/` matched only
`bitpin/strategy_walkforward.py`, `bitpin/panel_research.py`, `scripts/strategy_evaluate.py`
and their tests — a research-comparator return for the daily-model benchmark route, not the
paper ledger report. `bitpin/paper_ledger_report.py` at `1eae025` emitted only absolute quote
amounts, so the roadmap §F requirement for a **gross/net return** metric and matrix Row 24's
first acceptance term (**بازده**) were genuinely unmet.

The finding is also blocked-safe to close: `bitpin/paper_fill_simulation.py:436`
`_number_field` validates `spent_quote` as a *representable* Decimal but never requires it to
be positive, so the zero/negative denominator guard required by criterion (2) is load
bearing and is covered by tests, not hypothetical.

## 4. What was implemented

`bitpin/paper_ledger_report.py`:

- New `_return_ratios(sums)` helper and a `return_ratios` block in `totals` and in every
  `symbols[...]` block. `sums` keeps its exact previous shape, so no existing consumer of
  `sums` changes.
- `gross_return_ratio = (Σ received_quote − Σ spent_quote) / Σ spent_quote`,
  `net_return_ratio = Σ net_quote / Σ spent_quote`,
  `fee_share_ratio = (Σ entry_fee_quote + Σ exit_fee_quote) / Σ spent_quote`, all computed on
  `Decimal` under the existing 60-digit local context and rendered by the existing
  `_fixed`/`_text` helpers.
- `basis="deployed_notional_quote"` and `deployed_notional_quote` make the denominator
  explicit in the payload, so the ratio cannot be read as a portfolio return.
- When `Σ spent_quote <= 0` all three ratios are `None` with a stated
  `unavailable_reason`; never `0`, `inf`, `NaN`, or a `ZeroDivisionError`.
- Two new `LIMITATIONS` entries and one new `ASSUMPTIONS` entry state that this is a return
  over deployed notional, not a capital or benchmark return, that undeployed capital and
  unrealized positions are excluded, that `gross − net` is the modeled fee share, and that a
  null is never a zero.
- `render_text` prints the return block for totals and a per-symbol return line.
- `REPORT_SCHEMA_VERSION` bumped `1` → `2` because the documented output contract gained
  keys. The single assertion that pinned `1` was updated to `2`.

`scripts/paper_ledger_report.py`: module docstring (`--help` body) names
`gross_return_ratio`, `net_return_ratio`, `fee_share_ratio`, and states the not-a-capital-
return limit and the not-positive-denominator rule. No new flag, no new exit code.

`tests/test_paper_ledger_report.py`: new `ReturnRatioTests` class, 14 cases.

`docs/PAPER_LEDGER_REPORT_FA.md`: metric table gains the four `return_ratios` fields; the
"deliberately not reported" list drops the gross/net return line and keeps benchmark,
capital return, fill/refusal rate, and risk; the output-structure section documents the new
block and the schema bump; the remaining-items list marks the return criterion satisfied
with its test named and keeps the other four open.

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md`: Row 24 stays **partial** — it records N90 as
closed for the return criterion, names `ReturnRatioTests`, and keeps benchmark, capital
return, fill rate, and risk listed as outstanding. The supplementary reference table gains a
`_return_ratios` row.

### Hand-checked numbers used as the test oracle

`_three_fills` deploys `Σ spent_quote = 175`, receives `Σ received_quote = 176`, realizes
`Σ net_quote = −0.2285`, and pays `Σ entry_fee = 0.6125`, `Σ exit_fee = 0.616`:

```
gross_return_ratio = 1/175                =  0.005714285714
net_return_ratio   = −0.2285/175          = −0.001305714286
fee_share_ratio    = (0.6125+0.616)/175   =  0.00702
gross − net        = 0.005714285714 + 0.001305714286 = 0.007020000000 ✓
```

The fee differential therefore reconciles exactly, which is what makes the gross/net
distinction a measurement rather than decoration.

## 5. Verification

Full suite on the modified tree, twice (same result both times):

```
python3 -m unittest discover -s tests        → Ran 3324 tests in 134.089s → OK (skipped=21)  [exit 0]
python3 -m unittest discover -s tests        → OK (skipped=21)                               [exit 0]
python3 -m unittest tests.test_paper_ledger_report -v → Ran 50 tests → OK
```

Counting, measured with the loader rather than inferred:

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3324
→ total executions    : 3324
→ distinct bare names : 3309
→ names reused >1     : 15
```

- **Unique test IDs: 3324.** Equals the runner's `Ran 3324`. **Total executions: 3324** — no
  `subTest` inflation.
- **Outcome: 3303 passed, 21 skipped, 0 failed, 0 errors** (3324 − 21).
- Delta against the measured baseline (3310): **+14**, exactly the 14 new
  `ReturnRatioTests` cases, re-measured above as 36 → 50 in the module's own run.
- The 21 skips are byte-identical in reason and count to the baseline (8 Linux root-only
  transaction integration, 6 + 3 legacy/live confirmation paper-first separation, 2 legacy
  live-order separation, 1 `research/` staging, 1 Windows junction). No new skip was
  introduced.

`python3 scripts/paper_ledger_report.py --help` prints both ratio names and the
not-positive-denominator rule, satisfying criterion (6) without adding a flag.

## 6. Diff review

Five files changed, `+293 / −17`. Inspected for secrets, unsafe execution paths, and scope
expansion:

- No new import in any changed file; `paper_ledger_report.py` still imports only `decimal`,
  `json`, and `paper_fill_simulation`, and `tests/test_paper_ledger_report.py::
  ImportIsolationTests` re-passes, confirming no broker, runner, notify, llm, api, markets,
  risk, wallet, mine, or credential module is pulled in.
- No network call, no credential read, no order path, no risk-limit or eligibility numeric,
  no change to `guard_paper_runner`, no workflow file touched. The three fixed flags
  (`execution_mode="paper_only"`, `order_authorized=False`, `profitability_claim=False`)
  are unchanged and still asserted on every status.
- No previously locked behaviour changed: `refused_corrupt_ledger`, `empty`,
  `insufficient_sample`, and `refused_unreadable_ledger` still null every aggregate;
  determinism and file-order independence still hold; the source ledger is still never
  mutated.
- No `main` commit, merge, force-push, or history rewrite. No PR was created, closed,
  retargeted, un-drafted, or merged.

## 7. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that the cost model reflects real fills, that replay matches real microstructure, or that
  any candidate is paper-eligible.
- The return ratios are returns over notional deployed inside a simulation with a
  conservative cost model. They are **not** evidence about profitability, are not a return
  on capital, are not benchmark-relative, and must not be quoted as performance.
- No candidate can become paper-eligible from this pass: `contract_risk_status` remains
  `unknown` because no free verifier exists, and `bitpin/memecoin_policy.py` rejects that
  correctly.
- The traceability matrix still carries no weights, so an overall progress percentage is not
  calculable from it. Row 24 stays **partial**; only the return criterion inside it is
  satisfied.
- `guard_paper_runner` governs only the paper CLI `Runner`; nothing here claims it disables
  every live CLI or `LiveBroker` entrypoint.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used.

## 8. Remaining blockers (unchanged)

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. Row 39 stays blocked.
- **Row 24 benchmark, capital return, fill/refusal rate, portfolio risk**: each needs data
  the ledger does not hold. Correctly reported as unavailable rather than invented.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria and numeric risk limits** (roadmap §G): owner decisions.
- **Scheduling (N24)**: the 12-hour cadence is still inert — `schedule` triggers run only
  from the default branch and the supervisor workflow is absent on `main`. Owner action
  required.

## 9. Next task

P2 **N53** (`docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` still claims no coding agent runtime is
connected) and P2 **N47** (branch-scope note for the live `confirm-live` sections), then P3
**N88** (refresh PR #1's description to the real head) and **N91** (record the concurrent-run
re-fetch rule in `docs/OPENHANDS_INTEGRATION_FA.md`). Row 24's next closable item is the
fill/refusal rate, which needs a separately recorded attempted-intent log — a real product
capability, not a documentation change.
