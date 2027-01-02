# OpenHands read-only audit — 2026-12-31 (twenty-fifth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `26ad85649d5bfd23641ddc586513f15766100e63`
("feat(paper): evaluate the intent gate before any snapshot lookup (Run 17)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe below ran
offline against hand-written fixtures under `/tmp/audit25`.

This is the first pass of a new operating session. It re-establishes the safety
invariants from scratch, re-measures the baseline independently, **closes N78 as
resolved** (the previous pass's P1 task, now implemented in `26ad856`), re-verifies
N79 and N77, and reports one new capability-blocking finding (N80) that earlier passes
did not cover.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=26ad8564…` = local `git rev-parse HEAD` = `26ad8564…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /commits/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` (unchanged, dated 2026-12-24) | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/26ad8564…/check-runs` → 6 of 6 `completed`/`success` | PASS |

CI at the audit head (6 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52987981856/job/164063145001 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52987981856/job/164063145607 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52987981816/job/164063145423 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52987981831/job/164063145413 |
| `Public market and RSS research` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52987971918/job/164063114660 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164063929036 |

All five checks ran at this head because `26ad856` touches `scripts/paper_fill_sim.py`,
which is on the research workflow's path allowlist
(`.github/workflows/memecoin-research-manual.yml:32`).

Workflow permissions re-read at head and unchanged:
`autonomous-development-supervisor.yml` (`contents: read`, `pull-requests: read`),
`python-tests.yml` (`contents: read`), `free-security-scans.yml` (`contents: read`),
`memecoin-research-manual.yml` (`contents: read`), `codeql.yml` (`actions: read`,
`contents: read`, `security-events: write` — GitHub-managed CodeQL). No agent granted
itself write authority; no workflow was modified.

## 2. Baseline re-measured in this session

```
python3 --version
→ Python 3.13.15

python3 -m unittest discover -s tests
→ Ran 3248 tests in 132.826s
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
- Delta against the twenty-fourth pass (`91f8da5`, 3235): **+13**. The thirteen tests
  added by Run 17 in `tests/test_paper_fill_sim_cli.py` are exactly the delta:

```
test_live_intent_is_named_even_without_a_usable_snapshot
test_order_authorized_intent_is_named_even_without_a_usable_snapshot
test_unknown_intent_field_is_named_even_without_a_usable_snapshot
test_non_mapping_intent_is_named_even_without_a_usable_snapshot
test_negative_notional_is_named_even_without_a_usable_snapshot
test_unreadable_decision_at_is_refused_as_an_invalid_intent
test_valid_intent_without_any_record_keeps_the_missing_snapshot_status
test_unknown_field_value_is_never_echoed
test_live_intent_never_reaches_the_ledger
test_journal_route_answers_the_intent_gate_first
test_report_route_answers_the_intent_gate_first
test_text_format_prints_the_gate_counter
test_gate_refusal_set_names_the_three_intent_statuses
```

The 21 skips, by exact reason as printed by the runner:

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

`grep -rn "TODO\|FIXME" bitpin/ scripts/` → no match. No unfinished-implementation
marker exists in product code.

## 3. N78 — CLOSED as resolved (previous pass's P1 task, implemented in `26ad856`)

Run 17 extracted `paper_fill_simulation.gate_intent` (`bitpin/paper_fill_simulation.py:285-303`)
as the single public gate helper and made `simulate_intents`
(`scripts/paper_fill_sim.py:381-426`) call it **before** `select_snapshot`. This pass
re-verified the closure independently against hand-written fixtures.

Direct probe (no usable snapshot of any kind — empty index):

| Intent | Status now | `stages[0]` / later stages | `summary.intent_gate_refusals` |
|---|---|---|---|
| `execution_mode="live"`, `order_authorized=true` | `refused_non_paper_intent` | `intent=refused`, all later `not_reached` | 1 |
| unknown field `api_key="SECRET-VALUE"` | `refused_unknown_intent_field` | `intent=refused`, all later `not_reached` | 1 |
| `notional_quote="-5"` | `refused_invalid_intent` | `intent=refused`, all later `not_reached` | 1 |
| `decision_at="not-a-time"` | **`refused_invalid_intent`** | `intent=refused`, all later `not_reached` | 1 |
| valid paper-only intent | `refused_no_recorded_snapshot` | `intent=passed`, `latency=refused` | 0 |

Every acceptance criterion from the twenty-fourth pass §7 holds:

1. One public helper builds the intent-stage refusal from `_base_result` + `_intent_gate`;
   `gate_intent` is imported and used by the CLI. **Met.**
2. `simulate_intents` calls it before `select_snapshot`; refusals carry the named status
   with `intent` refused and later stages `not_reached`. **Met.**
3. The snapshot-family statuses are produced only for gate-passing intents, including
   `decision_at="not-a-time"`, which is now `refused_invalid_intent` on every route.
   **Met** — this was the case the previous pass proved unreachable.
4. `summary.intent_gate_refusals` exists and the text renderer prints it. **Met.**
5. The unknown-field value is never echoed:
   `"SECRET-VALUE" in json.dumps(out)` → **`False`**. **Met.**
6. Tests exist for each status, the valid-intent regression, the no-echo rule, both
   `--journal` and `--report` route ordering, and a live intent never reaching the
   ledger. **Met** (13 tests, §2).
7. `docs/PAPER_FILL_SIMULATION_FA.md` documents the ordering. **Met.**

Both halves of the original defect are fixed: the paper-gate refusal is now always named,
and the emitted `stages` list is present and readable instead of collapsing to
`[('latency','refused')]`.

## 4. N79 re-verified independently (inherited, still open) — and it is a Trade Replay determinism defect

`scripts/paper_fill_sim.py:266-298` (`load_journal_snapshots`) calls

```
read_journal(path, max_book_age_seconds=max_snapshot_age_seconds,
             mid_price_policy=MID_POLICY_ALLOW_BOOK_DERIVED)
```

without passing `now`. `read_journal` (`bitpin/journal_staged_fill.py:517-535`)
therefore defaults to `time.time()`, and `adapt_journal_record` refuses a record older
than `max_book_age_seconds` relative to that wall clock with
`refused_journal_stale_evidence` (`:437-439`).

Reproduced end to end this session with an intent whose `decision_at` equals the record's
`received_at` (a legitimate, non-look-ahead replay):

```
age=5    s loaded=1  invalid=0  refusals=[]                              -> status=filled
age=3600 s loaded=0  invalid=1  refusals=['refused_journal_stale_evidence'] -> status=refused_no_recorded_snapshot
```

Why this matters, re-stated with one added reason:

1. **The documented route cannot do what its documentation says.**
   `docs/PAPER_FILL_SIMULATION_FA.md:196-197` states that a saved research report strips
   the book by safety design, "so replay a recorded book with `--journal`". With a 120 s
   wall-clock bound, the only `--journal` replay that succeeds is one started within two
   minutes of capture. The capability "replay a recorded book" is effectively
   unavailable.
2. **The documentation itself contradicts the call site.** The same document prints
   `read_journal(path, *, symbol=None, now, max_book_age_seconds, …)`
   (`docs/PAPER_FILL_SIMULATION_FA.md:166`) — `now` is presented as a required keyword —
   while `load_journal_snapshots` never supplies it. The documented contract and the
   implemented one disagree.
3. **New in this pass — it is a product-capability defect, not merely a usability one.**
   Traceability matrix **Row 23 (Trade Replay)** states the acceptance criterion
   "بازپخش deterministic از رویدادهای نسخه‌بندی‌شده" — *deterministic replay of versioned
   events*. N79 makes replay of identical journal bytes produce **different outcomes
   depending on when the replay is started**, which is a direct violation of that
   criterion for the `--journal` route. It should be tracked against Row 23 as well as
   against the paper-fill CLI docs.
4. **The two recorded-snapshot routes apply different freshness semantics.** `--snapshots`
   judges a record against `decision_at + latency_seconds` inside `simulate_staged_fill`
   and never consults the wall clock, so the same book evidence is replayable through
   `--snapshots` but not through `--journal`. The adapter's extra wall-clock gate is an
   artefact of the capture-time adapter being reused unchanged for offline replay.
5. **On top of being wrong, the failure is mislabelled** — see §5 (N80), which this pass
   separates from N79 because it survives a clock fix.

This is a fail-closed defect: no fill is invented, `execution_mode` stays `paper_only`,
`order_authorized` stays `false`, and nothing reaches an order path. It is reported as P1
because it blocks a documented product capability.

The directed fix remains small and weakens no gate: give the replay a declared reference
time (`--as-of EPOCH`, echoed in `config` and in the text output) passed down as `now`;
keep the default at wall clock so nothing changes silently; keep the adapter's other
validations (schema, provenance, timestamp order, future evidence, mid policy, level
validation) and keep `simulate_staged_fill`'s own freshness check at
`decision_at + latency_seconds`. Deriving the reference time implicitly from the intent
file is deliberately **not** proposed, because it would let an intent file silently
redefine freshness.

## 5. N80 (new, P1) — the `--journal` route reports "no record exists" for records that exist and were refused

`load_journal_snapshots` returns exactly
`['index', 'invalid_records', 'journal_records', 'journal_refusals', 'loaded', 'mid_price_policy', 'refusals', 'symbols']`.
It does **not** return `unusable_record_symbols` or `refused_at`, which are the two keys
`simulate_intents` consults (`scripts/paper_fill_sim.py:409-419`) to distinguish "a
record exists for this symbol but is unusable" from "no record exists at all".

Consequence: on the `--journal` route the `_refused_before` branch and the
`_has_unusable_record` branch are **structurally unreachable**. Probed with one
well-formed-but-refused record for `BTC_IRT` and one `BTC_IRT` intent:

| Record defect | Named journal refusal | Intent status reported | True meaning |
|---|---|---|---|
| crossed book | `refused_journal_crossed_book` | **`refused_no_recorded_snapshot`** | record exists and is unusable |
| mid outside spread | `refused_journal_mid_price` | **`refused_no_recorded_snapshot`** | record exists and is unusable |
| empty side | `refused_journal_empty_side` | **`refused_no_recorded_snapshot`** | record exists and is unusable |

The summary proves the same loss of signal — the two counters that should attribute these
are structurally zero:

```
no_usable_book = 0   no_usable_record = 0   no_recorded_snapshot = 1
journal refusal actually recorded: ['refused_journal_crossed_book']
```

`STATUS_SNAPSHOT_UNUSABLE_RECORD` (`refused_snapshot_unusable_record`) and
`STATUS_SNAPSHOT_WITHOUT_LEVELS` (`refused_snapshot_missing_levels`) are therefore
unreachable through `--journal`. An owner debugging why a recorded book produced no fill
is told the book does not exist, when it exists and was refused for a specific, named,
reported reason.

This is distinct from N79 and from N77:

- **N79** is the wall-clock freshness bound refusing evidence that is legitimately
  replayable.
- **N80** is the *reporting* of a refused record as a *missing* record. It survives any
  clock fix: even with `--as-of`, a genuinely crossed or credential-tainted record would
  still be reported as "no record exists".
- **N77** is the claim that `SNAPSHOT_REFUSAL_STATUSES` is the vocabulary of all three
  routes; N80 is the claim that the *intent-level* status distinguishes missing from
  unusable.

Fail-closed: no fill is invented, no live path is touched. Reported as P1 because it
misdirects the operator away from the actual refusal reason and blocks trustworthy replay
evidence (Row 23).

Directed fix, smallest complete: have `load_journal_snapshots` populate
`unusable_record_symbols` from the journal envelope's `symbol` for each refused record
(the envelope does carry `symbol`; only the refusal rows omit it), and pass the existing
refusals through while keeping the `--snapshots` semantics unchanged. Correct the
docstring's "journal record itself carries no usable symbol" justification, which this
pass measured to be inaccurate. No gate rule, adapter validation, or dependency changes.

## 6. N77 re-verified (inherited, still open)

`load_journal_snapshots` copies the adapter's refusals into `inputs.snapshot_refusals` in
the snapshot-input shape, but the `status` values are the adapter's `refused_journal_*`
vocabulary. Measured this pass:

```
refusal keys   : {('line', 'reason', 'status')}
journal statuses: ['refused_journal_schema_version', 'refused_journal_line_not_json']
SNAPSHOT_REFUSAL_STATUSES: 5 members, all 'refused_snapshot_*'
intersection with SNAPSHOT_REFUSAL_STATUSES: {} (empty)
```

The count invariant (`invalid_records == len(refusals)`) holds on this route. The
vocabulary claim does not: `scripts/paper_fill_sim.py:29-34`, `:213-227` and
`docs/PAPER_FILL_SIMULATION_FA.md:217-227` present the five-member
`SNAPSHOT_REFUSAL_STATUSES` set as the vocabulary for all three routes.

The earlier precision defect is re-confirmed: the `load_journal_snapshots` docstring
justifies the hard-coded `symbol: None` with "the journal record itself carries no usable
symbol". That reason is inaccurate — the journal envelope carries `symbol`; only the
adapter's refusal rows report `line`/`reason`/`status`. The `null` is an echo-conservative
choice, not a property of the record.

`SNAPSHOT_REFUSAL_STATUSES` has no production consumer, so this is a contract and
documentation defect today, not a live failure. N80's fix will make the `symbol` available
and lets N77's docstring correction be made truthfully in the same pass.

## 7. Carried findings re-verified at head

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while the branch carries 27 `AUDIT_*.md` records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `grep -c "confirm-live\|I ACCEPT THE RISK" README.md` → `5` | **OPEN** |
| **Row 10** market regime implemented and evaluated but not wired into research | `grep -c regime bitpin/memecoin_research.py` → `0`; imported only by `scripts/market_regime_eval.py` and its tests | OPEN, deliberately deferred (owner decision) |
| **Row 23** Trade Replay determinism | violated by N79 (§4.3); was previously tracked only as a CLI usability issue | **OPEN — now attributed to Row 23** |
| **N65/N66 (P3)** `behind_by` / merge-base reporting | `git rev-parse --is-shallow-repository` → `true`; this pass read PR head/base and `main` from the API instead of trusting local merge-base output | CARRIED |
| **N24** 12-hour cadence | `.github/workflows/autonomous-development-supervisor.yml:6` still carries `cron: "17 */12 * * *"`, inert while the workflow exists only on a feature branch | OPEN, owner action |

## 8. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 18 (N79)**: make recorded-journal replay possible without weakening freshness. | (1) `load_journal_snapshots` accepts a declared replay reference time and passes it as `now` to `read_journal`. (2) `scripts/paper_fill_sim.py` gains `--as-of EPOCH`; the value is echoed in `config.replay_reference_time` and in the text output; omitting it keeps today's wall-clock behaviour byte-identical. (3) The staged simulation still refuses `refused_stale_at_fill` when the record is not fresh at `decision_at + latency_seconds`; the adapter keeps schema, provenance, timestamp-order, future-evidence, mid-policy and level validation unchanged. (4) Tests: a journal older than the freshness bound replays with `--as-of` and fills; the same journal without `--as-of` still refuses; `--as-of` before the record's `received_at` still refuses future evidence; `--as-of` after `decision_at + latency + max_age` still refuses at the latency stage; a malformed `--as-of` is an `invalid_input` exit (code 2), not a traceback; the refusal remains a named status on `--journal`. (5) `docs/PAPER_FILL_SIMULATION_FA.md` documents the reference-time semantics, that replay determinism is bounded by the declared time, and corrects the `read_journal` signature note that presents `now` as caller-supplied while the CLI omitted it. (6) No default changes, no new dependency, no network, no credential, no workflow permission. (7) Same identical journal bytes replayed with the same `--as-of` twice produce byte-identical output (the Row 23 determinism criterion). |
| **P1 — run 19** | **Run 19 (N80)**: stop reporting a refused journal record as a missing one. | (1) `load_journal_snapshots` returns `unusable_record_symbols` built from each refused record's envelope `symbol` (never from the refusal rows, which omit it), and the same key semantics as `load_snapshots`. (2) An intent whose only record for its symbol was refused reports `refused_snapshot_unusable_record` with `intent=passed` and `summary.no_usable_record` incremented, on all three route shapes. (3) A symbol with genuinely no record still reports `refused_no_recorded_snapshot`. (4) Tests: one per refused-record class (`crossed book`, `mid_price`, `empty_side`, `level`) proving the intent status and the counter; one proving the missing-record case is unchanged; one proving `no_usable_book`/`no_usable_record` are no longer structurally zero on `--journal`. (5) No change to `_intent_gate`, the adapter's validations, or the producer's stripping rule. (6) Full suite green. |
| P2 | **N77**: make the refusal vocabulary claim true per route | Document that `--journal` passes the adapter's `refused_journal_*` statuses through unchanged and that `SNAPSHOT_REFUSAL_STATUSES` governs `--snapshots`/`--report`; correct `scripts/paper_fill_sim.py:29-34`, `:213-227` and `docs/PAPER_FILL_SIMULATION_FA.md:217-227`; fix the "journal record carries no usable symbol" justification. Add one test asserting every status the journal route emits belongs to a single declared set. No behaviour change. Best folded into Run 19 once `symbol` is available. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Record that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path. |
| P3 | **N65/N66**: correct the audit trail's reporting notes | Cite the compare/PR API, explain `behind_by` through the paired add/revert commits, and state the two test-count definitions separately per §2. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. Paper eligibility stays unreachable by
  construction, which is correct fail-closed behaviour and also means
  `paper_candidate_shortlist` (`bitpin/memecoin_research.py:90-129`) is empty in practice.
- **G10**: the historical 40-item list must come from owner records.
- **N49**: rollback namespace and retention need an owner policy.
- **Promotion criteria** and **numeric risk limits** (roadmap §G): owner policy decisions.
- **Contract-risk verification**: no free, independent verifier identified, so the status
  stays `unknown` and fail-closed.
- **Market regime wiring (Row 10)**: classifier and out-of-sample evaluation exist; wiring
  into scoring is an owner decision after review.
- **Scheduling (N24)**: the 12-hour cadence needs an owner-authorized automation. The
  supervisor workflow's cron is inert on a feature branch, and this session has no
  authority to add a schedule on `main` or to grant itself write permission.

## 9. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that drift metrics are calibrated, that the cost model reflects real fills, or that any
  candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit25`. No Bitpin endpoint,
  news feed, or on-chain source was contacted; no live market claim is made. The
  `filled` outcome in §4 is a simulated fill over a hand-written book with an assumed
  `queue_ahead_ratio`, not real depth.
- The traceability matrix still carries no weights, so an overall progress percentage is
  not calculable from it.
- "N78 closed" means the thirteen acceptance criteria of the twenty-fourth pass §7 were
  re-verified against fixtures; it does not mean the paper fill simulator is validated
  against real market microstructure.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 10. Next task

Implement **Run 18** per §8 in one bounded commit: add a declared replay reference time
(`--as-of EPOCH`) threaded through `load_journal_snapshots` into `read_journal(now=…)`,
keep the wall-clock default byte-identical, keep every existing adapter and staged-fill
gate intact, cover the six clock cases plus the repeat-replay determinism case, and
correct the `read_journal` signature note. Run 19 (N80) follows immediately after, and
N77 is best folded into it.
