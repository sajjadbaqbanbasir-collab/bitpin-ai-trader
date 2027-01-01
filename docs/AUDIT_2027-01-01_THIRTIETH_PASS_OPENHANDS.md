# OpenHands read-only audit — 2027-01-01 (thirtieth pass, first run of a new session)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `ae4d31f322e4621555737a84b5dd602760451b17`
("fix(paper): name refused journal records by their validated symbol and cause
(N80, N81/N85, N86)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe ran offline
against hand-written fixtures under `/tmp/audit30`.

This is the first pass of a new operating session. It re-establishes the safety
invariants from scratch, re-measures the baseline independently, confirms that the
previous session's Run 19a/19b (`ae4d31f`) genuinely closed N80, N81/N85, N86 and N77,
and adds one new product-capability finding (N87).

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=ae4d31f…` = local `git rev-parse HEAD` = `ae4d31f…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /git/ref/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/ae4d31f…/check-runs` → 6 of 6 `completed`/`success` | PASS |

Note on the initial workspace state: the sandbox started on
`openhands-workspace-2W5cHJDdvTiSsFVBIcbiSj`, which tracked `main`. Because this is a
shallow clone, a plain `git fetch origin <branch>` writes `FETCH_HEAD` but does not create
an `origin/<branch>` remote-tracking ref, so `git checkout -B <branch> origin/<branch>`
fails with "not a commit". The permitted branch was therefore created from `FETCH_HEAD`
(`git checkout -B feature/memecoin-intelligence-paper-first FETCH_HEAD`) before any other
action. No work was performed while `main` was checked out, and no commit was made to
`main`.

CI at the audit head (6 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53104594389/job/164444834690 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53104594389/job/164444834335 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53104594490/job/164444834390 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53104594392/job/164444834084 |
| `Public market and RSS research` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53104590491/job/164444822903 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164445473809 |

Workflows re-read at head and unchanged: 5 active workflows. No workflow was modified and
no agent granted itself write authority.

## 2. Baseline re-measured in this session

```
python3 -m unittest discover -s tests
→ Ran 3274 tests in 133.179s
→ OK (skipped=21)
→ exit 0
```

A second, verbose run reproduced the same result exactly:

```
python3 -m unittest discover -s tests -v
→ Ran 3274 tests in 133.897s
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
- Delta against the twenty-ninth pass (`1ba2e08`, 3259): **+15**. Run 19a/19b (`ae4d31f`)
  states "+15 (RefusalSymbolTests, JournalRefusedRecordReportingTests,
  RefusalVocabularyDocumentationTests)"; the measured delta matches exactly and nothing
  was silently lost between sessions.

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
`NotImplementedError` occurrences are abstract base-class methods in `bitpin/broker.py`,
`bitpin/backtest.py` and `bitpin/strategies/trend.py`, not unfinished product code. No
unfinished-implementation marker exists in product code.

## 3. Run 19a/19b verified fixed (N80, N81/N85, N86, N77 all closed)

The twenty-ninth pass left four open findings and specified Run 19a (`N81`/`N85`) and Run
19b (`N80`/`N86`/`N77`) as the two P1 tasks. Both are committed in `ae4d31f`. This pass
re-tested each claim independently against new fixtures rather than trusting the commit
message.

### 3.1 N81/N85 — refusal symbol is bound only after validation

`bitpin/journal_staged_fill.py` raises `refusal_symbol` from `None` to the validated
envelope symbol only at the `SYMBOL_PATTERN.fullmatch` step; `_refuse()` reads the
current binding. Measured refusal shape (`now` fixed):

| Record | `status` | `symbol` | `observed_at` |
|---|---|---|---|
| crossed book, valid symbol | `refused_journal_crossed_book` | `DOGE_USDT` | `995.0` |
| empty ask side, valid symbol | `refused_journal_empty_side` | `DOGE_USDT` | `995.0` |
| declared mid outside spread | `refused_journal_mid_price` | `DOGE_USDT` | `995.0` |
| credential key + **valid** symbol | `refused_journal_credential_field` | `None` | `None` |
| credential key + **invalid** symbol | `refused_journal_credential_field` | `None` | `None` |
| credential key **inside payload** | `refused_journal_credential_field` | `None` | `None` |
| invalid symbol only | `refused_journal_symbol_mismatch` | `None` | `None` |

