"""HTTP API for local study check-ins."""

from math import isfinite

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from study_service.advice import next_question, recommendation
from study_service.analytics import AnalyticsV1, mark_evidence_for_score
from study_service.schemas import (
    AnalyticsUnavailableResponse,
    CheckIn,
    ModelClustersResponse,
    ModelLearningCurveResponse,
    StudyResult,
)
from study_service.scoring import estimate


def _matching_analytics(request: Request) -> AnalyticsV1 | None:
    bundle = getattr(request.app.state, "bundle", None)
    analytics = getattr(request.app.state, "analytics", None)
    if bundle is None or analytics is None:
        return None
    if analytics.model_version != bundle[2]:
        return None
    return analytics


def _require_analytics(request: Request) -> AnalyticsV1:
    analytics = _matching_analytics(request)
    if analytics is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "model_analytics_unavailable"},
        )
    return analytics


def create_app(bundle=None, *, lifespan=None, analytics=None) -> FastAPI:
    app = FastAPI(lifespan=lifespan)
    app.state.bundle = bundle
    app.state.analytics = (
        AnalyticsV1.model_validate(analytics) if isinstance(analytics, dict) else analytics
    )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        detail = jsonable_encoder(
            exc.errors(),
            custom_encoder={float: lambda value: value if isfinite(value) else str(value)},
        )
        return JSONResponse(status_code=422, content={"detail": detail})

    @app.post("/v1/study-check-ins", response_model=StudyResult)
    def study_check_in(answers: CheckIn, request: Request):
        score, version = estimate(answers, request.app.state.bundle)
        rec = recommendation(answers)
        if score is not None and version is not None:
            loaded_analytics = _matching_analytics(request)
            if loaded_analytics is not None and loaded_analytics.model_version == version:
                evidence, sentence = mark_evidence_for_score(score, loaded_analytics)
                rec = {
                    **rec,
                    "reason": f"{rec['reason']}\n{sentence}",
                    "mark_evidence": evidence,
                }
        return {
            "estimated_exam_score": score,
            "model_version": version,
            "recommendation": rec,
            "optional_question": next_question(answers),
        }

    @app.get(
        "/v1/model/clusters",
        response_model=ModelClustersResponse,
        summary="Precomputed K-means study-hours vs predicted-score clusters",
        responses={
            503: {
                "model": AnalyticsUnavailableResponse,
                "description": (
                    "Model analytics are missing, invalid, or do not match the loaded model."
                ),
            }
        },
    )
    def model_clusters(request: Request):
        """Return aggregated study-hours vs predicted-mark clusters for the loaded model."""
        return _require_analytics(request).clusters

    @app.get(
        "/v1/model/learning-curve",
        response_model=ModelLearningCurveResponse,
        summary="Precomputed Ridge learning curve",
        responses={
            503: {
                "model": AnalyticsUnavailableResponse,
                "description": (
                    "Model analytics are missing, invalid, or do not match the loaded model."
                ),
            }
        },
    )
    def model_learning_curve(request: Request):
        """Return training and validation MAE across nested training-student sample sizes."""
        return _require_analytics(request).learning_curve

    return app
