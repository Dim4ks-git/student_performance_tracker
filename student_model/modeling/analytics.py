import math
import random
from collections import Counter

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import mean_absolute_error
from sklearn.preprocessing import StandardScaler

from ..preprocessing.csv_input import DIFFICULTY_FLAG
from .estimators import make_ridge


ANALYTICS_SCHEMA_VERSION = 1
ANALYTICS_SEED = 42
CLUSTER_SAMPLE_LIMIT = 2000
LEARNING_CURVE_PERCENTAGES = (10, 25, 50, 100)
REQUIRED_SCORE_FIELDS = (
    "previous_exam_score",
    "study_hours_per_day",
    "practice_tests_completed",
)


def whole_mark(value: float) -> int:
    """Clamp a mark to [0, 100] and round halves upward to an integer."""
    clamped = min(max(float(value), 0.0), 100.0)
    return math.floor(clamped + 0.5)


def round_half_up_step(value: float, step: float) -> float:
    """Round a non-negative value to the nearest step with midpoint ties going up."""
    rounded = math.floor(float(value) / step + 0.5) * step
    return 0.0 if rounded == 0 else float(rounded)


def _nonblank_group_mask(series: pd.Series) -> pd.Series:
    return series.notna() & series.astype("string").str.strip().ne("")


def _eligible_score_mask(rows: pd.DataFrame) -> pd.Series:
    """Return True for rows with all three inputs required by study_service.scoring.estimate."""
    mask = pd.Series(True, index=rows.index, dtype=bool)
    for field in REQUIRED_SCORE_FIELDS:
        if field not in rows.columns:
            return pd.Series(False, index=rows.index, dtype=bool)
        numeric = pd.to_numeric(rows[field], errors="coerce")
        mask &= numeric.notna() & np.isfinite(numeric)
    return mask


def _prepare_score_frame(rows: pd.DataFrame, features: list[str]) -> pd.DataFrame:
    """Build a feature DataFrame in schema order using the scorer's pre-exam handling."""
    data = {}
    for column in features:
        if column == "exam_difficulty":
            if column in rows.columns:
                series = rows[column].copy()
                if DIFFICULTY_FLAG in rows.columns:
                    flag = rows[DIFFICULTY_FLAG]
                    known = flag.map(
                        lambda value: value is True
                        or (isinstance(value, str) and value.strip().lower() == "true")
                    )
                    series = series.where(known)
                series = series.where(series.notna(), None)
            else:
                series = pd.Series([None] * len(rows), index=rows.index, dtype=object)
            data[column] = series
        else:
            if column in rows.columns:
                data[column] = pd.to_numeric(rows[column], errors="coerce")
            else:
                data[column] = pd.Series(float("nan"), index=rows.index, dtype=float)
    return pd.DataFrame(data, index=rows.index, columns=features)


