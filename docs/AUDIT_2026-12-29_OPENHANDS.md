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

## 8. Re-audit at HEAD `1dedf90` (after Runs 5a, 5b and 6)

Read-only pass on the same day, four commits after the audit above. It re-verifies the
invariants, re-measures the test evidence, corrects two documentation claims that the
next runs must not repeat, and re-scopes the next capability. No source file was changed
by this pass.

### 8.1 Verified invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `1dedf90ad77f5714620e333665ef908bd4b5475f` | — |
| PR #1 is open | `GET /repos/.../pulls/1` → `"state": "open"` | PASS |
| PR #1 remains Draft | `"draft": true` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=1dedf90…` = `git rev-parse HEAD` | PASS |
| PR #1 is not merged | `"merged": false`, `mergeable: true` | PASS |
| `main` untouched | `origin/main` = `fe41db420f1d95ffd14de9c38930e99591db5dd7`; not checked out | PASS |
| Working tree clean before the pass | `git status --porcelain` empty | PASS |

### 8.2 Test and CI evidence at `1dedf90`

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests -v
Ran 3006 tests in 132.156s
OK (skipped=21)
```

Counts: **3006 unique tests**; local executions 3006 (2985 passed, 21 skipped, 0 failed).
CI matrix executions 6012 (5970 passed, 42 skipped, 0 failed). Skip census unchanged:
8 Linux root-only transaction integration, 6 legacy live confirmation disabled, 3 live
confirmation unavailable, 2 legacy live-order integration disabled, 1 `research/` not
staged on the server, 1 Windows junction regression.

Focused reruns of the modules added since the previous audit, all green:

| Command | Result |
|---|---|
| `-p "test_research_forecast*.py"` | `Ran 31 tests`, OK |
| `-p "test_forecast_evaluation.py"` | `Ran 34 tests`, OK |
| `-p "test_paper_fill_sim*.py"` | `Ran 58 tests`, OK |
| `-p "test_research_isolation.py"` | `Ran 5 tests`, OK |

CI on `1dedf90` — five checks, all success:

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` — `Ran 3006 tests`, `OK (skipped=21)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52488414221/job/162380148054 |
| `unittest (3.12)` — `Ran 3006 tests`, `OK (skipped=21)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52488414221/job/162380148721 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52488414248/job/162380147542 |
| `CodeQL` (PR check) | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/162381348766 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52488414326/job/162380148516 |

### 8.3 Capability status correction

Three plan items from §6 are now implemented and tested; they are still not "Done"
because no real journal sample, real snapshot or operator deployment exists yet.

| Plan item | State on `1dedf90` | Evidence |
|---|---|---|
| Run 5a — forecast emission + opt-in journal | Implemented | `bitpin/research_forecast.py`; `--journal`/`--forecast-horizon-seconds` in `scripts/memecoin_research.py`; `docs/RESEARCH_FORECAST_JOURNAL_FA.md`; 31 + CLI tests |
| Run 5b — horizon resolution + calibration report | Implemented | `bitpin/forecast_evaluation.py`; `--evaluate-journal`; 34 tests including "every record accounted for exactly once" and "evaluation does not mutate records" |
| Run 6 — paper-only staged fill simulation | Implemented | `bitpin/paper_fill_simulation.py`, `scripts/paper_fill_sim.py`; 58 tests; imports only `execution_feasibility` |
| G5 — memecoin research in the panel | **Open** | `grep -rli memecoin bitpin/panel_*.py bitpin/static/` returns no file |
| Run 7 — read-only panel research view | **Not started, blocked on an input** | see N25 |

### 8.4 New findings

**N24 — Every `schedule:` trigger in this repository is inert.** Workflows exist only on
`feature/memecoin-intelligence-paper-first`; `git ls-tree -r origin/main | grep
'.github/workflows'` returns nothing, and GitHub starts scheduled workflows only from the
default branch. `GET /actions/runs?event=schedule` returns `total_count: 0` for the whole
repository history. Consequences: the research workflow's `*/15 * * * *` and the
supervisor's `17 */12 * * *` have never fired. Per-workflow event counts for the
supervisor: `push` 3, `schedule` 0, `workflow_dispatch` 0. Any claim of a running 12-hour supervisor
or a 15-minute research cadence is unverified. A 12-hour agent cadence therefore requires
an owner-authorized OpenHands automation or a default-branch workflow change, neither of
which an agent on this branch may perform. Treat scheduling as an external blocker.

**N25 — Research still has no durable, panel-readable output.** `scripts/memecoin_research.py`
has no `--save`/`--output` flag (`grep -c 'add_argument("--save|--output|--write'` → 0); its
report exists only on stdout. The research workflow persists it with a shell redirect and
a 7-day artifact. `bitpin/panel_research.py` reads five fixed `/var/lib/...` snapshots
(`PUBLIC_PATHS`) plus two `/var/lib/bitpin-bot/...` files, none of them research. So the
panel view (Run 7) has no validated input today, and the "saved research report" accepted
by `scripts/paper_fill_sim.py` can only come from an operator redirect.

**N26 — The research smoke workflow no longer covers the research modules it exercises.**
`memecoin-research-manual.yml` path filters list `scripts/memecoin_research.py`,
`bitpin/memecoin_*.py`, `bitpin/news*.py`, `bitpin/candle_analysis.py`, `bitpin/api.py`,
`bitpin/pinned_https.py`. They omit `bitpin/research_forecast.py`,
`bitpin/research_forecast_journal.py`, `bitpin/forecast_evaluation.py`,
`bitpin/paper_fill_simulation.py` and `scripts/paper_fill_sim.py`, all of which the research
CLI imports or runs. Evidence: the `1dedf90` push produced `Python tests`, `CodeQL`,
`Free security scans` but no research run; the last research run is `bef03d7`
(https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52470930121).
A syntax- or import-level break in those modules would reach the branch with only unit-test
coverage.

**N27 — PR #1 body is two audits behind.** The body's last section is "Audit pass 6 —
2026-12-28 … Commit `e9669a2…`". It does not mention the 2026-12-29 audit, the forecast
emitter/journal, horizon evaluation or the fill simulation. This is the same
documentation-accuracy defect as N21 and must be fixed in a run that also changes the
described behaviour, using only observed results.

**N28 — `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` overstates the supervisor.** It states the
workflow triggers "every 12 hours (at 00:17 and 12:17 UTC)". Per N24 no scheduled run has
ever occurred. The document must say the cron entry is inert until the workflow exists on
the default branch, or until an owner-authorized automation exists.

### 8.5 Prioritized plan for the next runs