The credential guard fires before symbol validation, so the exact hazard the twenty-ninth
pass called out (§5 there) is now structurally impossible: a credential-bearing record
reports `symbol: None` whether or not its symbol would have been valid, and no
unvalidated field is echoed. A non-JSON journal line reports
`{'line': 1, 'symbol': None, 'status': 'refused_journal_line_not_json'}`, so
`STATUS_REFUSED_LINE` keeps `symbol: None` as required.

### 3.2 N80 — a refused journal record is no longer reported as a missing one

`load_journal_snapshots` now returns `refused_at` and `unusable_record_symbols`, and its
`refusals` rows carry the adapter's validated symbol and `refused_journal_*` status.
Probes:

| Probe | Measured result |
|---|---|
| `load_journal_snapshots` keys | includes `refused_at`, `unusable_record_symbols` |
| crossed-book record | `refused_at = {'DOGE_USDT': [995.0]}`, `unusable_record_symbols = []` |
| refusal row | `{'line': 1, 'symbol': 'DOGE_USDT', 'status': 'refused_journal_crossed_book'}` |
| `invalid_records` vs `len(refusals)` | `1` vs `1` (the documented equality holds on this route) |
| intent status (crossed book) | `refused_snapshot_without_levels` — no longer `refused_no_recorded_snapshot` |
| summary (crossed book) | `no_usable_book=1`, `no_recorded_snapshot=0`, `no_usable_record=0` |
| intent status (genuinely absent symbol `BTC_USDT`) | `refused_no_recorded_snapshot` |
| summary (absent symbol) | `no_recorded_snapshot=1`, `no_usable_book=0`, `no_usable_record=0` |

Both acceptance conditions hold: a refused record is attributed to its cause, a symbol
with no record at all keeps the missing-record label, and `no_usable_book` is no longer
structurally zero on `--journal`. Fail-closed behaviour is unchanged — the outcome is a
refusal in every case and no fill is invented.

### 3.3 N86 / N77 — the documented vocabulary now matches per-route behaviour

`scripts/paper_fill_sim.py` module help now states what each route emits: `--snapshots`
and `--report` use the closed `SNAPSHOT_REFUSAL_STATUSES` set, while `--journal` passes
the adapter's `refused_journal_*` vocabulary through unchanged into
`inputs.snapshot_refusals[].status` and `inputs.journal_refusals`. The former
"on all three routes" claim and the single-vocabulary `symbol` claim are gone. The
docstring likewise reserves `refused_no_recorded_snapshot` for symbols with no record at
all, "including records refused before their symbol was validated" — which is exactly the
behaviour measured in §3.2. N86 and N77 are closed as documentation defects.

## 4. New finding N87 (P1): the staged paper-fill ledger is write-only evidence

`scripts/paper_fill_sim.py --ledger PATH` appends deterministic, integrity-hashed,
paper-only fill records to a JSONL ledger through
`bitpin.paper_fill_simulation.JsonlPaperFillLedger`, and `JsonlPaperFillLedger.inspect()`
can read them back. No product route, script, or test **aggregates** them.

Measured this session, end to end:

```
scripts/paper_fill_sim.py --journal … --intents … --as-of 1000 --ledger /tmp/audit30/ledger/fills.jsonl
→ exit 0, ledger block {"appended": 2, "duplicates": 0, "enabled": true,
                        "execution_mode": "paper_only", "order_authorized": false,
                        "status": "ok", "write_errors": []}
→ result statuses ['filled', 'filled']

JsonlPaperFillLedger(path).inspect()
→ status "clean", records 2
→ record fields: content_hash, decision_at, entry_fee_quote, entry_vwap,
   execution_mode, exit_fee_quote, exit_sold_base, fill_attempt_at, fill_id,
   filled_base, latency_seconds, model_version, net_quote, order_authorized,
   partial_fill, queue_ahead_ratio, received_quote, recorded_at, snapshot_observed_at,
   schema_version, spent_quote, status, symbol, target_notional_quote,
   total_round_trip_cost_bps
→ output keys: corrupt_lines, execution_mode, order_authorized, records, status,
   truncated_final_line
```

