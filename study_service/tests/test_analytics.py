import copy
import hashlib
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import httpx
import joblib
import pandas as pd
from sklearn.linear_model import Ridge

from study_service.analytics import AnalyticsV1, load_analytics
from study_service.api import create_app
from study_service.schemas import StudyResult
from study_service.server import app as server_app


def make_analytics_payload(
    model_version: str = "v1",
    dataset_sha256: str = "d" * 64,
    *,
    bucket_overrides: dict[int, tuple[int, int]] | None = None,
) -> dict:
    buckets = [
        {"mark": mark, "correct_students": 0, "predicted_students": 0}
        for mark in range(101)
    ]
    overrides = bucket_overrides or {75: (2, 3), 76: (0, 1)}
    for mark, (correct, predicted) in overrides.items():
        buckets[mark] = {
            "mark": mark,
            "correct_students": correct,
            "predicted_students": predicted,
        }
    return {
        "schema_version": 1,
        "model_version": model_version,
        "dataset_sha256": dataset_sha256,
        "clusters": {
            "model_version": model_version,
            "x_axis": "study_hours_per_day",
            "y_axis": "predicted_exam_score",
            "sample_students": 5,
            "clusters": [
                {"cluster_id": 0, "x": 1.5, "y": 55.0, "students": 2},
                {"cluster_id": 1, "x": 4.5, "y": 80.0, "students": 3},
            ],
            "points": [
                {"cluster_id": 0, "x": 1.5, "y": 55.0, "students": 2},
                {"cluster_id": 1, "x": 4.5, "y": 80.0, "students": 3},
            ],
        },
        "learning_curve": {
            "model_version": model_version,
            "metric": "mae",
            "unit": "marks",
            "validation_students": 100,
            "points": [
                {"training_students": 10, "training_mae": 8.0, "validation_mae": 8.5},
                {"training_students": 50, "training_mae": 8.1, "validation_mae": 8.3},
            ],
        },
        "mark_evidence": {
            "source": "held_out_test",
            "buckets": buckets,
        },
    }


