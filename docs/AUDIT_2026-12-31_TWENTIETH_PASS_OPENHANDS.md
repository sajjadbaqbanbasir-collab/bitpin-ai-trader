# OpenHands read-only audit — 2026-12-31 (twentieth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `66ca848ad32a94132ef25fb5004862f50c4a04f4` ("feat: adapt recorded
journal books to the staged paper fill model (Run 13)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented. No request was made to Bitpin, an
exchange, a news feed, or any paid service; no credential, authenticated endpoint, order
path, deposit, withdrawal, or transfer was used. Every probe below ran offline against
hand-written `/tmp/audit20` fixtures.

This pass re-verifies the inherited findings and closes out **Run 13**, which was
committed but never audited. It also reports one new finding (N73/N74) about the
`--report` input route.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=66ca848a…` = local `git rev-parse HEAD` = remote branch SHA | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /commits/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` (unchanged) | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/66ca848a…/check-runs` → 6 of 6 `success` | PASS |

CI at the audit head (6 checks, all `completed`/`success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52923479586/job/163848919392 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52923479586/job/163848919747 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52923479706/job/163848920518 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52923479625/job/163848919738 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163849738505 |
| `Public market and RSS research` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52923474124/job/163848902785 |

Six checks ran, not five: this head is a code commit, so the
`memecoin-research-manual.yml` path allowlist matched. Trigger-scope difference, not a
regression.

## 2. Baseline re-measured in this session

```
python3 --version
→ Python 3.13.15

python3 -m unittest discover -s tests
→ Ran 3188 tests in 131.421s
→ OK (skipped=21)
```

