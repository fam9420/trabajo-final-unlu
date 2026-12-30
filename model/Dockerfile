# Se entrena UNA vez, al construir la imagen, y queda horneado en ella.
FROM python:3.12-slim

ARG VCS_REF=unknown
LABEL org.opencontainers.image.revision="$VCS_REF"

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY train.py serve.py features.py .
COPY artifacts/ ./artifacts/
COPY data/ ./data/
RUN python train.py

EXPOSE 8081
ENV MODEL_PATH=/app/model.joblib PORT=8081

HEALTHCHECK --interval=5s --timeout=3s --start-period=5s --retries=10 \
  CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://localhost:%s/healthz' % os.environ.get('PORT', '8081'), timeout=2)"]

CMD ["python", "serve.py"]
