"""Leakage-aware expanding walk-forward split planner.

This module only creates chronological index splits. It does not fit models,
select parameters, create trading signals, or execute orders.
"""
import math
from numbers import Real


class WalkForwardError(ValueError):
    """Raised when a time series cannot be split safely."""


def _positive_int(value, name, minimum):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise WalkForwardError("%s must be an integer >= %d" % (name, minimum))
    return value


def _timestamps(values):
    if not isinstance(values, (list, tuple)) or not values:
        raise WalkForwardError("timestamps must be a non-empty list or tuple")
    result = []
    previous = None
    for index, value in enumerate(values):
        if isinstance(value, bool) or not isinstance(value, Real):
            raise WalkForwardError("timestamp at index %d must be numeric" % index)
        current = float(value)
        if not math.isfinite(current):
            raise WalkForwardError("timestamp at index %d is not finite" % index)
        if previous is not None and current <= previous:
            raise WalkForwardError("timestamps must be strictly increasing")
        result.append(current)
        previous = current
    return result


def build_walk_forward_splits(timestamps, train_size, test_size,
                              step_size=None, purge_bars=0,
                              embargo_bars=0):
    """Build expanding-window folds with non-overlapping out-of-sample tests.

    train_size is the initial number of observations available for training.
    Each fold advances its training cutoff by step_size (default: test_size).
    purge_bars observations immediately before each test window are excluded
    from that fold's training set. embargo_bars observations immediately
    after each test window are excluded from all later training sets.

    The caller must choose purge/embargo lengths appropriate to its label
    horizon and feature overlap. Indices refer to the original input sequence.
    """
    ts = _timestamps(timestamps)
    n = len(ts)
    train_size = _positive_int(train_size, "train_size", 1)
    test_size = _positive_int(test_size, "test_size", 1)
    if step_size is None:
        step_size = test_size
    step_size = _positive_int(step_size, "step_size", test_size)
    purge_bars = _positive_int(purge_bars, "purge_bars", 0)
    embargo_bars = _positive_int(embargo_bars, "embargo_bars", 0)

    folds = []
    embargo_ranges = []
    train_end = train_size
    fold_number = 0

    while True:
        test_start = train_end + purge_bars
        test_end = test_start + test_size
        if test_end > n:
            break

        excluded = set()
        for start, end in embargo_ranges:
            excluded.update(range(start, min(end, train_end)))
        train_indices = [i for i in range(train_end) if i not in excluded]
        test_indices = list(range(test_start, test_end))
        if not train_indices:
            raise WalkForwardError("embargo leaves a fold without training observations")

        if set(train_indices).intersection(test_indices):
            raise WalkForwardError("training and test indices overlap")
        if ts[train_indices[-1]] >= ts[test_indices[0]]:
            raise WalkForwardError("training data is not strictly earlier than test data")

        embargo_start = test_end
        embargo_end = min(n, test_end + embargo_bars)
        folds.append({
            "fold": fold_number,
            "train_indices": train_indices,
            "test_indices": test_indices,
            "purged_indices": list(range(train_end, test_start)),
            "embargoed_after_test_indices": list(range(embargo_start, embargo_end)),
            "train_start_ts": ts[train_indices[0]],
            "train_end_ts": ts[train_indices[-1]],
            "test_start_ts": ts[test_indices[0]],
            "test_end_ts": ts[test_indices[-1]],
        })
        if embargo_end > embargo_start:
            embargo_ranges.append((embargo_start, embargo_end))

        fold_number += 1
        train_end += step_size

    if not folds:
        raise WalkForwardError("not enough observations for one complete walk-forward fold")
    return folds
