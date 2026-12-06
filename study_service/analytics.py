"""Load, validate, and look up precomputed model analytics from a bundle directory."""

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from study_service.schemas import ModelClustersResponse, ModelLearningCurveResponse


ANALYTICS_SCHEMA_VERSION = 1


def _reject_nonfinite(constant: str):
    raise ValueError(f"Non-finite JSON constant is not allowed: {constant}")


def _load_strict_json(path: Path) -> object:
    text = path.read_text(encoding="utf-8")
    return json.loads(text, parse_constant=_reject_nonfinite)


def _require_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{name} must be finite")
    return numeric


def whole_mark(value: float) -> int:
    """Clamp a mark to [0, 100] and round halves upward to an integer."""
    clamped = min(max(float(value), 0.0), 100.0)
    return math.floor(clamped + 0.5)


class MarkEvidenceBucket(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    mark: Annotated[int, Field(strict=True, ge=0, le=100)]
    correct_students: Annotated[int, Field(strict=True, ge=0)]
    predicted_students: Annotated[int, Field(strict=True, ge=0)]

    @model_validator(mode="after")
    def _check_counts(self):
        if self.correct_students > self.predicted_students:
            raise ValueError("correct_students cannot exceed predicted_students")
        return self


class MarkEvidenceTable(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    source: Literal["held_out_test"]
    buckets: list[MarkEvidenceBucket]

    @model_validator(mode="after")
    def _check_buckets(self):
        if len(self.buckets) != 101:
            raise ValueError(f"Expected 101 mark buckets, got {len(self.buckets)}")
        for expected_mark, bucket in enumerate(self.buckets):
            if bucket.mark != expected_mark:
                raise ValueError(
                    f"Bucket index {expected_mark} has unexpected mark {bucket.mark}"
                )
        return self


class AnalyticsV1(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    schema_version: Annotated[int, Field(strict=True)]
    model_version: str = Field(min_length=1)
    dataset_sha256: str = Field(min_length=1)
    clusters: ModelClustersResponse
    learning_curve: ModelLearningCurveResponse
    mark_evidence: MarkEvidenceTable

    @model_validator(mode="before")
    @classmethod
    def _reject_coerced_numeric_types(cls, data):
        if not isinstance(data, dict):
            return data
        clusters = data.get("clusters")
        if isinstance(clusters, dict):
            for key in ("clusters", "points"):
                items = clusters.get(key)
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, dict):
                            if "x" in item:
                                _require_number(item["x"], f"clusters.{key}.x")
                            if "y" in item:
                                _require_number(item["y"], f"clusters.{key}.y")
        curve = data.get("learning_curve")
        if isinstance(curve, dict) and isinstance(curve.get("points"), list):
            for item in curve["points"]:
                if isinstance(item, dict):
                    if "training_mae" in item:
                        _require_number(item["training_mae"], "learning_curve.training_mae")
                    if "validation_mae" in item:
                        _require_number(item["validation_mae"], "learning_curve.validation_mae")
        return data

    @model_validator(mode="after")
    def _check_invariants(self):
        if self.schema_version != ANALYTICS_SCHEMA_VERSION:
            raise ValueError(f"Unsupported analytics schema_version: {self.schema_version}")
        if self.clusters.model_version != self.model_version:
            raise ValueError("clusters.model_version does not match analytics model_version")
        if self.learning_curve.model_version != self.model_version:
            raise ValueError(
                "learning_curve.model_version does not match analytics model_version"
            )

        self._validate_clusters()
        self._validate_learning_curve()
        return self

    def _validate_clusters(self) -> None:
        payload = self.clusters
        if payload.sample_students == 0:
            if payload.clusters or payload.points:
                raise ValueError("Empty cluster sample must have empty clusters and points")
            return

        if not payload.clusters:
            raise ValueError("Non-empty cluster sample must contain at least one cluster")

        expected_totals = {}
        previous_centroid = None
        for index, centroid in enumerate(payload.clusters):
            if centroid.cluster_id != index:
                raise ValueError(
                    f"Cluster IDs must be sequential starting at 0, got {centroid.cluster_id}"
                )
            coords = (centroid.x, centroid.y)
            if previous_centroid is not None and coords < previous_centroid:
                raise ValueError("Cluster centroids must be sorted by (x, y)")
            previous_centroid = coords
            expected_totals[centroid.cluster_id] = centroid.students

        if sum(expected_totals.values()) != payload.sample_students:
            raise ValueError("Cluster student counts must sum to sample_students")

        point_totals: dict[int, int] = defaultdict(int)
        previous_key = None
        for point in payload.points:
            if point.cluster_id not in expected_totals:
                raise ValueError(f"Point references unknown cluster_id {point.cluster_id}")
            key = (point.cluster_id, point.x, point.y)
            if previous_key is not None and key <= previous_key:
                raise ValueError("Cluster points must be strictly sorted by (cluster_id, x, y)")
            previous_key = key
            point_totals[point.cluster_id] += point.students

        for cluster_id, expected in expected_totals.items():
            if point_totals[cluster_id] != expected:
                raise ValueError(
                    f"Point counts for cluster {cluster_id} sum to {point_totals[cluster_id]}, "
                    f"expected {expected}"
                )

    def _validate_learning_curve(self) -> None:
        points = self.learning_curve.points
        if not points:
            raise ValueError("Learning curve must contain at least one point")
        previous_size = 0
        for point in points:
            if point.training_students <= previous_size:
                raise ValueError("Learning curve training_students must be strictly ascending")
            previous_size = point.training_students


def load_analytics(directory, expected_model_version: str) -> AnalyticsV1:
    """Load and validate analytics_v1 from a bundle directory against its manifest."""
    bundle_dir = Path(directory)
    manifest = _load_strict_json(bundle_dir / "manifest.json")
    if not isinstance(manifest, dict):
        raise ValueError("manifest.json must be a JSON object")

    manifest_model_version = manifest.get("model_version")
    manifest_dataset_sha256 = manifest.get("dataset_sha256")
    if manifest_model_version != expected_model_version:
        raise ValueError("manifest.json model_version does not match loaded bundle")
    if not isinstance(manifest_dataset_sha256, str) or not manifest_dataset_sha256:
        raise ValueError("manifest.json dataset_sha256 must be a nonempty string")

    metrics = _load_strict_json(bundle_dir / "metrics.json")
    if not isinstance(metrics, dict):
        raise ValueError("metrics.json must be a JSON object")

    raw_analytics = metrics.get("analytics_v1")
    if not isinstance(raw_analytics, dict):
        raise ValueError("metrics.json is missing a valid analytics_v1 object")

    analytics = AnalyticsV1.model_validate(raw_analytics)
    if analytics.model_version != expected_model_version:
        raise ValueError("analytics_v1.model_version does not match loaded bundle")
    if analytics.dataset_sha256 != manifest_dataset_sha256:
        raise ValueError("analytics_v1.dataset_sha256 does not match manifest dataset_sha256")
    return analytics


def mark_evidence_for_score(score: float, analytics: AnalyticsV1) -> tuple[dict, str]:
    """Look up held-out test counts for a clamped score and format its explanation sentence."""
    mark = whole_mark(score)
    bucket = analytics.mark_evidence.buckets[mark]
    evidence = {
        "mark": mark,
        "correct_students": bucket.correct_students,
        "predicted_students": bucket.predicted_students,
        "source": analytics.mark_evidence.source,
    }
    if bucket.predicted_students == 0:
        sentence = (
            f"In the demo evaluation, no evaluation students were predicted to score {mark}/100."
        )
    else:
        noun = "student" if bucket.predicted_students == 1 else "students"
        sentence = (
            f"In the demo evaluation, {bucket.correct_students} of {bucket.predicted_students} "
            f"{noun} predicted to score {mark}/100 earned that mark after rounding."
        )
    return evidence, sentence
