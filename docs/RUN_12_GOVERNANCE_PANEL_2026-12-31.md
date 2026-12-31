# Run 12 — panel-readable forecast governance (N48)

Branch: `feature/memecoin-intelligence-paper-first` (PR #1, Draft). Parent commit:
`8217b9a`. Capability chosen by the sixteenth-pass audit.

## What changed

The governance CLI computed a drift comparison, printed it, and discarded it, so the
operator panel could not review the evidence (N48). The payload is now persisted as a
versioned, allowlist-only, paper-only document that the panel re-validates on read.

| File | Change |
|---|---|
| `bitpin/forecast_governance_snapshot.py` | New. Projects the governance payload into a bounded document, re-validates it on read, and reuses `research_snapshot`'s atomic writer and credential-key guard. |
| `scripts/memecoin_research.py` | Opt-in `--save-governance PATH`. Writes only when the comparison completed (exit code 0). |
| `bitpin/panel_research.py` | Seventh fixed panel source plus one read-only rendered block. |
| `.github/workflows/memecoin-research-manual.yml` | New module added to the `push.paths` filter (recurrence guard for the N36/N44/N40 class). |
| `docs/FORECAST_GOVERNANCE_FA.md` | "writes nothing" corrected; opt-in path documented. |
| `docs/PANEL_FA.md` | "sixth source" corrected; the seventh source and its block documented (N62). |
| `tests/test_forecast_governance_snapshot.py` | New. 36 tests. |

Unchanged on purpose: `build_research_snapshot`, snapshot schema v1/v2, screening,
scoring, ranking, and every existing test file.

## Refusals enforced

The producer and the reader share one validator, so a hand-edited file is held to the
same rules as a produced one. Refused: unknown `schema_version`; non-`paper_only`
execution mode; `order_authorized` that is not literally `false`; a status other than
`recorded`; verdict, comparison status, gate status, or reason outside the allowlist;
counts that are negative, boolean, or above the ceiling; `resolved_count` greater than
`record_count`; `later_at` not greater than `earlier_at`; non-finite or oversized
deltas; a `journal` block claiming a write; a `promotion_gate` that disagrees with the
comparison; and any credential-shaped key.

An unavailable delta is stored as `null` and rendered "unavailable"; it is never a
zero. A missing, invalid, or stale document renders a named status and no numbers, so
an unreadable artifact can never look like a clean comparison.

## Verification (measured in this run, Python 3.13.15)

```
python -m unittest discover -s tests
→ Ran 3137 tests in 134.406s
→ OK (skipped=21)               exit 0

python -m unittest tests.test_forecast_governance tests.test_forecast_governance_cli \
                   tests.test_research_snapshot tests.test_panel_research
→ Ran 118 tests in 0.215s
→ OK                            exit 0   (the §2 baseline, unmodified)

python -m unittest tests.test_forecast_governance_snapshot
→ Ran 36 tests in 0.140s
→ OK                            exit 0

python -m unittest tests.test_research_isolation tests.test_panel_i18n
→ Ran 13 tests
→ OK                            exit 0
```

Baseline before the change was 3101 tests; the new file adds 36. Unique test methods:
3137 (`grep -rho "def test_[a-z0-9_]*" tests/*.py | wc -l`), matching the runner's own
`Ran 3137`, so unique and executed counts coincide. `subTest` blocks (220) do not
affect the runner's count.

## Two defects the new tests caught before commit

1. The read-side validator reused the producer's journal shape, so every stored
   document validated as `invalid`. Split into `_journal` (producer) and
   `_stored_journal` (reader).
2. `JOURNAL_STATUSES` listed `ok`, but `JsonlResearchForecastJournal.inspect()` reports
   `clean`. `--save-governance` therefore failed on a healthy journal.

Also hardened: `True == 1` in Python, so `schema_version` is now matched with a strict
integer type check instead of equality.

## Non-claims

- A green suite shows the tested paths behave as their assertions claim. It does not
  show the drift metrics are calibrated, that any candidate is paper-eligible, or that
  live trading would be safe.
- Nothing here promotes a strategy, authorizes an order, or adds an activation control.
  `promotion_gate` remains closed even for a perfect comparison.
- No Bitpin, news, or market endpoint was contacted by this run's tests. No credential,
  authenticated endpoint, order path, deposit, withdrawal, transfer, or paid service was
  used.

## Next task

Run 9c (N53): align `docs/AUTONOMOUS_DEVELOPMENT_ENGINE.md:18`, which still says no
verified free coding-agent runtime is connected to this repository. Documentation only;
no workflow permission change.