Every economic quantity needed for Row 24 Performance Analytics is present per record
(`spent_quote`, `received_quote`, `entry_fee_quote`, `exit_fee_quote`, `net_quote`,
`total_round_trip_cost_bps`), yet `inspect()` returns an unaggregated list and no aggregate
keys at all. Searches confirm nothing consumes it:
`grep -rn "JsonlPaperFillLedger\|\.inspect()"` finds only the writer in
`scripts/paper_fill_sim.py:520` and unrelated journals
(`research_forecast_journal`, `memecoin_research`); the four `inspect()` assertions in
`tests/test_paper_fill_simulation.py` test the write/read mechanics only.

`bitpin/performance.py` is not a substitute: it is the legacy runner-log report
(`read_runner_log`, `parse_fills`, `equity_points`, `collect`) reading runner state, not
this ledger. `bitpin/portfolio_replay.py` is a different engine — sequential multi-asset
replay from journal events with its own `win_rate` and CSV export — and does not read the
staged paper-fill ledger either.

Why this is a product gap rather than a style preference: roadmap §F requires "a separate
report for gross/net return, drawdown, turnover, fill rate, profit-to-loss, sample count
and confidence interval", and matrix Row 24 (Performance Analytics) requires those
metrics "from the real Paper ledger". Today the paper-fill chain ends at
`row 22 Paper Broker → writes ledger`, with no `row 24` consumer, so simulated fills are
recorded but never turned into reviewable evidence.

One honesty constraint must be designed in, not discovered later: `_validate_record`
requires `status in FILL_STATUSES`, so **the ledger records only fills and partial fills
and cannot express a refusal**. A fill rate over intents is therefore not derivable from
the ledger alone and must not be inferred or invented. `inspect()` likewise excludes
`corrupt_lines` from `records` while only reporting them, so an aggregator that ignores
`status == "corrupt"` would silently report metrics over an incomplete ledger.

