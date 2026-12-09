FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ARASH_HOST=0.0.0.0 \
    ARASH_PORT=8000

WORKDIR /app

RUN groupadd --system arash && useradd --system --gid arash --create-home arash

COPY requirements.txt ./
# Installer ready20-install1: tolerate slow downloads and reuse completed files.
# Keep the cache outside the final image; TLS verification remains enabled.
ARG ARASH_PIP_TIMEOUT=120
ARG ARASH_PIP_RETRIES=5
RUN --mount=type=cache,id=arash-ai-pip,target=/root/.cache/pip,sharing=locked \
    python -m pip install --timeout "${ARASH_PIP_TIMEOUT}" --retries "${ARASH_PIP_RETRIES}" -r requirements.txt

# Keep numerical concurrency bounded without invalidating the dependency cache.
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1

COPY . .
RUN mkdir -p /app/data/forward_spool && chown -R arash:arash /app

USER arash
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=45s --retries=3 \
  CMD python -c "import json,urllib.request; r=json.load(urllib.request.urlopen('http://127.0.0.1:8000/healthz',timeout=3)); assert r['status']=='ok'"

CMD ["waitress-serve", "--listen=0.0.0.0:8000", "--threads=6", "wsgi:application"]
