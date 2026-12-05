# One recipe for the gateway and the three games. SERVICE picks which one.
#   docker build -f docker/python.Dockerfile --build-arg SERVICE=quiz .
FROM python:3.12-slim

ARG SERVICE
ENV SERVICE=${SERVICE} \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/shared

RUN useradd --uid 10001 --create-home --shell /usr/sbin/nologin arcade

WORKDIR /app
# Only this service's packages, installed before the code so code changes rebuild quickly.
COPY ${SERVICE}/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && rm /tmp/requirements.txt

# The code (.dockerignore keeps out .env, the web app, data, logs and reports).
COPY --chown=arcade:arcade . /app
RUN mkdir -p /app/data/logs /app/data/traces /app/data/calls /app/data/mystery /app/reports /run/arcade-secrets \
    && chown -R arcade:arcade /app/data /app/reports /run/arcade-secrets

USER arcade
WORKDIR /app/${SERVICE}
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT} --no-server-header"]
