# OpenHands read-only audit and prioritized plan — 2026-12-30 (second pass)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch `feature/memecoin-intelligence-paper-first`, at PR #1 head
`a3fac58a3d8912cc144912749164a7fea0b9499a`. No source or test file was changed by this
pass; the only file added is this audit record. No exchange credential, authenticated
endpoint, live order path, deposit, withdrawal, transfer, or paid service was used or
contacted. Public unauthenticated endpoints were probed and are unreachable from this
sandbox (see N42 re-confirmation).

This pass re-verifies the 2026-12-30 audit against the head that came after it, checks
the prior findings independently instead of trusting the record, and adds three findings
that were not in the earlier record. It does not mark any product capability Done.

## 1. Verified safety invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `a3fac58a3d8912cc144912749164a7fea0b9499a` | — |
| Remote feature branch tip equals local HEAD | `git ls-remote origin refs/heads/feature/memecoin-intelligence-paper-first` → `a3fac58…` | PASS |
| PR #1 is open | `GET /repos/.../pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 is not merged | `merged=false` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=a3fac58…` = `git rev-parse HEAD` | PASS |
| `main` untouched | `git ls-remote origin refs/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7`, equal to local `main`; never checked out for writing | PASS |
| Working tree clean before audit | `git status --porcelain` → empty | PASS |
| Live order lock present | `bitpin/api.py:65` `LIVE_ORDER_EXECUTION_ENABLED = False`; order POST/DELETE rejected at `api.py:575` and `api.py:753-774` | PASS |
| Live CLI entrypoints disabled | `scripts/run_bot.py:970` `cmd_live` and `scripts/run_bot.py:1068` `cmd_confirm_live` call `die(...)` on their first line | PASS |
| Research modules import no execution/wallet/alerting module | `tests/test_research_isolation.py` AST allowlist and subprocess test, 15 modules incl. `forecast_governance` and `research_snapshot` | PASS |

PR #1 metadata observed: `mergeable=true`, `mergeable_state=clean`, 799 commits,
152 changed files, +26485/−106.

