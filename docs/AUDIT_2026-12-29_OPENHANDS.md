# OpenHands read-only audit and prioritized plan — 2026-12-29

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch `feature/memecoin-intelligence-paper-first`. No source file was changed by this
pass. No exchange credential, authenticated endpoint, live order path, deposit,
withdrawal, transfer, or paid service was used or contacted. Only public, read-only data
paths were inspected.

This pass re-verifies the 2026-12-28 audit against HEAD `29870ac`, corrects the status of
two plan items, and re-scopes the next run. It does not mark any product capability Done.

## 1. Verified invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `29870ac6593fe71149129639ec47819f1771fdda` | — |
| PR #1 is open | `gh pr view 1 --json state` → `OPEN` | PASS |
| PR #1 remains Draft | `isDraft=true` | PASS |
| PR #1 base is `main` | `baseRefName=main` | PASS |
| PR #1 head is the permitted branch | `headRefName=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `headRefOid=29870ac…` = `git rev-parse HEAD` | PASS |
| PR #1 is not merged | `state=OPEN`, `mergeable=MERGEABLE` | PASS |
| `main` untouched | `origin/main` = `fe41db420f1d95ffd14de9c38930e99591db5dd7`; not checked out | PASS |
| Working tree clean before audit | `git status --porcelain` empty | PASS |

## 2. Test and CI evidence

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests -v
Ran 2887 tests in 133.250s
OK (skipped=21)
```

Counts: **2887 unique tests**; local executions 2887 (2866 passed, 21 skipped,
0 failed). No skip is counted as a pass.

CI on HEAD `29870ac` — every check is green, including the `CodeQL` PR check that
failed on the two previous heads:

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52423014582/job/162163437105 |
| `unittest (3.12)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52423014582/job/162163436740 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52423014525/job/162163436310 |
| `CodeQL` (PR check) | **success** | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/162164028667 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52423014556/job/162163436701 |
| `Public market and RSS research` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52423005548/job/162163408552 |

CI matrix executions: 5774 (5732 passed, 42 skipped, 0 failed).

Skip census (21, unchanged from the 2026-12-28 audit):

| Count | Reason |
|---:|---|
| 8 | Linux root-only transaction integration |
| 6 | Legacy live confirmation behavior disabled in the paper-first build |
| 3 | Live confirmation intentionally unavailable in the paper-first build |
| 2 | Legacy live-order integration intentionally disabled |
| 1 | `research/` not copied to the server (`deploy/lib.sh stage_code`) |
| 1 | Windows junction regression |

## 3. Product capability status against the roadmap

Roadmap sections are from `docs/MEMECOIN_INTELLIGENCE_ROADMAP_FA.md`; the 40-area matrix
is `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md`.

| Roadmap section | State on `29870ac` | Evidence |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | `bitpin/memecoin_market_data.py` uses public `markets()`, `tickers()`, `orderbook()` only |
| B. Discovery ingestion | Partial | Public Bitpin REST/WS + RSS-only news; no verified free on-chain contract mapping |
| C. Token and market risk gate | Implemented, fail-closed by construction | `bitpin/token_risk.py`, `bitpin/contract_evidence.py`; default provider `None` → `contract_risk_unknown` |
| D. Market integrity | Implemented | `bitpin/market_integrity.py`, bounded trade sample with explicit coverage labels |
| E. Opportunity scoring | Implemented as ranking only | `technical_opportunity` states "not a return probability or trade signal"; no versioned weight calibration |
| F. Research / backtest / paper | Partial | Screening, cost floor (`execution_feasibility.py`), forecast journal module; **no forecast producer, no calibration, no research-driven fill simulation** |
| G. Independent risk governor | Exists for the paper Runner, not for research | `bitpin/risk.py`, `bitpin/paper_first.py` guard the `Runner`+`PaperBroker` pair only |
| H. Learning and governance | Partial | Append-only journal primitive exists; no outcome resolution, calibration, drift, or promotion gate |

## 4. Gap status, re-checked by inspection

