# OpenHands read-only audit — 2027-01-01 (twenty-sixth pass)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft).
Audit head: `661d8034393ab559613b0417eed1d85354883ca3`
("docs: record twenty-fifth-pass read-only audit (N80 journal unusable-record label)").

Scope: **read-only audit only.** No source, test, workflow, or configuration file was
edited and no product capability was implemented in this pass. No request was made to
Bitpin, an exchange, a news feed, or any paid service; no credential, authenticated
endpoint, order path, deposit, withdrawal, or transfer was used. Every probe below ran
offline against hand-written fixtures under `/tmp/audit26`.

This is the first pass of a new operating session. It re-establishes the safety
invariants from scratch, re-measures the baseline independently, independently
reproduces the two inherited P1 defects (N79, N80), and reports **four new findings** —
one of which (N81) invalidates the previous pass's directed fix for N80 and must be
resolved before Run 19 can be implemented as written.

## 1. Safety invariants verified before the audit

| Check | Evidence (this session) | Result |
|---|---|---|
| Checked-out branch is the permitted one | `git rev-parse --abbrev-ref HEAD` → `feature/memecoin-intelligence-paper-first` | PASS |
| PR #1 state | `GET /repos/.../pulls/1` → `state=open`, `draft=true`, `merged=false` | PASS |
| PR #1 base/head refs | `base.ref=main`, `head.ref=feature/memecoin-intelligence-paper-first` | PASS |
| Branch HEAD equals PR head SHA | `head.sha=661d8034…` = local `git rev-parse HEAD` = `661d8034…` | PASS |
| Only one PR exists | `GET /pulls?state=all` → count `1` | PASS |
| `main` untouched | `GET /git/ref/heads/main` → `fe41db420f1d95ffd14de9c38930e99591db5dd7` | PASS |
| Working tree clean before the audit | `git status --porcelain` → empty | PASS |
| CI green at the audit head | `GET /commits/661d8034…/check-runs` → 5 of 5 `completed`/`success` | PASS |

Note on the initial workspace state: the sandbox started on
`openhands-workspace-7g78ymfLjD0qGQxfUkOuEm`, which tracked `main`. The permitted branch
was fetched explicitly (`refs/heads/feature/…:refs/remotes/origin/feature/…`) and checked
out before any other action, because a plain `git fetch origin <branch>` on a shallow
clone did not create the remote-tracking ref. No work was performed while `main` was
checked out, and no commit was made to `main`.

CI at the audit head (5 checks, all `success`):

