#!/usr/bin/env bash
set -euo pipefail
FRONT=/opt/ritro1/ritrohub/RitroHUB.ir/frontend
DEPLOY=/opt/ritro-deploy
API=ritro1-api-1
WEB=ritro1-web
BUILD_LOG=/tmp/ritro-build.log

mkdir -p "$DEPLOY/app" "$DEPLOY/alembic" "$DEPLOY/scripts" "$DEPLOY/frontend-src" "$DEPLOY/frontend-static"

echo "== backend =="
docker cp "$DEPLOY/app/." "$API:/app/app/"
docker cp "$DEPLOY/alembic/." "$API:/app/alembic/"
docker cp "$DEPLOY/scripts/." "$API:/app/scripts/"
docker exec "$API" alembic upgrade head </dev/null
docker restart "$API" </dev/null >/dev/null 2>&1

echo "== frontend =="
rm -rf "$FRONT/src" "$FRONT/static"
cp -r "$DEPLOY/frontend-src" "$FRONT/src"
cp -r "$DEPLOY/frontend-static" "$FRONT/static"
# Build inside node:20-alpine: the host has no usable npm and the old host build hung.
# stdout/stderr go to a log file and stdin is /dev/null so the ssh session can never hang
# waiting on the docker build's inherited file descriptors.
if ! timeout 900 docker run --rm -v "$FRONT":/app -w /app node:20-alpine sh -c "npm run build" </dev/null >"$BUILD_LOG" 2>&1; then
  echo "frontend build failed"
  tail -n 60 "$BUILD_LOG" || true
  exit 1
fi
tail -n 5 "$BUILD_LOG" || true
docker restart "$WEB" </dev/null >/dev/null 2>&1

echo "== brand check =="
ls -l "$FRONT/static/assets/brand/ritrohub-cat.png" "$FRONT/static/assets/brand/ritrohub-logo.webp" "$FRONT/static/assets/brand/ritrohub-cat.webp" "$FRONT/static/assets/brand/ritrohub-logo.png" "$FRONT/static/favicon.ico"
echo "deploy done"
