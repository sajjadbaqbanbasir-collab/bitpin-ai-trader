# OpenHands read-only audit — 2026-12-31 (seventeenth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `e528f0a989f788e9cc853dbcfd3280333f15dd22` ("feat(governance): publish a
panel-readable governance projection (Run 12)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented. No network request was made to Bitpin or
any other market/news service; no credential, authenticated endpoint, live order path,
deposit, withdrawal, transfer, or paid service was used. Two local CLI probes were run
against hand-written `/tmp` fixtures to measure behaviour that the repository claims; both
are offline and neither contacts an exchange. This record and the plan in §7 are the only
deliverables.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=e528f0a989f7…` = local `git rev-parse HEAD` = `e528f0a989f7…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → one entry, number 1, open, draft | PASS |
| `main` untouched | `git rev-parse origin/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` (unchanged) | PASS |
| No secrets tracked | `git ls-files \| grep -Ei "\.env$\|secret\|credential\|\.pem$\|id_rsa"` → none | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/e528f0a9…/check-runs` → 6 of 6 `success` | PASS |

CI at the audit head:

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52892366687/job/163747225484 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52892366687/job/163747226030 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52892366724/job/163747225637 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52892366728/job/163747225794 |
| `Public market and RSS research` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52892359729/job/163747203452 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163747871180 |

Six checks ran; none failed and none was skipped. The supervisor workflow and the manual
research workflow are not both present in this list because each has its own trigger paths
(`memecoin-research-manual.yml` ran because Run 12 touched a listed module).

## 2. Baseline re-measured in this session (not inherited)

```
python --version
→ Python 3.13.15                (local sandbox)

python -m unittest discover -s tests
→ Ran 3137 tests in 131.342s
→ OK (skipped=21)               exit 0
```

```
python -m unittest tests.test_forecast_governance_snapshot \
                   tests.test_forecast_governance tests.test_forecast_governance_cli \
                   tests.test_research_snapshot tests.test_panel_research