| Check | Link |
|---|---|
| `unittest (3.11)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52996742977/job/164092624243 |
| `unittest (3.12)` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52996742977/job/164092624579 |
| `Analyze Python code` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52996742956/job/164092624268 |
| `Free security scanners` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/actions/runs/52996743012/job/164092624334 |
| `CodeQL` | https://github.com/sajjadbaqbanbasir-collab/bitpin-ai-trader/runs/164093433315 |

The commit under audit touches only `docs/`, so `Public market and RSS research` and
`Verify project guardrails and validate current head` did not trigger; their path filters
are unchanged and both were green on the previous code head `26ad856`.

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
→ Ran 3248 tests in 133.123s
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
  `TestCase` classes (e.g. `test_config_validation`, `test_dry_run_writes_nothing`).
- **Outcome: 3227 passed, 21 skipped, 0 failed, 0 errors** (3227 = 3248 − 21).
- Delta against the twenty-fifth pass (`661d803`, 3248): **0**. This pass added no code,
  so the baseline is unchanged by construction — the measurement confirms nothing was
  silently lost between sessions.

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

`grep -rn "TODO\|FIXME" bitpin/ scripts/` → no match. No unfinished-implementation marker
exists in product code.

## 3. N79 independently reproduced (P1, inherited, still open)

Claim under test: `load_journal_snapshots` (`scripts/paper_fill_sim.py:266-298`) calls
`read_journal(path, max_book_age_seconds=…, mid_price_policy=MID_POLICY_ALLOW_BOOK_DERIVED)`
without `now`, so the adapter defaults to `time.time()` and refuses evidence older than
`max_snapshot_age_seconds` relative to the **wall clock** rather than to the intent's
`decision_at`.

Code confirmed at head: `read_journal` (`bitpin/journal_staged_fill.py:517-535`) accepts
`now` as a keyword and `_clock` (`:153-162`) falls back to `time.time()` when it is `None`.
`load_journal_snapshots` never supplies it. `docs/PAPER_FILL_SIMULATION_FA.md:166` prints
`read_journal(path, *, symbol=None, now, max_book_age_seconds, …)`, presenting `now` as a
caller-supplied keyword, while the only production caller omits it — the documented and
implemented contracts disagree.

Independent probe this session, one intent whose `decision_at` equals the record's
`received_at`, identical journal bytes, only the age differing:

```
fresh (age=5s)      exit=0 status='filled'                        journal_refusals=[]
stale (age=3600s)   exit=0 status='refused_no_recorded_snapshot'  journal_refusals=['refused_journal_stale_evidence']
```

The defect reproduces exactly as reported. `docs/PAPER_FILL_SIMULATION_FA.md:196-197`
instructs the operator to replay a recorded book with `--journal` (the saved research
report strips the book by design), so the documented capability is reachable only when the
replay is started within `--max-snapshot-age-seconds` (default 120 s) of capture.

This violates traceability matrix **Row 23 (Trade Replay)**, whose acceptance criterion is
"بازپخش deterministic از رویدادهای نسخه‌بندی‌شده" — *deterministic replay of versioned
events*: identical journal bytes produce different outcomes depending on when the replay
starts.

Fail-closed: no fill is invented, `execution_mode` stays `paper_only`, `order_authorized`
stays `false`, nothing reaches an order path.

## 4. N80 independently reproduced (P1, inherited, still open)

Claim under test: `load_journal_snapshots` does not return `unusable_record_symbols` or
`refused_at`, so the `_has_unusable_record` and `_refused_before` branches in
`simulate_intents` (`scripts/paper_fill_sim.py:409-419`) are structurally unreachable on
the `--journal` route, and a refused record is reported as a missing one.

Structural check at head:

```
load_journal_snapshots(...) keys:
  ['index', 'invalid_records', 'journal_records', 'journal_refusals',
   'loaded', 'mid_price_policy', 'refusals', 'symbols']
'unusable_record_symbols' present: False
'refused_at' present: False
```

Behavioural probe, one well-formed-but-refused record per symbol, one intent per symbol:

| Record defect | Named journal refusal | Intent status reported | `no_usable_book` | `no_usable_record` | `no_recorded_snapshot` |
|---|---|---|---|---|---|
| crossed book | `refused_journal_crossed_book` | `refused_no_recorded_snapshot` | 0 | 0 | 1 |
| empty ask side | `refused_journal_empty_side` | `refused_no_recorded_snapshot` | 0 | 0 | 1 |

`STATUS_SNAPSHOT_UNUSABLE_RECORD` (`refused_snapshot_unusable_record`) and
`STATUS_SNAPSHOT_WITHOUT_LEVELS` (`refused_snapshot_without_levels`) are unreachable
through `--journal`, and the two counters that should attribute them are structurally
zero. An operator debugging why a recorded book produced no fill is told the book does not
exist, when it exists and was refused for a specific, named, already-reported reason.

N80 is distinct from N79: it survives any clock fix. Even with a declared reference time,
a genuinely crossed record would still be reported as "no record exists".

Fail-closed: no fill is invented, no live path is touched. Reported as P1 because it
misdirects the operator and blocks trustworthy replay evidence (Row 23).

## 5. N81 (new, P1) — the previous pass's directed fix for N80 is not implementable as written

The twenty-fifth pass §5 directs: *"have `load_journal_snapshots` populate
`unusable_record_symbols` from the journal envelope's `symbol` for each refused record
(the envelope does carry `symbol`; only the refusal rows omit it)"*.

The second clause is true, but the conclusion does not follow. Measured this session:

```
read_journal(...) refusal row  → {"line": 1, "status": "refused_journal_crossed_book",
                                  "reason": "journal record book is crossed or locked"}
refusal row keys               → ['line', 'reason', 'status']
read_journal(...) return keys  → ['adapted', 'execution_mode', 'invalid_records',
                                  'mid_price_policy', 'order_authorized', 'records',
                                  'refusals', 'snapshots']
