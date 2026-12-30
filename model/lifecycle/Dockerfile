# Imagen de los jobs (ingesta / predicción / actuals). Contexto: raíz del repo.
#   docker build -f model/lifecycle/Dockerfile -t jobs:local .
FROM python:3.12-slim

ARG VCS_REF=unknown
LABEL org.opencontainers.image.revision="$VCS_REF"

WORKDIR /app

COPY model/lifecycle/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY model/lifecycle/ ./lifecycle/
COPY model/artifacts/ ./model/artifacts/
COPY module1/ ./module1/
COPY common/ ./common/

ENV PYTHONPATH=/app \
    BUNDLE_PATH=/app/model/artifacts/spike_detector.joblib

CMD ["python", "-m", "lifecycle.daily", "--help"]
