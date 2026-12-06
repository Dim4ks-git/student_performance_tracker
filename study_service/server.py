"""Uvicorn entry point for the local study service."""

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from study_service.analytics import load_analytics
from study_service.api import create_app
from study_service.scoring import load_bundle

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    directory = os.environ.get("STUDY_MODEL_DIR")
    bundle = None
    analytics = None
    if directory:
        try:
            bundle = load_bundle(directory)
        except Exception:
            logger.warning(
                "Could not load the study model bundle. Serving advice only.",
                exc_info=True,
            )
        if bundle is not None:
            try:
                analytics = load_analytics(directory, bundle[2])
            except Exception:
                logger.warning(
                    "Could not load model analytics. Analytics endpoints will return 503.",
                    exc_info=True,
                )
    app.state.bundle = bundle
    app.state.analytics = analytics
    yield


app = create_app(lifespan=lifespan)
