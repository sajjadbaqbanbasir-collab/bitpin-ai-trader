import unittest

from bitpin.walk_forward import WalkForwardError, build_walk_forward_splits


class WalkForwardSplitTests(unittest.TestCase):
    def test_expanding_windows_are_chronological_and_non_overlapping(self):
        folds = build_walk_forward_splits(
            list(range(20)), train_size=8, test_size=3)
        self.assertEqual(len(folds), 4)
        self.assertEqual(folds[0]["train_indices"], list(range(8)))
        self.assertEqual(folds[0]["test_indices"], [8, 9, 10])
        self.assertEqual(folds[1]["train_indices"], list(range(11)))
        for fold in folds:
            self.assertLess(fold["train_end_ts"], fold["test_start_ts"])
            self.assertFalse(set(fold["train_indices"]) &
                             set(fold["test_indices"]))

    def test_purge_gap_is_excluded_from_training(self):
        folds = build_walk_forward_splits(
            list(range(20)), train_size=8, test_size=3, purge_bars=2)
        first = folds[0]
        self.assertEqual(first["train_indices"], list(range(8)))
        self.assertEqual(first["purged_indices"], [8, 9])
        self.assertEqual(first["test_indices"], [10, 11, 12])

    def test_embargo_after_test_is_excluded_from_later_training(self):
        folds = build_walk_forward_splits(
            list(range(30)), train_size=8, test_size=3,
            step_size=3, embargo_bars=2)
        self.assertGreaterEqual(len(folds), 2)
        self.assertEqual(folds[0]["embargoed_after_test_indices"], [11, 12])
        self.assertNotIn(11, folds[1]["train_indices"])
        self.assertNotIn(12, folds[1]["train_indices"])

    def test_test_windows_never_overlap(self):
        folds = build_walk_forward_splits(
            list(range(30)), train_size=8, test_size=4, step_size=4)
        seen = set()
        for fold in folds:
            current = set(fold["test_indices"])
            self.assertFalse(seen & current)
            seen.update(current)

    def test_irregular_but_increasing_timestamps_are_supported(self):
        values = [100, 105, 117, 140, 141, 200, 250, 400, 401]
        folds = build_walk_forward_splits(
            values, train_size=4, test_size=2)
        self.assertEqual(folds[0]["train_end_ts"], 140.0)
        self.assertEqual(folds[0]["test_start_ts"], 141.0)

    def test_rejects_duplicate_or_out_of_order_timestamps(self):
        for values in ([1, 2, 2, 4], [1, 3, 2, 4]):
            with self.subTest(values=values):
                with self.assertRaises(WalkForwardError):
                    build_walk_forward_splits(values, 2, 1)

    def test_rejects_non_finite_or_non_numeric_timestamps(self):
        for values in ([1, float("nan"), 3], [1, float("inf"), 3],
                       [1, "2", 3], [1, True, 3]):
            with self.subTest(values=values):
                with self.assertRaises(WalkForwardError):
                    build_walk_forward_splits(values, 2, 1)

    def test_rejects_invalid_sizes_and_insufficient_history(self):
        with self.assertRaises(WalkForwardError):
            build_walk_forward_splits(list(range(10)), 0, 2)
        with self.assertRaises(WalkForwardError):
            build_walk_forward_splits(list(range(10)), 5, 2, step_size=1)
        with self.assertRaises(WalkForwardError):
            build_walk_forward_splits(list(range(6)), 5, 2)

    def test_boolean_sizes_are_not_accepted_as_integers(self):
        with self.assertRaises(WalkForwardError):
            build_walk_forward_splits(list(range(10)), True, 2)


if __name__ == "__main__":
    unittest.main()
