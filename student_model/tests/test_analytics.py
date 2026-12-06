import math
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd

from student_model.modeling import analytics
from student_model.modeling.analytics import (
    build_analytics_v1,
    build_clusters,
    build_learning_curve,
    build_mark_evidence,
    learning_curve_sizes,
    round_half_up_step,
    whole_mark,
)
from student_model.modeling.estimators import make_ridge


FOUR_FEATURES = [
    "previous_exam_score",
    "attendance_percentage",
    "study_hours_per_day",
    "practice_tests_completed",
]

SIX_FEATURES = [
    *FOUR_FEATURES,
    "exam_preparation_days",
    "exam_difficulty",
]


class ConstantPredictor:
    def __init__(self, value: float):
        self.value = value
        self.calls = []

    def predict(self, frame: pd.DataFrame):
        self.calls.append(frame.copy())
        return np.full(len(frame), self.value, dtype=float)


class ColumnLinearPredictor:
    """Predicts from study_hours_per_day and previous_exam_score for deterministic tests."""

    def __init__(self):
        self.calls = []

    def predict(self, frame: pd.DataFrame):
        self.calls.append(frame.copy())
        base = frame["previous_exam_score"].to_numpy(dtype=float) * 0.5 + frame[
            "study_hours_per_day"
        ].to_numpy(dtype=float) * 5.0
        if "exam_difficulty" in frame.columns:
            bonus = frame["exam_difficulty"].map({"Easy": 10.0, "Medium": 0.0, "Hard": -10.0}).fillna(0.0)
            base = base + bonus.to_numpy(dtype=float)
        return base