| ID | Gap | Status on `29870ac` | Evidence |
|---|---|---|---|
| G0 | Failing high-severity CodeQL check | **Closed** | `key_fingerprint` is now PBKDF2-HMAC-SHA256, 210k iterations, 16-byte digest (`bitpin/api.py:171-195`); `CodeQL` PR check success |
| G1 | Notional order-book feasibility and round-trip cost | **Closed** | `bitpin/execution_feasibility.py`, `--execution-notional`, 13 tests added in Run 4b |
| G2 | Forecast-to-outcome calibration loop | **Open** | no module resolves forecasts; see N19/N20 |
| G3 | Research not connected to any paper fill simulation | Open | `bitpin/paper_first.py` guards the paper CLI Runner only; nothing consumes research results |
| G4 | No live evidence-producing path to paper eligibility | **Blocked** | `quote_volume_24h` unknown → `quote_volume_unknown` rejection in `MemecoinResearchCycle.run` |
| G5 | Memecoin research absent from the panel | Open | `grep -rli memecoin bitpin/panel_*.py bitpin/static` → no match |
| G6 | Contract-risk source unavailable at zero cost | **Blocked** | `bitpin/memecoin_research.py` default `contract_risk_provider=None` → `contract_risk_unknown` |
| G7 | 24h quote-turnover schema unproven | **Blocked** | adapter reads only `quote_volume_24h`; public ticker rows lack volume fields |
| G8 | Durable research history | **Partially closed** | module `bitpin/research_forecast_journal.py` exists with 10 tests; **it has no production consumer** (N19) |
| G9 | Stale PR body | **Partially closed** | body now describes the paper-only build, but its "Latest validation — 2026-12-25 / PR HEAD 74a1909" section is stale (N21) |
| G10 | Historical 40-customization list | **Blocked** | requires owner records; must not be invented |
| G11 | Research isolation untested | **Closed** | `tests/test_research_isolation.py` pins `research_forecast_journal` with zero intra-package imports |
| G12 | Journal module undocumented for operators | New | no `docs/*.md` page describes the journal schema, path choice, or repair procedure |

## 5. New findings from this pass

**N19 — The forecast journal is a tested primitive with no caller.** `grep -rln
research_forecast_journal --include=*.py bitpin scripts tests` returns only
`tests/test_research_forecast_journal.py` and `tests/test_research_isolation.py`.
`scripts/memecoin_research.py` exposes `--quote`, `--max-symbols`, `--depth-levels`,
`--format`, `--require-rss-proxy`, `--execution-notional` — there is **no `--journal`
flag**, so Run 4 acceptance criterion 9 is unmet and no forecast record can be produced by
any supported entrypoint.

**N20 — Run 5 as planned has no input.** `grep -rn "forecast_return|horizon_seconds"`
outside the journal module returns nothing: the research cycle emits no forecast value,
horizon, or reference price tuple that the journal requires. Resolving "journal records
whose horizon elapsed" would therefore evaluate an empty file. Run 5 must first gain a
deterministic forecast emitter; that emitter is a modeling decision that must be
documented and labelled a baseline, not a profitability model.

**N21 — PR #1 body validation block is stale.** The body ends with "Latest validation —
2026-12-25 — PR HEAD: `74a1909…`", four implementation runs behind `29870ac`. This is a
documentation-accuracy defect, not a safety defect; it must be corrected in the run that
changes the described behavior, and it must never be corrected by claiming results that
were not observed.

**N22 — The cost floor and the forecast are different products and must stay separate.**
`execution_feasibility.LIMITATIONS` correctly states the round-trip cost is a snapshot
lower bound and not an expected return. A future forecast emitter must not reuse the cost
floor as a return signal, and the cost floor must not be promoted into `forecast_return`.

**N23 — Journal safety properties are only asserted at module level.** Because nothing
writes a journal through the research workflow, the "failed journal write must not drop
research output" property (Run 4 criterion 9) is untested end to end. The next run must
add the CLI-level test, not only module tests.

## 6. Prioritized implementation plan

Every run keeps `execution_mode="paper_only"` and `order_authorized=False`, imports no
broker, runner, wallet, notification, or order module into the research path, adds
focused tests, runs the full suite, and stops on a failed invariant.

### Run 5a (P0) — Deterministic research forecast emission and opt-in journal writing

Goal: make the existing journal reachable from the supported entrypoint, with an explicit
and documented forecast definition.

Acceptance criteria:

