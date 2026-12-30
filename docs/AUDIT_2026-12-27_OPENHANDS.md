# OpenHands read-only audit and prioritized plan — 2026-12-27

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch. No source file was changed by this audit; no exchange credential, authenticated
endpoint, live order path, or paid service was used or contacted.

## 1. Verified invariants (checked before the audit)

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is the permitted branch | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD SHA | `31c0aa979d79aac09ce79984f7e941a5349b3171` | — |
| PR #1 is open | `GET /repos/.../pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=31c0aa9...` = branch HEAD | PASS |
| Working tree clean before audit | `git status --porcelain` empty | PASS |
| No obvious live secret in tree | placeholder-only matches such as `sk-TESTKEY...` in `tests/` | PASS |
| Live CLI disabled in this build | `scripts/run_bot.py::cmd_live` starts with `die("Live execution is disabled in this paper-only build...")` | PASS |

`main` was never checked out, modified, or pushed to. PR #1 remained open and Draft; it
was not merged, retargeted, or marked ready.

## 2. Test evidence

Local run (this sandbox, Python 3.13.15):

```
python -m unittest discover -s tests -v
Ran 2824 tests in 129.182s
OK (skipped=21)
```

CI on the same HEAD (`31c0aa9`), from the workflow job logs:

| Workflow | Result | Tests | Link |
|---|---|---|---|
| Python tests (3.12) | success | `Ran 2824 tests in 64.318s`, `OK (skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52162974272 |
| Python tests (3.11) | success | `Ran 2824 tests in 76.824s`, `OK (skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52162974272 |
| CodeQL security analysis | success | — | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52162974271 |
| Free security scans | success | — | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52162974286 |

Counting: 2824 unique tests; 5648 total executions across the two CI interpreter runs
(2822 passed + 21 skipped per run). 21 skips are explicit: 10 legacy live-confirmation/live-order
paths disabled by this paper-first build, 8 Linux root-only transaction tests, 1 Windows-only
junction test, 1 server-staging-only test, 1 live-confirmation test. No skip is counted as a pass.

These results prove the existing suite is green. They do not prove product completeness,
fill realism, profitability, or end-to-end readiness of any capability.

## 3. Implemented surface (verified by inspection)

- Market data: `bitpin/memecoin_market_data.py` (`BitpinReadOnlyMarketData`) uses only public
  `markets()`, `tickers()`, `orderbook()`, optional `matches()`, and `candles()`; it builds
  `observed_at`/`fetched_at`, spread in bps, bid/ask depth, bounded book levels, six candle
  timeframes, and merges REST/WebSocket/rest-poll trade samples with deduplication.
- Screening: `bitpin/memecoin_policy.py` (`ScreeningConfig`, `screen_candidate`) validates
  Decimal ranges, symbol membership in the live Bitpin catalogue, staleness, spread, volume,
  depth, and contract-risk status.
- Research cycle: `bitpin/memecoin_research.py` (`MemecoinResearchCycle`) composes screening,
  RSS-only news risk, token-risk gate, multi-timeframe technical analysis, market integrity,
  research ranking, coverage accounting (catalogue / scanned / unscanned / per-quote snapshot
  success), and a `paper_candidate_shortlist` that requires independent paper eligibility.
- Supporting research modules already present and tested: `news_risk.py`, `token_risk.py`,
  `contract_evidence.py`, `market_integrity.py`, `candle_analysis.py`, `flow_*`, `whale_*`,
  `defi_*`, `market_regime.py`, `evidence_*`, `strategy_*`, `portfolio_replay.py`.
- Paper safety: `bitpin/paper_first.py` (`validate_paper_runner`, `guard_paper_runner`,
  `run_paper_cycle`) re-checks concrete `Runner` + `PaperBroker` + both `mode == "paper"` at the
  cycle boundary; `cmd_live` is disabled; `api.py` keeps a bounded allow-list with no
  withdraw/deposit/transfer route.

## 4. Unfinished capabilities found by this audit

| # | Gap | Evidence | Impact |
|---|---|---|---|
| G1 | No execution-feasibility / round-trip cost model for research candidates | Book levels and spread exist in the adapter, but no module converts them into "can a given notional actually fill, and at what cost"; `execution_backtest.py` operates only on OHLCV panels | Roadmap §E requires an independent *Bitpin executability* score; matrix rows 20/22 are unaudited in practice |
| G2 | No forecast→outcome journal or calibration loop | `memecoin_research` ranks candidates but stores no prediction, and nothing evaluates a rank at a later horizon; `evidence_statistics.py` scores external rows, not research forecasts | Roadmap §H "record the prediction at issuance, evaluate at a predefined horizon" is unimplemented; rows 12/27 stay unaudited |
| G3 | Research cycle is not connected to any paper/fill simulation | `docs/MEMECOIN_RESEARCH_CYCLE_FA.md` states the cycle does not run `PaperBroker` and that a staged order simulator is a separate prerequisite | Roadmap §F and rows 21/22/39 cannot be accepted |
| G4 | Paper eligibility is unreachable by construction in real runs | `apply_rss_only_news_risk` always adds `rss_only_requires_manual_review` for non-veto news; `_apply_token_risk_gate` needs `no_flags_detected` + `evidence_valid is True`; `quote_volume_24h` is `unknown` for every live ticker | Correct fail-closed behaviour, but there is no evidence-producing path, so the research layer cannot improve on evidence |
| G5 | Memecoin research is absent from the panel/dashboard | `grep -rn memecoin bitpin/panel_*.py` returns nothing while the research CLI emits rich JSON | Rows 29/31 have no research/opportunity view |
| G6 | Contract-risk evidence source does not exist under zero-cost constraints | `docs/BITPIN_PUBLIC_DATA_SCHEMA_AUDIT_FA.md`: asset→network→contract mapping needs the authenticated `/api/v2/wlt/networks/` endpoint | Genuine blocker; `unknown` must stay fail-closed. Not schedulable by an agent |
| G7 | 24h quote turnover schema unproven | Same audit: live tickers carry no `base_volume`/`quote_volume`; candle `volume` unit unverified | Genuine blocker; must not be estimated into the required field |
| G8 | No recorded, durable research history | The research CLI prints JSON to stdout and CI uploads a 7-day artifact; nothing accumulates | G2 and any drift analysis are impossible without persistence |

## 5. Prioritized plan (one bounded capability per run)

Each item must keep `execution_mode=paper_only` / `order_authorized=false`, must not weaken any
existing gate, must not import `Broker`/`LiveBroker`/order paths, and must add focused tests plus
a full-suite run before commit.

### P0 — Run 2: Order-book execution feasibility and round-trip cost (`G1`)

New pure, deterministic module (working name `bitpin/execution_feasibility.py`) that consumes an
already-collected snapshot and a target notional, and returns a tiered feasibility result.

Acceptance criteria:

1. Walks ask levels for a simulated taker buy and bid levels for the simulated exit; reports
   filled base/quote, VWAP, unfilled remainder, depth-limited partial fill, slippage bps vs mid,
   modelled taker fee, and total round-trip cost in bps.
2. Fails closed with a named status (`insufficient_depth`, `invalid_book`, `stale_book`,
   `unknown_price`) instead of inventing liquidity; no value is derived from base volume or
   candle volume.
3. Result always carries `execution_mode="paper_only"`, `order_authorized=False`, an explicit
   `model`/`assumptions`/`limitations` block, and never mutates screening eligibility.
4. Research report exposes the result per candidate as descriptive data; a test proves that
   changing the notional or depth cannot flip `eligible_for_paper`.
5. Tests cover: full fill, depth-limited partial fill, crossed/empty book, stale observation,
   non-representable and negative notional, and malformed level rows.
6. Full suite green on Python 3.11 and 3.12 in CI; no new skip.

### P0 — Run 3: Research forecast journal (`G8`, prerequisite for `G2`)

Append-only JSONL journal with schema version, run identity, and record-level provenance.

Acceptance criteria: idempotent append keyed by (symbol, issued_at); corrupt/truncated lines
reported not silently dropped; every record carries `execution_mode="paper_only"` and
`order_authorized=false`; no secrets or absolute host paths; deterministic output for equal input.

### P1 — Run 4: Horizon outcome evaluation and calibration (`G2`)

Resolve journal records whose horizon elapsed against subsequently observed public closes only.

Acceptance criteria: unresolved records are reported as `unresolved_missing_price` /
`unresolved_stale`, never dropped; reports hit rate, median forward return, rank statistic and
sample counts with coverage; refuses to emit a verdict when the sample is too small; explicitly
states that results are research evidence, not a profitability claim or trade authorization.

### P1 — Run 5: Paper-only staged fill simulation on research candidates (`G3`)

Deterministic simulator over recorded snapshots using the P0 cost model, with a virtual ledger.

Acceptance criteria: fee/slippage/depth-cap/partial-fill/latency modelled with labelled
assumptions; state persisted separately from live and paper-runner state directories; refuses
non-`PaperBroker`-equivalent inputs; tests prove no order endpoint or `LiveBroker` is reachable.

### P2 — Run 6+: Panel research/opportunity view (`G5`), then drift reporting

Read-only dashboard section fed by the journal summary, with freshness/stale indicators and
Paper/Live separation preserved. No secret display; no order control.

### Blocked — not schedulable by an agent

`G6` (verified contract risk needs an authenticated route or a maintainable audited
asset→network→contract mapping), `G7` (quote-turnover schema proof), and creation of a 12-hour
OpenHands Cloud automation (requires an owner session and explicit GitHub authorization). The
existing read-only `autonomous-development-supervisor.yml` already runs every 12 hours
(`cron: "17 */12 * * *"`) and is independent of this agent.

## 6. Non-claims

- No capability is marked Done by this audit; "components exist" is not completion.
- The suite being green does not show that any candidate is paper-eligible, that fills are
  realistic, or that the research ranking has predictive value.
- No API key, token, wallet data, order endpoint, or paid service was used. Public data only.
