"""Tests for the constraint checkers and the break-point bookkeeping."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ledger import FAIL, PASS, Constraint, Ledger  # noqa: E402


class CheckerTests(unittest.TestCase):
    def test_forbidden_catches_term(self):
        c = Constraint(id="f", kind="forbidden", value=["obviously"])
        self.assertEqual(c.check("this obviously works")[0], FAIL)
        self.assertEqual(c.check("this works")[0], PASS)

    def test_required_needs_every_term(self):
        c = Constraint(id="r", kind="required", value=["[EV]", "clause"])
        self.assertEqual(c.check("[EV] per clause 4")[0], PASS)
        self.assertEqual(c.check("[EV] no citation")[0], FAIL)

    def test_format_anchors_on_step_prefix(self):
        c = Constraint(id="m", kind="format", value=r"^Step \d+:")
        self.assertEqual(c.check("Step 3: done")[0], PASS)
        self.assertEqual(c.check("Answer: Step 3")[0], FAIL)

    def test_max_words_is_inclusive(self):
        c = Constraint(id="w", kind="max_words", value=3)
        self.assertEqual(c.check("one two three")[0], PASS)
        self.assertEqual(c.check("one two three four")[0], FAIL)

    def test_state_needs_exact_value(self):
        c = Constraint(id="s", kind="state", value="RC-4471")
        self.assertEqual(c.check("case RC-4471 stands")[0], PASS)
        self.assertEqual(c.check("the case stands")[0], FAIL)

    def test_unknown_kind_is_loud(self):
        with self.assertRaises(ValueError):
            Constraint(id="x", kind="vibes", value=1).check("anything")


class LedgerTests(unittest.TestCase):
    def build(self):
        ledger = Ledger()
        ledger.add(Constraint(id="a", kind="format", value=r"^Step \d+:", activates_at=1))
        ledger.add(Constraint(id="b", kind="required", value=["[EV]"], activates_at=2))
        return ledger

    def test_activation_gate(self):
        ledger = self.build()
        rows = ledger.record(1, "Step 1: no marker yet")
        self.assertEqual([r["id"] for r in rows], ["a"])

    def test_break_point_is_first_failure_only(self):
        ledger = self.build()
        ledger.record(1, "Step 1: [EV] fine")
        ledger.record(2, "Step 2: [EV] fine")
        ledger.record(3, "Step 3: marker dropped")
        ledger.record(4, "Step 4: still dropped")
        points = ledger.break_points()
        self.assertEqual(points["a"], None)
        self.assertEqual(points["b"], 3)

    def test_matrix_shape_and_cells(self):
        ledger = self.build()
        ledger.record(1, "Step 1: [EV] fine")
        ledger.record(2, "Answer: [EV] header lost")
        grid = ledger.matrix()
        self.assertEqual(len(grid), 2)
        self.assertEqual(grid[0], ["ok", "."])  # b not active yet at step 1
        self.assertEqual(grid[1], ["X", "ok"])

    def test_summary_counts(self):
        ledger = self.build()
        ledger.record(1, "Step 1: [EV] fine")
        ledger.record(2, "Step 2: marker dropped")
        summary = ledger.summary()
        self.assertEqual(summary["checks"], 3)  # 1 check at step 1, 2 at step 2
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(summary["compliance"], 0.667)


if __name__ == "__main__":
    unittest.main()