read["records"]                → int (a count, not the parsed envelopes)
```

`load_journal_snapshots` receives only `snapshots`, `refusals` and the `records` **count**.
It has no access to the parsed envelope, so it cannot recover `symbol` for a refused
record. At the refusal site (`bitpin/journal_staged_fill.py:571-577`) the parsed `record`
**is** in scope and does carry `symbol` — the information exists one layer below where the
previous pass expected to consume it.

Therefore Run 19 requires a small, additive adapter change before the CLI change:
`read_journal` must expose the refused record's symbol in an echo-safe form (a usable
non-empty string only, exactly the rule `load_snapshots` already applies at
`scripts/paper_fill_sim.py:236-240`), or expose a `line → symbol` index. The
`STATUS_REFUSED_LINE` case (line is not valid JSON) has no envelope at all and must stay
`None`.

This is not a scope expansion; it is the missing precondition for the capability the
previous pass specified. Recorded as P1 because it blocks Run 19.

## 6. N82 (new, P2) — one refused-record class in the previous pass's test list is unreachable without a `mid_price` field

The twenty-fifth pass §5 lists four refused-record classes to cover in Run 19:
`crossed book`, `mid_price`, `empty_side`, `level`. Measured this session under the CLI's
actual policy (`mid_price_policy="allow_book_derived"`):

| Fixture | Refusal produced |
|---|---|
| record with **no** `mid_price` field, book bid 1 / ask 2 | `ADAPTED` (not refused) |
| record with `mid_price: 100.5` (float) | `refused_journal_mid_price` |
| record with `mid_price: "500"` outside the book spread | `refused_journal_mid_price` |
| record with a zero-amount level | `refused_journal_level` |

`refused_journal_mid_price` **is** reachable, but only when the record explicitly carries a
`mid_price`. A record without the field is adapted because the CLI derives the mid from
the book by design (`docs/PAPER_FILL_SIMULATION_FA.md:132-135`). A first attempt in this
pass used a bid-1/ask-2 book with no `mid_price` and observed `partial_fill` instead of a
refusal, which is the trap Run 19's fixture must avoid.

No code change is implied; this is a precision correction to the Run 19 test list.

## 7. N77 re-verified (inherited, still open)

```
SNAPSHOT_REFUSAL_STATUSES            → 5 members, all 'refused_snapshot_*'
journal route refusal statuses       → ['refused_journal_crossed_book', …]
intersection                         → {} (empty)
```

`scripts/paper_fill_sim.py:29-34`, `:213-227` and `docs/PAPER_FILL_SIMULATION_FA.md:217-227`
present the five-member `SNAPSHOT_REFUSAL_STATUSES` set as the vocabulary of all three
routes. On `--journal` the statuses are the adapter's `refused_journal_*` vocabulary
instead. The count invariant (`invalid_records == len(refusals)`) does hold on this route.

`SNAPSHOT_REFUSAL_STATUSES` has no production consumer, so this is a contract and
documentation defect today, not a live failure. N81's fix makes the `symbol` available and
lets N77's docstring correction ("the journal record itself carries no usable symbol",
`scripts/paper_fill_sim.py:277-280`) be corrected truthfully in the same pass.

## 8. N83 (new, P2) — PR #1's top description block is stale by ten passes

`GET /pulls/1` returns a body whose first block is headed *"Read-only audit — fifteenth
pass — head `a68ae2a` (2026-12-31)"*. The actual head is `661d803` (twenty-fifth pass).
Ten passes of code and documentation have landed since that block was written, including
Runs 13 through 17.

This is the same failure mode as the previously recorded N61 and N38: the PR body is the
only owner-facing summary, and it currently understates the branch by ten passes. It is
recorded here rather than fixed, because this pass is audit-only and the body is not a
repository file.

## 9. N84 (new, P3) — `__pycache__` artifacts pollute naive `grep` audits

`bitpin/__pycache__/*.pyc` exists in the working tree. `.gitignore:48` ignores
`__pycache__/` and `git ls-files | grep -c '\.pyc$'` → `0`, so there is **no** commit risk
and the tree is clean. The practical consequence is that repository-wide `grep` for
audit purposes returns binary `.pyc` matches (this pass saw
`grep: bitpin/__pycache__/memecoin_research.cpython-313.pyc: binary file matches`), which
can mislead a "does X exist?" check. Future audits should grep `bitpin/ scripts/ tests/`
with `--include='*.py'`.

## 10. Carried findings re-verified at head

| Finding | Evidence checked this session | Status |
|---|---|---|
| **N53 (P2)** engine-status document contradicts observed provenance | `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18` still reads "No verified, free-to-run coding agent runtime is currently connected to this repository/infrastructure" while the branch carries 28 `AUDIT_*.md` records and multiple code commits | **OPEN** |
| **N47 (P2)** README documents a live workflow this branch disables | `grep -c "confirm-live" README.md` → `5`; `README_FA.md` → `6` | **OPEN** |
| **Row 10** market regime implemented and evaluated but not wired into research | `PUBLIC_PATHS` and research modules unchanged; classifier reachable only from `scripts/market_regime_eval.py` and its tests | OPEN, deliberately deferred (owner decision) |
| **Row 23** Trade Replay determinism | violated by N79 (§3); now also blocked in reporting by N80 (§4) | **OPEN** |
| **Row 39** research → paper bridge | `paper_candidate_shortlist` exists (`bitpin/memecoin_research.py:53,90,654`) and is consumed by `bitpin/portfolio_replay.py:86` and `bitpin/research_snapshot.py:402,452`; the bridge is **inert by construction** because `portfolio_replay.py:104` requires `paper_eligible is True`, which G4/G6/G7 keep unreachable | OPEN, blocked (owner data) |
| **N62** panel source count in docs | `PUBLIC_PATHS` has 7 sources including `forecast_governance`; Run 12 landed | CLOSED (re-verified) |
| **N65/N66 (P3)** `behind_by` / merge-base reporting | `git rev-parse --is-shallow-repository` → `true`; this pass read PR head/base and `main` from the API instead of trusting local merge-base output | CARRIED |
| **N24** 12-hour cadence | `autonomous-development-supervisor.yml:6` still carries `cron: "17 */12 * * *"`, inert while the workflow exists only on a feature branch | OPEN, owner action |