Every run keeps `execution_mode="paper_only"`, `order_authorized=False`, imports no broker,
runner, wallet, notification, order or model module on the research path, adds focused
tests, runs the full suite, and stops on a failed invariant.

#### Run 7a (P0) — Durable, validated research snapshot producer

Goal: give research a machine-readable, evidence-preserving output that the panel and the
fill simulator can consume without shell redirects. This is the enabling half of gap G5.

Acceptance criteria:

1. New `bitpin/research_snapshot.py`, stdlib-only, that projects a completed research
   report into a versioned snapshot (`schema_version`, `generated_at`, `execution_mode`,
   `order_authorized`, universe counts, screened candidates with named rejection reasons,
   shortlist, forecast-journal summary when present, cost-floor summary when present).
2. The projection is allowlist-based: unknown keys are dropped, and no credential-like key
   (`api_key`, `secret`, `token`, `password`, `authorization`) can appear in the snapshot;
   a test asserts this against a report carrying decoy fields.
3. Text fields are length-bounded and headline text is not copied verbatim; only counts and
   source identifiers are retained, so untrusted RSS content never reaches a rendered page.
4. `--save PATH` on `scripts/memecoin_research.py`: atomic write (`os.replace` of a temp
   file in the target directory), bounded size, refuses symlinks and non-regular targets,
   and never writes when the report did not complete. Without `--save`, stdout is
   byte-identical to today for equal input.
5. A failed save reports a named status on stderr with a distinct non-zero exit code while
   the full report is still printed (same pattern as the journal failure).
6. Tests: schema and allowlist, decoy-secret rejection, atomic replace, symlink refusal,
   no file without the flag, save-failure still prints the report, determinism for equal
   input, and proof that saving cannot change `eligible_for_paper`, `order_authorized`,
   screening reasons or shortlist order.
7. `bitpin/research_snapshot.py` added to `RESEARCH_MODULES` and
   `ALLOWED_INTRA_PACKAGE_IMPORTS` with no execution imports.
8. `docs/MEMECOIN_RESEARCH_SNAPSHOT_FA.md` documents the schema, path/ownership, retention
   and repair procedure. PR #1 body refreshed with observed results (N27).

#### Run 7b (P1) — Read-only panel view of the research snapshot

1. Sixth fixed public source path (for example `/var/lib/bitpin-memecoin-research/research.json`)
   read through the existing bounded reader (size cap, symlink refusal, JSON only).
2. Only `schema_version == 1`, `execution_mode == "paper_only"` and
   `order_authorized is False` snapshots are accepted; anything else renders `invalid`.
3. `fresh`/`stale`/`missing`/`invalid` follow the existing `_state` rules with an explicit
   freshness window, and a stale snapshot never renders as green.
4. Bilingual section with candidate count, rejection-reason histogram, shortlist, and a
   limitations note. No secrets, no order controls, no owner activation control, no raw
   headline text.
5. Tests: accept/reject by version and mode, staleness boundaries, oversized file, symlink,
   malformed JSON, escaping of hostile symbol text, and an end-to-end assertion that the
   rendered page contains no broker/order affordance and no secret-shaped string.

#### Run 8 (P2) — Forecast governance: drift and promotion gate

1. Deterministic drift comparison between two calibration windows with explicit
   `insufficient_sample` refusal below `MIN_SAMPLE_FOR_VERDICT`.
2. A promotion gate that can only ever return `not_promoted` or `insufficient_evidence`;
   nothing in the research path may be promoted to paper eligibility by calibration output.
3. Tests prove the gate cannot mutate journal records, eligibility, or shortlist order.

#### Small correctness follow-ups

- N26: add the five research modules and `scripts/paper_fill_sim.py` to the research
  workflow path filters. This changes no permission and grants no authority; it only makes
  the existing read-only smoke run observe the code it exercises.
- N28: correct `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` to describe the observed trigger
  state.

#### Blocked — unchanged

- **G4/G6/G7:** no public 24h quote turnover field and no auditable contract mapping at zero
  cost. `unknown` stays fail-closed; `base_volume`, candle volume and `volume × close` must
  not be promoted into `quote_volume_24h`.
- **G10:** the historical 40-item list must come from owner records.
- **Scheduling (N24):** 12-hour runs require owner authorization or a default-branch
  workflow. The research `*/15` cadence is inert and, if ever activated, is an
  owner-visible product decision.

### 8.6 Non-claims

- This pass changed documentation only; no capability moves to Done.
- 3006 green tests and five green checks do not show that any candidate is paper-eligible,
  that the baseline forecast is accurate, that simulated fills are realistic, or that
  research ranking has predictive value.
- Runs 5a/5b/6 are implemented and unit-tested and are reachable through the research CLI,
  but they have no scheduled or deployed consumer, no real journal sample and no operator
  deployment; their outputs remain research evidence only.
- No secret, credential, wallet, authenticated endpoint, order path, or paid service was
  used or contacted. Public read-only data only; the repository is public, so no GitHub
  Actions minutes were purchased.

## 9. Independent read-only audit at HEAD `e0cdcb3` (after Run 7a)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on
`feature/memecoin-intelligence-paper-first`. No source file was changed by this pass. No
exchange credential, authenticated endpoint, live order path, deposit, withdrawal,
transfer, or paid service was used or contacted; only public read-only data paths were
inspected. This pass re-verifies the §8 audit against the current head, measures the test
evidence locally, corrects two implementation assumptions that Run 7b would otherwise
inherit, and re-scopes the next capability.

### 9.1 Verified invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `e0cdcb345d58174eabc72b382964ee2274bd2441` | — |
| PR #1 is open | `GET /repos/.../pulls/1` → `"state": "open"` | PASS |
| PR #1 remains Draft | `"draft": true` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=e0cdcb3…` = `git rev-parse HEAD` | PASS |
| PR #1 is not merged | `"merged": false`, `mergeable: true`, `mergeable_state: clean` | PASS |
| `main` untouched | `origin/main` = `fe41db420f1d95ffd14de9c38930e99591db5dd7`; `main` not checked out for work | PASS |
| Working tree clean before the pass | `git status --porcelain` empty | PASS |

