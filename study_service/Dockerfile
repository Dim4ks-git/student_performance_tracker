# syntax=docker/dockerfile:1

FROM --platform=$BUILDPLATFORM python:3.12-slim AS source

WORKDIR /src
COPY study_service/ ./study_service/

RUN rm -rf ./study_service/tests \
           ./study_service/requirements.txt \
           ./study_service/Dockerfile \
           ./study_service/.venv \
           ./study_service/.idea \
    && python -m compileall -q study_service \
    && find ./study_service -type d -name '__pycache__' -exec rm -rf {} + \
    && find ./study_service -type f -name '*.py[cod]' -delete

FROM python:3.12-slim AS runtime

LABEL org.opencontainers.image.title="study-service" \
      org.opencontainers.image.description="FastAPI study check-in and exam score estimation service"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY student_model/requirements.txt ./student_model/requirements.txt
COPY study_service/requirements.txt ./study_service/requirements.txt

RUN python -m pip install --no-cache-dir --upgrade pip \
    && python -m pip install --no-cache-dir -r study_service/requirements.txt \
    && rm -rf ./student_model ./study_service \
    && groupadd --system appuser \
    && useradd --system --gid appuser --create-home --home-dir /home/appuser appuser

COPY --from=source --chown=appuser:appuser /src/study_service ./study_service

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/openapi.json', timeout=3).read()"]

CMD ["python", "-m", "uvicorn", "study_service.server:app", "--host", "0.0.0.0", "--port", "8000"]
