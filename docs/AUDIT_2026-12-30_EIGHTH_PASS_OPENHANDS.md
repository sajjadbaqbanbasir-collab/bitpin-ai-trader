# OpenHands read-only audit and prioritized plan — 2026-12-30 (eighth pass)

Scope: read-only audit of `sajjadbaqbanbasir-collab/bitpin-ai-trader` on the permitted
branch `feature/memecoin-intelligence-paper-first`, at PR #1 head
`5289cfd50b8d4859a4ba913fbff1111fb5a430e3`. No source or test file was changed by this
pass; the only file added is this audit record. No exchange credential, authenticated
endpoint, live order path, deposit, withdrawal, transfer, or paid service was used or
contacted. Public read-only data only.

Every invariant below was re-verified from scratch in this session. Every open finding was
re-checked against the code in the working tree, not trusted from a prior audit.

## 1. Verified safety invariants

| Check | Evidence | Result |
|---|---|---|
| Checked-out branch is permitted | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD | `5289cfd50b8d4859a4ba913fbff1111fb5a430e3` | — |
| Remote feature tip equals local HEAD | `git ls-remote origin refs/heads/feature/memecoin-intelligence-paper-first` → `5289cfd…` | PASS |
| PR #1 is open | `GET /repos/.../pulls/1` → `state=open` | PASS |
| PR #1 remains Draft | `draft=true` | PASS |
| PR #1 is not merged | `merged=false` | PASS |
| PR #1 base is `main` | `base.ref=main` | PASS |
| PR #1 head is the permitted branch | `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=5289cfd…` = `git rev-parse HEAD` | PASS |
| PR #1 `mergeable_state` | `clean` | PASS |
| `main` untouched | `origin/main` still `fe41db4…`; `main` never checked out for writing | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| No live execution enabled | `bitpin/api.py:65` `LIVE_ORDER_EXECUTION_ENABLED = False` | PASS |
| Research path cannot import execution modules | `tests/test_research_isolation.py` (AST-level import pins) | PASS |
| No real secret in the branch diff | `git diff origin/main..HEAD` secret scan returns only synthetic fixtures annotated `# gitleaks:allow -- synthetic test fixture` | PASS |

PR #1 metadata observed at this head: 807 commits, 159 changed files, +28396/−106, Draft,
open.

## 2. Test evidence at `5289cfd`

Local, this sandbox, Python 3.13.15:

```
python3 -m unittest discover -s tests
Ran 3078 tests in 131.637s
OK (skipped=21)
```

- 3078 unique test cases; 3057 passed, 21 skipped, 0 failed, 0 errors, exit code 0.
- Growth from the seventh pass (`3072` at `55aeec2`) is exactly the 6 tests added by Run 10
  in `tests/test_candle_analysis.py`. No other drift.
- All 21 skips were enumerated with `-v`. Every one is deliberate and branch- or
  platform-scoped, none masks a failure:
  - 11 × live-path skips: 6 × "Legacy live confirmation behavior is disabled in this
    paper-first branch", 3 × "Live confirmation is intentionally unavailable in this
    paper-first branch", 2 × "Legacy live-order integration is intentionally disabled in
    this paper-first branch"
  - 8 × "Linux root-only transaction integration"
  - 1 × "Windows junction regression"
  - 1 × "research/ is not copied to the server (deploy/lib.sh stage_code)"

CI on head `5289cfd` via `/commits/5289cfd…/check-runs` — six checks, all success:

| Check | Result | Link |
|---|---|---|
| `unittest (3.11)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52724368723/job/163177818176 |
| `unittest (3.12)` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52724368723/job/163177818704 |
| `Analyze Python code` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52724368871/job/163177818822 |
| `CodeQL` PR gate | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/163178725979 |
| `Free security scanners` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52724368758/job/163177818648 |
| `Public market and RSS research` | success | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52724359326/job/163177787245 |

Job logs confirm the matrix numbers directly (`gh run view 52724368723 --log`):
`unittest (3.11)` → `Ran 3078 tests in 88.094s`, `OK (skipped=21)`; `unittest (3.12)` →
`Ran 3078 tests in 81.992s`, `OK (skipped=21)`. Matrix executions: 6156 (6114 passed,
42 skipped, 0 failed).

The honest gap from the seventh pass is now closed: `5289cfd` touched
`bitpin/candle_analysis.py`, which is inside the research workflow's `push` filter, and
`Public market and RSS research` ran and passed on this head.

## 3. Re-verification of findings against the code

| Finding | Code evidence at `5289cfd` | State |
|---|---|---|
| **N33 (P1)** unversioned scoring weights | Run 10 landed: `bitpin/candle_analysis.py:23` `_TREND_WEIGHTS = MappingProxyType({"1m": 1, "5m": 2, "15m": 3})`, `:24` `WEIGHT_SCHEMA_VERSION = 1`, `:26-33` `_weight_set_id()` derives a sha256 slug from key order and values, `:342-343` emits `weight_set_id` and `weight_schema_version`. Six new tests in `tests/test_candle_analysis.py:245-290` pin consistency, mutation sensitivity, stability, and that the two keys are the only additions. | **CLOSED** |
| **N48 (P2)** snapshot has no governance/drift projection | `grep -rn "governance\|drift" bitpin/research_snapshot.py` → no match; `_screened_candidate` (`:343-360`) projects only symbol/status/score/reason/feasibility fields. | OPEN |
| **N53 (P2)** engine-status doc contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still states "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure", while this branch carries nine OpenHands-produced audit records and code commits. | OPEN |
| **N47 (P2)** README documents a live workflow this branch disables | `README.md:188,219,242,278,301` and `README_FA.md:167,198,235,240,255` still document `confirm-live` / `I ACCEPT THE RISK`; `grep -n "LIVE_ORDER_EXECUTION_ENABLED\|branch scope" README.md` → no match, so no branch-scope note exists. | OPEN |
| **N49** strategy/model rollback + post-mortem | still no artifact; needs an owner-defined version namespace and retention policy. | BLOCKED |
| **G3/N45 (P1)** no book depth reaches paper fills | `bitpin/paper_fill_simulation.py:277-302` `_queue_view` returns `None` unless the snapshot carries both `ask_levels` and `bid_levels`; no research artifact emits those levels. | OPEN, design decision |
| **Row 10 integration** market regime is not wired into research | `grep -n "regime" bitpin/memecoin_research.py` → no match; `bitpin/market_regime.py` exists and is tested standalone by `tests/test_market_regime.py`. | OPEN, deliberately deferred by roadmap wording |
| **Row 12 publication gap** weight id stops at the technical block | `bitpin/research_snapshot.py:22` `SCHEMA_VERSION = 1`; `_screened_candidate` does not project `weight_set_id`, so the id is dropped by the allowlist before it reaches the snapshot or the panel. | OPEN — next run (Run 10b) |

Independent checks added by this pass:

- No orphaned module: every `bitpin/*.py` module except `__init__.py` is imported by at
  least one test file.
- The next planned change is safe additively: `tests/test_research_snapshot.py` and
  `tests/test_panel_research.py` assert individual candidate keys
  (`technical_score`, `data_coverage_pct`) and never compare a whole candidate dict, so a
  new allowlisted key cannot silently pass a stale pin.
- `bitpin/research_snapshot.py` is inside the research workflow's `push` filter
  (`.github/workflows/memecoin-research-manual.yml:20`), so Run 10b will produce its own
  green research run as evidence.
- Panel acceptance is currently an exact equality against `SCHEMA_VERSION`
  (`bitpin/panel_research.py:347`), so bumping the snapshot version without teaching the
  panel a supported-version set would turn every existing version-1 artifact `invalid`.
  Run 10b must add the supported set, not just the new writer.
- `.github/workflows/autonomous-development-supervisor.yml` declares `contents: read` and
  `pull-requests: read` only. It is a validator, not a coding agent. No workflow was
  changed by this pass.

## 4. Capability status against the roadmap

| Roadmap section | State at `5289cfd` | Note |
|---|---|---|
| A. Market universe and Bitpin adapter | Implemented, read-only | public client carries no credential arguments |
| B. Discovery ingestion | Partial | RSS headlines only; asset→network→contract mapping blocked (G4/G6/G7) |
| C. Token and market risk gate | Fail-closed by construction | `contract_risk_unknown` remains the default |
| D. Market integrity | Implemented | freshness/coverage labels only, no wash-trade verdicts |
| E. Opportunity scoring | Weights now versioned in the technical block | publication into the snapshot/panel still missing (Run 10b) |
| F. Research / backtest / paper | Pieces exist, not connected end to end | `paper_fill_simulation` needs book depth (G3/N45) |
| G. Independent risk governor | Paper CLI `Runner` only, by design | unchanged |
| H. Learning and governance | Delta rule reachable from the research CLI; not visible in the panel | N48/N49 remain |
| I. Global news intelligence | Research path only | unchanged |

## 5. Prioritized plan with acceptance criteria

Every implementation run keeps `execution_mode="paper_only"` and `order_authorized=False`,
imports no broker/runner/wallet/notification/order/model module on the research path, adds
focused tests, runs the full suite, inspects the diff, and stops on a failed invariant.

### Run 10b (P1, next) — Publish the weight-set identity into the research snapshot

Traceability: roadmap section E ("وزن‌ها نسخه‌بندی شوند") and traceability matrix row 12
("امتیاز قابل توضیح با وزن‌ها"). Run 10 created the identity; this run makes it observable.

1. `bitpin/research_snapshot.py`: project `technical_weight_set_id` (validated against
   `_IDENTIFIER`) and `technical_weight_schema_version` (`_optional_int`) from
   `row["technical_analysis"]["technical_opportunity"]` inside `_screened_candidate`.
   Missing or malformed input yields `None`; never invent a default and never raise.
2. Bump `SCHEMA_VERSION` from `1` to `2`, and export a `SUPPORTED_SCHEMA_VERSIONS`
   frozenset `{1, 2}`.
3. `bitpin/panel_research.py`: accept any version in `SUPPORTED_SCHEMA_VERSIONS` instead of
   an exact match, and read the two new candidate fields as optional validated values
   (string ≤ `MAX_IDENTIFIER_CHARS`, int), rendering `None` when a version-1 artifact omits
   them. A version-1 snapshot must remain `accepted`, not `invalid`.
4. Tests:
   - `tests/test_research_snapshot.py`: the two fields appear when the payload carries them;
     they are `None` when absent; a credential-shaped or over-long id is dropped, not
     passed through; `SCHEMA_VERSION == 2` and `1 in SUPPORTED_SCHEMA_VERSIONS`;
     rendered bytes stay deterministic; `order_authorized` stays `False`.
   - `tests/test_panel_research.py`: a version-2 snapshot with the fields renders them; a
     version-1 snapshot without them stays `accepted` with `None`; an unsupported version
     (e.g. `3`) stays `invalid`; a malformed id is not rendered.
5. No computed value changes: `score`, `weighting`, `data_coverage_pct`, `confidence_pct`,
   `weighted_trend_total`, `available_trend_weight`, `intraday_direction` are untouched.
6. `tests/test_candle_analysis.py`, `tests/test_memecoin_research.py`,
   `tests/test_research_forecast.py` must pass unmodified. If any must change, stop and
   re-scope instead of weakening it.
7. Run the full suite; confirm a green `Public market and RSS research` run on the new head.

### Run 12 (P2) — Panel-readable governance projection (N48)

Add a versioned, allowlisted `governance` section to the research snapshot built only from
`bitpin/forecast_governance.compare_windows` / `promotion_gate` output, plus one read-only
panel row. Fail closed on missing, stale, or insufficient sections. No activation control
and no promotion switch: governance is reported, never applied.

### Run 13 (P2) — Operator runbook truth pass (N47)

Add a short branch-scope note to `README.md` and `README_FA.md`: live entrypoints are
disabled on this branch (`LIVE_ORDER_EXECUTION_ENABLED = False`; `cmd_live` /
`cmd_confirm_live` are legacy and unreachable from the research path), and the documented
live workflow belongs to the upstream product, not to this branch's scope. Documentation
only; no behaviour change.

### Run 9c (P2) — Align the engine-status document with observed provenance (N53)

Documentation only: `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:16-22` must state that OpenHands
coding runs produced audit records and code commits on the permitted branch, that the
file-based supervisor workflow itself remains read-only (`contents: read`), and that Phase 2
entry criteria are recorded per run in the audit trail. No workflow permission change.

### Run 11 (P1, design decision required first) — Bridge research output to paper fills (G3/N45)

Choose a versioned, allowlist-only order-book capture format (or a paired recording) and
feed a recorded shortlist plus explicit paper intents into
`bitpin/paper_fill_simulation.py` through deterministic offline files, preserving every
existing refusal. Not startable until the capture format and its provenance fields are
defined in a doc and reviewed.

### Blocked — not schedulable by an agent

- G4/G6/G7: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost.
- G10: the historical 40-item list must come from owner records.
- N49 rollback/post-mortem: needs an owner-defined version namespace and retention policy.
- Promotion criteria: owner policy decision, not agent-inventable.
- Scheduling (N24): the 12-hour cadence requires an owner-authorized automation. The
  `autonomous-development-supervisor.yml` cron (`17 */12 * * *`) runs only from the default
  branch and is read-only; `memecoin-research-manual.yml` is serialized by its own
  `concurrency` group, so research cycles cannot overlap.

## 6. Non-claims

- This pass changed documentation only. Run 10b is not started.
- 3078 green tests show that the tested paths behave as their tests assert. They do not show
  that any candidate is paper-eligible, that the weights are well chosen, that forecast
  governance has predictive value, that simulated fills are realistic, or that live trading
  would be safe.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used or contacted.