### 9.2 Test and CI evidence at `e0cdcb3`

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests -v
Ran 3036 tests in 134.024s
OK (skipped=21)
```

Counts: **3036 unique tests**; local executions 3036 (3015 passed, 21 skipped, 0 failed).
Skip census re-verified from the verbose log and unchanged: 8 Linux root-only transaction
integration, 6 legacy live confirmation disabled, 3 live confirmation unavailable, 2
legacy live-order integration disabled, 1 `research/` not staged on the server, 1 Windows
junction regression.

Focused reruns, all green:

| Command (`python -m unittest discover -s tests -p …`) | Result |
|---|---|
| `test_research_snapshot.py` | `Ran 30 tests`, OK |
| `test_research_forecast.py` | `Ran 21 tests`, OK |
| `test_forecast_evaluation.py` | `Ran 34 tests`, OK |
| `test_paper_fill_simu*.py` | `Ran 41 tests`, OK |
| `test_memecoin*.py` | `Ran 115 tests`, OK |
| `test_panel_research.py` | `Ran 30 tests`, OK |
| `test_research_isolation.py` | `Ran 5 tests`, OK |
| `test_research_forecast_journal.py` | `Ran 10 tests`, OK |

CI check conclusions for `e0cdcb3`, read from the check-runs API in this pass — all seven
`success`:

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52502251762/job/162426862656 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52502251762/job/162426861714 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52502251727/job/162426862363 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/162428055425 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52502251693/job/162426862047 |
| `Public market and RSS research` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52502239605/job/162426822883 |
| `Verify project guardrails and validate current head` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52502239575/job/162426822976 |

This pass verified check conclusions, not job logs. CI execution counts are therefore not
independently re-measured here; the per-job `Ran 3036 tests` figures in the PR body were not
re-read.

### 9.3 Status changes since §8

| Item | State on `e0cdcb3` | Evidence |
|---|---|---|
| Run 7a — research snapshot producer | Implemented and unit-tested | `bitpin/research_snapshot.py` (631 lines); `--save` in `scripts/memecoin_research.py`; `docs/MEMECOIN_RESEARCH_SNAPSHOT_FA.md`; 30 tests |
| N26 — research workflow path filters | Closed | `.github/workflows/memecoin-research-manual.yml` lists the five research modules and `scripts/paper_fill_sim.py`; research run observed on the push |
| N27 — stale PR body | Closed | PR body now reports `e0cdcb3`, 3036 local tests, the seven check links and the non-claims |
| N28 — overstated supervisor schedule | Closed | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` now states both schedules are inert until an owner-authorized default-branch workflow exists |
| G5 — memecoin research in the panel | **Open** | `grep -rli memecoin bitpin/panel_*.py bitpin/static/` still returns no file |
| Run 7b — panel view of the snapshot | Not started | no consumer of `bitpin.research_snapshot` outside `scripts/memecoin_research.py` and tests |
| Run 8 — forecast drift and promotion gate | Not started | `grep -rln promot bitpin/*.py` matches only `evidence_policy`, `kimi_experiment`, `strategy_shadow`, `strategy_walkforward`; no forecast governance module exists |

### 9.4 New findings

**N29 — The documented snapshot path has no producer.** `grep -rn
"bitpin-memecoin-research" --include=*.py --include=*.yml .` matches only the Actions
artifact name in `memecoin-research-manual.yml`; outside `docs/` nothing writes
`/var/lib/bitpin-memecoin-research/research.json`. `--save` exists but is only reachable
when an operator invokes the CLI; there is no systemd unit, timer, or deployment step for
it. A panel reader added in Run 7b will therefore render `missing` on every current
deployment until an owner installs a producer. Run 7b must show that state explicitly and
must never render it as green or as "no candidates".