## 5. Product capability state (unchanged by this pass)

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` still carries **no weights**, so an overall
completion percentage is not calculable from it and **no capability moves to Done** in
this pass. The matrix's own update policy requires a real file/function reference, a
test, and CI output before any status changes; a read-only audit produces none of those.

Row 23 (Trade Replay) is now correct on both counts the twenty-ninth pass raised: Run 18
gave it a deterministic `--as-of` replay route and Run 19b fixed its refused-record
reporting. It still cannot be marked Done from this pass because a status change needs a
commit that the audit itself does not author.

The clearest remaining product gap is the one measured in §4: **Row 22 → Row 24 is
disconnected**. Row 39 (Memecoin Research → Paper bridge) stays blocked by G4/G6/G7.

## 6. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 20 (N87)**: turn the staged paper-fill ledger into a deterministic, paper-only aggregate evidence summary. | (1) A new module (suggested `bitpin/paper_ledger_report.py`) reads a ledger path through `JsonlPaperFillLedger.inspect()` and returns one mapping with `schema_version`, `status`, `records`, `symbols`, `totals`, `cost_bps_unit`, `intent_outcome_coverage`, `limitations`, `execution_mode="paper_only"`, `order_authorized=False`, `profitability_claim=False`. (2) Aggregates per symbol and in total over exactly the ledger's economic fields — `spent_quote`, `received_quote`, `entry_fee_quote`, `exit_fee_quote`, `net_quote` sums plus `total_round_trip_cost_bps` min/median/max/mean — using `Decimal`, serialized as strings. (3) `status` is one of `ok`, `empty`, `insufficient_sample`, `refused_corrupt_ledger`; `refused_corrupt_ledger` is returned whenever `inspect()["status"] == "corrupt"` or `truncated_final_line` is set, and in that case **every** numeric aggregate is `None` — corrupt lines are never silently dropped from a reported average. (4) `empty` and `insufficient_sample` report `None`, never `0`, and no aggregate is presented as a measurement when the sample is below a declared `min_records`. (5) `intent_outcome_coverage="unavailable_from_ledger"` with a stated reason: the ledger stores only `filled`/`partial_fill`, so no fill rate, win rate, or refusal rate is claimed. (6) Determinism: identical ledger bytes produce byte-identical JSON with `sort_keys=True`; aggregation order is `(recorded_at, fill_id)` so file order cannot change the result; the ledger is opened read-only and never mutated. (7) Offline and costless: stdlib only plus `bitpin.paper_fill_simulation`; an AST test asserts the module imports no broker, runner, wallet, notification, network, or credential module, mirroring `tests/test_journal_staged_fill.py`. (8) A read-only CLI (suggested `scripts/paper_ledger_report.py`) with `--format json|text` and documented, distinct exit codes for `ok`, `insufficient_sample`, and `refused_corrupt_ledger`/unreadable. (9) Tests (≥14): hand-computed `Decimal` aggregation, determinism, file-order independence, empty ledger, single corrupt line, truncated final line, insufficient sample, per-symbol grouping, cost-bps statistics, `None`-not-zero on refusal, the three fixed output flags, the no-forbidden-import AST check, and CLI JSON/text/exit codes. (10) Full suite green in CI on 3.11 and 3.12. (11) No numeric risk limit, promotion threshold, or paper-eligibility change is introduced: those stay owner policy. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | The doc still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" and "This phase is NOT a code-generation or code-editing agent", which the 839-commit branch contradicts. Record that OpenHands sessions produced audit records and code commits on the permitted branch, that the supervisor workflow remains `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only, no code change. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections (`README.md:191,222,245,281,304`). No change to the live code path. |
| P3 | **N88**: refresh PR #1's description to the real head | The body's top block still cites the twenty-ninth pass at `395cd81`, while the head is `ae4d31f` with 3274 tests. Replace it with the current head and pass number and label older validation blocks historical. Description-only edit; PR #1 stays open and Draft. |
| P3 | **N65/N66/N84**: correct the audit trail's reporting notes | Cite the compare/PR API for head reporting, keep the two test-count definitions separate, and grep `--include='*.py'` to avoid `__pycache__` false matches. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. `bitpin/memecoin_policy.py` appends
  `contract_risk_unknown` for `unknown`/`unavailable` and ends with `eligible = not
  reasons`, so `eligible_for_paper` stays `False` by construction, which keeps the Row 39
  bridge inert and `paper_candidate_shortlist` empty in practice. Correct fail-closed
  behaviour, not a bug to route around.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): owner policy decisions.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: classifier and out-of-sample evaluation exist; wiring
  into scoring is an owner decision after review.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert on a feature branch (GitHub runs `schedule` triggers
  from the default branch only), and this session has no authority to add a schedule on
  `main` or to grant itself write permission. No automation was created, so runs do not
  overlap; each run must re-verify §1 before touching code.

## 7. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that replay is validated against real market microstructure, that the cost model reflects
  real fills, or that any candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit30`. No Bitpin endpoint, news
  feed, or on-chain source was contacted; no live market claim is made. The `filled` and
  `refused_snapshot_without_levels` outcomes above are validated recorded books over
  hand-written levels, not real depth.
- No candidate can become paper-eligible from this audit: `contract_risk_status` remains
  `unknown` because no free verifier exists, and the policy rejects that correctly.
- The traceability matrix still carries no weights, so an overall progress percentage is
  not calculable from it. No capability moves to Done.
- `guard_paper_runner` governs only the paper CLI `Runner`; nothing here claims it
  disables every live CLI or `LiveBroker` entrypoint.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 8. Next task

Implement **Run 20 (N87)** per §6 in one bounded commit: a deterministic, offline,
paper-only aggregate summary of the staged paper-fill ledger, with `refused_corrupt_ledger`
refusing to report any average over a partially valid ledger and
`intent_outcome_coverage="unavailable_from_ledger"` preventing any invented fill rate.
Then, only if `main` and PR #1 invariants still hold, pick up the P2 documentation
alignments (N53, N47) and the P3 PR-description refresh (N88).