→ Ran 154 tests in 0.343s
→ OK                            exit 0
```

Counting method, measured rather than assumed:

- **Unique test methods: 3137** — `grep -rho "def test_[a-z0-9_]*" tests/*.py | wc -l`
  → 3137, which equals the runner's own `Ran 3137 tests`. Unique and executed counts
  coincide; `subTest` blocks do not change the runner's count.
- **Total executions: 3137** — from the runner's own line above.
- **Outcome of those 3137 executions: 3116 passed, 21 skipped, 0 failed, 0 errors**
  (3116 = 3137 − 21; the passed figure is derived from the runner's printed count and
  skip count, not separately printed).

Repository size at head: 88 modules matching `bitpin/*.py`, 131 files matching
`tests/*.py`.

Diff to `main` via `GET /compare/main...feature/memecoin-intelligence-paper-first`:
`status=diverged`, `ahead_by=819`, `behind_by=2`, 173 files in the compare window.
`behind_by=2` remains bookkeeping, not lost work: the two `main` commits after the merge
base are `4b4e16b` (adds `bitpin/candle_analysis.py`) and `fe41db4` (removes the same
file), which net to zero (carried forward from N65 of the sixteenth pass).

## 3. Run 12 verified against the sixteenth pass's acceptance criteria

The sixteenth pass fixed ten acceptance criteria for Run 12 (N48). Each was re-checked
against the head code in this session.

| # | Criterion | Evidence at `e528f0a` | Verdict |
|---|---|---|---|
| 1 | Paper-only governance document, written atomically, re-validated on read; unknown `schema_version`, non-paper mode, authorized orders, malformed/hostile fields refused | `bitpin/forecast_governance_snapshot.py` (350 lines) defines `EXECUTION_MODE = "paper_only"`, `SUPPORTED_SCHEMA_VERSIONS = frozenset({1})`, `_token`/`_count`/`_delta` allowlist validators, and imports `write_snapshot_atomic` + `credential_keys_in` from `research_snapshot` | PASS |
| 2 | Refusal renders a named status ("not recorded"), never zeros and never a clean comparison | `panel_research.py:543` returns `{'status': 'missing'}`; `_governance_section` (`:943`) prints a named explanation per status and prints no numbers outside `status == 'recorded'` | PASS |
| 3 | One read-only block: comparison status/reason, both window verdicts with counts, at most four bounded deltas, promotion-gate outcome; `"unavailable"` renders unavailable, never `0` | `MAX_GOVERNANCE_DELTAS_SHOWN` slices `GOVERNANCE_METRICS`; `_governance_delta` (`:936`) returns the "Unavailable" span when `_num(value) is None` | PASS |
| 4 | No activation/promotion/order control; a projection with anything other than `paper_only` / `order_authorized=false` is dropped | Module docstring and validators; the rendered block contains no form, button, or action element (`awk 'NR>=943 && NR<=1008' bitpin/panel_research.py | grep -nE "<form|<button|method=|action="` → no match) | PASS |
| 5 | Stale or invalid artifacts render a named status using the existing freshness rule | `_governance_snapshot` (`:508`) applies `_fresh(clean['generated_at'], now, GOVERNANCE_SNAPSHOT_MAX_AGE)` and maps `read_status`/`stale`/`invalid` to named statuses | PASS |
| 6 | `build_research_snapshot`, scoring, ranking and the existing snapshot tests untouched; the 118-test focused baseline passes unmodified | `git show --stat e528f0a` touches no snapshot/scoring module; the focused run above is 154 tests (118 baseline + 36 new) and green | PASS |
| 7 | New focused tests cover present, absent, empty-vs-zero, malformed, hostile, stale, non-paper | `tests/test_forecast_governance_snapshot.py` — 484 lines, 36 tests, green | PASS |
| 8 | New module added to `push.paths` of `memecoin-research-manual.yml` in the same commit | `.github/workflows/memecoin-research-manual.yml:25` lists `bitpin/forecast_governance_snapshot.py` | PASS |
| 9 | `FORECAST_GOVERNANCE_FA.md` stops claiming the mode writes nothing; `PANEL_FA.md` amended from "sixth" to name the seventh source | `docs/PANEL_FA.md:53,55,72` name the sixth and seventh sources | PASS |
| 10 | Full suite green with the failure count at zero | §2: `Ran 3137 tests`, `OK (skipped=21)`, exit 0 | PASS |

Run 12 is therefore closed on its stated criteria. Two defects it reported fixing before
commit (producer/reader journal shape, and `ok` vs `clean` journal status) are visible in
the module as the separate `_journal`/`_stored_journal` paths and the `JOURNAL_STATUSES`
set containing `clean`.

## 4. Findings re-verified against code

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N48 (P2)** governance evidence had no panel-readable projection | `grep -n "forecast_governance" bitpin/panel_research.py` → `:45` path constant, `:508` `_governance_snapshot`, `:943` `_governance_section`, `:1027` render call | **CLOSED by Run 12** |
| **N62 (P3)** panel guide pinned the source count at six | `docs/PANEL_FA.md:53,55,72` now introduce the sixth and seventh sources explicitly | **CLOSED by Run 12** |
| **N63** adding a panel source is additive-safe | `panel_research.py:474-479` builds one card per `PUBLIC_PATHS` key; no count assertion in the panel tests | CONFIRMED (used, no longer needed) |
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure", while this branch now carries twenty OpenHands audit records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `README.md` still documents `confirm-live` / `I ACCEPT THE RISK`; no branch-scope note exists | **OPEN** |
| **G3/N45 + N58 (P1)** research output does not reach paper fills | Still true as stated, but its stated blocker is wrong — see N68. `bitpin/paper_fill_simulation.py:277` `_queue_view` requires `ask_levels`/`bid_levels`; `bitpin/memecoin_research.py:445-449` deliberately strips both from the report snapshot; nothing in `bitpin/` or `scripts/` emits the fill-snapshot contract | **OPEN — re-scoped, now unblocked** |
| **N64 (P3)** `python-tests.yml` validates through the PR `synchronize` event | Unchanged process note; this audit read the run URLs after the push, not before | CARRIED |
| **N65/N66 (P3)** `behind_by` and local merge-base reporting | Re-measured with the compare API in §2; the shallow clone (`git rev-parse --is-shallow-repository` → `true`) still cannot compute a local merge base | CARRIED |
| **Row 10** market regime is not wired into research | `grep -n "regime" bitpin/memecoin_research.py` → no match; roadmap §E defers the wiring until out-of-sample evaluation exists | OPEN, deliberately deferred |

## 5. New findings

### N68 — the versioned, allowlisted book capture that G3 was waiting for already exists

The previous four audits recorded G3/N45/N58 as "blocked on an owner design decision,
because no agreed, versioned, allowlist-only order-book capture artifact exists". That
premise does not survive inspection of `bitpin/market_journal.py`:

- `market_journal.py:17` `_SCHEMA_VERSION = 1`;
- `:18-23` `_EVENT_KINDS` allowlists exactly four public kinds, three of which are book
  snapshots (`rest_initial_order_book`, `websocket_order_book_snapshot`,
  `rest_resync_order_book`);
- `:24-28` `_TOP_LEVEL_FIELDS` allowlists the payload keys;
- `:29-33` `_SECRET_PARTS` strips credential-shaped keys;
- `:538` `append` writes `schema_version`, `event_id`, `source="bitpin_public_market"`,
  `event_type`, `symbol`, `received_at`, `source_timestamp`, `payload`, `status="recorded"`
  with `0o600`, `O_NOFOLLOW`, single-link and size bounds.

That is a versioned, allowlist-only capture artifact with provenance. It is already
populated by `bitpin/websocket_research.py:119` and already validated by
`bitpin/event_execution_replay.py:75` `_validated_snapshot`, which enforces
`schema_version == 1`, `source`, `status`, `event_type`, `symbol`, freshness
(`received_at − source_timestamp`), level ordering, and a non-crossed book.

What is missing is not a format or an owner policy. What is missing is a **documented
adapter from one journal record to the `simulate_staged_fill` snapshot contract**.

### N69 — the `--report` route of `scripts/paper_fill_sim.py` is structurally dead

`scripts/paper_fill_sim.py:78` `snapshots_from_report` reads `candidates[].snapshot` from a
saved research report, and `:128` `load_snapshots` accepts any record carrying `symbol` and
`observed_at`. But `bitpin/memecoin_research.py:445-449` builds `public_snapshot` by
excluding `bid_levels`, `ask_levels`, `recent_trades`, and `candles_by_timeframe`, so a
report produced by the real CLI can never carry levels.

Measured, offline, with a hand-written report in the producer's own shape:

```
python scripts/paper_fill_sim.py --report /tmp/audit69/report.json \
                                 --intents /tmp/audit69/intents.jsonl
→ snapshots_loaded 1
→ status  refused_invalid_snapshot
→ reason  snapshot ask_levels is not a level list
→ order_authorized False
```

The refusal is correct and fail-closed — no fill is invented. The defect is that the
documented route can never succeed. The only test that exercises it
(`tests/test_paper_fill_sim_cli.py:211`) feeds a hand-built report whose snapshot still
contains levels, so the suite cannot see the mismatch.

### N70 — no producer emits the fill-snapshot contract, and the journal is not consumable

Measured with a journal record in the exact shape `JsonlMarketJournal.append` writes:

```
python scripts/paper_fill_sim.py --snapshots /tmp/audit69/journal.jsonl \
                                 --intents /tmp/audit69/intents.jsonl
→ snapshots_loaded 1
→ status  refused_no_recorded_snapshot
```

The record is loaded but unusable: it carries `received_at` and `payload.bids/asks`, not
the `observed_at` + `ask_levels`/`bid_levels` + `mid_price` contract that
`bitpin/execution_feasibility.py:289-292` requires. So the recorded public book evidence
that already exists on disk cannot reach the paper fill simulator by any supported route.

## 6. Why Run 13 is the correct next capability

Roadmap §F asks for paper simulation with fees, slippage, partial fills and conservative
scenarios; §D and §E require execution feasibility to be measured from real depth. The
simulator, the cost model, the ledger, the journal, and the provenance validator all exist
and are green. Only the join between them is missing, and the join is small, offline, and
fully testable.

Choosing it also resolves the contradiction in the previous plan: G3 was marked "blocked
on an owner design decision" while the design it asked for was already implemented in
`market_journal.py` and `event_execution_replay.py`. Treating an existing, tested,
allowlisted format as the agreed artifact requires no policy change, no credential, no
network call, and no paid service.

Scope boundary for Run 13 — deliberately excluded, so the change stays reviewable:

- no new capture format and no change to `market_journal.py`'s schema;
- no change to `paper_fill_simulation.py`, `execution_feasibility.py`, or their tests;
- no strategy, ranking, eligibility, promotion, or order-authorization logic;
- no runner, broker, wallet, notification, or network import;
- no live or authenticated path of any kind.

## 7. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 13 (G3/N45/N58, N68, N69, N70)**: bridge recorded public book evidence to the paper fill simulator | (1) A new module converts one journal record to the exact `simulate_staged_fill` snapshot contract (`symbol`, `observed_at`, `mid_price` as `Decimal`, `ask_levels`, `bid_levels`, `depth_levels`) and refuses with a **named** status instead of raising or estimating. (2) Provenance rules match `event_execution_replay._validated_snapshot`: `schema_version == 1`, `source == "bitpin_public_market"`, `status == "recorded"`, book-kind `event_type` allowlist, symbol match, `received_at ≥ source_timestamp`, freshness bound, non-empty and correctly ordered levels, non-crossed book. (3) `observed_at` is the journal's `received_at` (local receipt), never a synthesized exchange time; `mid_price` is computed from best bid/ask with `Decimal` and is never a float. (4) Refused: missing/extra/unknown fields, non-paper `execution_mode`, `order_authorized` other than `False`, credential-shaped keys, NaN/Infinity/negative/zero levels, future `received_at`, duplicate or unsorted levels, empty sides. (5) A stream reader converts a JSONL journal with bounded size and per-record named refusals, counts invalid records, and never aborts the whole stream on one bad line. (6) `scripts/paper_fill_sim.py` gains an additive `--journal PATH` route that is mutually exclusive with `--snapshots`/`--report`; the two existing routes and their tests are unchanged. (7) End-to-end test: journal record → adapter → `simulate_staged_fill` yields `filled` or `partial_fill` with `execution_mode="paper_only"` and `order_authorized=False`, and a stale/future/crossed record yields the corresponding named refusal, never a fill. (8) The adapter imports no broker, runner, wallet, notification, network, or credential module (assert by import-graph test, as `tests/test_research_isolation.py` already does for research). (9) New module added to the `push.paths` filter of `.github/workflows/memecoin-research-manual.yml` in the same commit (recurrence guard for the N36/N44/N40 class). (10) `docs/PAPER_FILL_SIMULATION_FA.md` documents the journal route and states plainly that a journal record is the agreed capture artifact, replacing the "blocked on a design decision" note; `docs/MARKET_JOURNAL_FA.md` cross-references it. (11) Full suite green with zero failures; report the new unique-test count. |
| P2 | **Run 9c (N53)**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Records that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow itself stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only; no workflow permission change. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path itself. |
| P3 | **N69 follow-up**: make the report route honest | Either document that `--report` cannot carry levels (and point users to the journal route from Run 13), or have the CLI report `refused_no_levels_in_report` with a named reason instead of the generic invalid-snapshot status. No change to the producer's stripping rule, which is a safety boundary. |
| P3 | **N65/N66/N64**: correct the audit trail's reporting notes | Cite the compare API and explain `behind_by` through the paired add/revert commits. No code or workflow change. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria**: an owner policy decision, not agent-inventible.
- **Contract-risk verification**: no free, independent verifier has been identified, so the
  status stays `unknown` and fail-closed.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert off the default branch and read-only by design.

## 8. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that drift metrics are calibrated, that the cost model reflects real fills, that any
  candidate is paper-eligible, or that live trading would be safe.
- No product capability was implemented by this pass. Nothing was marked complete.
- The two CLI probes in §5 used hand-written `/tmp` fixtures. They demonstrate the
  producer/consumer contract mismatch; they are not evidence about any live market.
- The capability matrix carries no weights, so an overall progress percentage is not
  calculable from it.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted. No Bitpin or news endpoint was called.
- PR #1 remains open and Draft; `main` was not modified.

## 9. Next task

Implement **Run 13** per §7 in one bounded commit: the journal-record adapter that carries
recorded public book evidence into `simulate_staged_fill`, with the `--journal` CLI route,
the focused refusal tests, the isolation test, the workflow path filter, and the two
documentation amendments in the same commit.