**N30 — The panel's generic `_state` misclassifies a valid snapshot.** `panel_research._
state()` returns `doc["status"]` only when it is a key of `STATES`; a research snapshot
carries `status="completed_with_candidates"`, which is not in `STATES`. Verified in this
pass: `_state({... "status": "completed_with_candidates" ...}, "ok", NOW, 900)` returns
`invalid`. Reusing `_state` unchanged would paint every healthy snapshot invalid. Run 7b
must validate against `research_snapshot.COMPLETED_REPORT_STATUSES` and map it to a display
state itself.

**N31 — Adding a sixth source touches three test/doc assumptions.** `collect()`'s docstring
says "Five public snapshots"; `tests/test_panel_research.py` patches `PUBLIC_PATHS` with a
five-key dict in `setUp`; `render()` draws one source card per `PUBLIC_PATHS` key. Run 7b
must update all three together, or the new section is unreachable from the fixture and the
source-card row silently omits it.

**N25 update — partially closed.** The CLI now exposes `--save`, so a producer exists, but
it is operator-invoked only (N29). The Actions artifact remains the only automatic output.

**N24 unchanged.** All `schedule:` triggers stay inert on this branch
(`GET /actions/runs?event=schedule` was `0` in §8; nothing on this head changes it).

### 9.5 Prioritized plan for the next runs

Every run keeps `execution_mode="paper_only"`, `order_authorized=False`, imports no broker,
runner, wallet, notification, order or model module on the research path, adds focused
tests, runs the full suite, and stops on a failed invariant.

#### Run 7b (P0) — Read-only panel view of the research snapshot

Goal: close the read half of G5 so a validated snapshot, once produced, is visible without
a shell or a browser console.

1. Sixth fixed source in `bitpin/panel_research.py`:
   `memecoin_research -> /var/lib/bitpin-memecoin-research/research.json`, read through the
   existing bounded `_read()` (size cap, symlink/device refusal, duplicate-key and
   non-finite rejection).
2. Acceptance is explicit and fail-closed: only `schema_version == 1`,
   `execution_mode == "paper_only"`, `order_authorized is False`, and `status` in
   `COMPLETED_REPORT_STATUSES` are accepted. Anything else renders `invalid`; absence
   renders `missing`; a `generated_at` outside an explicit window renders `stale`
   (N29/N30). No accepted snapshot is ever rendered green.
3. Projection is allowlist-based and bounded: universe counts, per-candidate
   `symbol`/`screening_status`/score/rank plus `rejection_reasons`, the ordered shortlist,
   the `rejection_reason_counts` histogram, and the optional `forecast_journal` counts.
   Unknown keys, HTML, control characters, oversized values and non-finite numbers are
   dropped. The snapshot's own text fields are re-escaped at render time; no raw RSS text
   is read even if a snapshot carried it.
4. Bilingual section with candidate count, rejection-reason histogram, shortlist table, an
   explicit `missing`/`invalid`/`stale` explanation, and a limitations note stating that a
   snapshot is not paper eligibility, not a forecast accuracy claim and not an order
   authorization. No secret display, no order control, no owner activation control, no
   request-path input.
5. Tests: accept/reject by `schema_version`, `execution_mode`, `order_authorized` and
   `status`; `missing`/`invalid`/`stale`/fresh boundaries; oversized file; symlink; FIFO;
   malformed JSON; duplicate keys; hostile symbol and reason text escaped; histogram and
   shortlist caps; a test proving the section cannot alter `sources` statuses or weights;
   and an end-to-end page assertion that the rendered HTML contains no broker/order
   affordance and no secret-shaped string.
6. Update `collect()`'s docstring, the test fixture `PUBLIC_PATHS` and the source-card row
   together (N31), and add the new module edge to `tests/test_research_isolation.py` only
   if a research module is imported (panel code may import `research_snapshot` constants;
   pin that it imports no execution module).
7. `docs/PANEL_FA.md` and `docs/MEMECOIN_RESEARCH_SNAPSHOT_FA.md` describe the sixth
   source, the accepted statuses, the freshness window, and the fact that an unproduced
   path renders `missing` (N29). PR #1 body refreshed with observed results only.

#### Run 8 (P1) — Forecast governance: drift and promotion gate

1. Deterministic comparison of two calibration windows over journal records, reusing
   `bitpin/forecast_evaluation.py` primitives, with `insufficient_sample` refusal below the
   documented minimum and per-window coverage carried into the comparison.
2. A promotion gate whose only possible outputs are `not_promoted` and
   `insufficient_evidence`; nothing in the research path can be promoted to paper
   eligibility by calibration output.
3. Tests prove the gate cannot mutate journal records, eligibility, or shortlist order, and
   that drift output cannot be promoted into `forecast_return` or the cost floor (N22).

#### Small follow-ups

- Optional, owner-deployed producer: a `deploy/` unit and timer that run
  `scripts/memecoin_research.py --save /var/lib/bitpin-memecoin-research/research.json` as
  the research service user, documented as inert until the owner installs it (N29). Unit
  files alone do not constitute a running deployment and must not be reported as one.

#### Blocked — unchanged

- **G4/G6/G7:** no public 24h quote-turnover field and no auditable asset→network→contract
  mapping at zero cost. `unknown` stays fail-closed; `base_volume`, candle volume and
  `volume × close` must not be promoted into `quote_volume_24h`.
- **G10:** the historical 40-item list must come from owner records.
- **Scheduling (N24):** the 12-hour cadence requires an owner-authorized automation or a
  default-branch workflow; both `schedule:` entries on this branch are inert.

### 9.6 Non-claims

- This pass changed documentation only; no capability moves to Done and Run 7b is not
  started.
- 3036 green local tests and seven green CI checks do not show that any candidate is
  paper-eligible, that the baseline forecast is accurate, that simulated fills are
  realistic, or that research ranking has predictive value.
- A panel section added in Run 7b would display stored evidence only; it would not produce
  evidence and would not authorize anything.
- No secret, credential, wallet, authenticated endpoint, order path, or paid service was
  used or contacted. Public read-only data only; the repository is public, so no GitHub
  Actions minutes were purchased.

## 10. Read-only audit at HEAD `088927f` (after Run 7b) — first run of the scheduled agent

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on
`feature/memecoin-intelligence-paper-first`. This pass changed no source file and no
test. No exchange credential, authenticated endpoint, live order path, deposit,
withdrawal, transfer, or paid service was used or contacted. Only public read-only data
paths were inspected, and no local network probe of a public API succeeded (see N32), so
this pass makes no new data-schema claim.

### 10.1 Verified invariants at the start of the pass

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `088927fccb0b3a36b46c03afb7a1bc9c8e41e93f` | — |
| PR #1 is open | `GET /repos/.../pulls/1` → `"state": "open"` | PASS |
| PR #1 remains Draft | `"draft": true` | PASS |
| PR #1 base is `main` | `base.ref = main` | PASS |
| PR #1 head is the permitted branch | `head.ref = feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha = 088927f…` = `git rev-parse HEAD` | PASS |
| PR #1 is not merged | `"merged": false`, `mergeable: true`, `mergeable_state: clean` | PASS |
| `main` untouched | `origin/main` = `fe41db420f1d95ffd14de9c38930e99591db5dd7`; never checked out | PASS |
| Working tree clean before the pass | `git status --porcelain` empty | PASS |

### 10.2 Test and CI evidence at `088927f`

Local, this sandbox, Python 3.13:

```
python -m unittest discover -s tests -v
Ran 3045 tests in 130.014s
OK (skipped=21)
```

Counts: **3045 unique tests**; local executions 3045 (3024 passed, 21 skipped, 0
failed, exit code 0). Skip census re-read from the verbose log and unchanged: 8 Linux
root-only transaction integration, 6 legacy live confirmation disabled, 3 live
confirmation unavailable, 2 legacy live-order integration disabled, 1 `research/` not
staged on the server, 1 Windows junction regression. No skip is counted as a pass.

CI on `088927f`, conclusions read from the check-runs API and the job logs in this pass:

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | success, `Ran 3045 tests`, `OK (skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52527604452/job/162512552638 |
| `unittest (3.12)` | success, `Ran 3045 tests`, `OK (skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52527604452/job/162512553211 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52527604521/job/162512552369 |
| `CodeQL` PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/162513468241 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52527604451/job/162512551910 |

CI matrix executions: 6090 (6048 passed, 42 skipped, 0 failed).

### 10.3 Status of the planned capabilities

| Item | State on `088927f` | Evidence |
|---|---|---|
| Run 7a — validated research snapshot producer | Implemented, unit-tested | `bitpin/research_snapshot.py`; `--save` on `scripts/memecoin_research.py`; 30 tests |
| Run 7b — read-only panel view of the snapshot | Implemented, unit-tested | sixth source `memecoin_research` in `bitpin/panel_research.py:36`; section renderer at `panel_research.py:676`; `tests/test_panel_research.py` now 39 tests |
| Run 7b isolation claim | Verified true, not merely asserted in a commit message | `tests/test_panel_research.py:567` parses `bitpin/panel_research.py` and asserts it imports `research_snapshot` constants but no execution module |
| G5 — memecoin research in the panel | Read half closed; producer half open (N29) | panel renders `missing` until an operator installs a producer |
| Run 8 — forecast drift and promotion gate | **Not started** | `grep -rn "promot" bitpin/*.py` matches only `evidence_policy`, `kimi_experiment`, `strategy_shadow`, `strategy_walkforward`; no governance module exists |
| G9/N27 — stale PR body | Closed for Run 7b | PR body ends with the Run 7b section and the `088927f` check links; the 2026-12-25 "Latest validation" block is historical and labelled as such |

### 10.4 New findings

**N32 — This sandbox has no outbound path to the public Bitpin API.** `curl -s --max-time
25 https://api.bitpin.ir/api/v1/mkt/markets/` was terminated by the timeout in this pass.
Consequence for the audit trail: no data-schema question (24h quote turnover, contract
mapping) can be re-verified from a local probe here. The only public-data observation path
is the CI `Bitpin memecoin research (manual, read-only)` workflow. A future run must not
describe a locally unverified schema as verified, and must not treat a local timeout as
evidence that an endpoint lacks a field.

**N33 — Scoring weights carry no version identifier.** `bitpin/candle_analysis.py`
computes `weights = {"1m": 1, "5m": 2, "15m": 3}` inline and republishes them as
`technical_opportunity.weighting`; `grep -rn "WEIGHT_VERSION\|SCORING_VERSION" bitpin/*.py`
returns nothing. Roadmap section E requires versioned weights. This is a real gap, but a
low-priority one: the emitted numbers must stay identical when a version label is added,
otherwise stored snapshots and forecasts would silently change meaning.

**N34 — The newest head has no research smoke run, by design.** The Run 7b commit touched
`bitpin/panel_research.py`, `tests/test_panel_research.py` and docs, none of which is in
the research workflow's `push` path filters. The most recent read-only research run is
therefore `e0cdcb3` (https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52502239605).
Panel behaviour is covered by the two `unittest` jobs; the research CLI itself was not
re-executed on this head. A future run that changes a research module must confirm a new
research run appears, not assume the earlier run covers it.

### 10.5 Prioritized plan with acceptance criteria

Every run keeps `execution_mode="paper_only"`, `order_authorized=False`, imports no broker,
runner, wallet, notification, order or model module on the research path, adds focused
tests, runs the full suite, inspects the diff, and stops on a failed invariant.

#### Run 8 (P0, next) — Forecast governance: drift comparison and a non-promoting gate

1. New stdlib-only `bitpin/forecast_governance.py` that imports only
   `bitpin.forecast_evaluation`; added to `RESEARCH_MODULES` and
   `ALLOWED_INTRA_PACKAGE_IMPORTS` in `tests/test_research_isolation.py` with that single
   edge and no execution import.
2. `compare_windows(records, candles_by_symbol, earlier_at, later_at, timeframe,
   min_sample)` reuses `evaluate_forecasts` for both windows and returns per-window
   `hit_rate`, `median_forward_return`, `rank_statistic`, `coverage`, `resolved_count`,
   `status_counts`, plus explicit deltas. Either window below `MIN_SAMPLE_FOR_VERDICT`
   returns `insufficient_sample` with the observed counts; a metric that is `None` in a
   window is reported as `unavailable`, never as zero.
3. `promotion_gate(summary)` has an explicitly closed output set
   `{not_promoted, insufficient_evidence}` and an enumerated reason. No input, including a
   perfect drift summary, can return a promoting status; the function has no parameter that
   names a strategy, market, or eligibility record.
4. Both outputs carry `execution_mode="paper_only"`, `order_authorized=False`, a meaning
   string, and contain no field named `forecast_return`, `expected_return`, or
   `eligible_for_paper`; the cost floor is not reused as a return (N22).
5. Tests: identical windows → zero delta and `not_promoted`; a degraded later window →
   negative delta with the reason preserved; sample below the minimum in either window →
   `insufficient_sample`; determinism for equal input; a test proving the caller's records
   and candle rows are not mutated; a test proving the outputs cannot alter journal
   records, `eligible_for_paper`, `order_authorized`, or shortlist order.
6. Read-only CLI surface: `--governance-journal`, `--governance-earlier-at <epoch>` and
   `--governance-later-at <epoch>` on `scripts/memecoin_research.py`, emitting the
   governance block in the report. Without these flags the payload is byte-identical to
   the current behaviour for equal input; a missing/unreadable journal is an explicit
   refusal, not a zero-sample "pass".
7. `docs/FORECAST_GOVERNANCE_FA.md` documents the windows, the refusal rules, the closed
   promotion status set, and states that the output is research evidence only.
8. Full local suite green with no new skip, both `unittest` jobs green, PR #1 still open
   and Draft, base `main`, and the PR body updated with the observed head and checks.

#### Run 9 (P2) — Versioned scoring-weight schema

Add a stable weight-set identifier to `technical_opportunity` output without changing any
computed score, with tests pinning byte-compatibility of `score`, `weighting`,
`weighted_trend_total` and `trend_components`, and documenting that the identifier is
provenance, not calibration (N33).

#### Run 10 (P2, optional) — Operator-installed snapshot producer unit

`deploy/` unit and timer that run `scripts/memecoin_research.py --save
/var/lib/bitpin-memecoin-research/research.json` as the research service user, documented
as inert until the owner installs it (N29). Unit files alone are not a deployment.

#### Blocked — unchanged, not schedulable by an agent

- **G4/G6/G7:** no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost, and this sandbox cannot observe the API at
  all (N32). `unknown` stays fail-closed; `base_volume`, candle volume and
  `volume × close` must not be promoted into `quote_volume_24h`.
- **G10:** the historical 40-item list must come from owner records.
- **Scheduling (N24):** the 12-hour cadence needs an owner-authorized automation or a
  default-branch workflow; both `schedule:` entries on this branch are inert.

### 10.6 Non-claims

- This pass changed documentation only; no capability moves to Done and Run 8 is not
  started.
- 3045 green local tests, 6090 green CI executions and five green checks do not show that
  any candidate is paper-eligible, that the baseline forecast is accurate, that simulated
  fills are realistic, or that research ranking has predictive value.
- The panel section from Run 7b displays stored evidence only; it produces no evidence and
  authorizes nothing.
- No secret, credential, wallet, authenticated endpoint, order path, or paid service was
  used or contacted. Public read-only data only; the repository is public, so no GitHub
  Actions minutes were purchased.

## 11. Read-only audit at HEAD `d4305b0` (scheduled run, after Run 8)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on
`feature/memecoin-intelligence-paper-first`. This pass changed no source file and no test;
it appends this section to the audit document. No exchange credential, authenticated
endpoint, live order path, deposit, withdrawal, transfer, or paid service was used or
contacted. The only outbound request was a public, unauthenticated `GET` to the Bitpin
markets endpoint, which timed out (N32 still holds).

Bottom line: the newest head is **red**. Run 8's module exists, but the suite fails on
HEAD locally and in both CI test jobs, and the module still has no supported entrypoint.
Nothing in this pass marks a capability Done.

### 11.1 Verified invariants at the start of the pass

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `d4305b01a65262bc1e38e11296230b7a50b002b8` | — |
| PR #1 is open | `GET /repos/.../pulls/1` → `"state": "open"` | PASS |
| PR #1 remains Draft | `"draft": true` | PASS |
| PR #1 base is `main` | `base.ref = main` | PASS |
| PR #1 head is the permitted branch | `head.ref = feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha = d4305b0…` = `git rev-parse HEAD` | PASS |
| PR #1 is not merged | `"merged": false` | PASS |
| PR #1 mergeability | `mergeable: true`, `mergeable_state: unstable` (caused by the failing test job) | NOTE |
| `main` untouched | `origin/main` = `fe41db420f1d95ffd14de9c38930e99591db5dd7`; never checked out | PASS |
| Working tree clean before the pass | `git status --porcelain` empty | PASS |

### 11.2 Test and CI evidence at `d4305b0`

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests -v
Ran 3057 tests in 129.916s
FAILED (failures=1, skipped=21)
```

Counts: **3057 unique tests**; local executions 3057 (3035 passed, 1 failed, 21 skipped,
exit code 1). Skip census unchanged: 8 Linux root-only transaction integration, 6 legacy
live confirmation disabled, 3 live confirmation unavailable, 2 legacy live-order
integration disabled, 1 `research/` not staged on the server, 1 Windows junction
regression. No skip is counted as a pass.

CI at `d4305b0`, conclusions read from the check-runs API and the job log in this pass:

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | **failure** — `Ran 3057 tests`, `FAILED (failures=1, skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52539881221/job/162554813358 |
| `unittest (3.12)` | **failure** — same single test | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52539881221/job/162554812464 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52539881287/job/162554689383 |
| `CodeQL` PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/162555934179 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52539881243/job/162554753280 |

The failing test is identical locally and on both CI interpreters:

```
FAIL: test_insufficient_earlier_window_refuses_comparison
      (test_forecast_governance.ForecastGovernanceTests)
  File "tests/test_forecast_governance.py", line 42
    self.assertEqual(result["deltas"]["hit_rate"], "unavailable")
AssertionError: -0.85 != 'unavailable'
```

### 11.3 Capability status against the roadmap at `d4305b0`

| Roadmap section | State on `d4305b0` | Evidence |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | `bitpin/memecoin_market_data.py` public endpoints only |
| B. Discovery ingestion | Partial | public REST/WS + RSS-only news; no free on-chain contract mapping |
| C. Token and market risk gate | Implemented, fail-closed by construction | default `contract_risk_provider=None` → `contract_risk_unknown` |
| D. Market integrity | Implemented | `bitpin/market_integrity.py` with explicit coverage labels |
| E. Opportunity scoring | Ranking only; **no versioned weights** (N33 open) | `bitpin/candle_analysis.py:258` inline `weights = {"1m": 1, "5m": 2, "15m": 3}` |
| F. Research / backtest / paper | Mostly implemented as separate pieces: screening, cost floor, forecast emission, journal, evaluation, staged paper fill simulation; **not connected end to end** (G3) | `bitpin/research_forecast.py`, `bitpin/research_forecast_journal.py`, `bitpin/forecast_evaluation.py`, `bitpin/paper_fill_simulation.py` |
| G. Independent risk governor | Paper CLI `Runner` only, by design | `bitpin/paper_first.py` |
| H. Learning and governance | **Module exists, unreachable, and currently failing its own regression test** | `bitpin/forecast_governance.py`; see N35/N37 |

### 11.4 New findings

**N35 — The newest head fails its own governance regression test, in three places at once.**
Local Python 3.13, CI 3.11 and CI 3.12 all fail
`test_insufficient_earlier_window_refuses_comparison` with `-0.85 != 'unavailable'`. Cause:
`compare_windows` computes a numeric delta whenever both windows report a metric value,
even when a window's `verdict` is `insufficient_sample`; the test and the §10.5 acceptance
criterion ("refuse a verdict below a documented minimum") require `unavailable`. Commit
`d4305b0` ("Correct forecast drift regression fixture") adjusted the fixture for the
*degradation* test only, so this test still fails. The safe resolution is to fix the
implementation, not the test: a numeric drift computed from a below-minimum window would
present untrustworthy evidence as a directly comparable number. `promotion_gate` already
cannot promote, so this is a correctness/consistency defect rather than a trading-safety
escape — but a red required check invalidates any claim of a green suite.

**N36 — A new research module still triggers no research smoke run.** `bitpin/forecast_governance.py`
is absent from the `push.paths` filters of `.github/workflows/memecoin-research-manual.yml`,
so `724aec3` produced no read-only research run. This is the same class of omission as N34.

**N37 — Third instance of "tested primitive with no caller".** `grep -rn "compare_windows\|promotion_gate"
--include=*.py .` outside `tests/` matches only the defining module. Run 8 acceptance
criterion 6 (`--governance-journal`, `--governance-earlier-at`, `--governance-later-at` on
`scripts/memecoin_research.py`) was not implemented: `grep -n "governance" scripts/memecoin_research.py`
returns nothing. The pattern previously appeared for the journal (N19) and for the snapshot
producer (N29). The run checklist therefore needs an explicit hard gate: a capability is not
complete until a supported entrypoint reaches it and a test proves that entrypoint.

**N38 — PR #1 body is behind the described behavior again.** Its newest audit section still
says "Run 8 … is not started" and cites `4bc00dc`. It must be refreshed in the run that
changes the described behavior, with observed values only.

### 11.5 Prioritized plan with acceptance criteria

Every run keeps `execution_mode="paper_only"`, `order_authorized=False`, imports no broker,
runner, wallet, notification, order or model module on the research path, adds focused
tests, runs the full suite, inspects the diff, and stops on a failed invariant.

#### Run 9a (P0, next) — Restore a green suite by correcting governance delta semantics

1. In `bitpin/forecast_governance.py`, compute a metric delta only when **both** windows
   carry `verdict == descriptive_evidence_only`; otherwise every entry in `deltas` is the
   string `"unavailable"`. Per-window diagnostics stay reported with their verdict so the
   refusal remains explainable; no missing or refused metric becomes zero.
2. Docstring and `docs/FORECAST_GOVERNANCE_FA.md` state the rule explicitly: deltas require
   a verdict-bearing window pair; below-minimum windows are reported, never compared.
3. Tests: the currently failing test passes; a new test asserts that a numeric delta is
   impossible when either window is `insufficient_sample` (including the later-window case);
   a new test asserts per-window `verdict` and counts are preserved; a test asserts
   `promotion_gate` returns `insufficient_evidence` for such a summary.
4. Full local suite green (no new skip); both `unittest` jobs green on 3.11 and 3.12; CodeQL
   and the free scanners stay green; PR #1 open, Draft, base `main`.
5. PR body refreshed with the observed head, test counts and check links (N38).

#### Run 9b (P0) — Make governance reachable from the supported entrypoint (Run 8 criterion 6)

1. `--governance-journal PATH`, `--governance-earlier-at <epoch>`, `--governance-later-at <epoch>`
   on `scripts/memecoin_research.py`, mutually exclusive with `--journal`, `--evaluate-journal`,
   `--save` and `--execution-notional`, reusing the existing bounded public candle reads.
2. The governance block is emitted in the report; a missing, unreadable or corrupt journal is
   an explicit refusal (`journal_unreadable` / `journal_corrupt`) with a non-zero exit code,
   never a zero-sample "pass".
3. Without the flags, the payload is byte-identical to current behaviour for equal input.
4. Tests: CLI-level acceptance, refusal, mutual-exclusion, and a test proving governance
   output cannot alter `eligible_for_paper`, `order_authorized`, screening reasons or
   shortlist order.
5. `bitpin/forecast_governance.py` added to the research workflow `push.paths` (N36) and a
   research smoke run confirmed on the new head.

#### Run 10 (P1) — Versioned scoring-weight schema (N33)

Add a stable weight-set identifier to `technical_opportunity` output without changing any
computed value, with tests pinning byte-compatibility of `score`, `weighting`,
`weighted_trend_total` and `trend_components`, and documentation that the identifier is
provenance, not calibration.

#### Run 11 (P1, larger) — Bridge research output to the paper-only fill simulation (G3)

Feed a recorded research snapshot's shortlist into `bitpin/paper_fill_simulation.py` with a
deterministic, offline input file, keeping the existing refusals (live intent, unknown
field, future data, stale snapshot) and proving no order endpoint or `LiveBroker` is
reachable.

#### Run 12 (P2, optional) — Operator-installed snapshot producer unit

`deploy/` unit and timer for `scripts/memecoin_research.py --save`, documented as inert
until the owner installs it. Unit files alone are not a deployment (N29).

#### Blocked — unchanged, not schedulable by an agent

- **G4/G6/G7:** no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. This sandbox cannot reach the public API at
  all (N32 re-confirmed), so no local probe can change that. `unknown` stays fail-closed.
- **G10:** the historical 40-item list must come from owner records.
- **Scheduling (N24):** the 12-hour cadence needs an owner-authorized automation or a
  default-branch workflow; both `schedule:` entries on this branch are inert.

### 11.6 Non-claims

- This pass changed documentation only; no capability moves to Done and no test or source
  file changed.
- 3057 tests with 1 failure are not "a green suite". The single failure is reported above
  with its local and CI links; it is not waived, skipped or reinterpreted as passing.
- A later green run would not show that any candidate is paper-eligible, that the baseline
  forecast is accurate, that simulated fills are realistic, or that research ranking has
  predictive value.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer or paid service was used or contacted. The only outbound request was an
  unauthenticated public `GET` that timed out; the repository is public, so no GitHub
  Actions minutes were purchased.

## 12. Read-only audit at HEAD `ae039dd` (scheduled run)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on
`feature/memecoin-intelligence-paper-first`. `AGENTS.md` and
`docs/OPENHANDS_INTEGRATION_FA.md` were read first. This pass changed no source file and
no test; it appends this section to the audit document. No exchange credential,
authenticated endpoint, live order path, deposit, withdrawal, transfer, or paid service
was used or contacted. The only outbound requests were one unauthenticated public `GET`
to the Bitpin markets endpoint (timed out after 25 s, exit 124) and unauthenticated
GitHub API reads.

Bottom line: the newest head is still **red**, `ae039dd` is a documentation commit on top
of the red `d4305b0`, and Run 9a from §11.5 was not started. No capability moves to Done.

### 12.1 Verified invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `ae039dd92e1796355af33a9088f5aea3913385ec` | — |
| PR #1 is open | `GET /repos/.../pulls/1` → `"state": "open"` | PASS |
| PR #1 remains Draft | `"draft": true` | PASS |
| PR #1 base is `main` | `base.ref = main` | PASS |
| PR #1 head is the permitted branch | `head.ref = feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha = ae039dd…` = `git rev-parse HEAD` | PASS |
| PR #1 is not merged | `"merged": false` | PASS |
| `main` untouched | `origin/main` = `fe41db420f1d95ffd14de9c38930e99591db5dd7`; never checked out | PASS |
| Working tree clean before the pass | `git status --porcelain` empty | PASS |
| Commit delta since the §11 audit | `git log d4305b0..HEAD` → 1 commit, documentation only | NOTE |

### 12.2 Test and CI evidence at `ae039dd`

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests -v
Ran 3057 tests in 131.903s
FAILED (failures=1, skipped=21)
```

Counts: **3057 unique tests**; local executions 3057 (3035 passed, 1 failed, 21 skipped,
exit code 1, 0 errors). Four `ERROR`-prefixed lines in the log are expected runtime
warnings printed by the code under test (`PUMP GUARD`, `TRADING HALTED`), not unittest
errors. Skip census unchanged from §11.2: 8 Linux root-only transaction integration,
6 legacy live confirmation disabled, 3 live confirmation unavailable, 2 legacy live-order
integration disabled, 1 `research/` not staged on the server, 1 Windows junction
regression. No skip is counted as a pass.

CI at `ae039dd`, conclusions read from the check-runs API:

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | **failure** | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52548526022/job/162584437448 |
| `unittest (3.12)` | **failure** | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52548526022/job/162584436875 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52548526038/job/162584435705 |
| `CodeQL` PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/162585482092 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52548525853/job/162584435200 |

CI matrix executions: 6114 (6070 passed, 2 failed, 42 skipped). The single failing test is
the same one named in §11.2 and fails identically locally, on 3.11 and on 3.12.

### 12.3 Capability status against the roadmap at `ae039dd`

| Roadmap section | State on `ae039dd` | Evidence |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | `bitpin/memecoin_market_data.py` public `markets()`, `tickers()`, `orderbook()` only |
| B. Discovery ingestion | Partial | public REST/WS + RSS-only news; no free on-chain contract mapping |
| C. Token and market risk gate | Implemented, fail-closed by construction | called from `bitpin/memecoin_research.py:14-19`; default providers `None` → `contract_risk_unknown` |
| D. Market integrity | Implemented | `bitpin/memecoin_research.py:428` calls `analyze_market_integrity` with explicit coverage labels |
| E. Opportunity scoring | Ranking only; no versioned weights (N33 open) | `bitpin/candle_analysis.py:258` inline `weights = {"1m": 1, "5m": 2, "15m": 3}` |
| F. Research / backtest / paper | Pieces exist and are individually reachable; **not connected end to end** (G3) | `research_forecast`, `research_forecast_journal`, `forecast_evaluation`, `research_snapshot` are reachable from `scripts/memecoin_research.py`; `paper_fill_simulation` only from `scripts/paper_fill_sim.py` |
| G. Independent risk governor | Paper CLI `Runner` only, by design | `bitpin/paper_first.py` |
| H. Learning and governance | **Module exists, unreachable, and still failing its own regression test** | `bitpin/forecast_governance.py`; see N39/N40 |

### 12.4 Findings of this pass

**N39 — Run 9a was not started; the head is still red.** Re-checked
by inspection and by execution: `bitpin/forecast_governance.py:63-66` still computes
`deltas[metric] = b - a` whenever both sides are non-`None`, without consulting the
`enough` flag computed on line 61. `test_insufficient_earlier_window_refuses_comparison`
therefore fails with `-0.85 != 'unavailable'` on all three interpreters. The documented
contract in `docs/FORECAST_GOVERNANCE_FA.md` ("اختلاف فقط وقتی عددی است که هر دو سمت مقدار
معتبر داشته باشند") already forbids this, so the defect is implementation drift, not a
contract dispute. `promotion_gate` still cannot promote, so this is a
correctness/consistency defect, not a trading-safety escape — but a red required check
invalidates any claim of a green suite.

**N40 — The governance capability is still unreachable, and its module still triggers no
research smoke run.** `grep -rn "compare_windows\|promotion_gate" --include=*.py .` outside
`tests/` matches only the defining module, and `grep -n governance scripts/memecoin_research.py`
returns nothing, so §11.5 Run 9b criterion 1 is unimplemented. Separately,
`bitpin/forecast_governance.py` is absent from the `push.paths` filters of
`.github/workflows/memecoin-research-manual.yml`, and the workflow-run list for this branch
contains no `Public market and RSS research` run for `724aec3`, `d4305b0` or `ae039dd`.
This is the fourth instance of the "tested primitive with no caller" pattern (after N19,
N29, N37).

**N41 — The PR body audit block lags the PR head by one documentation commit.** It cites
`d4305b0` as the audited head while the PR head is `ae039dd`. No described behavior changed,
so this is a documentation-accuracy defect only; it must be refreshed with observed values
in the run that changes described behavior, never with unobserved claims.

**N42 — This sandbox still cannot reach the public Bitpin API.** `curl --max-time 25` to
`https://api.bitpin.org/api/v1/mkt/markets/` exited 124 with no HTTP status. N32 is
re-confirmed: no live-data probe of `quote_volume_24h`, contract mapping, or ticker schema
can be produced from here, so G4/G6/G7 stay blocked regardless of further local runs.

### 12.5 Prioritized plan with acceptance criteria

Every run keeps `execution_mode="paper_only"`, `order_authorized=False`, imports no broker,
runner, wallet, notification, order or model module on the research path, adds focused
tests, runs the full suite, inspects the diff, and stops on a failed invariant.

#### Run 9a (P0, next) — Restore a green suite by correcting governance delta semantics

1. In `bitpin/forecast_governance.py`, derive every entry of `deltas` only when **both**
   windows report `verdict == descriptive_evidence_only`; otherwise the entry is the string
   `"unavailable"`. Per-window metrics and counts stay reported with their verdict so the
   refusal remains explainable, and no missing or refused metric becomes `0`.
2. Docstring and `docs/FORECAST_GOVERNANCE_FA.md` state the rule explicitly: a delta
   requires a verdict-bearing window pair; below-minimum windows are reported, never
   compared.
3. Tests: the failing test passes; a new test asserts no numeric delta is possible when the
   *later* window is `insufficient_sample`; a new test asserts per-window `verdict`,
   `resolved_count` and `record_count` are preserved alongside `unavailable` deltas; a test
   asserts `promotion_gate` returns `insufficient_evidence` for such a summary; a test
   asserts the refused-metric path never emits `0`.
4. Full local suite green with no new skip; both `unittest` jobs green on 3.11 and 3.12;
   CodeQL and the free scanners stay green; PR #1 open, Draft, base `main`.
5. PR body refreshed with the observed head, test counts and check links (N41).

#### Run 9b (P0) — Make governance reachable from the supported entrypoint

1. `--governance-journal PATH`, `--governance-earlier-at <epoch>`, `--governance-later-at <epoch>`
   on `scripts/memecoin_research.py`, mutually exclusive with `--journal`,
   `--evaluate-journal`, `--save` and `--execution-notional`, reusing the existing bounded
   public candle reads.
2. The governance block is emitted in the report; a missing, unreadable or corrupt journal is
   an explicit refusal (`journal_unreadable` / `journal_corrupt`) with a non-zero exit code,
   never a zero-sample "pass".
3. Without the flags the payload stays byte-identical to current behaviour for equal input.
4. Tests: CLI-level acceptance, refusal, mutual-exclusion, and a test proving governance
   output cannot alter `eligible_for_paper`, `order_authorized`, screening reasons or
   shortlist order.
5. `bitpin/forecast_governance.py` added to the research workflow `push.paths` (N40) and a
   research smoke run confirmed on the new head.

#### Run 10 (P1) — Versioned scoring-weight schema (N33)

Add a stable weight-set identifier to `technical_opportunity` output without changing any
computed value, with tests pinning byte-compatibility of `score`, `weighting`,
`weighted_trend_total` and `trend_components`, and documentation that the identifier is
provenance, not calibration.

#### Run 11 (P1, larger) — Bridge research output to the paper-only fill simulation (G3)

Feed a recorded research snapshot shortlist into `bitpin/paper_fill_simulation.py` through a
deterministic offline input file, keeping the existing refusals (live intent, unknown
field, future data, stale snapshot) and proving no order endpoint or `LiveBroker` is
reachable.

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

### 12.6 Non-claims

- This pass changed documentation only; no capability moves to Done and Run 9a is not
  started.
- 3057 local tests with 1 failure are not "a green suite". The failure is reported above
  with local and CI evidence; it is not waived, skipped or reinterpreted as passing.
- A future green run would not show that any candidate is paper-eligible, that the baseline
  forecast is accurate, that simulated fills are realistic, or that research ranking has
  predictive value.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer or paid service was used or contacted. Public read-only data only; the
  repository is public, so no GitHub Actions minutes were purchased.
