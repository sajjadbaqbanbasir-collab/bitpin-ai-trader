# OpenHands read-only audit — 2026-12-31 (twenty-second pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `21c30d40014e36d10142843aa2d3877edc862295` ("feat(research): evaluate the
market regime classifier out of sample (Run 15)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented. No request was made to Bitpin, an
exchange, a news feed, or any paid service; no credential, authenticated endpoint, order
path, deposit, withdrawal, or transfer was used. Every probe below ran offline against
hand-written `/tmp/audit22` fixtures.

This pass audits `21c30d4`, which the twenty-first pass never saw: that pass audited
`467807d` and recorded Run 14 as its next task. Run 14 landed in `e02ddb5` and Run 15 in
`21c30d4`, so **the inherited P1 plan is already implemented** and this pass verifies it
independently instead of repeating it. One new runtime finding (**N76**) is reported for
the drop paths Run 14 did not cover.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=21c30d40…` = local `git rev-parse HEAD` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /commits/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/21c30d40…/check-runs` → 5 of 5 `success` | PASS |

CI at the audit head (5 checks, all `completed`/`success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52946041729/job/163923754294 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52946041729/job/163923753801 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52946041781/job/163923753574 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52946041713/job/163923752839 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163924560457 |

Five checks, not six: `21c30d4` touches no path in the
`memecoin-research-manual.yml` allowlist, so that workflow did not trigger. This is the
carried N64 trigger-scope difference, not a regression.

## 2. Baseline re-measured in this session

```
python3 --version
→ Python 3.13.15

python3 -m unittest discover -s tests -v
→ Ran 3225 tests in 132.439s
→ OK (skipped=21)
```

Counting, measured with the loader rather than inferred:

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3225
→ total executions    : 3225
→ distinct bare names : 3211
→ names reused >1     : 14
→ test modules        : 134
```

- **Unique test IDs (module + class + method): 3225.** Equals the runner's `Ran 3225`.
- **Total executions: 3225.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3211**, because 14 names are reused across different
  `TestCase` classes. The 3211 figure is the unique-name count, not the unique test count.
- **Outcome: 3204 passed, 21 skipped, 0 failed, 0 errors** (3204 = 3225 − 21).
- Delta against the twenty-first pass (`467807d`, 3188): **+37**. Run 14 added
  `tests/test_paper_fill_sim_cli.py` cases and Run 15 added
  `tests/test_market_regime_evaluation.py` + `tests/test_market_regime_eval_cli.py`.

The 21 skips are the two established families, not new gaps: 11 `Live confirmation is
intentionally unavailable in this paper-first branch` / `Legacy live-order integration is
intentionally disabled in this paper-first branch`, and 10 `Linux root-only transaction
integration`.

Repository size at head: 90 modules matching `bitpin/*.py`, 8 strategy modules, 134 files
matching `tests/*.py`, 26 scripts, 5 workflows in `.github/workflows/`, 78 markdown files
in `docs/` including 24 audit records.

## 3. Inherited Run 14 plan verified independently at runtime

The twenty-first pass left Run 14 (N73, N74, N75) as its next task. `git compare`
`467807d...21c30d4` → `ahead_by 3`, `behind_by 0`, and the three commits are
`c1727d5` (audit record), `e02ddb5` (Run 14), `21c30d4` (Run 15). Run 14 is therefore
already on the branch. Rather than trust its tests, each defect was re-probed from
hand-written fixtures:

| Probe | Fixture | Observed at `21c30d4` |
|---|---|---|
| N73 — `--report` cannot fill and now says so | report shaped exactly as the producer emits it (book stripped) | `invalid_snapshot_records: 1`, `snapshot_refusals: 1`, `report_snapshots_without_levels: 1`, `status_counts {"refused_snapshot_without_levels": 1}`, reason names `--journal`, `rc=0`, `order_authorized False` |
| N75 — a level-less newer record must not shadow a usable one | usable `995.0` + level-less `996.0` | `filled: 1`, `invalid_snapshot_records: 1` — the usable book fills |
| N75 control — same two records, reversed | level-less `995.0` + usable `996.0` | `filled: 1`, `invalid_snapshot_records: 1` — identical outcome |
| Malformed book is named, never indexed | `ask_levels [["100"]]` | `refused_snapshot_without_levels`, `invalid_snapshot_records: 1`, `snapshot_refusals[0].status = refused_snapshot_malformed_levels` |

All three inherited findings are **closed at `21c30d4`**, and the fix preserves the
fail-closed direction: the simulator still refuses rather than inventing depth, and every
probe keeps `execution_mode="paper_only"` with `order_authorized=false`. The producer's
stripping rule in `bitpin/memecoin_research.py:445-449` was left untouched, as Run 14
criterion (8) required.

Run 15 (market regime out-of-sample evaluation) was spot-checked for scope, not re-audited:
`bitpin/market_regime_evaluation.py` imports only `math`, `statistics`, `typing` and
`bitpin.market_regime`; `scripts/market_regime_eval.py` imports only the standard library
plus that module. No network, credential, or order-path import exists in either file.

```
python3 -m unittest tests.test_market_regime_evaluation tests.test_market_regime_eval_cli \
    tests.test_paper_fill_sim_cli tests.test_paper_fill_simulation tests.test_research_isolation
→ Ran 100 tests in 0.343s
→ OK
```

## 4. New finding

### N76 (P1) — records dropped for identity reasons are counted but never named, so the refusal is misattributed

`load_snapshots` (`scripts/paper_fill_sim.py:185-220`) has three drop paths. Only one of
them records a named refusal:

| Drop path | Code | Counted in `invalid_records` | Named in `refusals` |
|---|---|---|---|
| record is not a mapping | `scripts/paper_fill_sim.py:199-201` | yes | **no** |
| `symbol` is not a non-empty string | `scripts/paper_fill_sim.py:204-206` | yes | **no** |
| `observed_at` is unusable | `scripts/paper_fill_sim.py:204-206` | yes | **no** |
| book is missing/malformed | `scripts/paper_fill_sim.py:207-214` | yes | yes |

This contradicts two written contracts:

- the function's own docstring — "Every record that is read but not indexed is counted in
  ``invalid_records`` and named in ``refusals``" (`scripts/paper_fill_sim.py:190-193`);
- `docs/PAPER_FILL_SIMULATION_FA.md:214-219`, which states that a record read but not
  indexed appears in `inputs.snapshot_refusals` with `line`, `symbol`, and a named status
  from the closed set.

Probe over five records, one per outcome:

```
python3 -c "from scripts.paper_fill_sim import load_snapshots; ..."
→ loaded            : 5
→ invalid_records   : 4
→ indexed symbols   : ['DOGE_USDT']
→ named refusals    : 1   (only the level-less BONK_USDT record)
```

Three consequences, the same defect class as N73 but on the paths Run 14 did not cover:

1. **A recorded snapshot is reported as never recorded.** With one `PEPE_USDT` record whose
   `observed_at` is unusable, the intent for `PEPE_USDT` returns
   `refused_no_recorded_snapshot` — "no recorded snapshot exists at or before the decision
   time" — although a record for that symbol was present in the file:
   ```
   python3 scripts/paper_fill_sim.py --snapshots /tmp/audit22/snap_badtime.jsonl \
       --intents /tmp/audit22/intents_pepe.jsonl --format text
   → Snapshots loaded: 1 (unusable records skipped: 1)
   → Snapshot refusals: 0 (named in inputs.snapshot_refusals)
   → Refusal counts: refused_no_recorded_snapshot=1
   ```
   `docs/PAPER_FILL_SIMULATION_FA.md:227` explicitly promises this case is *not* confused
   with `refused_no_recorded_snapshot`; today only the book path honours that promise.
2. **The total and the attribution disagree.** `invalid_snapshot_records` and
   `len(snapshot_refusals)` are the same number on the `--journal` route by construction —
   `bitpin/journal_staged_fill.py:555-583` appends a refusal for *every* non-adapted record,
   so `invalid_records == len(refusals)` always. The `--snapshots`/`--report` route breaks
   that invariant, so an operator cannot tell a partial loss from a clean input by reading
   the counters.
3. **The lost record is unattributable.** An operator holding a 4-vs-1 gap has no `line`,
   no symbol, and no reason, and so cannot repair the recording that produced it.

This is a research-evidence defect, not a safety hole: every probe keeps
`execution_mode="paper_only"` and `order_authorized=false`, and the fail-closed direction is
preserved (the run refuses rather than pricing a fill from an unusable record). It is
reported because the same honesty standard Run 14 applied to the book path has not yet been
applied to the identity paths.

## 5. Carried findings re-verified at head

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while the branch carries 24 prior `AUDIT_*.md` records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `grep -n "confirm-live\|I ACCEPT THE RISK" README.md` → lines 191, 222, 245, 281, 304 | **OPEN** |
| **Row 10** market regime is implemented and evaluated but not wired into research | `grep -c regime bitpin/memecoin_research.py` → `0`; no `market_regime` importer outside its own module, CLI, and tests. The matrix now records the classifier and its out-of-sample evaluation as implemented; wiring remains an owner decision | OPEN, deliberately deferred |
| **N64 (P3)** CI triggering process note | `21c30d4` ran 5 checks, `467807d` ran 5; the sixth appears only when the research workflow's `push.paths` allowlist matches | CARRIED, re-confirmed |
| **N65/N66 (P3)** `behind_by` / merge-base reporting | `git rev-parse --is-shallow-repository` → `true`; this pass used `GET /compare/467807d...21c30d4` → `behind_by 0` | CARRIED |

`grep -rn "TODO\|FIXME\|NotImplementedError" bitpin/ scripts/` returns only the abstract
base-class raises in `bitpin/broker.py`, `bitpin/backtest.py`, and
`bitpin/strategies/trend.py`. No unfinished-implementation marker exists in the product
code.

## 6. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 16 (N76)**: make the recorded-snapshot input contract name every dropped record, not only the ones with a bad book | (1) `load_snapshots` in `scripts/paper_fill_sim.py` appends exactly one `refusals` entry for **every** record it reads but does not index, so the invariant `invalid_records == len(refusals)` holds on the `--snapshots` and `--report` routes exactly as it already holds on the `--journal` route. (2) The closed status set grows to five members — `refused_snapshot_missing_levels`, `refused_snapshot_malformed_levels`, plus `refused_snapshot_not_a_mapping`, `refused_snapshot_unusable_symbol`, `refused_snapshot_unusable_observed_at` — and each entry carries `line` (1-based JSONL line or report list index) and `status`. (3) `symbol` is echoed only when it is already a usable non-empty string; otherwise the entry carries `symbol: None`, so no unvalidated payload value is echoed. No other payload value is echoed. (4) An intent whose symbol has records dropped only for identity reasons returns a new named status `refused_snapshot_unusable_record` whose reason says a record existed for the symbol but could not be used, keeping `refused_no_recorded_snapshot` reserved for symbols with no record at all; `refused_snapshot_without_levels` keeps its current meaning and its `--journal` hint. `summary` gains `no_usable_record` alongside `no_usable_book`, and both stay separated from `no_recorded_snapshot`. (5) `execution_mode="paper_only"` and `order_authorized=false` hold in every new refusal path, and no level is invented. (6) Behaviour for records that *are* indexed is unchanged: ordering, newest-at-or-before selection, every existing fill assertion, and `report_snapshots_without_levels` semantics pass without modification. (7) Tests: one test asserts the `invalid_records == len(refusals)` invariant across a mixed fixture covering all five statuses; one per new status; one reproduces N76 end to end (a bad-timestamp record for the intent's symbol yields `refused_snapshot_unusable_record`, **not** `refused_no_recorded_snapshot`); one proves a bad-symbol record does not echo its value; one asserts the `--journal` route still satisfies the same invariant, so the two routes cannot drift again. (8) `scripts/paper_fill_sim.py` docstring and `docs/PAPER_FILL_SIMULATION_FA.md` state the five-member closed set and the `invalid_records == len(refusals)` invariant; the producer's stripping rule in `bitpin/memecoin_research.py` is not touched. (9) No change to the validation contract in `bitpin/paper_fill_simulation.py` or `bitpin/journal_staged_fill.py`, no new dependency, no network, no credential, no workflow permission change. (10) Full suite green with zero failures; report the unique-ID count and the `set`-based name count separately, per §2. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Records that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow itself stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only; no workflow permission change. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path itself. |
| P3 | **N64/N65/N66**: correct the audit trail's reporting notes | Cite the compare API, explain `behind_by` through the paired add/revert commits, and state the two test-count definitions separately per §2. No code or workflow change. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. Paper eligibility therefore stays
  unreachable by construction, which is the correct fail-closed behaviour.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): both are owner policy
  decisions. An agent must not invent a daily-loss cap or a drawdown cap.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: the classifier and its out-of-sample evaluation now
  exist; wiring it into scoring remains an owner decision after review of the evaluation.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert off the default branch and read-only by design.

## 7. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that drift metrics are calibrated, that the cost model reflects real fills, or that any
  candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit22`. No Bitpin endpoint, news
  feed, or on-chain source was contacted; no live market claim is made.
- The `filled` outcomes above reflect an assumed `queue_ahead_ratio` over a hand-written
  book, not real depth.
- Run 15 was checked for scope and imports only; this pass makes no claim about the
  statistical validity of its out-of-sample result.
- The capability matrix still carries no weights, so an overall progress percentage is not
  calculable from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 8. Next task

Implement **Run 16** per §6 in one bounded commit: name every dropped record in
`inputs.snapshot_refusals`, extend the closed status set to five members, add the
`refused_snapshot_unusable_record` intent-level route with `summary.no_usable_record`, and
enforce the `invalid_records == len(refusals)` invariant across both the `--snapshots` and
`--journal` routes — with no change to the producer's stripping rule, the simulator's
validation contract, or any workflow permission.
