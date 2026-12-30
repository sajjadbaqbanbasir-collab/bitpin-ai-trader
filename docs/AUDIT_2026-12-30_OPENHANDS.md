# OpenHands read-only audit and prioritized plan — 2026-12-30

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch `feature/memecoin-intelligence-paper-first`. No source or test file was changed by
this pass; the only file added is this audit record. No exchange credential,
authenticated endpoint, live order path, deposit, withdrawal, transfer, or paid service
was used or contacted. Public, unauthenticated data paths were inspected only, and the
public API could not be reached from this sandbox at all (see N42).

This pass re-verifies the 2026-12-29 audit against HEAD `5b101bd`, records that the
previously red head is now green, and re-scopes the next capability. It does not mark any
product capability Done.

## 1. Verified invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `5b101bd8527634cc9d28eb8d54cd4cce126604ac` | — |
| PR #1 is open | `GET /pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=5b101bd…` = `git rev-parse HEAD` | PASS |
| PR #1 is not merged | `state=open`, `mergeable=true`, `mergeable_state=clean` | PASS |
| `main` untouched | `origin/main` = `fe41db420f1d95ffd14de9c38930e99591db5dd7`, identical to the GitHub branch tip; never checked out for writing | PASS |
| Working tree clean before audit | `git status --porcelain` empty | PASS |

## 2. Test and CI evidence

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests -v
Ran 3057 tests in 130.320s
OK (skipped=21)
```

`python -m unittest discover -s tests -t .` is **not** a valid invocation for this
repository because `tests/` has no `__init__.py`; it fails with
`ImportError: Start directory is not importable`. The `-s tests` form above is the one
that matches the workflow.

Counts: **3057 unique tests**; local executions 3057 (3036 passed, 21 skipped, 0 failed).
No skip is counted as a pass.

CI on HEAD `5b101bd` — every check is green, including both `unittest` jobs that were
red on `724aec3`, `d4305b0` and `ae039dd`:

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52565954958/job/162645153480 |
| `unittest (3.12)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52565954958/job/162645153767 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52565955007/job/162645153823 |
| `CodeQL` PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/162646247234 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52565954968/job/162645153919 |
| `Public market and RSS research` | **not triggered** for this head | see N44 |

CI matrix executions: 6114 (6072 passed, 42 skipped, 0 failed). The 3.11 job log itself
reports `Ran 3057 tests … OK (skipped=21)`, so local and CI counts agree exactly.

Skip census (21, unchanged from the 2026-12-29 audit):

| Count | Reason |
|---:|---|
| 8 | Linux root-only transaction integration |
| 6 | Legacy live confirmation behavior disabled in the paper-first branch |
| 3 | Live confirmation intentionally unavailable in the paper-first branch |
| 2 | Legacy live-order integration intentionally disabled in the paper-first branch |
| 1 | `research/` is not copied to the server (`deploy/lib.sh stage_code`) |
| 1 | Windows junction regression |

## 3. Capability status against the roadmap at `5b101bd`

| Roadmap section | State on `5b101bd` | Evidence |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | `bitpin/memecoin_market_data.py` exposes public `markets()`, `tickers()`, `orderbook()` only |
| B. Discovery ingestion | Partial | public REST/WS plus RSS-only news; still no free, auditable on-chain contract mapping |
| C. Token and market risk gate | Implemented, fail-closed by construction | default providers `None` → `contract_risk_unknown` |
| D. Market integrity | Implemented | `analyze_market_integrity` with explicit coverage labels |
| E. Opportunity scoring | Ranking only; no versioned weight set (N33 open) | `bitpin/candle_analysis.py:258` inline `weights = {"1m": 1, "5m": 2, "15m": 3}` |
| F. Research / backtest / paper | Pieces exist and are individually reachable; **still not connected end to end** (G3) | `paper_fill_simulation` reachable only from `scripts/paper_fill_sim.py`; the research snapshot records no book depth (N45) |
| G. Independent risk governor | Paper CLI `Runner` only, by design | `bitpin/paper_first.py` |
| H. Learning and governance | **Delta semantics fixed; capability still unreachable from any supported entrypoint** | `bitpin/forecast_governance.py`; see N43/N44 |

## 4. Findings of this pass

**N43 — Run 9a landed and the suite is green, but its documentation half is only
partly done.** Commit `5b101bd` adds the verdict gate to `compare_windows`
(`bitpin/forecast_governance.py:63-70`) and strengthens
`test_insufficient_earlier_window_refuses_comparison` to assert `unavailable` for all four
metrics. Local and CI runs are green, so the previous red head is resolved. However
Run 9a criterion 2 is only partly satisfied: `compare_windows`'s docstring still says only
that "metrics absent in either view remain unavailable", and
`docs/FORECAST_GOVERNANCE_FA.md` still says only that a delta is numeric when "both sides
have a valid value". Neither states the actual rule — a delta additionally requires
`verdict == descriptive_evidence_only` on **both** windows. The implementation is
stricter than the document, so this is a documentation-drift defect, not a safety escape,
but the contract a reviewer reads must match the code.

**N44 — The governance capability still has no production caller, and no research
workflow run was triggered on this head.** `grep -rn "compare_windows\|promotion_gate"
--include=*.py .` outside `tests/` matches only the defining module, and
`grep -n governance scripts/memecoin_research.py` returns nothing. `bitpin/forecast_governance.py`
is still absent from the `push.paths` filters of
`.github/workflows/memecoin-research-manual.yml`, and the run list for `5b101bd` contains
only `Python tests`, `CodeQL security analysis` and `Free security scans` — no
`Public market and RSS research`. This is the fourth instance of the "tested primitive
with no caller" pattern (after N19, N29, N37) and it is now the top unblocked gap.