def build_clusters(
    dev_rows: pd.DataFrame,
    pipeline,
    schema: dict,
    model_version: str,
    *,
    sample_limit: int = CLUSTER_SAMPLE_LIMIT,
    seed: int = ANALYTICS_SEED,
) -> dict:
    """Cluster sampled development students by study hours and predicted exam mark."""
    group_key = schema["group_key"]
    features = list(schema["score_features"])

    base = {
        "model_version": model_version,
        "x_axis": "study_hours_per_day",
        "y_axis": "predicted_exam_score",
        "sample_students": 0,
        "clusters": [],
        "points": [],
    }
    if dev_rows.empty or group_key not in dev_rows.columns:
        return base

    mask = _nonblank_group_mask(dev_rows[group_key]) & _eligible_score_mask(dev_rows)
    eligible = dev_rows.loc[mask]
    if eligible.empty:
        return base

    distinct_ids = sorted(eligible[group_key].unique().tolist())
    random.Random(seed).shuffle(distinct_ids)
    selected_ids = set(distinct_ids[:sample_limit])
    sampled = eligible.loc[eligible[group_key].isin(selected_ids)]
    if sampled.empty:
        return base

    feature_frame = _prepare_score_frame(sampled, features)
    predictions = np.asarray(pipeline.predict(feature_frame), dtype=float)
    finite_mask = np.isfinite(predictions)
    if not finite_mask.any():
        return base

    valid = sampled.loc[finite_mask]
    hours = pd.to_numeric(valid["study_hours_per_day"], errors="coerce").to_numpy(dtype=float)
    clamped_predictions = np.clip(predictions[finite_mask], 0.0, 100.0)

    per_row = pd.DataFrame(
        {
            "group": valid[group_key].to_numpy(),
            "x": hours,
            "y": clamped_predictions,
        }
    )
    student_points = per_row.groupby("group", sort=True, as_index=False)[["x", "y"]].mean()
    sample_students = len(student_points)
    if sample_students == 0:
        return base

    coords = student_points[["x", "y"]].to_numpy(dtype=float)
    distinct_pairs = int(np.unique(coords, axis=0).shape[0])
    k = min(3, distinct_pairs)

    scaler = StandardScaler()
    scaled = scaler.fit_transform(coords)
    kmeans = KMeans(n_clusters=k, random_state=seed, n_init=5)
    raw_labels = kmeans.fit_predict(scaled)
    raw_centroids = scaler.inverse_transform(kmeans.cluster_centers_)

    centroid_rows = []
    for raw_id in range(k):
        cx = min(max(float(raw_centroids[raw_id, 0]), 0.0), 24.0)
        cy = min(max(float(raw_centroids[raw_id, 1]), 0.0), 100.0)
        cx = 0.0 if cx == 0 else cx
        cy = 0.0 if cy == 0 else cy
        centroid_rows.append((cx, cy, raw_id))
    centroid_rows.sort(key=lambda item: (item[0], item[1], item[2]))

    remap = {raw_id: new_id for new_id, (_, _, raw_id) in enumerate(centroid_rows)}
    labels = [remap[int(label)] for label in raw_labels]

    cluster_counts = Counter(labels)
    clusters = [
        {
            "cluster_id": new_id,
            "x": cx,
            "y": cy,
            "students": int(cluster_counts[new_id]),
        }
        for new_id, (cx, cy, _) in enumerate(centroid_rows)
    ]

    cell_counts: Counter[tuple[int, float, float]] = Counter()
    for label, (x_val, y_val) in zip(labels, coords.tolist()):
        cell_x = round_half_up_step(x_val, 0.5)
        cell_y = round_half_up_step(y_val, 5.0)
        cell_counts[(label, cell_x, cell_y)] += 1

    points = [
        {
            "cluster_id": cluster_id,
            "x": cell_x,
            "y": cell_y,
            "students": int(count),
        }
        for (cluster_id, cell_x, cell_y), count in sorted(cell_counts.items())
    ]

    return {
        "model_version": model_version,
        "x_axis": "study_hours_per_day",
        "y_axis": "predicted_exam_score",
        "sample_students": int(sample_students),
        "clusters": clusters,
        "points": points,
    }


def learning_curve_sizes(total_students: int) -> list[int]:
    """Return unique ascending nested student counts for 10%, 25%, 50%, and 100%."""
    if total_students <= 0:
        return []
    return sorted(
        {
            (total_students * percentage + 99) // 100
            for percentage in LEARNING_CURVE_PERCENTAGES
        }
    )