1. New stdlib-only `bitpin/research_forecast.py` that derives a forecast record from data
   already present in the research result. Documented baseline rule, applied to the
   cycle's own diagnostics: direction = `technical_opportunity.intraday_direction`
   (bullish/bearish/neutral); magnitude = `volatility_context.timeframes["15m"]
   .atr14_percent / 100` (one ATR of the 15m timeframe); `forecast_return =
   direction_sign × magnitude`, clamped to a documented bound. The docstring and the
   report label it a research baseline, never a profit estimate or a trade signal.
2. Refusal is explicit and counted: neutral direction, unavailable ATR, insufficient
   timeframe coverage, unknown reference price, or a non-positive price yields
   `status="not_issued"` with a named reason. A refusal never becomes a zero forecast.
3. The emitter is added to `RESEARCH_MODULES` and `ALLOWED_INTRA_PACKAGE_IMPORTS` in
   `tests/test_research_isolation.py` with no execution imports.
4. Opt-in `--journal <path>` and `--forecast-horizon-seconds <int>` on
   `scripts/memecoin_research.py`. Without `--journal`, no file is created and the report
   payload is byte-identical to the current behavior for equal input.
5. With `--journal`, one record per issued forecast is appended through
   `JsonlResearchForecastJournal`; duplicate retries report `duplicate`; a write failure
   is reported on stderr with a non-zero exit code **and** the full research report is
   still emitted on stdout (N23).
6. Tests: sign and magnitude of the baseline, clamp and refusal cases, determinism for
   equal input, `(symbol, issued_at)` idempotency through the CLI, no file without the
   flag, failed-write still prints the report, and a test proving journal writing cannot
   change `eligible_for_paper`, `order_authorized`, screening reasons, or shortlist order.
7. `docs/RESEARCH_FORECAST_JOURNAL_FA.md` documents schema, path/ownership expectations,
   repair procedure for corrupt or truncated journals, and the baseline's limitations.
8. Full local suite green with no new skip; Python 3.11/3.12 CI green; PR #1 open, Draft,
   base `main`; PR body validation block refreshed with the observed head and checks (N21).

### Run 5b (P1) — Horizon outcome resolution and calibration report

1. New `bitpin/forecast_evaluation.py` resolving journal records only against later
   public closes obtained through the existing read-only adapter.
2. Unresolved records are reported as `unresolved_missing_price` or `unresolved_stale`;
   none is silently dropped, and coverage is reported alongside every metric.
3. Report hit rate (sign agreement), median forward return, a rank statistic over issued
   forecasts, sample counts, and coverage. Refuse a verdict (`insufficient_sample`) below
   a documented minimum.
4. Output states explicitly that it is research evidence, not a profitability claim and
   not an order authorization. A test proves evaluation cannot mutate journal records or
   eligibility.
5. No new network surface beyond public candle reads already used by the adapter.

### Run 6 (P1) — Paper-only staged fill simulation

Deterministic simulator over recorded snapshots reusing the Run 3 cost model, with a
virtual ledger stored apart from runner/broker state, labelled latency and queue
assumptions, refusal of non-paper inputs, and tests proving no order endpoint or
`LiveBroker` is reachable.

### Run 7 (P2) — Read-only panel research view

Panel section fed by the journal summary, with freshness/stale indicators, no secret
display, no order controls, and Paper/Live separation preserved.

### Blocked — not schedulable by an agent without owner input or a new verified source

- **G4/G6/G7:** genuine paper eligibility needs an auditable asset→network→contract
  mapping and a provable 24h quote-turnover source. `unknown` stays fail-closed.
- **G10:** the historical 40-item list must come from owner records.
- **Cadence change (N16 in the 2026-12-28 audit):** the research workflow still runs
  `*/15 * * * *`; reducing it is owner-visible product behavior, not an agent default.
- **12-hour OpenHands Cloud automation:** requires an owner session and explicit GitHub
  authorization. The read-only `autonomous-development-supervisor.yml` already runs every
  12 hours and is not the coding agent.

## 7. Non-claims

- No product capability is marked Done by this audit; it changed documentation only.
- 2887 green tests and six green checks do not show that any candidate is paper-eligible,
  that simulated fills are realistic, or that research ranking has predictive value.
- The cost floor is a snapshot lower bound, not an expected return.
- A forecast emitter defined in Run 5a would be an untested baseline; issuing a forecast
  is not evidence that the forecast is accurate, and calibration must be able to report
  that it is not.
- No secret, credential, wallet, authenticated endpoint, order path, or paid service was
  used. Public read-only data only.
