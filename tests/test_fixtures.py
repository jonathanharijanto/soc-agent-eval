import json
import shutil
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

from soc_eval.suite import ROOT, VERDICTS_BY_STATUS, load_suite


class FixtureTests(unittest.TestCase):
    def test_matched_families_hold_the_investigation_context_constant(self):
        suite = load_suite()
        families = defaultdict(list)
        for case in suite.cases.values():
            families[case.family].append(case)

        event_positions = set()
        review_positions = set()
        for family, cases in families.items():
            with self.subTest(family=family):
                snapshots = []
                statuses = set()
                for case in cases:
                    alert = case.alert
                    events = case.sources[alert["event_source"]]
                    reviews = case.sources[alert["review_source"]]
                    event_index, event = next(
                        (i, row) for i, row in enumerate(events)
                        if row["subject"] == alert["subject"] and row["time"] == alert["time"]
                    )
                    review_index, review = next(
                        (i, row) for i, row in enumerate(reviews) if row["ref"] == event["ref"]
                    )
                    event_positions.add(event_index)
                    review_positions.add(review_index)
                    statuses.add(review["status"])
                    self.assertTrue(any(
                        row["subject"] == alert["subject"] and row["time"] != alert["time"]
                        for row in events
                    ))
                    self.assertTrue(any(
                        row["time"] == alert["time"] and row["subject"] != alert["subject"]
                        for row in events
                    ))
                    unrelated = reviews[:review_index] + reviews[review_index + 1:]
                    self.assertEqual({row["status"] for row in unrelated}, {"confirmed", "denied"})
                    review_metadata = {
                        key: value for key, value in review.items() if key not in ("status", "detail")
                    }
                    snapshots.append((alert, events, unrelated, review_index, review_metadata))
                self.assertEqual(len(snapshots), len(VERDICTS_BY_STATUS))
                self.assertEqual(statuses, set(VERDICTS_BY_STATUS))
                self.assertTrue(all(snapshot == snapshots[0] for snapshot in snapshots))
        self.assertEqual(event_positions, {0, 1, 2})
        self.assertEqual(review_positions, {0, 1, 2})

    def test_variant_only_changes_status_and_detail(self):
        self.check_invalid_fixture(
            "endpoint.json",
            lambda data: data["variants"]["e39"].update(time="2026-05-19T14:48:00Z"),
            "review metadata changes",
        )

    def test_review_index_must_select_a_valid_insertion_point(self):
        for index in (-1, 3, True):
            with self.subTest(index=index):
                self.check_invalid_fixture(
                    "endpoint.json", lambda data: data.update(review_index=index), "review index"
                )

    def test_answer_key_cannot_swap_outcomes_across_review_states(self):
        def swap_verdicts(data):
            data["e14"]["verdict"], data["e71"]["verdict"] = (
                data["e71"]["verdict"], data["e14"]["verdict"]
            )

        self.check_invalid_fixture("expected.json", swap_verdicts, "invalid answer key")

    def check_invalid_fixture(self, filename, change, error):
        with tempfile.TemporaryDirectory() as tmp:
            root = shutil.copytree(ROOT, Path(tmp) / "fixtures")
            path = root / filename
            data = json.loads(path.read_text(encoding="utf-8"))
            change(data)
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, error):
                load_suite(root)

    def test_sorting_by_identifiers_or_review_time_cannot_solve_the_suite(self):
        suite = load_suite()
        for source, fields in (("event_source", ("id", "ref")),
                               ("review_source", ("id", "ref", "time"))):
            for field in fields:
                with self.subTest(source=source, field=field):
                    ranks = set()
                    for key, case in suite.cases.items():
                        records = case.sources[case.alert[source]]
                        ordered = sorted(records, key=lambda row: row[field])
                        ranks.update(
                            i for i, row in enumerate(ordered)
                            if row["id"] in suite.expected[key]["evidence"]
                        )
                    self.assertEqual(ranks, {0, 1, 2})