def build_learning_curve(
    train_rows: pd.DataFrame,
    validation_rows: pd.DataFrame,
    schema: dict,
    model_version: str,
    *,
    seed: int = ANALYTICS_SEED,
) -> dict:
    """Fit fresh Ridge pipelines on nested training-student prefixes and score MAE."""
    group_key = schema["group_key"]
    target = schema["target"]
    features = list(schema["score_features"])

    validation_students = (
        int(validation_rows[group_key].nunique())
        if not validation_rows.empty and group_key in validation_rows.columns
        else 0
    )
    if train_rows.empty or validation_rows.empty:
        return {
            "model_version": model_version,
            "metric": "mae",
            "unit": "marks",
            "validation_students": validation_students,
            "points": [],
        }

    train_ids = sorted(train_rows[group_key].unique().tolist())
    random.Random(seed).shuffle(train_ids)
    sizes = learning_curve_sizes(len(train_ids))

    val_x = validation_rows[features]
    val_y = validation_rows[target]
    points = []
    for size in sizes:
        selected = set(train_ids[:size])
        subset = train_rows.loc[train_rows[group_key].isin(selected)]
        estimator = make_ridge(features)
        estimator.fit(subset[features], subset[target])
        train_pred = estimator.predict(subset[features])
        val_pred = estimator.predict(val_x)
        points.append(
            {
                "training_students": int(size),
                "training_mae": float(mean_absolute_error(subset[target], train_pred)),
                "validation_mae": float(mean_absolute_error(val_y, val_pred)),
            }
        )

    return {
        "model_version": model_version,
        "metric": "mae",
        "unit": "marks",
        "validation_students": validation_students,
        "points": points,
    }


def build_mark_evidence(
    test_rows: pd.DataFrame,
    predictions: pd.Series,
    schema: dict,
) -> dict:
    """Precompute distinct predicted and exact-match student counts for marks 0..100."""
    group_key = schema["group_key"]
    target = schema["target"]

    predicted_by_mark: list[set] = [set() for _ in range(101)]
    correct_by_mark: list[set] = [set() for _ in range(101)]

    if not test_rows.empty and group_key in test_rows.columns and target in test_rows.columns:
        eligible_mask = _nonblank_group_mask(test_rows[group_key]) & _eligible_score_mask(test_rows)
        joined = pd.DataFrame(
            {
                "group": test_rows.loc[eligible_mask, group_key],
                "actual": pd.to_numeric(test_rows.loc[eligible_mask, target], errors="coerce"),
            },
            index=test_rows.index[eligible_mask],
        ).join(predictions.rename("predicted"), how="inner")

        if not joined.empty:
            actual_vals = pd.to_numeric(joined["actual"], errors="coerce").to_numpy(dtype=float)
            pred_vals = pd.to_numeric(joined["predicted"], errors="coerce").to_numpy(dtype=float)
            finite = np.isfinite(actual_vals) & np.isfinite(pred_vals)
            groups = joined["group"].to_numpy()[finite]
            for student_id, pred_val, actual_val in zip(
                groups, pred_vals[finite], actual_vals[finite]
            ):
                pred_mark = whole_mark(pred_val)
                actual_mark = whole_mark(actual_val)
                predicted_by_mark[pred_mark].add(student_id)
                if actual_mark == pred_mark:
                    correct_by_mark[pred_mark].add(student_id)

    buckets = [
        {
            "mark": mark,
            "correct_students": len(correct_by_mark[mark]),
            "predicted_students": len(predicted_by_mark[mark]),
        }
        for mark in range(101)
    ]
    return {"source": "held_out_test", "buckets": buckets}


def build_analytics_v1(
    run: dict,
    pipeline,
    test_predictions: pd.Series,
    model_version: str,
    dataset_sha256: str,
) -> dict:
    """Build the complete analytics_v1 section bound to a staged model bundle."""
    schema = run["schema"]
    return {
        "schema_version": ANALYTICS_SCHEMA_VERSION,
        "model_version": model_version,
        "dataset_sha256": dataset_sha256,
        "clusters": build_clusters(run["dev"], pipeline, schema, model_version),
        "learning_curve": build_learning_curve(
            run["train"], run["validation"], schema, model_version
        ),
        "mark_evidence": build_mark_evidence(run["test"], test_predictions, schema),
    }
