# OpenHands read-only audit — 2026-12-31 (twenty-first pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `467807d2d857a6a127aece91ca52891ff8905177` ("docs: record twentieth-pass
read-only audit and the Run 14 plan (N73/N74)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented. No request was made to Bitpin, an
exchange, a news feed, or any paid service; no credential, authenticated endpoint, order
path, deposit, withdrawal, or transfer was used. Every probe below ran offline against
hand-written `/tmp/audit21` fixtures.

This is the first pass audited at `467807d`: the twentieth-pass record audited `66ca848`
and its own commit was never re-checked. The inherited Run 14 plan is re-verified
independently here, and one new runtime finding (**N75**) is reported that the twentieth
pass did not observe.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=467807d2…` = local `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /commits/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/467807d2…/check-runs` → 5 of 5 `success` | PASS |

CI at the audit head (5 checks, all `completed`/`success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52928701656/job/163865961522 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52928701656/job/163865961228 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52928701594/job/163865960803 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52928701598/job/163865960455 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163866731260 |

Five checks, not six: `467807d` is a docs-only commit, so the
`memecoin-research-manual.yml` path allowlist did not match. This is the N64
trigger-scope difference, not a regression.

## 2. Baseline re-measured in this session

```
python3 --version
→ Python 3.13.15

python3 -m unittest discover -s tests
→ Ran 3188 tests in 129.669s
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
- Delta against the twentieth pass: **0**. No source or test file changed at `467807d`,
  which is consistent with a docs-only commit.

Repository size at head: 89 modules matching `bitpin/*.py`, 132 files matching
`tests/*.py`, 5 workflows in `.github/workflows/`, 24 audit records in `docs/` including
this one.

## 3. Inherited Run 14 findings re-verified at runtime

### N73 confirmed — the `--report` route cannot fill, and reports itself healthy

The producer strips the book unconditionally (`bitpin/memecoin_research.py:445-449`), so a
saved report never carries `bid_levels`/`ask_levels`. A report shaped exactly as the
producer emits it:

```
python3 scripts/paper_fill_sim.py --report /tmp/audit21/report_prod.json \
    --intents /tmp/audit21/intents.jsonl
→ rc=0
→ execution_mode paper_only | order_authorized False
→ inputs: snapshots_loaded 1, invalid_snapshot_records 0, snapshot_symbols ["DOGE_USDT"]
→ summary: status_counts {"refused_invalid_snapshot": 1}
→ reason: "snapshot ask_levels is not a level list"
```

All three defects named in the twentieth pass reproduce exactly: the documented route
yields zero fills at `rc=0`, the coverage counters report a clean input while nothing was
usable, and the refusal is attributed to the snapshot at the `participation` stage instead
of naming `--journal` as the recorded-book replay route.

### N74 confirmed — the suite is structurally unable to see N73

`scripts/paper_fill_sim.py:136-153` `load_snapshots` counts a record invalid only when
`symbol` or `observed_at` is unusable. `tests/test_paper_fill_sim_cli.py:211`
`test_saved_research_report_is_accepted` builds its report from the local `_snapshot()`
helper (`tests/test_paper_fill_sim_cli.py:24-35`), which still carries
`bid_levels`/`ask_levels` and therefore asserts `filled == 1` against a shape the producer
never emits.

## 4. New finding

### N75 (P1) — a level-less record shadows a usable book and still counts as loaded

`load_snapshots` indexes every record that has a usable `symbol` and `observed_at`, with no
check that the record can actually price a fill. Because `select_snapshot`
(`scripts/paper_fill_sim.py:191`) takes the newest record at or before the decision time,
a level-less record that is **newer** than a complete one wins the selection and converts a
fillable run into a refusal. Two probes over the same two records, differing only in
ordering:

| Fixture order | `invalid_snapshot_records` | Outcome |
|---|---|---|
| usable `995.0`, level-less `996.0` (level-less is newer) | `0` | `refused_invalid_snapshot` — "snapshot ask_levels is not a level list" |
| level-less `995.0`, usable `996.0` (usable is newer) | `0` | `partial_fill` |

```
python3 scripts/paper_fill_sim.py --snapshots /tmp/audit21/snap_mixed.jsonl --intents ...
→ inputs: snapshots_loaded 2, invalid_snapshot_records 0
→ summary: status_counts {"refused_invalid_snapshot": 1}
```

Three consequences:

1. **A recorded fill opportunity is silently lost.** A usable book was present for the
   symbol and the intent was refused anyway.
2. **The counters cannot reveal it.** Both runs report `invalid_snapshot_records: 0` and
   the same `snapshots_loaded: 2`; the input block looks identical in a loss and a fill.
3. **The refusal is misattributed.** The named status points at the snapshot's shape, not
   at the indexing rule that admitted an unusable record.

This is a research-evidence defect, not a safety hole: `execution_mode="paper_only"` and
`order_authorized=false` hold in both probes, and the fail-closed direction is preserved
(the run refuses rather than inventing depth). N75 is the runtime consequence of the same
missing usability gate that N73/N74 describe, and it is already covered by Run 14
criterion (7); it is recorded separately because the twentieth pass described only the
counter and test blindness, not the shadowing loss.

## 5. Carried findings re-verified at head

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while the branch carries 23 prior `AUDIT_*.md` records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `grep -n "confirm-live\|I ACCEPT THE RISK" README.md` → lines 191, 222, 245, 281, 304 | **OPEN** |
| **Row 10** market regime is not wired into research | `grep -c regime bitpin/memecoin_research.py` → `0`; no `market_regime` importer outside its own module and tests | OPEN, deliberately deferred until out-of-sample evaluation exists |
| **N69** `--report` route is structurally dead | Restated as N73; confirmed at `rc=0` with zero fills | **OPEN** |
| **N64 (P3)** CI triggering process note | `467807d` ran 5 checks, `66ca848` ran 6; the difference is the `push.paths` allowlist | CARRIED, re-confirmed |
| **N65/N66 (P3)** `behind_by` / merge-base reporting | `git rev-parse --is-shallow-repository` → `true` | CARRIED |

`grep -rn "TODO\|FIXME\|NotImplementedError" bitpin/ scripts/` returns only the abstract
base-class raises in `bitpin/broker.py`, `bitpin/backtest.py`, and
`bitpin/strategies/trend.py`. No unfinished-implementation marker exists in the product
code.

## 6. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 14 (N73, N74, N75)**: make the recorded-snapshot input contract honest about book usability | (1) `load_snapshots` in `scripts/paper_fill_sim.py` gains a presence/shape gate: a record with usable `symbol` + `observed_at` but no usable level lists is **not** indexed for fills and **is** counted in `inputs.invalid_snapshot_records`. "Usable" means `bid_levels`/`ask_levels` are non-empty lists of 1-or-2-element lists. (2) Each such record appears in a new `inputs.snapshot_refusals` list carrying `line`, `symbol`, and a named status from a closed set (`refused_snapshot_missing_levels`, `refused_snapshot_malformed_levels`); no payload value is echoed. (3) When `--report` is the source, level-less candidate snapshots are additionally counted in `inputs.report_snapshots_without_levels`, and an intent whose selected symbol had only refused records returns the named status `refused_snapshot_without_levels` with a reason naming `--journal` as the recorded-book replay route; `execution_mode="paper_only"` and `order_authorized=false` are preserved. (4) `--snapshots` behaviour for records that do carry levels is unchanged: ordering, newest-at-or-before selection, and every existing fill assertion pass without modification except the one dishonest report test named in (5). (5) `tests/test_paper_fill_sim_cli.py::test_saved_research_report_is_accepted` is rebuilt from the producer's real stripped shape (excluding `recent_trades`, `bid_levels`, `ask_levels`, `candles_by_timeframe`) and asserts the honest outcome: exit 0, zero fills, the named refusal, and `report_snapshots_without_levels`. (6) A test proves a hand-made report that *does* carry levels still fills, so the gate is a usability check and not a new failure mode. (7) A test reproduces **N75**: a level-less record newer than a usable one for the same symbol is counted as invalid and the usable record still fills the intent; a second test proves one refused record cannot hide a usable one (closes N74). (8) `scripts/paper_fill_sim.py` docstring and `docs/PAPER_FILL_SIMULATION_FA.md` state that a saved research report carries no book by safety design, that `--report` therefore cannot produce a fill, and that `--journal` is the replay route; the producer's stripping rule in `bitpin/memecoin_research.py` is not touched. (9) No change to the validation contract in `bitpin/paper_fill_simulation.py`, no new dependency, no network, no credential, no workflow permission change. (10) Full suite green with zero failures; report the unique-ID count and the `sort -u` name count separately, per §2. |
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
  five-state classifier exists.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert off the default branch and read-only by design.

## 7. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that drift metrics are calibrated, that the cost model reflects real fills, or that any
  candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit21`. No Bitpin endpoint, news
  feed, or on-chain source was contacted; no live market claim is made.
- The `partial_fill` control reflects an assumed `queue_ahead_ratio` over a hand-written
  book, not real depth.
- The capability matrix still carries no weights, so an overall progress percentage is not
  calculable from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 8. Next task

Implement **Run 14** per §6 in one bounded commit: the recorded-snapshot usability gate,
the named `refused_snapshot_without_levels` route, the honest `--report` coverage counters,
the rebuilt report fixture derived from the producer's real stripped shape, the N75
shadowing test, and the docstring/documentation correction — with no change to the
producer's stripping rule, the simulator's validation contract, or any workflow permission.