## 11. Prioritized implementation plan with acceptance criteria

| Priority | Task | Acceptance criteria |
|---|---|---|
| **P1 — next run** | **Run 18 (N79)**: make recorded-journal replay possible without weakening freshness. | (1) `load_journal_snapshots` accepts a declared replay reference time and passes it as `now` to `read_journal`. (2) `scripts/paper_fill_sim.py` gains `--as-of EPOCH`; the value is echoed in `config.replay_reference_time` and in the text output; omitting it keeps today's wall-clock behaviour byte-identical. (3) `simulate_staged_fill` still refuses `refused_stale_at_fill` when the record is not fresh at `decision_at + latency_seconds`; the adapter keeps schema, provenance, timestamp-order, future-evidence, mid-policy and level validation unchanged. (4) Tests: a journal older than the freshness bound replays with `--as-of` and fills; the same journal without `--as-of` still refuses; `--as-of` before the record's `received_at` still refuses future evidence; `--as-of` after `decision_at + latency + max_age` still refuses at the latency stage; a malformed `--as-of` is an `invalid_input` exit (code 2), not a traceback; the refusal remains a named status on `--journal`. (5) `docs/PAPER_FILL_SIMULATION_FA.md` documents the reference-time semantics, states that replay determinism is bounded by the declared time, and corrects the `read_journal` signature note at `:166` that presents `now` as caller-supplied while the CLI omitted it. (6) No default changes, no new dependency, no network, no credential, no workflow permission. (7) The same identical journal bytes replayed twice with the same `--as-of` produce byte-identical output (Row 23). |
| **P1 — run 19** | **Run 19a (N81)**: expose the refused record's symbol from the adapter. | (1) `read_journal` refusal rows gain an echo-safe `symbol` that is a usable non-empty string or `None` — never a payload echo of any other field. (2) `STATUS_REFUSED_LINE` (unparseable JSON) keeps `symbol: None`. (3) A symbol-shaped credential field is still refused and never echoed. (4) Existing `read_journal` consumers keep their current keys; the change is additive. (5) Tests: each refusal class reports the envelope symbol; a non-JSON line reports `None`; a credential-bearing record reports `None`; the returned row shape is asserted explicitly. |
| **P1 — run 19** | **Run 19b (N80)**: stop reporting a refused journal record as a missing one. | (1) `load_journal_snapshots` returns `unusable_record_symbols` and `refused_at` with the same semantics as `load_snapshots`. (2) An intent whose only record for its symbol was refused reports `refused_snapshot_unusable_record` (or `refused_snapshot_without_levels` for a level-less record) with `intent=passed` and the matching summary counter incremented, on the `--journal` route. (3) A symbol with genuinely no record still reports `refused_no_recorded_snapshot`. (4) Tests: one per reachable refused-record class (`crossed book`, `empty_side`, `level`, and `mid_price` **with an explicit `mid_price` field**, per N82) proving the intent status and the counter; one proving the missing-record case is unchanged; one proving `no_usable_book`/`no_usable_record` are no longer structurally zero on `--journal`. (5) No change to `_intent_gate`, to the adapter's validations, or to the producer's stripping rule. (6) Full suite green. |
| P2 | **N77**: make the refusal-vocabulary claim true per route | Document that `--journal` passes the adapter's `refused_journal_*` statuses through unchanged and that `SNAPSHOT_REFUSAL_STATUSES` governs `--snapshots`/`--report`; correct `scripts/paper_fill_sim.py:29-34`, `:213-227`, the `:277-280` docstring, and `docs/PAPER_FILL_SIMULATION_FA.md:217-227`; add one test asserting every status the journal route emits belongs to one declared set. No behaviour change. Fold into Run 19b. |
| P2 | **N53**: align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md` with observed provenance | Record that OpenHands runs produced audit records and code commits on the permitted branch, that the supervisor workflow stays `contents: read`, and that Phase 2 criteria are tracked per run. Documentation only. |
| P2 | **N47**: mark the live workflow out of scope in `README.md` / `README_FA.md` | One short branch-scope note near the `confirm-live` sections; no change to the live code path. |
| P2 | **N83**: refresh PR #1's description to the real head | Replace the stale "fifteenth pass / `a68ae2a`" top block with the current head and pass number, and label older validation blocks historical. Requires an owner-authorized PR body edit. |
| P3 | **N65/N66/N84**: correct the audit trail's reporting notes | Cite the compare/PR API for head reporting, keep the two test-count definitions separate, and grep `--include='*.py'` to avoid `__pycache__` false matches. |

### Blocked, not schedulable by an agent

- **G4/G6/G7**: no proven public 24h quote-turnover field and no auditable
  asset→network→contract mapping at zero cost. Paper eligibility stays unreachable by
  construction, which keeps the Row 39 bridge inert and `paper_candidate_shortlist`
  (`bitpin/memecoin_research.py:90-129`) empty in practice. This is correct fail-closed
  behaviour, not a bug to route around.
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

## 12. Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not show
  that replay is validated against real market microstructure, that the cost model reflects
  real fills, or that any candidate is paper-eligible.
- Every probe ran against hand-written fixtures in `/tmp/audit26`. No Bitpin endpoint, news
  feed, or on-chain source was contacted; no live market claim is made. The `filled`
  outcome in §3 is a simulated fill over a hand-written book with an assumed
  `queue_ahead_ratio`, not real depth.
- The traceability matrix still carries no weights, so an overall progress percentage is
  not calculable from it. No capability moves to Done.
- `guard_paper_runner` governs only the paper CLI `Runner`; nothing here claims it disables
  every live CLI or `LiveBroker` entrypoint.
- No secret, credential, wallet, authenticated endpoint, order path, deposit, withdrawal,
  transfer, or paid service was used. No `main` commit, merge, or force-push occurred.
- PR #1 remains open and Draft. The only file added by this pass is this audit record.

## 13. Next task

Implement **Run 18** per §11 in one bounded commit: add `--as-of EPOCH`, thread it through
`load_journal_snapshots` into `read_journal(now=…)`, keep the wall-clock default
byte-identical, keep every adapter and staged-fill gate intact, cover the six clock cases
plus repeat-replay determinism, and correct the `read_journal` signature note at
`docs/PAPER_FILL_SIMULATION_FA.md:166`. Run 19a (N81) must precede Run 19b (N80), because
the adapter does not currently expose the refused record's symbol.