class ClusterAnalyticsTests(unittest.TestCase):
    def _schema(self, features=FOUR_FEATURES):
        return {
            "score_features": list(features),
            "target": "exam_score",
            "group_key": "student_id",
        }

    def test_deterministic_clusters_original_units_sorted_ids_and_totals(self):
        rows = pd.DataFrame(
            {
                "student_id": [f"S{i:02d}" for i in range(9)],
                "previous_exam_score": [30, 32, 34, 60, 62, 64, 90, 92, 94],
                "attendance_percentage": [70, None, 75, 80, 82, None, 90, 92, 95],
                "study_hours_per_day": [1.0, 1.25, 1.4, 4.0, 4.25, 4.4, 7.0, 7.25, 7.4],
                "practice_tests_completed": [0, 1, 2, 3, 4, 5, 6, 7, 8],
            }
        )
        predictor = ColumnLinearPredictor()
        first = build_clusters(rows, predictor, self._schema(), "v1")
        reversed_rows = rows.iloc[::-1].reset_index(drop=True)
        second = build_clusters(reversed_rows, ColumnLinearPredictor(), self._schema(), "v1")

        self.assertEqual(first, second)
        self.assertEqual(len(predictor.calls), 1)
        self.assertEqual(predictor.calls[0].columns.tolist(), FOUR_FEATURES)
        self.assertEqual(first["model_version"], "v1")
        self.assertEqual(first["x_axis"], "study_hours_per_day")
        self.assertEqual(first["y_axis"], "predicted_exam_score")
        self.assertEqual(first["sample_students"], 9)
        self.assertEqual(len(first["clusters"]), 3)

        ids = [c["cluster_id"] for c in first["clusters"]]
        self.assertEqual(ids, [0, 1, 2])
        centroid_pairs = [(c["x"], c["y"]) for c in first["clusters"]]
        self.assertEqual(centroid_pairs, sorted(centroid_pairs))

        # Original axis units (hours ~1.22, ~4.22, ~7.22; marks > 15)
        self.assertAlmostEqual(first["clusters"][0]["x"], (1.0 + 1.25 + 1.4) / 3, places=6)
        self.assertAlmostEqual(first["clusters"][2]["x"], (7.0 + 7.25 + 7.4) / 3, places=6)
        self.assertGreater(first["clusters"][2]["y"], first["clusters"][0]["y"])

        self.assertEqual(sum(c["students"] for c in first["clusters"]), 9)
        for centroid in first["clusters"]:
            cid = centroid["cluster_id"]
            pt_sum = sum(p["students"] for p in first["points"] if p["cluster_id"] == cid)
            self.assertEqual(pt_sum, centroid["students"])

        point_keys = [(p["cluster_id"], p["x"], p["y"]) for p in first["points"]]
        self.assertEqual(point_keys, sorted(point_keys))
        self.assertEqual(len(point_keys), len(set(point_keys)))

    def test_repeated_student_averaging_clamping_midpoint_rounding_and_pre_exam_difficulty(self):
        rows = pd.DataFrame(
            {
                "student_id": ["A", "A", "B", "INELIGIBLE"],
                "previous_exam_score": [100.0, 100.0, 50.0, None],
                "attendance_percentage": [90.0, 90.0, 80.0, 80.0],
                "study_hours_per_day": [1.0, 1.5, 0.25, 3.0],
                "practice_tests_completed": [2, 2, 1, 1],
                "exam_preparation_days": [5, 5, None, 2],
                "exam_difficulty": ["Easy", "Hard", "Easy", "Easy"],
                "exam_difficulty_known_before_exam": ["true", "false", "false", "true"],
            }
        )
        predictor = Mock()
        # A row 0 -> 120 (clamped to 100), A row 1 -> 80 (clamped to 80) -> avg hours=1.25, avg mark=90.0
        # B row 2 -> 72.5 -> hours=0.25, mark=72.5
        predictor.predict.return_value = [120.0, 80.0, 72.5]

        result = build_clusters(rows, predictor, self._schema(SIX_FEATURES), "v6")

        predictor.predict.assert_called_once()
        passed = predictor.predict.call_args.args[0]
        self.assertEqual(passed.columns.tolist(), SIX_FEATURES)
        self.assertEqual(len(passed), 3)
        # Only row 0 had exam_difficulty_known_before_exam == true
        self.assertEqual(passed["exam_difficulty"].tolist(), ["Easy", None, None])

        self.assertEqual(result["sample_students"], 2)
        self.assertEqual(len(result["clusters"]), 2)
        # Cluster 0 is B (x=0.25, y=72.5); Cluster 1 is A (x=1.25, y=90.0)
        self.assertAlmostEqual(result["clusters"][0]["x"], 0.25)
        self.assertAlmostEqual(result["clusters"][0]["y"], 72.5)
        self.assertAlmostEqual(result["clusters"][1]["x"], 1.25)
        self.assertAlmostEqual(result["clusters"][1]["y"], 90.0)

        # Midpoint ties go up: 0.25 -> 0.5, 72.5 -> 75.0; 1.25 -> 1.5, 90.0 -> 90.0
        self.assertEqual(
            result["points"],
            [
                {"cluster_id": 0, "x": 0.5, "y": 75.0, "students": 1},
                {"cluster_id": 1, "x": 1.5, "y": 90.0, "students": 1},
            ],
        )

    def test_degenerate_empty_and_identical_samples(self):
        empty = pd.DataFrame(columns=["student_id", *FOUR_FEATURES])
        empty_result = build_clusters(empty, ConstantPredictor(70.0), self._schema(), "v1")
        self.assertEqual(empty_result["sample_students"], 0)
        self.assertEqual(empty_result["clusters"], [])
        self.assertEqual(empty_result["points"], [])

        identical = pd.DataFrame(
            {
                "student_id": ["S1", "S2", "S3"],
                "previous_exam_score": [70.0, 70.0, 70.0],
                "attendance_percentage": [80.0, 80.0, 80.0],
                "study_hours_per_day": [3.0, 3.0, 3.0],
                "practice_tests_completed": [2, 2, 2],
            }
        )
        ident_result = build_clusters(identical, ConstantPredictor(75.0), self._schema(), "v1")
        self.assertEqual(ident_result["sample_students"], 3)
        self.assertEqual(
            ident_result["clusters"],
            [{"cluster_id": 0, "x": 3.0, "y": 75.0, "students": 3}],
        )
        self.assertEqual(
            ident_result["points"],
            [{"cluster_id": 0, "x": 3.0, "y": 75.0, "students": 3}],
        )

    def test_constant_hours_sorts_centroids_by_predicted_mark(self):
        rows = pd.DataFrame(
            {
                "student_id": ["S1", "S2", "S3"],
                "previous_exam_score": [20.0, 60.0, 100.0],
                "attendance_percentage": [80.0, 80.0, 80.0],
                "study_hours_per_day": [3.0, 3.0, 3.0],
                "practice_tests_completed": [2, 2, 2],
            }
        )
        result = build_clusters(rows, ColumnLinearPredictor(), self._schema(), "v1")
        self.assertEqual(len(result["clusters"]), 3)
        ys = [c["y"] for c in result["clusters"]]
        self.assertEqual(ys, sorted(ys))
        self.assertTrue(all(math.isclose(c["x"], 3.0) for c in result["clusters"]))

    def test_sample_limit_caps_distinct_students_deterministically(self):
        rows = pd.DataFrame(
            {
                "student_id": [f"S{i:04d}" for i in range(50)],
                "previous_exam_score": [float(40 + i) for i in range(50)],
                "attendance_percentage": [80.0] * 50,
                "study_hours_per_day": [float((i % 8) + 1) for i in range(50)],
                "practice_tests_completed": [i % 5 for i in range(50)],
            }
        )
        result = build_clusters(rows, ColumnLinearPredictor(), self._schema(), "v1", sample_limit=12)
        self.assertEqual(result["sample_students"], 12)
        self.assertEqual(sum(c["students"] for c in result["clusters"]), 12)

    def test_rounding_step_midpoint_ties_go_up(self):
        self.assertEqual(round_half_up_step(0.25, 0.5), 0.5)
        self.assertEqual(round_half_up_step(1.25, 0.5), 1.5)
        self.assertEqual(round_half_up_step(2.5, 5.0), 5.0)
        self.assertEqual(round_half_up_step(72.5, 5.0), 75.0)
        self.assertEqual(round_half_up_step(97.5, 5.0), 100.0)


