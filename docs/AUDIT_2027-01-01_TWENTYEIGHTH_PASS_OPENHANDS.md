# OpenHands read-only audit — 2027-01-01 (twenty-eighth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `2429bd1d835555e695c91628f216590217792550`
("docs: record twenty-seventh-pass read-only audit (N85 credential-before-symbol echo hazard)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe below ran
offline against hand-written fixtures under `/tmp/audit28`.

This is the first pass of a new operating session. It re-establishes the safety
invariants from scratch, re-measures the baseline independently, and independently
reproduces all three inherited P1 defects (N79, N80, N81/N85). It confirms the
twenty-seventh pass's findings and adds no new defect.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=2429bd1d…` = local `git rev-parse HEAD` = `2429bd1d…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /git/ref/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/2429bd1d…/check-runs` → 5 of 5 `completed`/`success` | PASS |

Note on the initial workspace state: the sandbox started on
`openhands-workspace-2KvsHceJI7Gs89IWt0GwGI`, which tracked `main`. The permitted branch
was fetched explicitly
(`refs/heads/feature/…:refs/remotes/origin/feature/…`, `--depth=100`) and checked out
before any other action, because a plain `git fetch origin <branch>` on this shallow
clone does not create the remote-tracking ref. No work was performed while `main` was
checked out, and no commit was made to `main`.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53074018138/job/164347933637 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53074018138/job/164347933906 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53074018213/job/164347934281 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/53074018146/job/164347933999 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164348622952 |

Workflow permissions re-read at head and unchanged: `autonomous-development-supervisor.yml`
(`contents: read`, `pull-requests: read`), `python-tests.yml` (`contents: read`),
`free-security-scans.yml` (`contents: read`), `memecoin-research-manual.yml`
(`contents: read`), `codeql.yml` (`actions: read`, `contents: read`,
`security-events: write` — GitHub-managed CodeQL). No workflow was modified and no agent
granted itself write authority.

## 2. Baseline re-measured in this session

```
python3 --version
→ Python 3.13.15

python3 -m unittest discover -s tests
→ Ran 3248 tests in 131.735s
→ OK (skipped=21)
→ exit 0
```

Counting, measured with the loader rather than inferred:

```
unittest.TestLoader().discover('tests')
→ unique test ids     : 3248
→ total executions    : 3248
→ distinct bare names : 3234
→ names reused >1     : 14
```

- **Unique test IDs (module + class + method): 3248.** Equals the runner's `Ran 3248`.
- **Total executions: 3248.** Unique and executed coincide; no `subTest` inflation.
- **Distinct bare method names: 3234**, because 14 names are reused across different
  `TestCase` classes.
- **Outcome: 3227 passed, 21 skipped, 0 failed, 0 errors** (3227 = 3248 − 21).
- Delta against the twenty-seventh pass (`fe2d239`, 3248): **0**. That pass added only a
  documentation file, so the baseline is unchanged by construction; the measurement
  confirms nothing was silently lost between sessions.

The 21 skips, by exact reason as printed by the runner under `-v`:

| Reason | Count |
|---|---|
| `Linux root-only transaction integration` | 8 |
| `Legacy live confirmation behavior is disabled in this paper-first branch` | 6 |
| `Live confirmation is intentionally unavailable in this paper-first branch` | 3 |
| `Legacy live-order integration is intentionally disabled in this paper-first branch` | 2 |
| `research/ is not copied to the server (deploy/lib.sh stage_code): update.sh runs the tests there` | 1 |
| `Windows junction regression` | 1 |

The live-confirmation and legacy live-order families (11) remain the deliberate
paper-first separation, not gaps.

`grep -rn "TODO\|FIXME" --include='*.py' bitpin/ scripts/` → no match. No
unfinished-implementation marker exists in product code.

## 3. N79 independently reproduced (P1, inherited, still open)

Claim under test: `load_journal_snapshots` (`scripts/paper_fill_sim.py`) calls
`read_journal(path, max_book_age_seconds=…, mid_price_policy=…)` without `now`, so the
adapter falls back to the wall clock and refuses evidence older than
`max_snapshot_age_seconds` relative to **now**, not to the intent's `decision_at`.

Code confirmed at head: `read_journal` (`bitpin/journal_staged_fill.py:517`) accepts
`now` as a keyword and `_clock` (`:153-162`) falls back to `time.time()` when it is
`None`. `load_journal_snapshots` never supplies it. `grep -n "as-of\|as_of\|replay_reference"`
across the CLI, the simulation module and its CLI tests → no match, so no reference-time
control exists anywhere.

Independent probe this session, deliberately holding the journal bytes **fixed** and
changing only the reference clock:

```
A  read_journal(now=T0+5, max_book_age_seconds=120)   adapted=1  refusals=[]
B  load_journal_snapshots(path, 120)  (wall clock)    loaded=0   refusals=['refused_journal_stale_evidence']
C  CLI --journal, intent.decision_at == record.received_at
                                                      exit=0 status=refused_no_recorded_snapshot
```

`load_journal_snapshots` returned keys:
`['index', 'invalid_records', 'journal_records', 'journal_refusals', 'loaded',
'mid_price_policy', 'refusals', 'symbols']`.

The same bytes are accepted evidence at their own instant (A) and refused as stale at
replay time (B). A one-hour-old recorded book therefore cannot be replayed through the
documented `--journal` route at all (C), and
`docs/PAPER_FILL_SIMULATION_FA.md` instructs the operator to use `--journal` as the replay
route for a recorded book.

This violates traceability matrix **Row 23 (Trade Replay)**, whose acceptance criterion is
"بازپخش deterministic از رویدادهای نسخه‌بندی‌شده" — *deterministic replay of versioned
events*.

Fail-closed: no fill is invented, `execution_mode` stays `paper_only`, `order_authorized`
stays `false`, nothing reaches an order path. The stale case refuses rather than filling.

## 4. N80 independently reproduced (P1, inherited, still open)

Claim under test: `load_journal_snapshots` does not return `unusable_record_symbols` or
`refused_at`, so the `_has_unusable_record` and `_refused_before` branches in
`simulate_intents` (`scripts/paper_fill_sim.py`) are structurally unreachable on the
`--journal` route, and a refused record is reported as a missing one.

Structural check at head: both branches read `snapshots.get(...)` with a default, and the
keys are absent from the `--journal` mapping (see §3). The branches are therefore dead on
that route.

Independent probe this session, one fresh record whose only defect is a crossed book
(staleness is not involved):

```
D  load_journal_snapshots refusals        → ['refused_journal_crossed_book']
   'refused_at' in result                 → False
   'unusable_record_symbols' in result    → False
E  CLI --journal, fresh record, decision_at == now
   status   → refused_no_recorded_snapshot
   reason   → 'no recorded snapshot exists at or before the decision time'
   inputs.snapshot_refusals → [(1, None, 'refused_journal_crossed_book')]
```

The record exists and was refused with a named status, yet the operator-facing result
asserts that no snapshot exists and echoes `symbol: None` even though the record carried
a valid `DOGE_USDT`. The journal route's own `inputs.journal_refusals` retains the true
status, so the report is internally inconsistent rather than silent.

Fail-closed: the outcome is a refusal either way; no fill is invented.

## 5. N81 / N85 re-confirmed (P1, inherited, still open)

The adapter does not expose the refused record's symbol, and the specified fix would echo
an unvalidated field if implemented literally.

Measured refusal-row shape and validation order this session:

| Record | Refusal | Row keys | Raw `symbol` in record |
|---|---|---|---|
| credential key + **valid** symbol | `refused_journal_credential_field` | `['line', 'reason', 'status']` | `DOGE_USDT` (never validated) |
| credential key + **invalid** symbol | `refused_journal_credential_field` | `['line', 'reason', 'status']` | `not-a-symbol` (never validated) |
| invalid symbol only | `refused_journal_symbol_mismatch` | `['line', 'reason', 'status']` | `not-a-symbol` (rejected) |
| credential key inside `payload` | `refused_journal_credential_field` | `['line', 'reason', 'status']` | `DOGE_USDT` (never validated) |

The credential guard (`bitpin/journal_staged_fill.py:362`) fires **before** the
`SYMBOL_PATTERN` validation at `:390` and short-circuits. A literal "echo the envelope's
`symbol`" implementation would re-emit an unvalidated field from exactly the record class
the credential guard exists to quarantine.

Required rule, unchanged from the twenty-seventh pass: bind the symbol only after step 5
succeeds, and report `symbol: None` for every refusal produced at steps 1–5.

Fail-closed today: no value from a credential-bearing record is currently echoed — the
refusal rows carry no `symbol` key at all. This is a hazard in the *specified* fix, not a
live leak.

## 6. Central product blocker re-confirmed (G4/G6/G7)

`bitpin/memecoin_policy.py` ends with `eligible = not reasons`, and appends
`contract_risk_unknown` whenever `contract_risk_status` is `unknown` or `unavailable`
(`:130-133`). No free, independent contract-risk verifier exists at zero cost, so the
status stays `unknown` and every candidate is rejected by construction. This is correct
fail-closed behaviour, not a defect to route around: it keeps the Row 39 bridge inert and
`paper_candidate_shortlist` empty in practice.

## 7. Product capability state (unchanged by this pass)

`docs/PRODUCT_TRACEABILITY_MATRIX_FA.md` still carries **no weights**, so an overall
completion percentage is not calculable from it and **no capability moves to Done** in
this pass. The matrix's own update policy requires a real file/function reference, a test,
and CI output before any status changes; a read-only audit produces none of those.

The two capabilities with the clearest remaining gap are unchanged:

- **Row 23 Trade Replay** — deterministic replay is blocked by N79.
- **Row 39 Memecoin Research → Paper bridge** — blocked by G4/G6/G7 (no proven free
  24h quote-turnover field, no auditable asset→network→contract mapping at zero cost).

## 8. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 18 (N79)**: make recorded-journal replay possible without weakening freshness. | (1) `load_journal_snapshots` accepts a declared replay reference time and passes it as `now` to `read_journal`. (2) `scripts/paper_fill_sim.py` gains `--as-of EPOCH`; the value is echoed in `config.replay_reference_time` and in the text output; omitting it keeps today's wall-clock behaviour byte-identical. (3) `simulate_staged_fill` still refuses `refused_stale_at_fill` when the record is not fresh at `decision_at + latency_seconds`; every adapter validation stays unchanged. (4) Tests: a journal older than the freshness bound replays with `--as-of` and fills; the same journal without `--as-of` still refuses; `--as-of` before the record's `received_at` still refuses future evidence; `--as-of` after `decision_at + latency + max_age` still refuses at the latency stage; a malformed `--as-of` is an `invalid_input` exit (code 2), not a traceback; the refusal remains a named status on `--journal`. (5) `docs/PAPER_FILL_SIMULATION_FA.md` documents the reference-time semantics and corrects the `read_journal` signature note, which presents `now` as caller-supplied while the only production caller omits it. (6) No default changes, no new dependency, no network, no credential, no workflow permission. (7) Identical journal bytes replayed twice with the same `--as-of` produce byte-identical output (Row 23). |
| **P1 — run 19** | **Run 19a (N81 + N85)**: expose the refused record's symbol from the adapter, echo-safe by construction. | (1) `read_journal` refusal rows gain a `symbol` that is a `SYMBOL_PATTERN`-validated string or `None`. (2) The symbol is bound only after step 5 of §5; every refusal raised at steps 1–5 reports `symbol: None`, so a credential-bearing record can never echo an unvalidated field. (3) `STATUS_REFUSED_LINE` (unparseable JSON) keeps `symbol: None`. (4) Existing `read_journal` consumers keep their current keys; the change is additive. (5) Tests: each book/mid/level refusal class reports the envelope symbol; a non-JSON line reports `None`; a credential-bearing record with a valid symbol reports `None`; a credential-bearing record with an invalid symbol reports `None`; the returned row shape is asserted explicitly. (6) Correct the false "carries no usable symbol" docstring in `scripts/paper_fill_sim.py`, which this pass confirmed is wrong. |
| **P1 — run 19** | **Run 19b (N80)**: stop reporting a refused journal record as a missing one. | (1) `load_journal_snapshots` returns `unusable_record_symbols` and `refused_at` with the same semantics as `load_snapshots`. (2) An intent whose only record for its symbol was refused reports `refused_snapshot_unusable_record` (or `refused_snapshot_without_levels` for a level-less record) with the matching summary counter incremented, on the `--journal` route. (3) A symbol with genuinely no record still reports `refused_no_recorded_snapshot`. (4) Tests: one per reachable refused-record class (`crossed book`, `empty_side`, `level`, `mid_price` **with an explicit `mid_price` field**) proving the intent status and the counter; one proving the missing-record case is unchanged; one proving `no_usable_book`/`no_usable_record` are no longer structurally zero on `--journal`. (5) No change to `_intent_gate`, to the adapter's validations, or to the producer's stripping rule. (6) Full suite green. |
| P2 | **N77**: make the refusal-vocabulary claim true per route | Document that `--journal` passes the adapter's `refused_journal_*` statuses through unchanged, including in `inputs.snapshot_refusals[].status`, and that `SNAPSHOT_REFUSAL_STATUSES` governs `--snapshots`/`--report`; correct `scripts/paper_fill_sim.py` module docstring and `docs/PAPER_FILL_SIMULATION_FA.md`; add one test asserting every status the journal route emits belongs to one declared set. No behaviour change. Fold into Run 19b. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Record that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path. |
| P2 | **N83**: refresh PR #1's description to the real head | Replace the stale "fifteenth pass" top block with the current head and pass number, and label older validation blocks historical. Requires an owner-authorized PR body edit. |
| P3 | **N65/N66/N84**: correct the audit trail's reporting notes | Cite the compare/PR API for head reporting, keep the two test-count definitions separate, and grep `--include='*.py'` to avoid `__pycache__` false matches. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. `eligible_for_paper` therefore stays
  `False` by construction, which keeps the Row 39 bridge inert and
  `paper_candidate_shortlist` empty in practice. Correct fail-closed behaviour, not a bug
  to route around.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): owner policy decisions.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: classifier and out-of-sample evaluation exist; wiring
  into scoring is an owner decision after review.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert on a feature branch (GitHub runs `schedule` triggers
  from the default branch only), and this session has no authority to add a schedule on
  `main` or to grant itself write permission. No automation was created, so runs do not
  overlap; each run must re-verify §1 before touching code.

## 9. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that replay is validated against real market microstructure, that the cost model reflects
  real fills, or that any candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit28`. No Bitpin endpoint, news
  feed, or on-chain source was contacted; no live market claim is made. The `adapted=1`
  outcome in §3 is a validated recorded book over hand-written levels, not real depth.
- The traceability matrix still carries no weights, so an overall progress percentage is
  not calculable from it. No capability moves to Done.
- `guard_paper_runner` governs only the paper CLI `Runner`; nothing here claims it disables
  every live CLI or `LiveBroker` entrypoint.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 10. Next task

Implement **Run 18** per §8 in one bounded commit: add `--as-of EPOCH`, thread it through
`load_journal_snapshots` into `read_journal(now=…)`, keep the wall-clock default
byte-identical, keep every adapter and staged-fill gate intact, cover the six clock cases
plus repeat-replay determinism, and correct the `read_journal` signature note in
`docs/PAPER_FILL_SIMULATION_FA.md`. Run 19a (N81 + N85) must precede Run 19b (N80),
because the adapter does not currently expose the refused record's symbol and must not
expose it unsafely.
