# OpenHands read-only audit and prioritized plan — 2026-12-28

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch. No source file was changed. No exchange credential, authenticated endpoint, live
order path, paid service, deposit, withdrawal, or transfer was used or contacted.

This audit re-verifies the 2026-12-27 audit, corrects one security-status claim, and
re-orders the next implementation runs. It does not mark any product capability Done.

## 1. Verified invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `29d901da3f64bed5f56048ae70c1c6f05fd1bd17` | — |
| PR #1 is open | `GET /repos/.../pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=29d901d...` = branch HEAD | PASS |
| PR #1 is not merged | `merged=false` | PASS |
| Working tree clean before audit | `git status --porcelain` empty | PASS |
| `main` not checked out or modified | local branch state unchanged | PASS |

## 2. Test evidence

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests -v
Ran 2824 tests in 127.809s
OK (skipped=21)
```

CI on HEAD `29d901d`:

| Workflow | Result | Evidence | Link |
|---|---|---|---|
| Python tests (3.11) | success | `Ran 2824 tests in 82.150s`, `OK (skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52164378454 |
| Python tests (3.12) | success | `Ran 2824 tests in 74.381s`, `OK (skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52164378454 |
| Free security scans | success | — | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52164378376 |
| CodeQL analysis workflow | success (analysis completed) | — | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52164378444 |

Counts: **2824 unique tests**. Local run: 2824 executions (2803 passed, 21 skipped,
0 failed). CI matrix: 5648 executions (5606 passed, 42 skipped, 0 failed). No skip is
counted as a pass.

Skipped tests by reason:

| Count | Reason |
|---:|---|
| 8 | Linux root-only transaction integration |
| 6 | Legacy live confirmation behavior disabled in the paper-first build |
| 3 | Live confirmation intentionally unavailable in the paper-first build |
| 2 | Legacy live-order integration intentionally disabled |
| 1 | Server staging path (`research/` not copied to the server) |
| 1 | Windows junction regression |

## 3. Security-status correction — CodeQL PR check is failing

The 2026-12-27 audit reported security checks as green. That was incomplete: the
**CodeQL analysis workflow** succeeded, but the GitHub Advanced Security **`CodeQL` PR
check failed** on both `31c0aa9` and `29d901d`.

Evidence from `gh pr checks 1`:

```
CodeQL               fail   2s   https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/161305143568
Analyze Python code  pass         https://github.com/.../actions/runs/52164378444/job/161304486059
Free security scanners pass      https://github.com/.../actions/runs/52164378376/job/161304486005
unittest (3.11)      pass         https://github.com/.../actions/runs/52164378454/job/161304486191
unittest (3.12)      pass         https://github.com/.../actions/runs/52164378454/job/161304486625
```

Check-run annotation:

- Alert title: **Use of a broken or weak cryptographic hashing algorithm on sensitive data**
- Rule: `py/weak-sensitive-data-hashing`; severity: **high**; 1 new alert
- Location: `bitpin/api.py:180`, the `hmac.new(..., hashlib.sha3_256)` call inside
  `key_fingerprint`
- The inline `# codeql[py/weak-sensitive-data-hashing]` comments on this branch did not
  suppress the alert in the PR check.

Impact: PR #1 currently has one failing required check. Any statement that the current
head is fully verified is incorrect until this check passes.

## 4. Implemented surface verified by inspection

- Market data: `BitpinReadOnlyMarketData` uses public `markets()`, `tickers()`,
  `orderbook()`, optional `matches()`, and optional `candles()`; it records local fetch
  time, ticker age, spread, top-of-book depth, bounded book levels, six candle timeframes,
  REST/WebSocket/rest-poll trade samples, and explicit `volume_status`.
- Screening: `screen_candidate` enforces symbol membership in the live Bitpin catalogue,
  Decimal range checks, staleness, spread, 24h quote volume, and both depth thresholds.
- Research cycle: `MemecoinResearchCycle` composes screening, RSS-only news risk,
  token-risk gating, multi-timeframe analysis, market integrity, research ranking,
  catalogue/snapshot coverage, and a shortlist that requires independent paper eligibility.
- Paper safety: `paper_first.py` re-validates the concrete `Runner` + `PaperBroker` and
  both `mode == "paper"` values at the cycle boundary. `scripts/run_bot.py::cmd_live`
  exits immediately. `api.py` sets `LIVE_ORDER_EXECUTION_ENABLED=False` and rejects order
  POST/DELETE plus `place_order`/`cancel_order`.
- Research isolation: AST inspection of `memecoin_research.py`, `memecoin_policy.py`,
  `memecoin_market_data.py`, `market_integrity.py`, `candle_analysis.py`, `news_risk.py`,
  `token_risk.py`, and `contract_evidence.py` finds no import of broker, runner, API,
  wallet, or notification modules.

## 5. Gap status versus the 2026-12-27 audit

| ID | Gap | Status on 2026-12-28 |
|---|---|---|
| G0 | PR #1 has a failing high-severity CodeQL check | **New / open**; corrected in §3 |
| G1 | No notional-based order-book execution feasibility or round-trip cost model | Open; no matching module or tests |
| G2 | No forecast-to-outcome journal or calibration loop | Open; `evidence_statistics.py` scores external rows, not research forecasts |
| G3 | Research cycle is not connected to any paper fill simulation | Open; documented as a separate prerequisite |
| G4 | No live evidence-producing path to paper eligibility | Open; `quote_volume_24h` is unknown and contract risk is unverified, so screening fails closed by construction |
| G5 | Memecoin research absent from panel/dashboard | Open; no `memecoin` reference in `bitpin/panel_*.py` |
| G6 | Contract-risk source unavailable under zero-cost constraints | Blocked; needs an independently auditable asset→network→contract mapping |
| G7 | 24h quote-turnover schema unproven | Blocked; ticker rows lack volume fields and candle volume unit is unproven |
| G8 | No durable research history | Open; CLI prints JSON and CI artifacts expire |
| G9 | PR #1 body is stale | New; body says the live CLI still exists and is not globally disabled, while the branch disables `cmd_live` and order endpoints |
| G10 | Historical 40-customization list unrecovered | Scope blocker; the traceability matrix says the list must not be invented |

## 6. Prioritized implementation plan

Each run must keep `execution_mode="paper_only"` and `order_authorized=False`, must not
weaken fail-closed gates, must not import `LiveBroker`/order paths, and must add focused
tests plus a full-suite run before committing to the permitted branch.

### Run 2 (P0) — Remediate the CodeQL high-severity alert (G0)

This is a verification blocker, not a product feature. It must be fixed properly, not by
suppressing or renaming around the query.

Acceptance criteria:

1. `key_fingerprint` no longer feeds a secret into a bare fast hash. Use a recognized slow
   KDF with an explicit work factor and a documented, fixed domain-separation salt, or
   replace the cache-identity mechanism with one that does not store or derive from the
   raw key in a weak form.
2. Output remains deterministic and stable across restarts, distinct for distinct keys,
   fixed length, and never contains or logs the raw key.
3. New tests cover determinism, key separation, output format, and absence of the raw key
   in the token-cache file and `repr`.
4. `gh pr checks 1` shows the `CodeQL` check passing.
5. Python 3.11/3.12 CI green; full local suite green; no new skip; no change to order
   guards, auth flow, or live-path behaviour.

### Run 3 (P0) — Order-book execution feasibility and round-trip cost (G1)

Add a pure, deterministic module (working name `bitpin/execution_feasibility.py`) that
consumes an already-collected snapshot and a target notional.

Acceptance criteria:

1. Walks ask levels for a simulated taker buy and bid levels for the simulated exit;
   reports filled base/quote, VWAP, unfilled remainder, depth-limited partial fill,
   slippage bps versus mid, modelled taker fee, and total round-trip cost in bps.
2. Fails closed with a named status (`insufficient_depth`, `invalid_book`, `stale_book`,
   `unknown_price`, `invalid_notional`) instead of inventing liquidity. No value is
   derived from base volume or candle volume.
3. Result carries `execution_mode="paper_only"`, `order_authorized=False`, model version,
   assumptions, and limitations. It never mutates screening eligibility.
4. The research report exposes the result per candidate as descriptive data; a test proves
   changing the notional or depth cannot flip `eligible_for_paper`.
5. Tests cover full fill, depth-limited partial fill, crossed/empty book, stale
   observation, non-representable and negative notional, and malformed level rows.
6. Python 3.11/3.12 CI green; full local suite green; no new skip.

### Run 4 (P0) — Research forecast journal (G8)

Append-only JSONL journal with schema version, run identity, and record-level provenance.

Acceptance criteria: idempotent append keyed by `(symbol, issued_at)`; corrupt or truncated
lines reported, not silently dropped; every record carries `execution_mode="paper_only"`
and `order_authorized=false`; no secrets or absolute host paths; deterministic output for
equal input; state confined to an explicit research directory.

### Run 5 (P1) — Horizon outcome evaluation and calibration (G2)

Resolve journal records whose horizon elapsed against later public closes only.

Acceptance criteria: unresolved records reported as `unresolved_missing_price` or
`unresolved_stale`, never dropped; reports hit rate, median forward return, rank statistic,
sample counts, and coverage; refuses a verdict when the sample is too small; explicitly
states that results are research evidence, not a profitability claim or trade
authorization.

### Run 6 (P1) — Paper-only staged fill simulation (G3)

Deterministic simulator over recorded snapshots using the Run 3 cost model, with a virtual
ledger.

Acceptance criteria: fee, slippage, depth cap, partial fill, and latency modelled with
labelled assumptions; state stored separately from live/paper-runner state; refuses
non-paper inputs; tests prove no order endpoint or `LiveBroker` is reachable.

### Run 7 (P2) — Panel research/opportunity view and drift reporting (G5)

Read-only dashboard section fed by the journal summary, with freshness/stale indicators,
no secret display, no order controls, and preserved Paper/Live separation.

### Documentation upkeep

Update the PR #1 body (G9) in the run that changes the described behavior, and keep the
traceability matrix evidence current. Do not mark a matrix row Done from documentation
alone.

### Blocked — not schedulable by an agent without owner input or a new verified source

- **G4/G6/G7:** producing genuine paper eligibility needs an auditable asset→network→
  contract mapping and a provably complete 24h quote-turnover source. Both are currently
  unavailable under zero-cost, no-credential constraints. `unknown` must stay fail-closed.
- **G10:** the historical 40-customization list must be recovered from owner records or
  explicitly replaced by the owner. It must not be invented.
- **12-hour OpenHands Cloud automation:** requires an owner session and explicit GitHub
  authorization. The existing read-only `autonomous-development-supervisor.yml` already
  runs every 12 hours and is independent of this agent.

## 7. Non-claims

- No product capability is marked Done by this audit.
- A green unit suite does not show that any candidate is paper-eligible, that fills are
  realistic, or that research ranking has predictive value.
- The successful CodeQL analysis workflow does not mean the PR security check passed; §3
  documents the failing check.
- No API key, token, wallet data, order endpoint, or paid service was used. Public data
  only.

## 8. Independent re-verification (run 2, later same day)

A second read-only pass re-verified §1–§6 against HEAD `c208507` and found the audit still
accurate. No source file was changed. Re-verified evidence:

| Check | Evidence | Result |
|---|---|---|
| Branch / PR head match | `git rev-parse HEAD` = PR `head.sha` = `c208507` | PASS |
| PR #1 open + Draft + base `main` | `state=open`, `draft=true`, `base.ref=main` | PASS |
| `main` untouched | local `main` = `origin/main` = `fe41db4` | PASS |
| Full suite | `Ran 2824 tests in 129.179s`, `OK (skipped=21)` | PASS |
| `CodeQL` PR check | still `fail`, `bitpin/api.py:180`, `py/weak-sensitive-data-hashing`, high | FAIL (G0 open) |

Exact skip census (21, unchanged): 8 Linux root-only transaction integration, 6 legacy live
confirmation disabled, 3 live confirmation intentionally unavailable, 2 legacy live-order
integration disabled, 1 `research/` not copied to server, 1 Windows junction regression.

### New findings not covered by §1–§7

**N1 — The G0 fix has a state-migration coupling that §6 omits.** `key_fingerprint` is not
only the token-cache tag (`TokenManager._fp`, `bitpin/api.py:349`); `account_fingerprint`
(`scripts/run_bot.py:255`) derives the live state-dir account binding from it and stores it
in `state_dir/<account file>`. Changing the digest algorithm therefore invalidates any
existing binding and would hard-stop with a "different account" error on a future live
deployment. No test pins a literal digest (`tests/test_runner.py` asserts only determinism,
order-independence and distinctness), so the suite will stay green and cannot catch this.
Run 2 must therefore: keep one shared implementation, document the one-time re-bind, and
add a test asserting the binding mismatch path still fails closed rather than silently
accepting a changed digest.

**N2 — The 15-minute research cron is zero-cost but not free of external effects.** The
repository is public, so Actions minutes are not billed. Remaining real limits: scheduled
workflows are auto-disabled after 60 days of repository inactivity, and each run issues
real public Bitpin REST/WebSocket requests (observed runtimes 3–23 min). No action needed
this run; it must not be described as "free compute" without the public-repo condition.

**N3 — Run 3 (G1) needs no new network surface.** `candidate_snapshot` already returns
`bid_levels`/`ask_levels` as `(price_str, amount_str)` tuples plus `best_bid`, `best_ask`,
`mid_price`, `observed_at`, `ticker_age_seconds`, `depth_levels`, `execution_mode`, and
`order_authorized`. An execution-feasibility module can therefore be a pure function over
an existing snapshot, keeping the research path offline and testable without mocks.

The prioritized plan in §6 is unchanged: Run 2 (G0) is still the only blocking item, and
Run 3 (G1) is the highest-value product capability that is safe to build with public data.

## 9. Third read-only pass (run 3)

Scope identical to §1–§8: read-only. No source file, workflow, or test was changed in
this run. No credential, authenticated endpoint, order path, deposit, withdrawal,
transfer, or paid service was used.

### 9.1 Invariants re-checked

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `1c1a06cf8f158b0f1959ff50b9caf8b52ee910a8` | — |
| PR #1 state | API `pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base / head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head | `head.sha=1c1a06c...` = local HEAD | PASS |
| `main` untouched | local `main` = `origin/main` = `fe41db4` | PASS |
| Working tree before audit | `git status --porcelain` empty | PASS |

### 9.2 Test evidence

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests
Ran 2824 tests in 127.507s
OK (skipped=21)
```

Focused memecoin/paper surface:

```
python -m unittest tests.test_memecoin_market_data tests.test_memecoin_policy \
    tests.test_memecoin_research tests.test_memecoin_research_cli tests.test_paper_first
Ran 112 tests in 0.078s
OK
```

CI on HEAD `1c1a06c` (run started 2026-12-28T03:11Z, about 53 minutes before this audit):

| Check | Result | Link |
|---|---|---|
| unittest (3.11) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52214796901/job/161466778599 |
| unittest (3.12) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52214796901/job/161466778196 |
| Analyze Python code | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52214796868/job/161466778176 |
| Free security scanners | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52214796934/job/161466778569 |
| CodeQL (PR gate) | **fail** | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/161467284446 |

Counts: **2824 unique tests**, 2824 local executions (2803 passed, 21 skipped, 0 failed).
Skipped tests are not counted as passes. The 21-skip census is unchanged from §2.

### 9.3 G0 re-confirmed with the check-run annotation

`GET /check-runs/161467284446` → `name=CodeQL`, `conclusion=failure`,
`output.title="1 new alert including 1 high severity security vulnerability"`.
`GET /check-runs/161467284446/annotations` → `path=bitpin/api.py`, `start_line=180`,
`level=failure`, message "*Sensitive data (password) is used in a hashing algorithm
(SHA3256) ... not a computationally expensive hash function*".

Additional operational note: `GET /repos/.../code-scanning/alerts` returns
`403 Resource not accessible by integration` for the token available to this agent.
Therefore acceptance criterion 4 of Run 2 must be verified through `gh pr checks 1`
plus the check-run annotation, not through the alerts API.

### 9.4 Gap status re-checked by inspection

| ID | Status on run 3 | Evidence |
|---|---|---|
| G0 | Open, blocking | §9.3 |
| G1 (execution feasibility / round-trip cost) | Open | `grep -n "notional\|execution_feasib\|round_trip\|slippage_bps" bitpin/memecoin_*.py bitpin/market_integrity.py scripts/memecoin_research.py` → no match |
| G2 (forecast→outcome calibration) | Open | no research forecast journal exists to resolve |
| G3 (research→paper fill simulation) | Open | `paper_first.py` guards the Runner cycle only; no research-driven simulation |
| G4 (live evidence for paper eligibility) | Blocked | token-risk and 24h turnover stay unknown, so eligibility fails closed by construction |
| G5 (panel view) | Open | `grep -rl memecoin bitpin/` → only market-data, policy, research, news_risk modules |
| G6 / G7 | Blocked | need an auditable contract mapping and a provable 24h quote-turnover source |
| G8 (durable research history) | Open | no JSONL research journal module; CLI prints JSON only |
| G9 (stale PR body) | Open | PR body still describes the live CLI as available |
| G10 (historical 40-item list) | Blocked | requires owner records |

### 9.5 New finding

**N4 — the memecoin research workflow is scheduled every 15 minutes.**
`.github/workflows/memecoin-research-manual.yml` uses `cron: "*/15 * * * *"`, i.e. up to
96 full-market research cycles per day. Each cycle issues real public Bitpin REST and
WebSocket requests across up to 100 symbols. This is zero-cost on a public repository, but
it is a real external side effect and a politeness/rate-limit risk, and it is far more
frequent than the 12-hour mission cadence. It is documented here, not changed: modifying
the schedule is a separate, owner-visible decision and is unrelated to the next product
capability.

### 9.6 Plan for the next runs (unchanged ordering)

Run 2 (P0, next) — remediate G0 in `bitpin/api.py::key_fingerprint` without suppressing
the CodeQL query, keeping one shared implementation so `account_fingerprint`
(`scripts/run_bot.py:255`) stays consistent, and adding a test that the state-dir account
binding still fails closed when the fingerprint changes (see N1). Acceptance criteria are
§6 Run 2, with criterion 4 verified through the PR check as described in §9.3.

Run 3 (P0) — `bitpin/execution_feasibility.py`, a pure function over an existing
`candidate_snapshot`. Acceptance criteria are §6 Run 3. N3 confirms no new network
surface is required: `candidate_snapshot` already returns `bid_levels`/`ask_levels`,
`best_bid`, `best_ask`, `mid_price`, `observed_at`, `ticker_age_seconds`, and
`depth_levels`, and the research report already embeds that snapshot per candidate.

### 9.7 Non-claims

- No capability is marked Done. No code was changed in this run.
- The green unit suite and the green 3.11/3.12 matrix do not mean any candidate is
  paper-eligible or that simulated fills are realistic.
- PR #1 remains blocked from a fully-verified status by the failing `CodeQL` check.
- No secret, credential, wallet, order endpoint, or paid service was used.

## 10. Fourth read-only pass (run 4, 2026-12-28T05:0xZ)

Scope identical to §1–§9: read-only. No source, test, or workflow file was changed. No
credential, authenticated endpoint, order path, deposit, withdrawal, transfer, or paid
service was used. Public read-only data only.

### 10.1 Invariants re-checked

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `a85a475d4b216c5a2c7bcbda639bc4e137d8d1cd` | — |
| PR #1 state | `pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base / head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head | `head.sha=a85a475d...` = local HEAD | PASS |
| `main` untouched | local `main` = `origin/main` = `fe41db42` | PASS |
| Working tree before audit | `git status --porcelain` empty | PASS |

### 10.2 Test evidence

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests
Ran 2824 tests in 127.961s
OK (skipped=21)
```

CI on HEAD `a85a475` (run started 2026-12-28T04:06Z):

| Check | Result | Link |
|---|---|---|
| unittest (3.11) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52221684500/job/161488852342 |
| unittest (3.12) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52221684500/job/161488851963 |
| Analyze Python code | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52221684504/job/161488851872 |
| Free security scanners | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52221684498/job/161488852119 |
| CodeQL (PR gate) | **fail** | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/161489532527 |

Counts: **2824 unique tests**, 2824 local executions (2803 passed, 21 skipped, 0 failed).
Skipped tests are not counted as passes. The 21-skip census is unchanged from §2.

### 10.3 G0 re-confirmed on `a85a475`

`GET /commits/a85a475/check-runs` → `CodeQL`, `conclusion=failure`.
`GET /check-runs/161489532527/annotations` → `path=bitpin/api.py`, `start_line=180`,
`annotation_level=failure`, message repeated three times: *"Sensitive data (password) is
used in a hashing algorithm (SHA3256) that is insecure for password hashing, since it is
not a computationally expensive hash function."*

The inline `# codeql[...]` comments at `bitpin/api.py:173-181` still do not suppress the
query. G0 remains the only blocking verification item.

### 10.4 Gap re-check with exact evidence

| ID | Status on run 4 | Evidence |
|---|---|---|
| G0 | Open, blocking | §10.3 |
| G1 (execution feasibility / round-trip cost) | Open | `grep -rn "notional\|round_trip\|slippage_bps\|execution_feasib" bitpin/memecoin_*.py bitpin/market_integrity.py` → no match |
| G2 (forecast→outcome calibration) | Open | no research forecast journal exists to resolve |
| G3 (research→paper fill simulation) | Open | `bitpin/paper_first.py` validates a `Runner`+`PaperBroker` pair only; nothing consumes research results |
| G4 (live evidence for paper eligibility) | Blocked | `bitpin/memecoin_market_data.py:19` reads turnover from one ticker key only (`_QUOTE_VOLUME_KEYS = ("quote_volume_24h",)`); the row is absent, so `quote_volume_24h=None` → `quote_volume_unknown` rejection in `MemecoinResearchCycle.run` |
| G5 (panel view) | Open | `grep -rl memecoin bitpin/panel_*.py` → no files |
| G6 (contract-risk source) | Blocked | `contract_risk_provider` defaults to `"unknown"` → `contract_risk_unknown` rejection |
| G7 (24h turnover schema) | Blocked | same evidence as G4; no provable turnover field |
| G8 (durable research history) | Open | `bitpin/market_journal.py` journals market research, not memecoin forecasts; the research CLI prints JSON only |
| G9 (stale PR body) | Open | PR body still states the live CLI "still exists and is gated by credentials and explicit live confirmation", while `scripts/run_bot.py:969-970` (`cmd_live`) calls `die(...)` on its first line |
| G10 (historical 40-item list) | Blocked | requires owner records |
| **G11 (new) research isolation is not tested** | **Open** | no test asserts that `memecoin_*.py`, `market_integrity.py`, `candle_analysis.py`, `news_risk.py`, `token_risk.py`, `contract_evidence.py` avoid broker/API/runner/wallet imports; §4 and §9.4 verified this by manual AST inspection only |

### 10.5 New findings

**N5 — traceability-matrix drift.** `docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` still pins its
baseline to `641b6f71…`, and row 10 says the CI acceptance of `bitpin/market_regime.py` "must
still be confirmed". That module and its tests exist and are covered by the green suite at
`a85a475`. Documentation drift only; no code defect. Refresh it in the run that first closes
a matrix row.

**N6 — G4/G7 cannot be unblocked by code alone.** The adapter accepts exactly one turnover
key name. Bitpin's public ticker rows do not carry it, so the value stays `None` and the
screen fails closed by construction. Any future code change that derives turnover from
candle volume or a bounded trade sample would be inventing data and must be rejected in
review.

**N7 — Run 3 (G1) must not reuse `bitpin/markets.py::simulate_leg`.** That helper already
walks the book with a taker fee, but `bitpin/markets.py:21` does `from .api import
atomic_write_json, read_json`, so importing it from a research module would transitively
pull in the credentialed API client and break the research-isolation property. Run 3 must
implement a self-contained Decimal book walk over the `(price_str, amount_str)` snapshot
levels. Fee inputs are already available without new configuration:
`DEFAULT_TAKER_FEE = 0.0035`, `DEFAULT_MAKER_FEE = 0.003`, config `fee_rate = 0.0035`.

**N8 — G11 makes N7 enforceable.** Because isolation is currently proven only by manual
inspection, the Run 3 change can silently break it. Run 3 therefore also adds an AST-based
test that pins the research module import allowlist.

### 10.6 Plan for the next run (unchanged ordering, one addition)

Run 2 (P0, next) — remediate G0 exactly as specified in §6 Run 2, with the state-binding
constraint from N1, verified through the PR check as described in §9.3.

Run 3 (P0) — `bitpin/execution_feasibility.py` per §6 Run 3, plus the N7 self-contained
book walk and the N8 import-isolation test.

Runs 4–7 and the blocked items are unchanged from §6.

### 10.7 Non-claims

- No capability is marked Done. No product code was changed in this run.
- The green local suite and the green 3.11/3.12 matrix do not mean any candidate is
  paper-eligible or that simulated fills would be realistic.
- PR #1 remains blocked from a fully-verified status by the failing `CodeQL` check.
- No secret, credential, wallet, order endpoint, or paid service was used.

## 11. Fifth read-only pass and next-run plan (run 5, 2026-12-28T07:06Z)

Scope: read-only. No product source, test, or workflow file was changed. No credential,
authenticated endpoint, order path, deposit, withdrawal, transfer, or paid service was
used. Public read-only data only.

### 11.1 Invariants re-checked

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `27c5974b3185fa79faccccdcb3d8445774d85be9` | — |
| PR #1 state | `pulls/1` → `state=open`, `draft=true` | PASS |
| PR #1 base / head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head | `head.sha=27c5974b...` = local HEAD | PASS |
| `main` untouched | local `main` = `origin/main` = `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree before audit | `git status --porcelain` empty | PASS |

### 11.2 Test evidence

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests -v
Ran 2830 tests in 131.289s
OK (skipped=21)
```

CI on HEAD `27c5974` (run created 2026-12-28T06:14:58Z):

| Check | Result | Evidence | Link |
|---|---|---|---|
| unittest (3.11) | pass | `Ran 2830 tests in 59.894s`, `OK (skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52237837570/job/161540194580 |
| unittest (3.12) | pass | `Ran 2830 tests in 79.632s`, `OK (skipped=21)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52237837570/job/161540194301 |
| Analyze Python code | pass | — | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52237837636/job/161540195147 |
| Free security scanners | pass | — | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52237837697/job/161540194988 |
| CodeQL (PR gate) | pass | — | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/161540787833 |

Counts: **2830 unique tests**. Local: 2830 executions (2809 passed, 21 skipped, 0 failed).
CI matrix: 5660 executions (5618 passed, 42 skipped, 0 failed). No skip is counted as a
pass. The 21-skip census is unchanged from §2.

### 11.3 G0 is closed

`bitpin/api.py::key_fingerprint` now derives the cache identity with
`hashlib.pbkdf2_hmac("sha256", ..., FINGERPRINT_SALT, FINGERPRINT_ITERATIONS=210_000,
dklen=16)`. The weak construct was removed, not suppressed: no `codeql[...]` annotation
remains, and `tests/test_api.py` pins the work factor, the domain-separation salt,
determinism, the 32-hex format, key separation, and the absence of the raw key. The
`CodeQL` PR check passes on `27c5974`. Run 2 acceptance criteria (§6) 1–5 are met. `main`
still reports the old digest behaviour; the change is only on the permitted branch.

### 11.4 Gap status re-checked by inspection

| ID | Status on run 5 | Evidence |
|---|---|---|
| G0 (CodeQL high alert) | **Closed** | §11.3 |
| G1 (order-book feasibility / round-trip cost) | Open | no `bitpin/execution_feasibility.py`; the only `notional` hits in `bitpin/` are the price-model backtests in `bitpin/backtest.py`, none walks the snapshot book |
| G2 (forecast→outcome calibration) | Open | no calibration/forecast module under `bitpin/`; `evidence_statistics.py` scores externally supplied rows |
| G3 (research→paper fill simulation) | Open | `bitpin/paper_first.py` validates a `Runner` + `PaperBroker` pair only; no research consumer |
| G4 / G7 (live paper eligibility, 24h turnover) | Blocked | `bitpin/memecoin_market_data.py:19` reads one ticker key (`quote_volume_24h`); the public row lacks it → `quote_volume_unknown` rejection by construction |
| G5 (panel/dashboard research view) | Open | `grep -rl memecoin bitpin/panel_*.py bitpin/static/*.js` → no files |
| G6 (contract-risk source) | Blocked | `contract_risk_provider=None` → `contract_risk_unknown` |
| G8 (durable research history) | Open | no research journal module; `scripts/memecoin_research.py` exposes only `--format json|text` and no output path |
| G9 (stale PR body) | **Closed in this run** | PR #1 body corrected to describe the paper-only build (§11.8) |
| G10 (historical 40-item list) | Blocked | requires owner records |
| G11 (research isolation untested) | Open | no runtime or AST isolation test; see §11.5 |

### 11.5 New finding N9 — the isolation invariant needs an exact definition

Manual import edges of the research modules: `memecoin_research` imports only
`.candle_analysis`, `.contract_evidence`, `.market_integrity`, `.memecoin_policy`,
`.news_risk`, `.token_risk`; `news_risk` imports `.memecoin_policy` and `.news`;
`memecoin_market_data` imports `.markets` (`parse_book`, `parse_symbol`). Because
`bitpin/markets.py:21` does `from .api import atomic_write_json, read_json`,
`bitpin.memecoin_market_data` transitively loads `bitpin.api`, whose order methods are
gated by `LIVE_ORDER_EXECUTION_ENABLED = False`.

Measured in this sandbox:

```
import bitpin.memecoin_research
  → bitpin.broker / bitpin.runner / bitpin.notify / bitpin.paper_first / bitpin.llm: absent
  → bitpin.api: absent, bitpin.markets: absent
import bitpin.memecoin_market_data
  → bitpin.api: present (through .markets)
```

So §4's phrasing ("no import of ... API ... modules") is imprecise for the adapter. The
enforceable invariant for the G11 test is: after importing every research module, none of
`bitpin.broker`, `bitpin.runner`, `bitpin.notify`, `bitpin.paper_first`, `bitpin.llm`,
`bitpin.capital`, `bitpin.risk` is in `sys.modules`. A "no `bitpin.api`" assertion would be
false today and would push a future agent to break the adapter instead of pinning the real
boundary.

### 11.6 Plan for the next run (Run 3, P0) — G1 + G11

Add `bitpin/execution_feasibility.py`: a pure, deterministic, stdlib-only Decimal function
over an already-collected snapshot and a target notional. It must not import
`bitpin.markets`, `bitpin.api`, `bitpin.broker`, or `bitpin.runner` (N7), and must not
fetch anything.

Acceptance criteria:

1. Simulated taker buy walks `ask_levels`; simulated exit walks `bid_levels`. The result
   reports filled base and quote, entry VWAP, exit VWAP, unfilled remainder, partial-fill
   flag, slippage bps versus `mid_price` on both legs, modelled taker fee, and total
   round-trip cost in bps.
2. Fails closed with a named status (`invalid_book`, `crossed_book`, `empty_book`,
   `stale_book`, `unknown_price`, `invalid_notional`, `insufficient_depth`) instead of
   inventing liquidity. Nothing is derived from base volume, candle volume, or the
   bounded trade sample.
3. Output carries `execution_mode="paper_only"`, `order_authorized=False`, a model version,
   explicit assumptions, and a limitations list; it never mutates screening eligibility.
4. `MemecoinResearchCycle` exposes the result per candidate as descriptive data (notional
   optional; when unset the status is `not_simulated`), and a test proves that changing the
   notional or the depth cannot change `eligible_for_paper` or `order_authorized`.
5. Tests cover: full fill, depth-limited partial fill, empty book, crossed book, stale
   observation, zero/negative/NaN/non-Decimal notional, malformed level rows, and fee
   monotonicity. Decimal accepted as `str`/`Decimal` only; floats rejected.
6. G11 isolation test: after importing all research modules, none of
   `bitpin.broker`, `bitpin.runner`, `bitpin.notify`, `bitpin.paper_first`, `bitpin.llm`,
   `bitpin.capital`, `bitpin.risk` appears in `sys.modules`; direct-import allowlist pinned
   for `bitpin/execution_feasibility.py`.
7. Full local suite green, no new skip, no change to order guards, auth, or live paths;
   Python 3.11/3.12 CI green; PR #1 still open, Draft, base `main`.

Runs 4–7 (G8 research journal, G2 calibration, G3 paper fill simulation, G5 panel view)
keep the criteria in §6. G4/G6/G7/G10 stay blocked exactly as in §6.

### 11.7 Non-claims

- No product capability is marked Done. No product code was changed in this run.
- 2830 green tests do not show that any candidate is paper-eligible, that fills are
  realistic, or that research ranking has predictive value.
- G0 being closed removes a verification blocker; it is not evidence about trading quality.
- No secret, credential, wallet, order endpoint, or paid service was used.

### 11.8 Documentation upkeep in this run

PR #1's body claimed the upstream `live` CLI "still exists and is gated by credentials and
explicit live confirmation". On this branch `scripts/run_bot.py::cmd_live` exits on its
first line and `bitpin/api.py` rejects order POST/DELETE and `place_order`/`cancel_order`
with `LIVE_ORDER_EXECUTION_ENABLED = False`. The bullet was corrected so the description
matches the branch. No other PR body section changed, and the PR remains open and Draft.

## 12. Sixth read-only pass (first run of the continuous mission) — 2026-12-28T08:0xZ

Scope: read-only audit. No product source, test, or workflow file was changed by this
pass. No exchange credential, authenticated endpoint, order path, deposit, withdrawal,
transfer, or paid service was used or contacted. Public read-only data only.

Purpose: independently re-verify the state after Run 3 (`7fd264e`), confirm which gaps
from §11 are genuinely closed, and pin the next run's scope and acceptance criteria.

### 12.1 Invariants re-checked

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `7fd264eadf98b593793589f52b7035058d195c59` | — |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base / head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head | `head.sha=7fd264e…` = local HEAD | PASS |
| `main` untouched | local `main` = `origin/main` = `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree before audit | `git status --porcelain` empty | PASS |
| No credential-bearing file touched | audit read only; no `config.json`, `api.txt`, token cache read | PASS |

### 12.2 Test evidence

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests
Ran 2864 tests in 132.042s
OK (skipped=21)          # exit 0
```

Verbose re-run for the skip census: `Ran 2864 tests in 131.771s`, `OK (skipped=21)`.

Counts: **2864 unique tests**; 2864 local executions = 2843 passed + 21 skipped, 0
failed, 0 errors. A skip is never counted as a pass. Run 3 added 34 tests to the 2830
recorded in §11.2 (24 in `tests/test_execution_feasibility.py`, 4 in
`tests/test_research_isolation.py`, remainder in the research-cycle tests).

Skip census (21, unchanged from §2/§11.6): 8 Linux root-only transaction integration,
6 legacy live confirmation disabled in the paper-first branch, 3 live confirmation
intentionally unavailable, 2 legacy live-order integration disabled, 1 `research/` not
copied to the server, 1 Windows junction regression. No new skip.

CI on HEAD `7fd264e` (all workflows completed successfully):

| Check | Result | Link |
|---|---|---|
| unittest (3.11) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52247869771/job/161572031687 |
| unittest (3.12) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52247869771/job/161572032027 |
| Analyze Python code | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52247869583/job/161572031423 |
| Free security scanners | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52247869594/job/161572031493 |
| CodeQL (PR gate) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/161572736914 |
| Public market and RSS research | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52247863420/job/161572011555 |

### 12.3 Gap status after Run 3

| ID | Gap | Status on this pass | Evidence |
|---|---|---|---|
| G0 | CodeQL high-severity alert | **Closed** | CodeQL PR gate green on `7fd264e` (§12.2) |
| G1 | Order-book feasibility / round-trip cost | **Closed** | `bitpin/execution_feasibility.py` (365 lines) + 24 tests; wired into `MemecoinResearchCycle`; fee constant pinned to `bitpin.markets.DEFAULT_TAKER_FEE` |
| G2 | Forecast→outcome calibration | Open | `evidence_statistics.py` scores caller-supplied 3-class rows (`score_predictions`); no research forecast exists to resolve |
| G3 | Research→paper fill simulation | Open | `paper_first.py` exposes `validate_paper_runner`/`guard_paper_runner`/`run_paper_cycle` only; no research consumer, no virtual ledger |
| G4 / G7 | Live turnover, 24h schema | Blocked | unchanged from §11.4 |
| G5 | Panel/dashboard research view | Open | `grep -rl memecoin bitpin/panel_*.py bitpin/static` → no files |
| G6 | Contract-risk source | Blocked | unchanged from §11.4 |
| G8 | Durable research history | Open | no research journal module; `scripts/memecoin_research.py` still exposes only `--quote/--max-symbols/--depth-levels/--format/--require-rss-proxy` and prints to stdout |
| G9 | Stale PR body | **Closed** | PR #1 body ends with the Run 3 section and the `7fd264e` validation links |
| G10 | Historical 40-item list | Blocked | requires owner records |
| G11 | Research isolation untested | **Closed** | `tests/test_research_isolation.py`: AST import allowlist per research module + subprocess `sys.modules` proof |

### 12.4 New findings

**N10 — the Run 3 model is reachable in tests but not in any real run.** The CLI has no
notional option, so `MemecoinResearchCycle` is constructed with `execution_notional_quote=None`
in `scripts/memecoin_research.py::build_report` and every production report therefore
records `execution_feasibility.status = "not_simulated"`. The capability is correct but
unobservable in the workflow artifact until a notional can be supplied. Adding that input
is small and adds no network surface.

**N11 — a feasibility result cannot be re-verified from the report.** The result records
`mid_price`, `entry_levels_consumed`, `exit_levels_consumed`, but not the input book
extent (`best_bid`, `best_ask`, `len(bid_levels)`, `len(ask_levels)`, `depth_levels`).
A later reader (or a journal record) cannot confirm which visible depth produced the
VWAP. Any journal built on this result must carry those fields to be auditable.

**N12 — snapshot depth is truncated by the adapter, so partial fills are structural.**
`BitpinReadOnlyMarketData` stores only `depth_levels` (default 10) pairs per side. The
simulator correctly reports `insufficient_depth` instead of inventing depth, but a
"partial fill" in a real report will usually mean "the snapshot was truncated", not
"the market was thin". The report and any journal must state `depth_levels` alongside the
result so the two are never conflated.

**N13 — `simulate_round_trip` measures exit cost against the same snapshot.** An entry
that is immediately exited at the same book cannot be negative-cost except through the
mid-based symmetry; results are a cost floor, never a profit estimate. Already stated in
`LIMITATIONS`; it must stay stated in every downstream consumer (journal, calibration,
panel) rather than being re-summarised as an expected return.

### 12.5 Prioritized plan and acceptance criteria

Every run keeps `execution_mode="paper_only"` and `order_authorized=False`, adds focused
tests, runs the full suite, reports unique tests vs executions, and stops on any failed
invariant.

**Run 4 (P0) — G8 durable research forecast journal.** New stdlib-only module
`bitpin/research_journal.py` plus an opt-in `--journal <path>` CLI flag.

Acceptance criteria:

1. Append-only JSONL with `schema_version`, run identity, and per-record provenance
   (symbol, `issued_at`, `observed_at`, `mid_price`, rank, scores, `depth_levels`,
   screening status and reasons, feasibility status).
2. Idempotent append keyed by `(symbol, issued_at)`; a duplicate append is a no-op that
   reports `duplicate`, not a second record.
3. Corrupt or truncated existing lines are reported to the caller (count + line numbers),
   never silently dropped or overwritten; the journal refuses to write into a file it
   cannot validate.
4. Every record carries `execution_mode="paper_only"` and `order_authorized=false`; the
   writer rejects a record whose values disagree.
5. No secrets, no absolute host paths, no credentials; state confined to an explicit
   configured directory; restrictive file mode like `JsonlMarketJournal`.
6. Deterministic output for equal input (record key order and encoding fixed); a
   `Clock`/path is injectable for tests.
7. `bitpin/research_journal.py` is added to the isolation allowlist in
   `tests/test_research_isolation.py` with no intra-package imports beyond allowed ones.
8. Writing the journal never changes `eligible_for_paper`, `order_authorized`, screening
   reasons, or the shortlist; a test proves it.

**Run 4b (P0, small) — N10/N11/N12 observability.** Add optional
`--execution-notional` to `scripts/memecoin_research.py` (str/Decimal only, rejected when
not positive) and add the input book extent (`best_bid`, `best_ask`, available level
counts, `depth_levels`) to the feasibility result. Tests: CLI rejects a float/invalid
notional; a report with a notional shows a non-`not_simulated` status; changing the
notional still cannot change eligibility. This remains descriptive data only.

**Run 5 (P1) — G2 horizon outcome evaluation.** Resolve journal records against later
public closes only; unresolved records reported (`unresolved_missing_price`,
`unresolved_stale`), never dropped; report hit rate, median forward return, rank
statistic, sample counts, coverage; refuse a verdict on a small sample; state explicitly
that the output is research evidence, not a profitability claim or authorization.

**Run 6 (P1) — G3 paper-only staged fill simulation.** Deterministic simulator over
recorded snapshots reusing the Run 3 cost model with a virtual ledger stored apart from
runner/broker state; labelled latency and queue assumptions; refuses non-paper inputs;
tests prove no order endpoint or `LiveBroker` is reachable.

**Run 7 (P2) — G5 read-only panel research view** fed by the journal summary, with
freshness/stale indicators, no secret display, no order controls, Paper/Live separation
preserved.

**Blocked, unchanged:** G4/G6/G7 (need an auditable asset→network→contract mapping and a
provable 24h quote-turnover source), G10 (owner records), and any 12-hour Cloud
automation (needs an owner session and explicit GitHub authorization).

### 12.6 Non-claims

- No product capability is marked Done. This pass changed documentation only.
- 2864 green tests do not show that any candidate is paper-eligible, that simulated fills
  are realistic, or that research ranking has predictive value.
- The green CodeQL gate removes a verification blocker; it says nothing about trading
  quality.
- No secret, credential, wallet, order endpoint, or paid service was used.

## 13. Seventh read-only pass — independent audit at the start of the continuous mission (2026-12-28T10:0xZ)

Scope: read-only. This pass changed documentation only. No product source, test, or
workflow file was modified. No exchange credential, authenticated Bitpin endpoint, order
path, deposit, withdrawal, transfer, or paid service was used or contacted. Public
read-only data only. The suite was executed locally; no source file was written by it.

Purpose: re-verify the repository independently of §1–§12 before any implementation run,
confirm which gaps are genuinely closed, and pin Run 4 with criteria that account for the
constraints found below.

### 13.1 Invariants re-checked

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `e9669a2737261b616404602ed29e89937f3c0f76` | — |
| PR #1 state | `GET /pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base / head | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head | `head.sha=e9669a27…` = local HEAD | PASS |
| `main` untouched | `git rev-parse main origin/main` → both `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree before audit | `git status --porcelain` → empty | PASS |
| PR #1 mergeable but not merged | `mergeable=MERGEABLE`, `merged=false` | PASS |

### 13.2 Test evidence

Local, this sandbox, Python 3.13.15:

```
python -m unittest discover -s tests
Ran 2864 tests in 136.313s
OK (skipped=21)          # exit 0
```

Verbose re-run for the skip census: `python -m unittest discover -s tests -v` →
`Ran 2864 tests in 131.771s`, `OK (skipped=21)`, exit 0.

Focused research/paper/journal surface:

```
python -m unittest tests.test_memecoin_market_data tests.test_memecoin_policy \
    tests.test_memecoin_research tests.test_memecoin_research_cli \
    tests.test_execution_feasibility tests.test_research_isolation \
    tests.test_paper_first tests.test_market_journal
Ran 178 tests in 0.497s
OK
```

Counts: **2864 unique tests**; 2864 local executions = 2843 passed + 21 skipped, 0 failed,
0 errors. A skip is never counted as a pass. The count is unchanged from §12.2.

Skip census measured from the verbose log (`grep -c "skipped '"` → 21):

| Count | Reason |
|---:|---|
| 8 | Linux root-only transaction integration |
| 6 | Legacy live confirmation behavior disabled in this paper-first branch |
| 3 | Live confirmation intentionally unavailable in this paper-first branch |
| 2 | Legacy live-order integration intentionally disabled in this branch |
| 1 | `research/` not copied to the server (deploy/lib.sh stage_code) |
| 1 | Windows junction regression |

No new skip. No live-path, order-guard, or auth behavior was exercised differently.

### 13.3 CI on HEAD `e9669a2` — every check green

Verified through `GET /commits/e9669a2…/check-runs` and `gh run list`; all three runs were
created 2026-12-28T08:11:54Z on this branch for `event=pull_request`.

| Check | Result | Link |
|---|---|---|
| unittest (3.11) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52254327947/job/161592725465 |
| unittest (3.12) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52254327947/job/161592725858 |
| Analyze Python code (CodeQL workflow) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52254327942/job/161592725797 |
| Free security scanners (Gitleaks/Trivy) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52254327944/job/161592725898 |
| CodeQL (PR gate check) | pass | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/161593775442 |

### 13.4 Safety surface re-verified by inspection

| Claim | Evidence | Result |
|---|---|---|
| Live order API disabled at module level | `bitpin/api.py:65` → `LIVE_ORDER_EXECUTION_ENABLED = False`; rejects order POST/DELETE at `api.py:575` and `place_order`/`cancel_order` at `api.py:753`, `api.py:773` | PASS |
| Live CLI exits before any broker work | `scripts/run_bot.py:969-970` → `cmd_live` calls `die(...)` on its first line | PASS |
| Paper cycle boundary guard exists | `bitpin/paper_first.py:16,34,54` → `validate_paper_runner`, `guard_paper_runner`, `run_paper_cycle` | PASS |
| Workflows hold no write authority over contents | all five workflows declare `permissions: contents: read` (CodeQL additionally `security-events: write`, which its own upload requires); no `secrets.*` reference in any workflow | PASS |
| Research path cannot reach execution modules | `tests/test_research_isolation.py` (AST allowlist + subprocess `sys.modules` proof), 4 tests, green | PASS |

### 13.5 Gap status re-verified independently

| ID | Gap | Status | Evidence from this pass |
|---|---|---|---|
| G0 | CodeQL high-severity alert | **Closed** | CodeQL PR gate green on `e9669a2` (§13.3) |
| G1 | Order-book feasibility / round-trip cost | **Closed** | `bitpin/execution_feasibility.py` (365 lines, `MODEL_VERSION="execution_feasibility_v1"`), 24 tests in `tests/test_execution_feasibility.py`, wired into `MemecoinResearchCycle` |
| G2 | Forecast→outcome calibration | Open | no calibration/forecast module in `bitpin/`; `evidence_statistics.py` scores caller-supplied rows |
| G3 | Research→paper fill simulation | Open | `bitpin/paper_first.py` exposes only the three Runner guards; no research consumer, no virtual ledger |
| G4 / G7 | Live 24h turnover, schema | Blocked | `bitpin/memecoin_market_data.py:19` reads only `quote_volume_24h`; public ticker rows lack it → `quote_volume_unknown` by construction |
| G5 | Panel research view | Open | `grep -rl -i memecoin bitpin/panel_*.py bitpin/static` → no files |
| G6 | Contract-risk source | Blocked | `bitpin/memecoin_research.py:215` default `contract_risk_provider=None`; `:272` returns `contract_risk_unknown` |
| G8 | Durable research history | Open | `bitpin/research_journal.py` does not exist; `scripts/memecoin_research.py` arguments are only `--quote`, `--max-symbols`, `--depth-levels`, `--format`, `--require-rss-proxy` (`:545-553`); no output path |
| G9 | Stale PR body | **Closed** | PR body describes the paper-only build (fixed in §11.8) |
| G10 | Historical 40-item list | Blocked | requires owner records |
| G11 | Research isolation untested | **Closed** | `tests/test_research_isolation.py` includes `execution_feasibility` in both the module list and the allowlist |

No TODO/FIXME markers exist in the memecoin/research path
(`grep -rn "TODO\|FIXME\|XXX" bitpin/memecoin_*.py bitpin/execution_feasibility.py
bitpin/token_risk.py bitpin/news_risk.py scripts/memecoin_research.py` → no match), so the
gaps above are the real remaining product work.

### 13.6 New findings from this pass

**N14 — `JsonlMarketJournal` cannot carry a forecast record, so Run 4 must not reuse its
writer.** `bitpin/market_journal.py:542` rejects any `kind` outside `_EVENT_KINDS`
(`:18-23`), and `_safe_payload` (`:162-193`) drops every key outside `_TOP_LEVEL_FIELDS`
(`:24-27`). A research forecast therefore cannot pass through `append()` without changing
the market journal's public schema. Run 4 should add a separate stdlib-only
`bitpin/research_journal.py` that reuses only the safety idioms already proven there
(`O_NOFOLLOW`, mode `0o600`, single-link regular-file check, symlink-free parent,
`json.dumps(sort_keys=True, separators=(",",":"), allow_nan=False)`) and leaves
`market_journal.py` byte-for-byte unchanged.

**N15 — a journal written inside the research workflow would be ephemeral.** That workflow
declares `permissions: contents: read` (`memecoin-research-manual.yml:21-22`) and uploads
with `retention-days: 7` (`:56`, `:75`). G8 durability can therefore be demonstrated only
locally (module + CLI + tests). Claiming durable research history from Actions artifacts
would be false, and committing a journal to the repository would require a write permission
and an owner decision that this agent must not make.

**N16 — the research cron runs up to 96 full-market cycles per day.** `cron: "*/15 * * * *"`
(`memecoin-research-manual.yml:6`), `timeout-minutes: 15` (`:33`), up to 100 symbols per
cycle. This is zero-cost on a public repository, but each run issues real public REST and
WebSocket requests, the mission cadence is 12 hours, and GitHub disables scheduled
workflows after 60 days of repository inactivity. Reducing the cadence narrows behavior
rather than broadening authority, but it changes product behavior and is owner-visible.
Recommended as a separate, standalone change with an explicit owner note; it must not be
bundled into Run 4.

**N17 — `empty_book` and `crossed_book` are unreachable through the research cycle.**
`candidate_snapshot` raises `MarketDataUnavailable` when either side is empty
(`bitpin/memecoin_market_data.py:195-196`) or when the book is crossed (`:198-199`), so
those feasibility statuses occur only for synthetic snapshots supplied directly to
`simulate_round_trip`. Journal and calibration consumers must expect such markets as
`snapshot_errors`, and must never read the absence of `empty_book` rows as evidence of
market quality.

**N18 — `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:16` is now stale.** It states "No verified,
free-to-run coding agent runtime is currently connected to this repository/
infrastructure", while this OpenHands session works on the permitted branch. The phase
description needs correcting; the supervisor workflow itself is still read-only and must
not be relabelled as the coding agent.

### 13.7 Prioritized plan and acceptance criteria

Every run keeps `execution_mode="paper_only"` and `order_authorized=False`, adds focused
tests, runs the full suite, reports unique tests versus executions, and stops on a failed
invariant. Ordering is unchanged from §12.5; the criteria below add the constraints from
N14–N17.

**Run 4 (P0) — G8 durable research forecast journal.**

1. New stdlib-only `bitpin/research_journal.py`. It imports no `bitpin` execution module
   (`markets`, `api`, `broker`, `runner`, `notify`, `llm`, `capital`, `risk`,
   `paper_first`) and is added to `RESEARCH_MODULES` plus
   `ALLOWED_INTRA_PACKAGE_IMPORTS` in `tests/test_research_isolation.py`. It must not
   subclass or edit `JsonlMarketJournal` (N14).
2. Append-only JSONL with a fixed record shape: `schema_version`, `run_id`,
   `generated_at`, `issued_at`, `symbol`, `observed_at`, `mid_price`, `best_bid`,
   `best_ask`, `bid_level_count`, `ask_level_count`, `depth_levels`, `rank`,
   `research_score`, screening `status` and `reasons`, and the feasibility `status` with
   its input extent when present.
3. Idempotent append keyed by `(symbol, issued_at)`: a duplicate reports `duplicate` and
   leaves the file byte-identical (proved by comparing file bytes before and after).
4. Corrupt or truncated existing lines are reported to the caller as a count plus 1-based
   line numbers, and the writer then refuses to append. It never truncates, rewrites, or
   silently drops a line.
5. The writer rejects a record whose `execution_mode` is not `paper_only` or whose
   `order_authorized` is not exactly `False`.
6. No secrets and no absolute host paths: values are type-checked and length-bounded, the
   record is redaction-tested against synthetic secret-like strings, and persisted files
   use mode `0o600`, `O_NOFOLLOW`, a single-link regular-file check, and a symlink-free
   parent directory.
7. Deterministic encoding for equal input, with an injectable clock and an explicit path;
   the module never creates a directory and never writes outside the configured path.
8. A test proves journal writing cannot change `eligible_for_paper`, `order_authorized`,
   screening reasons, or shortlist order, and that a run without the opt-in flag creates
   no file.
9. Opt-in `--journal <path>` on `scripts/memecoin_research.py`; a failed journal write must
   not silently drop research output, and must not alter the report payload.
10. Full local suite green with no new skip; Python 3.11/3.12 CI green; PR #1 still open,
    Draft, base `main`.

**Run 4b (P0, small) — N10/N11/N12 observability.**

1. `--execution-notional` accepts a positive `str`/`Decimal` only; a float, zero, negative,
   NaN, or non-numeric value exits non-zero with an explicit message and never simulates.
2. The feasibility result records its input book extent (`best_bid`, `best_ask`,
   `bid_level_count`, `ask_level_count`, `depth_levels`) so a later reader can re-verify
   which visible depth produced the VWAP.
3. With a notional supplied, the report shows a non-`not_simulated` status; a test proves
   that changing the notional or the depth cannot change `eligible_for_paper` or
   `order_authorized`. `LIMITATIONS` keeps stating that the result is a cost floor, not an
   expected return (N13).

**Run 5 (P1) — G2 horizon outcome evaluation.** Resolve journal records against later
public closes only; report `unresolved_missing_price` / `unresolved_stale` instead of
dropping records; publish hit rate, median forward return, rank statistic, sample counts
and coverage; refuse a verdict on a small sample; state explicitly that the output is
research evidence, not a profitability claim or an order authorization.

**Run 6 (P1) — G3 paper-only staged fill simulation.** Deterministic simulator over
recorded snapshots reusing the Run 3 cost model, with a virtual ledger stored apart from
runner/broker state, labelled latency and queue assumptions, refusal of non-paper inputs,
and tests proving no order endpoint or `LiveBroker` is reachable.

**Run 7 (P2) — G5 read-only panel research view** fed by the journal summary, with
freshness/stale indicators, no secret display, no order controls, and Paper/Live separation
preserved.

**Standalone, owner-visible items (not product capabilities, not schedulable silently):**
the N16 cadence reduction, the N18 document correction, and the 12-hour Cloud automation,
which still needs an owner session and explicit GitHub authorization.

**Blocked, unchanged:** G4/G6/G7 (need an auditable asset→network→contract mapping and a
provable 24h quote-turnover source) and G10 (owner records). `unknown` stays fail-closed.

### 13.8 Non-claims

- No product capability is marked Done by this pass. It changed documentation only.
- 2864 green tests and five green CI checks do not show that any candidate is
  paper-eligible, that simulated fills are realistic, or that research ranking has
  predictive value.
- The feasibility model is a cost floor on one snapshot; it is not a profit estimate.
- G8 durability is not demonstrated by this audit, and cannot be demonstrated from
  short-retention Actions artifacts (N15).
- No secret, credential, wallet, authenticated endpoint, order path, or paid service was
  used.


## Run 4 implementation — durable research forecast journal (2026-12-28)

- Added `bitpin/research_forecast_journal.py`, an opt-in append-only JSONL store for research forecast records. It is isolated from Bitpin clients, brokers, wallets, and order modules.
- Records include schema version, run identity, Bitpin symbol, issue time, horizon, reference price, forecast return, bounded source provenance, and explicit `execution_mode=paper_only` / `order_authorized=false`.
- Idempotency is keyed by `(symbol, issued_at)`. An exact duplicate is reported; a conflicting payload is rejected.
- Malformed complete lines and truncated final lines are reported by `inspect()`; appends refuse corrupt/truncated journals instead of silently dropping data. The owner must explicitly repair or archive the file.
- Files are created with mode 0600; no absolute path is serialized. Journal size is bounded. This is a persistence primitive, not yet connected to `MemecoinResearchCycle` or the panel, and does not resolve forecast outcomes or calibrate strategy weights.
- Added focused tests for provenance, idempotency, deterministic records, numeric validation, secret-field rejection, corruption/truncation, and paper-only invariants. CI evidence must be added after this commit's workflows complete.

## Run 4b implementation — cost-floor observability (2026-12-29)

Scope: Run 4b of §13.7 (N10/N11/N12). Paper-only research observability only. No
exchange credential, authenticated endpoint, order path, deposit, withdrawal, transfer,
or paid service was used or contacted. PR #1 stayed open and Draft; `main` was not
touched.

### What changed

- `bitpin/execution_feasibility.py`: every result, including fail-closed ones, now records
  the visible book extent it actually saw — `best_bid`, `best_ask`, `bid_level_count`,
  `ask_level_count`, and the adapter's per-side `depth_levels` bound (N11). The extent is
  derived from the same level rows the VWAP walked and never raises on a malformed
  snapshot. `LIMITATIONS` now states that a partial fill can mean the snapshot was
  truncated at `depth_levels` rather than that the market was thin (N12).
- `bitpin/memecoin_research.py`: `MemecoinResearchReport` carries
  `execution_notional_quote` and `execution_feasibility_status_counts`, so a reader can
  see whether a simulation ran without inspecting every candidate (N10).
- `scripts/memecoin_research.py`: opt-in `--execution-notional QUOTE_AMOUNT` validated by
  `parse_notional` plus a float-representability check. Zero, negative, NaN, infinity,
  empty, non-numeric, and out-of-range values exit 2 from argparse before any client is
  constructed. The payload records `execution_feasibility_config` with
  `execution_mode=paper_only` and `order_authorized=false`; the text summary shows the
  cost floor and explicitly denies a return-forecast meaning.
- `tests/test_research_isolation.py`: `research_forecast_journal` is now inside the
  pinned research isolation allowlist with no intra-package imports (Run 4 criterion 7).

### Acceptance criteria status

| Criterion (§13.7 Run 4b) | Status | Evidence |
|---|---|---|
| Notional accepts positive `str`/`Decimal` only; float/zero/negative/NaN/non-numeric exits non-zero without simulating | Met | `ExecutionNotionalOptionTests.test_cli_rejects_an_unusable_notional_before_any_market_call`, `test_cycle_rejects_a_float_or_unusable_notional` |
| Feasibility result records input book extent | Met | `BookExtentTests` (5 tests) |
| A supplied notional yields a non-`not_simulated` status and cannot change eligibility | Met | `test_build_report_with_a_notional_records_a_cost_floor_and_no_authorization`, `test_notional_and_depth_cannot_change_eligibility_or_the_shortlist` |
| `LIMITATIONS` keeps the cost-floor wording | Met | `test_limitations_distinguish_truncated_depth_from_thin_market` |
| No new skip; full suite green | Met | local run below |

### Test evidence (local, Python 3.13.15)

```
python -m unittest discover -s tests
Ran 2887 tests in 128.702s
OK (skipped=21)
```

Baseline before this run on `950c958`: `Ran 2874 tests`, `OK (skipped=21)`. This run adds
13 tests (5 feasibility, 8 CLI). Skip census unchanged (21). CI evidence is added to the
PR after the pushed commit's workflows complete.

### Not claimed

- No candidate becomes paper-eligible. The cost floor is a snapshot-level lower bound on
  round-trip cost, never an expected return, and it is still not connected to any fill
  simulator or ledger.
- The scheduled workflow still calls the CLI without `--execution-notional`, so scheduled
  artifacts keep reporting `not_simulated`. Choosing a per-quote notional (IRT and USDT
  differ by orders of magnitude) is an owner policy decision, not an agent default.

### Next task

Run 5 (§13.7, P1, G2): resolve journal records against later public closes only, report
`unresolved_missing_price`/`unresolved_stale` instead of dropping rows, publish hit rate,
median forward return, rank statistic, sample counts and coverage, and refuse a verdict on
a small sample. Blocked items G4/G6/G7/G10 are unchanged.