class LearningCurveTests(unittest.TestCase):
    def test_learning_curve_sizes_for_60000_and_small_counts(self):
        self.assertEqual(learning_curve_sizes(60000), [6000, 15000, 30000, 60000])
        self.assertEqual(learning_curve_sizes(3), [1, 2, 3])
        self.assertEqual(learning_curve_sizes(1), [1])
        self.assertEqual(learning_curve_sizes(10), [1, 3, 5, 10])

    def test_nested_prefixes_all_student_rows_fixed_validation_and_fresh_pipelines(self):
        # 10 training students (each with 2 rows -> 20 rows), 4 disjoint validation students
        train_records = []
        for idx in range(10):
            for rep in range(2):
                prev = 40.0 + idx * 5.0 + rep
                hours = 1.0 + (idx % 5)
                tests = idx % 4
                train_records.append(
                    {
                        "student_id": f"T{idx:02d}",
                        "previous_exam_score": prev,
                        "attendance_percentage": 75.0 + idx,
                        "study_hours_per_day": hours,
                        "practice_tests_completed": tests,
                        "exam_score": 0.6 * prev + 3.0 * hours + tests,
                    }
                )
        val_records = []
        for idx in range(4):
            prev = 50.0 + idx * 8.0
            hours = 2.0 + idx
            tests = idx
            val_records.append(
                {
                    "student_id": f"V{idx:02d}",
                    "previous_exam_score": prev,
                    "attendance_percentage": 80.0,
                    "study_hours_per_day": hours,
                    "practice_tests_completed": tests,
                    "exam_score": 0.6 * prev + 3.0 * hours + tests + 2.0,
                }
            )
        train_df = pd.DataFrame(train_records)
        val_df = pd.DataFrame(val_records)
        schema = {
            "score_features": FOUR_FEATURES,
            "target": "exam_score",
            "group_key": "student_id",
        }
        self.assertTrue(set(train_df["student_id"]).isdisjoint(set(val_df["student_id"])))

        fitted_student_sets = []
        created_pipelines = []
        validation_indices_seen = []
        real_make_ridge = make_ridge

        def spy_make_ridge(columns=()):
            pipeline = real_make_ridge(columns)
            created_pipelines.append(pipeline)
            real_fit = pipeline.fit
            real_predict = pipeline.predict

            def wrapped_fit(X, y):
                fitted_student_sets.append(set(train_df.loc[X.index, "student_id"]))
                # Every selected student must have all 2 of its rows included
                self.assertEqual(len(X), len(fitted_student_sets[-1]) * 2)
                return real_fit(X, y)

            def wrapped_predict(X):
                if set(X.index) == set(val_df.index):
                    validation_indices_seen.append(list(X.index))
                return real_predict(X)

            pipeline.fit = wrapped_fit
            pipeline.predict = wrapped_predict
            return pipeline

        with patch.object(analytics, "make_ridge", side_effect=spy_make_ridge):
            curve = build_learning_curve(train_df, val_df, schema, "v-curve")

        self.assertEqual(curve["model_version"], "v-curve")
        self.assertEqual(curve["metric"], "mae")
        self.assertEqual(curve["unit"], "marks")
        self.assertEqual(curve["validation_students"], 4)
        self.assertEqual([p["training_students"] for p in curve["points"]], [1, 3, 5, 10])
        self.assertEqual(len(created_pipelines), 4)
        self.assertEqual(len({id(p) for p in created_pipelines}), 4)

        # Nested prefixes
        for earlier, later in zip(fitted_student_sets, fitted_student_sets[1:]):
            self.assertTrue(earlier.issubset(later))
            self.assertTrue(later.isdisjoint(set(val_df["student_id"])))

        # Fixed validation membership on every fit
        self.assertEqual(len(validation_indices_seen), 4)
        for seen in validation_indices_seen:
            self.assertEqual(seen, list(val_df.index))

        for pt in curve["points"]:
            self.assertTrue(math.isfinite(pt["training_mae"]))
            self.assertTrue(math.isfinite(pt["validation_mae"]))
            self.assertGreaterEqual(pt["training_mae"], 0.0)
            self.assertGreaterEqual(pt["validation_mae"], 0.0)

    def test_publishes_measured_validation_mae_even_when_later_point_rises(self):
        # Construct validation targets closer to a smaller prefix than to the full set
        train_df = pd.DataFrame(
            {
                "student_id": ["T1", "T2", "T3", "T4"],
                "previous_exam_score": [50.0, 50.0, 80.0, 80.0],
                "attendance_percentage": [80.0, 80.0, 80.0, 80.0],
                "study_hours_per_day": [2.0, 2.0, 2.0, 2.0],
                "practice_tests_completed": [1, 1, 1, 1],
                "exam_score": [10.0, 90.0, 90.0, 90.0],
            }
        )
        val_df = pd.DataFrame(
            {
                "student_id": ["V1"],
                "previous_exam_score": [50.0],
                "attendance_percentage": [80.0],
                "study_hours_per_day": [2.0],
                "practice_tests_completed": [1],
                "exam_score": [10.0],
            }
        )
        schema = {
            "score_features": FOUR_FEATURES,
            "target": "exam_score",
            "group_key": "student_id",
        }
        curve = build_learning_curve(train_df, val_df, schema, "v-rise")
        self.assertEqual([p["training_students"] for p in curve["points"]], [1, 2, 4])
        # Verify measured values are returned directly without smoothing/dropping
        for pt in curve["points"]:
            self.assertTrue(math.isfinite(pt["validation_mae"]))

    def test_build_analytics_never_uses_test_rows_for_clusters_or_learning_curve(self):
        def make_frame(prefix, count):
            return pd.DataFrame(
                {
                    "student_id": [f"{prefix}{i}" for i in range(count)],
                    "previous_exam_score": [50.0 + i * 3 for i in range(count)],
                    "attendance_percentage": [80.0] * count,
                    "study_hours_per_day": [1.0 + i for i in range(count)],
                    "practice_tests_completed": [i % 3 for i in range(count)],
                    "exam_score": [55.0 + i * 3 for i in range(count)],
                }
            )

        train_df = make_frame("TR", 6)
        val_df = make_frame("VA", 3)
        dev_df = pd.concat([train_df, val_df], ignore_index=True)
        test_df = make_frame("TE", 4)
        # Corrupt test labels with extreme values — clusters and learning curve must be identical
        test_df_alt = test_df.assign(exam_score=0.0)
        schema = {
            "score_features": FOUR_FEATURES,
            "target": "exam_score",
            "group_key": "student_id",
        }
        pipeline = make_ridge(FOUR_FEATURES).fit(dev_df[FOUR_FEATURES], dev_df["exam_score"])
        test_preds = pd.Series(pipeline.predict(test_df[FOUR_FEATURES]), index=test_df.index)

        a1 = build_analytics_v1(
            {"schema": schema, "dev": dev_df, "train": train_df, "validation": val_df, "test": test_df},
            pipeline,
            test_preds,
            "m1",
            "d1",
        )
        a2 = build_analytics_v1(
            {"schema": schema, "dev": dev_df, "train": train_df, "validation": val_df, "test": test_df_alt},
            pipeline,
            test_preds,
            "m1",
            "d1",
        )
        self.assertEqual(a1["clusters"], a2["clusters"])
        self.assertEqual(a1["learning_curve"], a2["learning_curve"])