Counting, measured with the loader rather than inferred:

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3188
→ total executions    : 3188
→ distinct bare names : 3175
→ names reused >1     : 13
```

- **Unique test IDs (module + class + method): 3188.** Equals the runner's `Ran 3188`.
- **Total executions: 3188.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3175**, because 13 names are reused across different
  `TestCase` classes. The 3175 figure is the unique-name count, not the unique test count.
- **Outcome: 3167 passed, 21 skipped, 0 failed, 0 errors** (3167 = 3188 − 21).
- Delta against the nineteenth pass (3137): +51 tests, all from
  `tests/test_journal_staged_fill.py` (Run 13).

Repository size at head: 89 modules matching `bitpin/*.py`, 132 files matching
`tests/*.py`, 5 workflows in `.github/workflows/`.

## 3. Run 13 verified against its own acceptance criteria

Run 13 (commit `66ca848`) was planned in the nineteenth pass but not yet audited. Each
criterion is re-measured here.

### 3a. The adapter emits the staged-fill contract and never invents a fill path

```
python3 scripts/paper_fill_sim.py --journal /tmp/audit20/v.jsonl --intents /tmp/audit20/i2.jsonl
→ execution_mode paper_only | order_authorized False
→ inputs: journal_records 1, adapted_journal_records 1, journal_mid_price_policy allow_book_derived
→ summary: status_counts {"partial_fill": 1}, mean_total_round_trip_cost_bps 93.21…
```

End-to-end recorded book → adapted snapshot → `simulate_staged_fill` yields a
`partial_fill` with `execution_mode="paper_only"` and `order_authorized=False`
(criterion 9). A hand-written control fixture, so this is a contract result, not a market
claim.

### 3b. Every unusable record is a named refusal attributed to the adapter

| Probe input | Observed refusal status | Reason surfaced |
|---|---|---|
| `received_at` older than the freshness bound | `refused_journal_stale_evidence` | named; `invalid_snapshot_records` 1 |
| `received_at` in the future | `refused_journal_future_evidence` | named |
| `source_timestamp` after `received_at` | `refused_journal_timestamp_order` | named |
| bid `0.2000` vs ask `0.1000` | `refused_journal_crossed_book` | book is crossed or locked |
| float `mid_price` | `refused_journal_mid_price` | "declared mid_price is a float; a recorded mid must be a str/Decimal" |
| payload key `api_key` | `refused_journal_credential_field` | value never read |
| `order_authorized: true` | `refused_journal_order_authorized` | never authorizes an order |

The float-mid probe is the N72 fix confirmed at runtime: the refusal is raised **at the
adapter boundary** and is not reported as `refused_cost_model`.

A control probe also confirms the intent gate still dominates: an intent without
`execution_mode=paper_only` is `refused_non_paper_intent` even when the book adapted
cleanly, so journal adaption cannot widen the paper gate.

### 3c. CLI surface

```
python3 scripts/paper_fill_sim.py --journal j.jsonl --snapshots j.jsonl --intents i.jsonl
→ rc=2 | status invalid_input | "exactly one recorded snapshot source is allowed;
                                     got --journal and --snapshots"
```

The one-of check exists, and the two pre-existing routes keep their alias behaviour.
`grep -n journal .github/workflows/memecoin-research-manual.yml` →
`bitpin/journal_staged_fill.py` is in the `push.paths` allowlist (criterion 11).

### 3d. Isolation and documentation

`tests/test_journal_staged_fill.py` carries `ImportIsolationTests` (three tests:
standard-library-only allowlist, no `bitpin` import directive, and importing the adapter
pulls in no execution or credential module), satisfying criterion 10.
`docs/PAPER_FILL_SIMULATION_FA.md` documents the journal route and carries an explicit
comparison table against `run_portfolio_replay`, so the two are not presented as
duplicates (N71, criterion 12). `docs/MARKET_JOURNAL_FA.md` cross-references it.

**Run 13 verdict: criteria 1–13 satisfied at `66ca848`.** It is the first audited run
since Run 10c whose whole plan landed without a carry-over.

## 4. New finding

### N73 (P1) — the `--report` route cannot fill, but reports itself as healthy

`bitpin/memecoin_research.py:445-449` builds the published snapshot by excluding
`recent_trades`, `bid_levels`, `ask_levels`, `candles_by_timeframe`. That exclusion is a
deliberate safety boundary: a saved research report carries no book. The paper-fill CLI
nonetheless advertises the same saved report as a snapshot source
(`scripts/paper_fill_sim.py:10-12` and `docs/PAPER_FILL_SIMULATION_FA.md:60-62`).

A report shaped exactly as the real producer emits it:

```
python3 scripts/paper_fill_sim.py --report /tmp/audit20/report_prod.json --intents /tmp/audit20/i3.jsonl
→ rc=0 | execution_mode paper_only | order_authorized False
→ inputs: snapshots_loaded 1, invalid_snapshot_records 0, snapshot_symbols ["DOGE_USDT"]
→ summary: status_counts {"refused_invalid_snapshot": 1}
→ reason: "snapshot ask_levels is not a level list"
```

Three separate honesty defects, none of them a safety hole:

1. **The documented route can never produce a fill.** Every producer-shaped report is
   refused at simulation time.
2. **The coverage counters are wrong.** `invalid_snapshot_records` is `0` and the record
   is counted as *loaded*, so the input block looks clean while nothing was usable. The
   refusal then surfaces per intent, attributed to the snapshot rather than to the
   producer's stripping rule.
3. **The route is blamed at the wrong stage.** `refused_invalid_snapshot` does not say
   "a saved report never carries a book; replay the journal instead".

### N74 (P2) — the suite cannot see N73

`scripts/paper_fill_sim.py:load_snapshots` only counts a record invalid when `symbol` or
`observed_at` is unusable. `tests/test_paper_fill_sim_cli.py:182`
`test_unusable_snapshot_records_are_counted_not_hidden` therefore covers only that shape,
and `tests/test_paper_fill_sim_cli.py:211` `test_saved_research_report_is_accepted`
builds its report from the local `_snapshot()` helper
(`tests/test_paper_fill_sim_cli.py:24-35`), which still carries
`bid_levels`/`ask_levels`. The test asserts a shape the real producer never emits, so CI
is structurally unable to observe the dead route.

This is test-integrity, not a missing assertion: a green suite currently implies
"`--report` works", and that implication is false.

## 5. Carried findings re-verified at head

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while the branch carries 23 `AUDIT_*.md` records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `README.md:191,222,245,281,304` and `README_FA.md:170,201,238,243,258,294` still document `confirm-live` / `I ACCEPT THE RISK` | **OPEN** |
| **Row 10** market regime is not wired into research | `grep -c regime bitpin/memecoin_research.py` → `0` | OPEN, deliberately deferred until out-of-sample evaluation exists |
| **N69** `--report` route is structurally dead | Restated and sharpened as N73/N74 | **OPEN** |
| **N64 (P3)** CI triggering process note | `python-tests.yml` triggers on `push` + `pull_request`; `memecoin-research-manual.yml` on `push` with a path allowlist, so a docs-only commit runs five checks instead of six | CARRIED |
| **N65/N66 (P3)** `behind_by` / merge-base reporting | shallow clone; `git rev-parse --is-shallow-repository` → `true` | CARRIED |

## 6. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 14 (N73, N74)**: make the recorded-snapshot input contract honest about book usability | (1) `load_snapshots` in `scripts/paper_fill_sim.py` gains a presence/shape gate: a record with usable `symbol` + `observed_at` but no usable level lists is **not** indexed for fills and **is** counted in `inputs.invalid_snapshot_records`. "Usable" means `bid_levels`/`ask_levels` are non-empty lists of 1-or-2-element lists. (2) Each such record appears in a new `inputs.snapshot_refusals` list carrying `line`, `symbol`, and a named status from a closed set (`refused_snapshot_missing_levels`, `refused_snapshot_malformed_levels`); no payload value is echoed. (3) When `--report` is the source, level-less candidate snapshots are additionally counted in `inputs.report_snapshots_without_levels`, and an intent whose selected symbol had only refused records returns the named status `refused_snapshot_without_levels` with a reason naming `--journal` as the recorded-book replay route; `execution_mode="paper_only"` and `order_authorized=false` are preserved. (4) `--snapshots` behaviour for records that do carry levels is unchanged: ordering, newest-at-or-before selection, and every existing fill assertion pass without modification except the one dishonest report test named in (5). (5) `tests/test_paper_fill_sim_cli.py::test_saved_research_report_is_accepted` is rebuilt from the producer's real stripped shape (excluding `recent_trades`, `bid_levels`, `ask_levels`, `candles_by_timeframe`) and asserts the honest outcome: exit 0, zero fills, the named refusal, and `report_snapshots_without_levels`. (6) A test proves a hand-made report that *does* carry levels still fills, so the gate is a usability check and not a new failure mode. (7) A test proves level-less records are counted in `invalid_snapshot_records` and that one refused record cannot hide a usable one (closes N74). (8) `scripts/paper_fill_sim.py` docstring and `docs/PAPER_FILL_SIMULATION_FA.md` state that a saved research report carries no book by safety design, that `--report` therefore cannot produce a fill, and that `--journal` is the replay route; the producer's stripping rule in `bitpin/memecoin_research.py` is not touched. (9) No change to the validation contract in `bitpin/paper_fill_simulation.py`, no new dependency, no network, no credential, no workflow permission change. (10) Full suite green with zero failures; report the unique-ID count and the `sort -u` name count separately, per §2. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Records that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow itself stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only; no workflow permission change. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path itself. |
| P3 | **N64/N65/N66**: correct the audit trail's reporting notes | Cite the compare API, explain `behind_by` through the paired add/revert commits, and state the two test-count definitions separately per §2. No code or workflow change. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): both are owner policy
  decisions. An agent must not invent a daily-loss cap or a drawdown cap.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: deferred until an out-of-sample evaluation of the
  five-state classifier exists. Wiring a research-only classifier into candidate scoring
  before that evaluation would be an unscored behaviour change.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert off the default branch and read-only by design.

## 7. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that drift metrics are calibrated, that the cost model reflects real fills, or that any
  candidate is paper-eligible.
- Run 13 was verified against hand-written fixtures in `/tmp/audit20`. No Bitpin endpoint,
  news feed, or on-chain source was contacted; no live market claim is made.
- The control `partial_fill` reflects an assumed `queue_ahead_ratio` over a hand-written
  book, not real depth.
- The capability matrix still carries no weights, so an overall progress percentage is not
  calculable from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 8. Next task

Implement **Run 14** per §6 in one bounded commit: the recorded-snapshot usability gate,
the named `refused_snapshot_without_levels` route, the honest `--report` coverage counters,
the rebuilt report fixture derived from the producer's real stripped shape, and the
docstring/documentation correction — with no change to the producer's stripping rule, the
simulator's validation contract, or any workflow permission.
