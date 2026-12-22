# Ritro API image (lite). Build from the ZIP root:
#   docker build -f Ritro_backend/R.i.s.h/Dockerfile -t ritro-api .
#
# Registry mirrors: every FROM is prefixed with IMAGE_REGISTRY so an Iranian host can pull from
# a local mirror (docker.ir, registry.local, a Nexus/Artifactory proxy) without editing files:
#   docker build --build-arg IMAGE_REGISTRY=docker.ir ...
# Leave it empty (or docker.io) for the public registry. Compose passes the same value from .env.
ARG IMAGE_REGISTRY=docker.io
FROM ${IMAGE_REGISTRY}/library/python:3.12-slim

# PyPI mirror: --build-arg PIP_INDEX_URL=https://mirror.example/simple
# The default is the public index, so the build is unchanged when the arg is not supplied.
ARG PIP_INDEX_URL=https://pypi.org/simple
ARG PIP_TRUSTED_HOST=""

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
# All displayed dates are Persian/Jalali and the site is aimed at Iran: keep the runtime on Tehran
# time so log lines and any server-side date agree with the readers.
ENV TZ=Asia/Tehran
WORKDIR /app
COPY Ritro_backend/R.i.s.h/pyproject.toml ./
COPY Ritro_backend/R.i.s.h/app ./app
RUN if [ -n "${PIP_TRUSTED_HOST}" ]; then \
      pip install --index-url "${PIP_INDEX_URL}" --trusted-host "${PIP_TRUSTED_HOST}" . ; \
    else \
      pip install --index-url "${PIP_INDEX_URL}" . ; \
    fi && rm -rf /root/.cache
COPY Ritro_backend/R.i.s.h/alembic ./alembic
COPY Ritro_backend/R.i.s.h/alembic.ini ./alembic.ini
# Release 49: one-off WebP conversion helper for use inside the container.
COPY Ritro_backend/R.i.s.h/scripts ./scripts
RUN mkdir -p /app/site/data
COPY RitroHUB.ir/assets /app/site/assets
ENV FRONTEND_DIR=/app/site
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status==200 else 1)"
# --proxy-headers: nginx (127.0.0.1 only) sends the real client IP, which the rate limiter needs.
# The container port is published on 127.0.0.1 only, so trusting the forwarded header is safe.
# One worker: the default rate limiter is in-process unless REDIS_URL is set.
CMD ["sh", "-c", "mkdir -p /app/site/data && alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips='*' --no-server-header"]