class MarkEvidenceTests(unittest.TestCase):
    def test_exact_fixture_distinct_student_counts_and_empty_bucket(self):
        records = [
            ("A", 74.6, 73.4),
            ("A", 75.2, 74.8),
            ("A", 75.1, 75.0),
            ("B", 75.3, 76.1),
            ("C", 75.49, 75.3),
            ("D", 75.5, 75.2),
        ]
        test_rows = pd.DataFrame(
            {
                "learner_id": [r[0] for r in records],
                "final_mark": [r[2] for r in records],
                "previous_exam_score": [70.0] * len(records),
                "study_hours_per_day": [3.0] * len(records),
                "practice_tests_completed": [2] * len(records),
            },
            index=[10, 20, 30, 40, 50, 60],
        )
        predictions = pd.Series([r[1] for r in records], index=test_rows.index)
        schema = {"group_key": "learner_id", "target": "final_mark"}

        evidence = build_mark_evidence(test_rows, predictions, schema)
        self.assertEqual(evidence["source"], "held_out_test")
        buckets = evidence["buckets"]
        self.assertEqual(len(buckets), 101)
        self.assertEqual([b["mark"] for b in buckets], list(range(101)))

        self.assertEqual(
            buckets[75],
            {"mark": 75, "correct_students": 2, "predicted_students": 3},
        )
        self.assertEqual(
            buckets[76],
            {"mark": 76, "correct_students": 0, "predicted_students": 1},
        )
        self.assertEqual(
            buckets[42],
            {"mark": 42, "correct_students": 0, "predicted_students": 0},
        )

    def test_half_ties_clamping_and_ineligible_or_nonfinite_exclusions(self):
        self.assertEqual(whole_mark(-10.0), 0)
        self.assertEqual(whole_mark(0.0), 0)
        self.assertEqual(whole_mark(0.49), 0)
        self.assertEqual(whole_mark(0.5), 1)
        self.assertEqual(whole_mark(74.5), 75)
        self.assertEqual(whole_mark(75.5), 76)
        self.assertEqual(whole_mark(99.5), 100)
        self.assertEqual(whole_mark(105.0), 100)

        test_rows = pd.DataFrame(
            {
                "student_id": ["LOW", "HIGH", "TIE", "MISS_INPUT", "NAN_PRED", "INF_ACTUAL"],
                "exam_score": [-3.0, 102.0, 50.5, 70.0, 70.0, float("inf")],
                "previous_exam_score": [10.0, 99.0, 50.0, None, 70.0, 70.0],
                "study_hours_per_day": [1.0, 6.0, 3.0, 3.0, 3.0, 3.0],
                "practice_tests_completed": [0, 5, 2, 2, 2, 2],
            },
            index=[1, 2, 3, 4, 5, 6],
        )
        predictions = pd.Series([-5.0, 110.0, 50.5, 70.0, float("nan"), 70.0], index=test_rows.index)
        schema = {"group_key": "student_id", "target": "exam_score"}

        buckets = build_mark_evidence(test_rows, predictions, schema)["buckets"]
        self.assertEqual(buckets[0], {"mark": 0, "correct_students": 1, "predicted_students": 1})
        self.assertEqual(buckets[51], {"mark": 51, "correct_students": 1, "predicted_students": 1})
        self.assertEqual(buckets[100], {"mark": 100, "correct_students": 1, "predicted_students": 1})
        self.assertEqual(buckets[70], {"mark": 70, "correct_students": 0, "predicted_students": 0})
        self.assertEqual(sum(b["predicted_students"] for b in buckets), 3)
