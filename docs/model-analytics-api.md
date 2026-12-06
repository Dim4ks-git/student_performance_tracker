# Model Analytics & Prediction Evidence API

This document describes the read-only model analytics endpoints and the additive `recommendation.mark_evidence` field served by `study_service` for the JavaFX desktop client.

All analytics are precomputed when `student_model.finalize` builds a bundle and stored under `analytics_v1` in `metrics.json`. Runtime requests perform no model fitting, prediction, or CSV scanning.

## `GET /v1/model/clusters`

Returns a K-means clustering summary of daily study hours (`x`) versus the published Ridge model's predicted exam mark (`y`) for up to 2,000 sampled development students. Centroids are returned in original units (`cluster_id` sorted by `x`, then `y`), and `points` aggregates students into grid cells rounded to the nearest `0.5` hour and `5` marks (midpoints rounded up).

### `200 OK` example

```json
{
  "model_version": "a1b2c3...",
  "x_axis": "study_hours_per_day",
  "y_axis": "predicted_exam_score",
  "sample_students": 2000,
  "clusters": [
    {"cluster_id": 0, "x": 1.82, "y": 58.4, "students": 640},
    {"cluster_id": 1, "x": 3.51, "y": 71.2, "students": 710},
    {"cluster_id": 2, "x": 5.39, "y": 83.6, "students": 650}
  ],
  "points": [
    {"cluster_id": 0, "x": 1.5, "y": 55.0, "students": 18},
    {"cluster_id": 0, "x": 2.0, "y": 60.0, "students": 24}
  ]
}
```

## `GET /v1/model/learning-curve`

Returns training and validation mean absolute error (MAE, in marks out of 100) for fresh Ridge pipelines fitted on nested training-student prefixes (10%, 25%, 50%, 100%) and evaluated against the fixed validation split.

### `200 OK` example

```json
{
  "model_version": "a1b2c3...",
  "metric": "mae",
  "unit": "marks",
  "validation_students": 20000,
  "points": [
    {"training_students": 6000, "training_mae": 8.09, "validation_mae": 8.15},
    {"training_students": 15000, "training_mae": 8.11, "validation_mae": 8.14},
    {"training_students": 30000, "training_mae": 8.12, "validation_mae": 8.13},
    {"training_students": 60000, "training_mae": 8.13, "validation_mae": 8.13}
  ]
}
```

## `503 Service Unavailable` (both `GET` endpoints)

Returned when `STUDY_MODEL_DIR` is unset, the bundle is a legacy bundle without `analytics_v1`, or `analytics_v1` is corrupt, unsupported, or does not match the loaded model/dataset hashes:

```json
{
  "detail": {
    "code": "model_analytics_unavailable"
  }
}
```

## `POST /v1/study-check-ins` (`recommendation.mark_evidence`)

When a check-in produces a score and matching `analytics_v1` is loaded, `recommendation` includes `mark_evidence` and appends one evaluation sentence to `recommendation.reason` on a new line. For unscored requests or unavailable/mismatched analytics, `mark_evidence` and the extra sentence are omitted while existing nullable top-level fields remain explicitly `null`.

### Scored `200 OK` excerpt

```json
{
  "estimated_exam_score": 74.7,
  "model_version": "a1b2c3...",
  "recommendation": {
    "reason": "You reported infrequent revision and zero completed practice tests.\nIn the demo evaluation, 2 of 3 students predicted to score 75/100 earned that mark after rounding.",
    "action": "Make a five-question quiz from your class notes and try it from memory.",
    "follow_up": "Can you answer the missed questions on another day?",
    "mark_evidence": {
      "mark": 75,
      "correct_students": 2,
      "predicted_students": 3,
      "source": "held_out_test"
    }
  },
  "optional_question": null
}
```