def write_test_bundle(
    directory: Path,
    *,
    features: list[str],
    dataset_sha256: str = "a" * 64,
    include_analytics: bool = True,
    analytics_mutator=None,
) -> tuple[str, dict | None]:
    # Fit a tiny real Ridge pipeline for 4-feature or 6-feature compatibility tests
    frame = pd.DataFrame(
        {
            "previous_exam_score": [60.0, 80.0],
            "attendance_percentage": [70.0, 90.0],
            "study_hours_per_day": [2.0, 5.0],
            "practice_tests_completed": [0, 4],
            "exam_preparation_days": [2, 10],
            "exam_difficulty": [0.0, 1.0],
        }
    )
    if "exam_difficulty" in features:
        from sklearn.compose import ColumnTransformer
        from sklearn.impute import SimpleImputer
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import OneHotEncoder, StandardScaler

        frame = frame.assign(exam_difficulty=["Easy", "Hard"])
        numeric = [c for c in features if c != "exam_difficulty"]
        preprocess = ColumnTransformer(
            [
                (
                    "numeric",
                    Pipeline(
                        [("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]
                    ),
                    numeric,
                ),
                (
                    "categorical",
                    OneHotEncoder(
                        categories=[["Easy", "Medium", "Hard"]],
                        handle_unknown="ignore",
                        sparse_output=False,
                    ),
                    ["exam_difficulty"],
                ),
            ]
        )
        pipeline = Pipeline([("preprocess", preprocess), ("ridge", Ridge(alpha=1.0))])
        pipeline.fit(frame[features], [65.0, 85.0])
    else:
        from sklearn.impute import SimpleImputer
        from sklearn.pipeline import Pipeline
        from sklearn.preprocessing import StandardScaler

        pipeline = Pipeline(
            [
                ("impute", SimpleImputer(strategy="median")),
                ("scale", StandardScaler()),
                ("ridge", Ridge(alpha=1.0)),
            ]
        )
        pipeline.fit(frame[features], [65.0, 85.0])

    pipeline_path = directory / "score_pipeline.joblib"
    joblib.dump(pipeline, pipeline_path)
    model_version = hashlib.sha256(pipeline_path.read_bytes()).hexdigest()

    (directory / "feature_schema.json").write_text(
        json.dumps({"score_features": features}), encoding="utf-8"
    )
    (directory / "manifest.json").write_text(
        json.dumps({"model_version": model_version, "dataset_sha256": dataset_sha256}),
        encoding="utf-8",
    )

    metrics = {"suitability": "synthetic_demo_only"}
    analytics_payload = None
    if include_analytics:
        analytics_payload = make_analytics_payload(
            model_version=model_version, dataset_sha256=dataset_sha256
        )
        if analytics_mutator is not None:
            analytics_mutator(analytics_payload)
        metrics["analytics_v1"] = analytics_payload
    (directory / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
    return model_version, analytics_payload


class AnalyticsLoaderTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.features = [
            "previous_exam_score",
            "attendance_percentage",
            "study_hours_per_day",
            "practice_tests_completed",
        ]
        self.model_version, self.analytics = write_test_bundle(
            self.dir, features=self.features
        )

    def test_loads_valid_analytics_bound_to_manifest(self):
        loaded = load_analytics(self.dir, self.model_version)
        self.assertIsInstance(loaded, AnalyticsV1)
        self.assertEqual(loaded.model_version, self.model_version)
        self.assertEqual(loaded.clusters.sample_students, 5)
        self.assertEqual(len(loaded.mark_evidence.buckets), 101)

    def test_rejects_missing_corrupt_unsupported_and_mismatched_analytics(self):
        cases = [
            ("wrong_schema_version", lambda a: a.__setitem__("schema_version", 2)),
            ("bool_schema_version", lambda a: a.__setitem__("schema_version", True)),
            ("wrong_model_version", lambda a: a.__setitem__("model_version", "other")),
            ("wrong_dataset_hash", lambda a: a.__setitem__("dataset_sha256", "b" * 64)),
            (
                "nested_cluster_version_mismatch",
                lambda a: a["clusters"].__setitem__("model_version", "other"),
            ),
            (
                "nested_curve_version_mismatch",
                lambda a: a["learning_curve"].__setitem__("model_version", "other"),
            ),
            (
                "cluster_student_sum_mismatch",
                lambda a: a["clusters"].__setitem__("sample_students", 99),
            ),
            (
                "point_student_sum_mismatch",
                lambda a: a["clusters"]["points"][0].__setitem__("students", 1),
            ),
            (
                "non_ascending_curve",
                lambda a: a["learning_curve"]["points"][1].__setitem__("training_students", 10),
            ),
            (
                "wrong_bucket_count",
                lambda a: a["mark_evidence"]["buckets"].pop(),
            ),
            (
                "correct_exceeds_predicted",
                lambda a: a["mark_evidence"]["buckets"][75].__setitem__("correct_students", 5),
            ),
            (
                "bool_coordinate",
                lambda a: a["clusters"]["clusters"][0].__setitem__("x", True),
            ),
        ]
        for label, mutator in cases:
            with self.subTest(case=label), TemporaryDirectory() as tmp:
                bundle_dir = Path(tmp)
                version, _ = write_test_bundle(
                    bundle_dir, features=self.features, analytics_mutator=mutator
                )
                with self.assertRaises(ValueError):
                    load_analytics(bundle_dir, version)

        # Missing metrics.json
        (self.dir / "metrics.json").unlink()
        with self.assertRaises(FileNotFoundError):
            load_analytics(self.dir, self.model_version)

        # Corrupt JSON
        (self.dir / "metrics.json").write_text("{not valid json", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_analytics(self.dir, self.model_version)

        # Non-finite JSON constant (NaN)
        raw = json.dumps({"analytics_v1": self.analytics}).replace("8.5", "NaN")
        (self.dir / "metrics.json").write_text(raw, encoding="utf-8")
        with self.assertRaises(ValueError):
            load_analytics(self.dir, self.model_version)


class AnalyticsRouteTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.features = [
            "previous_exam_score",
            "attendance_percentage",
            "study_hours_per_day",
            "practice_tests_completed",
        ]
        self.scored_body = {
            "previous_exam_score": 73.4,
            "attendance_percentage": None,
            "study_hours_per_day": 3.42,
            "practice_tests_completed": 0,
            "revision_frequency": "Rarely",
        }

    async def _client_for(self, app):
        return await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            )
        )

    async def test_gets_return_precomputed_payloads_without_prediction(self):
        predictor = Mock()
        predictor.predict.return_value = [74.7]
        payload = make_analytics_payload(model_version="v1")
        app = create_app((predictor, self.features, "v1"), analytics=payload)
        client = await self._client_for(app)

        clusters_resp = await client.get("/v1/model/clusters")
        self.assertEqual(clusters_resp.status_code, 200)
        self.assertEqual(clusters_resp.json(), payload["clusters"])

        curve_resp = await client.get("/v1/model/learning-curve")
        self.assertEqual(curve_resp.status_code, 200)
        self.assertEqual(curve_resp.json(), payload["learning_curve"])

        predictor.predict.assert_not_called()

    async def test_scored_post_appends_mark_evidence_for_positive_zero_and_empty_buckets(self):
        predictor = Mock()
        payload = make_analytics_payload(
            model_version="v1",
            bucket_overrides={75: (2, 3), 76: (0, 1)},
        )
        app = create_app((predictor, self.features, "v1"), analytics=payload)
        client = await self._client_for(app)

        # Positive numerator and denominator (74.7 -> 75, 2 of 3)
        predictor.predict.return_value = [74.7]
        resp = await client.post("/v1/study-check-ins", json=self.scored_body)
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(
            body["recommendation"]["mark_evidence"],
            {
                "mark": 75,
                "correct_students": 2,
                "predicted_students": 3,
                "source": "held_out_test",
            },
        )
        self.assertEqual(
            body["recommendation"]["reason"],
            "You reported infrequent revision and zero completed practice tests.\n"
            "In the demo evaluation, 2 of 3 students predicted to score 75/100 earned that mark after rounding.",
        )
        self.assertEqual(
            body["recommendation"]["action"],
            "Make a five-question quiz from your class notes and try it from memory.",
        )
        self.assertEqual(
            body["recommendation"]["follow_up"],
            "Can you answer the missed questions on another day?",
        )

        # Zero correct count with positive denominator (75.5 -> 76, 0 of 1)
        predictor.predict.return_value = [75.5]
        resp_zero = await client.post("/v1/study-check-ins", json=self.scored_body)
        self.assertEqual(resp_zero.status_code, 200)
        rec_zero = resp_zero.json()["recommendation"]
        self.assertEqual(
            rec_zero["mark_evidence"],
            {
                "mark": 76,
                "correct_students": 0,
                "predicted_students": 1,
                "source": "held_out_test",
            },
        )
        self.assertIn(
            "In the demo evaluation, 0 of 1 student predicted to score 76/100 earned that mark after rounding.",
            rec_zero["reason"],
        )

        # Empty bucket (50.0 -> 50, 0 of 0)
        predictor.predict.return_value = [50.0]
        resp_empty = await client.post("/v1/study-check-ins", json=self.scored_body)
        self.assertEqual(resp_empty.status_code, 200)
        rec_empty = resp_empty.json()["recommendation"]
        self.assertEqual(
            rec_empty["mark_evidence"],
            {
                "mark": 50,
                "correct_students": 0,
                "predicted_students": 0,
                "source": "held_out_test",
            },
        )
        self.assertIn(
            "no evaluation students were predicted to score 50/100",
            rec_empty["reason"],
        )

    async def test_unscored_legacy_and_mismatched_paths_omit_mark_evidence_and_preserve_nulls(self):
        predictor = Mock()
        predictor.predict.return_value = [74.7]

        # 1. Unscored check-in with matching analytics
        app_valid = create_app(
            (predictor, self.features, "v1"),
            analytics=make_analytics_payload(model_version="v1"),
        )
        client_valid = await self._client_for(app_valid)
        unscored = await client_valid.post("/v1/study-check-ins", json={})
        self.assertEqual(unscored.status_code, 200)
        unscored_json = unscored.json()
        self.assertIsNone(unscored_json["estimated_exam_score"])
        self.assertIsNone(unscored_json["model_version"])
        self.assertIn("estimated_exam_score", unscored_json)
        self.assertIn("optional_question", unscored_json)
        self.assertNotIn("mark_evidence", unscored_json["recommendation"])
        self.assertNotIn("\n", unscored_json["recommendation"]["reason"])

        # 2. Legacy model (no analytics)
        app_legacy = create_app((predictor, self.features, "v1"), analytics=None)
        client_legacy = await self._client_for(app_legacy)
        for path in ("/v1/model/clusters", "/v1/model/learning-curve"):
            res = await client_legacy.get(path)
            self.assertEqual(res.status_code, 503)
            self.assertEqual(res.json(), {"detail": {"code": "model_analytics_unavailable"}})
        legacy_post = await client_legacy.post("/v1/study-check-ins", json=self.scored_body)
        self.assertEqual(legacy_post.status_code, 200)
        legacy_json = legacy_post.json()
        self.assertEqual(legacy_json["estimated_exam_score"], 74.7)
        self.assertNotIn("mark_evidence", legacy_json["recommendation"])
        self.assertNotIn("\n", legacy_json["recommendation"]["reason"])

        # 3. Mismatched analytics model_version
        app_mismatch = create_app(
            (predictor, self.features, "v1"),
            analytics=make_analytics_payload(model_version="v2"),
        )
        client_mismatch = await self._client_for(app_mismatch)
        for path in ("/v1/model/clusters", "/v1/model/learning-curve"):
            res = await client_mismatch.get(path)
            self.assertEqual(res.status_code, 503)
            self.assertEqual(res.json(), {"detail": {"code": "model_analytics_unavailable"}})
        mismatch_post = await client_mismatch.post("/v1/study-check-ins", json=self.scored_body)
        self.assertEqual(mismatch_post.status_code, 200)
        mismatch_json = mismatch_post.json()
        self.assertEqual(mismatch_json["estimated_exam_score"], 74.7)
        self.assertNotIn("mark_evidence", mismatch_json["recommendation"])
        self.assertNotIn("\n", mismatch_json["recommendation"]["reason"])

    async def test_startup_supports_four_and_six_feature_bundles_and_legacy_fallback(self):
        client = await self._client_for(server_app)

        for features in (
            self.features,
            [*self.features, "exam_preparation_days", "exam_difficulty"],
        ):
            with self.subTest(feature_count=len(features)), TemporaryDirectory() as tmp:
                bundle_dir = Path(tmp)
                version, _ = write_test_bundle(bundle_dir, features=features)
                with patch.dict(os.environ, {"STUDY_MODEL_DIR": str(bundle_dir)}):
                    async with server_app.router.lifespan_context(server_app):
                        c_res = await client.get("/v1/model/clusters")
                        l_res = await client.get("/v1/model/learning-curve")
                        p_res = await client.post("/v1/study-check-ins", json=self.scored_body)
                self.assertEqual(c_res.status_code, 200)
                self.assertEqual(c_res.json()["model_version"], version)
                self.assertEqual(l_res.status_code, 200)
                self.assertEqual(l_res.json()["model_version"], version)
                self.assertEqual(p_res.status_code, 200)
                p_json = p_res.json()
                self.assertEqual(p_json["model_version"], version)
                self.assertIn("mark_evidence", p_json["recommendation"])

        # Legacy bundle without analytics_v1: POST succeeds without mark_evidence, GETs return 503
        with TemporaryDirectory() as tmp:
            bundle_dir = Path(tmp)
            version, _ = write_test_bundle(
                bundle_dir, features=self.features, include_analytics=False
            )
            with (
                patch.dict(os.environ, {"STUDY_MODEL_DIR": str(bundle_dir)}),
                self.assertLogs("study_service.server", level="WARNING"),
            ):
                async with server_app.router.lifespan_context(server_app):
                    c_res = await client.get("/v1/model/clusters")
                    l_res = await client.get("/v1/model/learning-curve")
                    p_res = await client.post("/v1/study-check-ins", json=self.scored_body)
            self.assertEqual(c_res.status_code, 503)
            self.assertEqual(c_res.json(), {"detail": {"code": "model_analytics_unavailable"}})
            self.assertEqual(l_res.status_code, 503)
            self.assertEqual(l_res.json(), {"detail": {"code": "model_analytics_unavailable"}})
            self.assertEqual(p_res.status_code, 200)
            p_json = p_res.json()
            self.assertEqual(p_json["model_version"], version)
            self.assertIsNotNone(p_json["estimated_exam_score"])
            self.assertNotIn("mark_evidence", p_json["recommendation"])

    def test_study_result_serialization_excludes_only_none_mark_evidence(self):
        without_evidence = StudyResult.model_validate(
            {
                "estimated_exam_score": None,
                "model_version": None,
                "recommendation": {
                    "reason": "r",
                    "action": "a",
                    "follow_up": "f",
                },
                "optional_question": None,
            }
        )
        dumped = json.loads(without_evidence.model_dump_json())
        self.assertEqual(
            dumped,
            {
                "estimated_exam_score": None,
                "model_version": None,
                "recommendation": {"reason": "r", "action": "a", "follow_up": "f"},
                "optional_question": None,
            },
        )