## 2. Test evidence

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests -v
Ran 3057 tests in 133.050s
OK (skipped=21)
```

- 3057 unique tests, 3057 local executions: 3036 passed, 21 skipped, 0 failed, 0 errors.
- No skip is counted as a pass.

CI on the same head `a3fac58` — all five checks green:

| Check | Result | Log / URL |
|---|---|---|
| `unittest (3.11)` | success, `Ran 3057 tests … OK (skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52644162547/job/162913078154 |
| `unittest (3.12)` | success, `Ran 3057 tests … OK (skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52644162547/job/162913078713 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52644162485/job/162913078112 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52644162481/job/162913077851 |
| `CodeQL` PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/162913907686 |

CI matrix: 6114 executions (2 × 3057), 6072 passed, 42 skipped, 0 failed. The counts in
both job logs agree with the local run exactly.

Skip census (21, unchanged):

| Count | Reason |
|---:|---|
| 8 | Linux root-only transaction integration |
| 6 | Legacy live confirmation behavior is disabled in this paper-first branch |
| 3 | Live confirmation is intentionally unavailable in this paper-first branch |
| 2 | Legacy live-order integration intentionally disabled in this paper-first branch |
| 1 | `research/` is not copied to the server (`deploy/lib.sh stage_code`) |
| 1 | Windows junction regression |

`python -m unittest discover -s tests -t .` remains invalid for this repository
(`tests/` has no `__init__.py`); the `-s tests` form matches both workflows.

## 3. Capability status against the roadmap

| Roadmap section | State at `a3fac58` | Evidence inspected |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | `bitpin/memecoin_market_data.py` calls only `markets()`, `tickers()`, `orderbook()`, `public_candles()`; `_PublicMarketClient` refuses credentialed clients (tested) |
| B. Discovery ingestion | Partial | public REST/WS trade sampling + RSS-only news; no free auditable asset→network→contract mapping, so token risk stays `unknown` |
| C. Token and market risk gate | Implemented, fail-closed by construction | default providers are `None` → `contract_risk_unknown`; no path to paper eligibility without `no_flags_detected` |
| D. Market integrity | Implemented | `bitpin/market_integrity.py`, freshness and coverage labels, no verdict claims |
| E. Opportunity scoring | Ranking only; weights still unversioned (N33) | `bitpin/candle_analysis.py:258` inline `weights = {"1m": 1, "5m": 2, "15m": 3}` |
| F. Research / backtest / paper | Pieces exist and are individually reachable; not connected end to end (G3, refined by N48) | `scripts/paper_fill_sim.py` needs `bid_levels`/`ask_levels`; the research report deliberately strips them (`bitpin/memecoin_research.py:443-447`), and `bitpin/research_snapshot.py` v1 has no book section |
| G. Independent risk governor | Paper CLI `Runner` only, by design | `bitpin/paper_first.py` validates the concrete `Runner` + `PaperBroker` and both paper modes before every cycle |
| H. Learning and governance | Delta semantics fixed and tested; still unreachable from any supported entrypoint | `bitpin/forecast_governance.py`; no caller outside `tests/`; absent from the research workflow `push.paths` |

## 4. Findings of this pass

**N43 re-confirmed — governance documents understate the actual delta rule.**
`bitpin/forecast_governance.py:44-51` requires
`verdict == descriptive_evidence_only` on both windows before any delta becomes numeric
(`enough` guard at lines 61-62, applied at line 69). The docstring says only that "metrics absent in either
view remain unavailable", and `docs/FORECAST_GOVERNANCE_FA.md` says only that a delta is
numeric when "both sides have a valid value". The implementation is stricter than the
written contract, so this is documentation drift, not a safety escape — but a reviewer
reading either document would mis-state the rule.

**N44 re-confirmed — no production caller, and the research workflow still cannot be
triggered by a governance change.** `grep -rn "compare_windows\|promotion_gate"
--include=*.py .` matches only the defining module outside `tests/`. `grep -n
"forecast_governance" .github/workflows/memecoin-research-manual.yml` returns nothing,
and the `a3fac58` run list contains only `Python tests`, `CodeQL security analysis` and
`Free security scans` — no `Public market and RSS research`. This is the fourth
"tested primitive with no caller" instance after N19, N29 and N37, and it remains the top
unblocked product gap.

**N45 refined — the bridge has no recorded depth anywhere, not only in the saved
snapshot.** The earlier record said `bitpin/research_snapshot.py` projects no book rows.
That is true, and it is worse than recorded: the research report itself drops depth before
printing. `bitpin/memecoin_research.py:443-447` builds `public_snapshot` excluding
`recent_trades`, `bid_levels`, `ask_levels` and `candles_by_timeframe`, then stores it at
`candidates[].snapshot`. `scripts/paper_fill_sim.py:80-94` extracts exactly that
`candidates[].snapshot`, and `bitpin/paper_fill_simulation.py:277-305` refuses any record
whose `ask_levels`/`bid_levels` are not level lists. Therefore no artifact produced by
any current entrypoint can feed the paper fill simulation, and the bridge cannot be built
by inventing depth. Run 11 needs a versioned, allowlisted book capture (new opt-in flag
and schema) or a separate paired book recording. This is a design decision, not a coding
task that can start safely today.

**N46 worsened — the PR #1 validation block is now two heads and one day stale.** The
"Latest validation — 2026-12-25" section cites PR HEAD
`74a1909d01674c95c919a2331fe4f7a0a22b6a84`, while the observed PR head is `a3fac58` with
799 commits and 152 changed files. It must be refreshed with observed values in a run
that actually changes described behavior, never with unobserved claims.

**N47 (new) — the user-facing runbooks describe a live workflow this branch disables.**
`README.md:188,219,278,301` and `README_FA.md:167,198,235` instruct the operator to run
`confirm-live` and to start live trading, and `README_FA.md:23` states the software trades
with real money. On this branch `cmd_confirm_live` (`scripts/run_bot.py:1068`) and
`cmd_live` (`scripts/run_bot.py:970`) exit immediately with `die(...)`, and
`LIVE_ORDER_EXECUTION_ENABLED` is `False`. The upstream README is accurate for `main` and
false for this branch. This is a documentation-safety defect (an operator following the
runbook hits a disabled command with no explanation of the branch boundary), not a live
execution escape.

**N48 (new) — governance evidence still has no panel-readable projection.** Even with a
CLI caller, `bitpin/research_snapshot.py` (v1, `SCHEMA_VERSION = 1`) has no governance or
drift section, and `grep -n "governance\|drift" bitpin/research_snapshot.py
bitpin/panel_research.py` returns nothing. Section H evidence would exist only in console
output, so the read-only panel cannot show whether calibration drift is descriptive or
insufficient. A versioned snapshot addition is the natural follow-up, after the CLI caller
exists.

**N49 (new) — Section H has no rollback or post-mortem record.** The roadmap requires a
model/strategy version rollback and a recorded post-mortem. `grep -rn
"post_mortem\|postmortem\|rollback" --include=*.py bitpin scripts` finds only unrelated
hits (proxy rollback, chain reorg rollback, capital journal backup rollback). There is no
strategy/model version registry and no post-mortem artifact anywhere. This is an
unstarted capability, not a regression.

**N42 re-confirmed — this sandbox still cannot reach the public Bitpin API.**
`curl --max-time 20 -w '%{http_code}' https://api.bitpin.org/api/v1/mkt/markets/`
returned `status=000` with exit code 28 (timeout). No live probe of
`quote_volume_24h`, contract mapping or ticker schema can be produced from here, so
G4/G6/G7 remain blocked regardless of further local runs.

## 5. Prioritized plan with acceptance criteria

Every implementation run keeps `execution_mode="paper_only"` and
`order_authorized=False`, imports no broker, runner, wallet, notification, order or model
module on the research path, adds focused tests, runs the full suite, inspects the diff,
and stops on a failed invariant.

#### Run 9b (P0, next) — Make governance reachable from the supported entrypoint

1. Add `--governance-journal PATH`, `--governance-earlier-at <epoch>` and
   `--governance-later-at <epoch>` to `scripts/memecoin_research.py`. All three are
   required together and mutually exclusive with `--journal`, `--evaluate-journal`,
   `--save` and `--execution-notional`. Reuse `--evaluation-timeframe`,
   `--evaluation-candle-limit`, `--evaluation-max-symbols` and
   `--min-evaluation-sample`, and the same bounded per-symbol public candle reads.
2. Emit a `governance` block in the report. A missing, unreadable, or corrupt journal is
   an explicit refusal (`journal_unreadable` / `journal_corrupt`) with the existing
   unreadable-journal exit code `4`; never a zero-sample "pass". The block carries
   `execution_mode="paper_only"`, `order_authorized=false`, and the module's
   `meaning` string.
3. Without the new flags the payload stays byte-identical to current behaviour for equal
   input (compare a serialized run before/after on fixed fixtures).
4. Update the `compare_windows` docstring and `docs/FORECAST_GOVERNANCE_FA.md` to state
   the rule explicitly: a delta additionally requires
   `descriptive_evidence_only` on both windows; below-minimum windows are reported,
   never compared (closes N43).
5. Tests: CLI acceptance (compared and `insufficient_sample`), unreadable-journal
   refusal, corrupt-journal refusal, one mutual-exclusion case per conflicting option, and
   a test proving the governance block cannot alter `eligible_for_paper`,
   `order_authorized`, screening reasons or shortlist order.
6. Add `bitpin/forecast_governance.py` to the `push.paths` of
   `.github/workflows/memecoin-research-manual.yml` and confirm a
   `Public market and RSS research` run on the new head (closes N44).
7. Refresh the PR #1 validation block with the observed head, counts and check links
   (closes N46).

#### Run 10 (P1) — Versioned scoring-weight schema (N33)

Add a stable weight-set identifier to `technical_opportunity` output without changing any
computed value. Tests pin byte-compatibility of `score`, `weighting`,
`weighted_trend_total` and `trend_components`, and documentation states that the
identifier is provenance, not calibration.

#### Run 11 (P1, design decision required first) — Bridge research output to the
paper-only fill simulation (G3)

Decide between (a) a `schema_version`-bumped, allowlisted book capture written by an
opt-in flag, or (b) a separate paired book recording. Then feed a recorded shortlist plus
explicit paper intents into `bitpin/paper_fill_simulation.py` through deterministic
offline files, keeping the existing refusals (live intent, unknown field, future data,
stale snapshot, missing levels) and proving no order endpoint or `LiveBroker` is
reachable.

#### Run 12 (P2) — Panel-readable governance projection (N48)

After Run 9b exists, add a versioned, allowlisted governance/drift section to the
research snapshot and a read-only panel row that shows status, verdict per window and
sample counts, with fail-closed handling of missing or stale sections. No order or
activation control.

#### Run 13 (P2) — Operator runbook truth pass (N47)

Add a short branch-scope note to `README.md` and `README_FA.md` that states live
entrypoints are disabled on this branch, so an operator is not sent to a `confirm-live`
command that intentionally exits. Documentation only; no behavior change.

#### Blocked — not schedulable by an agent

- **G4/G6/G7:** no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost; N42 re-confirms this sandbox cannot
  observe the API at all. `unknown` stays fail-closed; `base_volume`, candle volume and
  `volume × close` must not be promoted into `quote_volume_24h`.
- **G10:** the historical 40-item list must come from owner records; it stays
  "recovery required" rather than invented.
- **N49 rollback/post-mortem:** needs an owner-defined strategy/model version namespace
  and retention policy before code can be written without inventing semantics.
- **Scheduling (N24):** the 12-hour coding cadence needs an owner-authorized automation or
  a default-branch workflow. `autonomous-development-supervisor.yml` runs every 12 hours
  but is read-only and is not the coding agent; the `schedule:` entries on this branch
  are inert.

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