**N45 — The planned research→paper bridge (Run 11 / G3) has a missing input, not just a
missing adapter.** `bitpin/research_snapshot.py` projects `screened_candidates` and
`shortlist` rows with screening, token-risk, integrity and technical fields only; no row
carries visible bid/ask levels or depth. `bitpin/paper_fill_simulation.py` requires a
recorded book snapshot (`_queue_view`, `simulate_staged_fill`) plus a paper intent. A
bridge therefore cannot be built from the current snapshot without inventing depth, which
the safety rules forbid. Either the snapshot schema gains a versioned, allowlisted book
capture (with `schema_version` bump and validator) or the bridge must consume a separate,
paired book recording. This re-scopes Run 11 and must be decided before any code is
written.

**N46 — The PR #1 description still carries a five-day-old validation block.** Its
"Latest validation — 2026-12-25" section cites PR HEAD `74a1909d01674c95c919a2331fe4f7a0a22b6a84`,
while the PR head is `5b101bd` and the PR now reports 798 commits and 151 changed files.
N41 is therefore worse than recorded, not merely one commit behind. The block must be
refreshed with observed values in a run that changes described behavior, never with
unobserved claims.

**N42 re-confirmed — this sandbox still cannot reach the public Bitpin API.**
`curl --max-time 20 https://api.bitpin.org/api/v1/mkt/markets/` returned HTTP status `000`
with exit code 28 (timeout). No live-data probe of `quote_volume_24h`, contract mapping or
ticker schema can be produced from here, so G4/G6/G7 remain blocked regardless of further
local runs.

## 5. Prioritized plan with acceptance criteria

Every run keeps `execution_mode="paper_only"`, `order_authorized=False`, imports no
broker, runner, wallet, notification, order or model module on the research path, adds
focused tests, runs the full suite, inspects the diff, and stops on a failed invariant.

#### Run 9b (P0, next) — Make governance reachable from the supported entrypoint

1. `--governance-journal PATH`, `--governance-earlier-at <epoch>`, `--governance-later-at <epoch>`
   on `scripts/memecoin_research.py`, mutually exclusive with `--journal`,
   `--evaluate-journal`, `--save` and `--execution-notional`, reusing the existing bounded
   public candle reads and `--evaluation-timeframe` / `--evaluation-candle-limit`.
2. The governance block is emitted in the report; a missing, unreadable or corrupt journal
   is an explicit refusal (`journal_unreadable` / `journal_corrupt`) with a non-zero exit
   code, never a zero-sample "pass".
3. Without the flags the payload stays byte-identical to current behaviour for equal input.
4. `compare_windows` docstring and `docs/FORECAST_GOVERNANCE_FA.md` state the rule
   explicitly: a delta requires `descriptive_evidence_only` on both windows; below-minimum
   windows are reported, never compared (closes N43).
5. Tests: CLI acceptance, refusal, mutual-exclusion, and a test proving governance output
   cannot alter `eligible_for_paper`, `order_authorized`, screening reasons or shortlist
   order.
6. `bitpin/forecast_governance.py` added to the research workflow `push.paths`, and a
   `Public market and RSS research` run confirmed on the new head (closes N44).
7. PR body refreshed with the observed head, test counts and check links (closes N46).

#### Run 10 (P1) — Versioned scoring-weight schema (N33)

Add a stable weight-set identifier to `technical_opportunity` output without changing any
computed value, with tests pinning byte-compatibility of `score`, `weighting`,
`weighted_trend_total` and `trend_components`, and documentation that the identifier is
provenance, not calibration.

#### Run 11 (P1, larger, needs a design decision first) — Bridge research output to the paper-only fill simulation (G3)

Resolve N45 first: either a `schema_version`-bumped, allowlisted book capture inside the
research snapshot, or a separate paired book recording. Then feed a recorded snapshot
shortlist into `bitpin/paper_fill_simulation.py` through a deterministic offline input
file, keeping the existing refusals (live intent, unknown field, future data, stale
snapshot) and proving no order endpoint or `LiveBroker` is reachable.

#### Run 12 (P2, optional) — Operator-installed snapshot producer unit

`deploy/` unit and timer for `scripts/memecoin_research.py --save`, documented as inert
until the owner installs it. Unit files alone are not a deployment (N29).

#### Blocked — unchanged, not schedulable by an agent

- **G4/G6/G7:** no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost; N42 re-confirms this sandbox cannot observe
  the API at all. `unknown` stays fail-closed; `base_volume`, candle volume and
  `volume × close` must not be promoted into `quote_volume_24h`.
- **G10:** the historical 40-item list must come from owner records.
- **Scheduling (N24):** the 12-hour cadence needs an owner-authorized automation or a
  default-branch workflow. `autonomous-development-supervisor.yml` already runs every 12
  hours but is read-only and is not the coding agent; the `schedule:` entries on this
  branch are inert.

## 6. Non-claims

- This pass changed documentation only; no capability moves to Done and Run 9b is not
  started.
- A green suite of 3057 tests shows that the tested code paths behave as their tests
  assert. It does not show that any candidate is paper-eligible, that the baseline
  forecast is accurate, that simulated fills are realistic, or that research ranking has
  predictive value.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer or paid service was used or contacted. Public read-only data only; the
  repository is public, so no GitHub Actions minutes were purchased.
