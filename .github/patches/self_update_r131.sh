#!/usr/bin/env bash
# RitroHub server-side self-update.
# The server pulls origin/main from GitHub itself (no slow rsync from Actions),
# stages the checkout the same way deploy.sh used to, rebuilds the frontend,
# restarts the containers, and rolls back automatically if the build fails.
#
# Usage:
#   self-update.sh [--if-changed] [--force] [--cron]
#   self-update.sh --check    compare deployed SHA with origin/main (read-only)
#   self-update.sh --status   print last deployed SHA / time (read-only)
set -euo pipefail

REPO_URL="${RITRO_REPO_URL:-https://github.com/the34kip/Ritro.git}"
REPO_DIR="${RITRO_REPO_DIR:-/opt/ritro-repo}"
BRANCH="${RITRO_BRANCH:-main}"
SITE="${RITRO_SITE:-/opt/ritro1/ritrohub}"
FRONT="$SITE/RitroHUB.ir/frontend"
DEPLOY="${RITRO_DEPLOY_DIR:-/opt/ritro-deploy}"
API="${RITRO_API_CONTAINER:-ritro1-api-1}"
WEB="${RITRO_WEB_CONTAINER:-ritro1-web}"
STATE="$DEPLOY/self-update.state"
LOCK="$DEPLOY/self-update.lock"
AUTO_FLAG="$DEPLOY/self-update.auto"
LOG="${RITRO_UPDATE_LOG:-/var/log/ritro-self-update.log}"
BUILD_LOG=/tmp/ritro-build.log
REPO_SITE="$REPO_DIR/Ritrohub/ritrohub"
REPO_BE="$REPO_SITE/Ritro_backend/R.i.s.h"
REPO_FE="$REPO_SITE/RitroHUB.ir/frontend"

MODE=update
IF_CHANGED=0
FORCE=0
CRON=0
for a in "$@"; do
  case "$a" in
    --if-changed) IF_CHANGED=1 ;;
    --force) FORCE=1 ;;
    --cron) CRON=1 ;;
    --check) MODE=check ;;
    --status) MODE=status ;;
    -h|--help) sed -n '2,10p' "$0"; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

state_get() {
  if [ -f "$STATE" ]; then sed -n "s/^$1=//p" "$STATE" | head -1; fi
}

if [ "$MODE" = status ]; then
  echo "deployed_sha=$(state_get SHA)"
  echo "deployed_at=$(state_get TIME)"
  echo "deployed_branch=$(state_get BRANCH)"
  echo "previous_sha=$(state_get PREV)"
  echo "auto_update=$([ -f "$AUTO_FLAG" ] && echo on || echo off)"
  exit 0
fi

if [ "$MODE" = check ]; then
  REMOTE_SHA=$(GIT_TERMINAL_PROMPT=0 git ls-remote "$REPO_URL" "refs/heads/$BRANCH" 2>/dev/null | awk '{print $1}' | head -1 || true)
  echo "remote_sha=$REMOTE_SHA"
  echo "deployed_sha=$(state_get SHA)"
  echo "deployed_at=$(state_get TIME)"
  exit 0
fi

mkdir -p "$DEPLOY" "$DEPLOY/backups" "$(dirname "$LOG")" 2>/dev/null || true

# Keep the log under ~1 MB.
if [ -f "$LOG" ] && [ "$(stat -c%s "$LOG" 2>/dev/null || echo 0)" -gt 1048576 ]; then
  tail -c 524288 "$LOG" > "$LOG.tmp" 2>/dev/null && mv "$LOG.tmp" "$LOG" || true
fi
if [ "${RITRO_NO_TEE:-0}" != "1" ]; then
  exec > >(tee -a "$LOG") 2>&1
fi

echo "===== $(date -u +%FT%TZ) self-update start ($* ) ====="

if [ "$CRON" = 1 ] && [ ! -f "$AUTO_FLAG" ]; then
  echo "cron: auto-update is off ($AUTO_FLAG missing)"
  exit 0
fi

exec 9>"$LOCK"
if ! flock -w 1200 9; then
  echo "another self-update is still running; giving up"
  exit 1
fi

export GIT_TERMINAL_PROMPT=0
clone_repo() {
  rm -rf "$REPO_DIR"
  git clone --quiet --depth=1 --branch "$BRANCH" "$REPO_URL" "$REPO_DIR"
}

if [ ! -d "$REPO_DIR/.git" ]; then
  echo "== cloning $REPO_URL =="
  clone_repo || { echo "clone failed"; exit 1; }
fi
cd "$REPO_DIR"
git remote set-url origin "$REPO_URL"

FETCH_OK=0
for try in 1 2 3; do
  if git fetch --quiet --depth=1 origin "$BRANCH"; then FETCH_OK=1; break; fi
  echo "fetch attempt $try failed, retrying"
  sleep 5
done
if [ "$FETCH_OK" = 0 ]; then
  echo "== re-cloning after failed fetch =="
  cd /
  clone_repo || { echo "re-clone failed"; exit 1; }
  cd "$REPO_DIR"
  git fetch --quiet --depth=1 origin "$BRANCH" || { echo "fetch failed after re-clone"; exit 1; }
fi
git checkout --quiet -B "$BRANCH" FETCH_HEAD
git reset --quiet --hard HEAD
git clean --quiet -fd
SHA=$(git rev-parse HEAD)
PREV=$(state_get SHA)

echo "target_sha=$SHA prev_sha=$PREV"

if [ "$IF_CHANGED" = 1 ] && [ "$FORCE" = 0 ] && [ "$SHA" = "$PREV" ]; then
  echo "already deployed $SHA; nothing to do"
  exit 0
fi

# Same prep the Actions deploy workflow runs before shipping the tree.
if command -v python3 >/dev/null 2>&1; then
  if [ -f "$REPO_DIR/scripts/apply_sync.py" ]; then
    echo "== deploy prep: apply_sync.py =="
    python3 "$REPO_DIR/scripts/apply_sync.py" || { echo "apply_sync failed"; exit 1; }
  fi
  if [ -f "$REPO_DIR/scripts/apply_paid.b64" ]; then
    echo "== deploy prep: apply_paid =="
    if gunzip -c "$REPO_DIR/scripts/apply_paid.b64" > /tmp/ritro_apply_paid.py 2>/dev/null; then
      python3 /tmp/ritro_apply_paid.py || { echo "apply_paid failed"; exit 1; }
    else
      echo "apply_paid.b64 could not be decoded, skipped"
    fi
    rm -f /tmp/ritro_apply_paid.py
  fi
else
  echo "python3 not found; skipping deploy prep scripts"
fi

for d in "$REPO_BE/app" "$REPO_BE/alembic" "$REPO_BE/scripts" "$REPO_FE/src" "$REPO_FE/static"; do
  [ -d "$d" ] || { echo "missing $d in checkout"; exit 1; }
done

echo "== staging =="
rm -rf "$DEPLOY/app" "$DEPLOY/alembic" "$DEPLOY/scripts" "$DEPLOY/frontend-src" "$DEPLOY/frontend-static"
cp -a "$REPO_BE/app" "$DEPLOY/app"
cp -a "$REPO_BE/alembic" "$DEPLOY/alembic"
cp -a "$REPO_BE/scripts" "$DEPLOY/scripts"
cp -a "$REPO_FE/src" "$DEPLOY/frontend-src"
cp -a "$REPO_FE/static" "$DEPLOY/frontend-static"

# Release 131: compare the site files themselves, not only the commit SHA. A push that
# only touches workflows/Bot/Launcher never changes these hashes, so it no longer
# rebuilds the frontend or restarts the containers (each restart was a 502 window).
hash_tree() {
  ( cd "$1" && find . -type f -print0 | sort -z | xargs -0 -r sha256sum | sha256sum | awk '{print $1}' )
}
FE_CFG=""
for f in package.json package-lock.json svelte.config.js vite.config.ts tsconfig.json; do
  if [ -f "$REPO_FE/$f" ]; then
    FE_CFG="$FE_CFG$f:$(sha256sum "$REPO_FE/$f" | awk '{print $1}')"$'\n'
  fi
done
FE_HASH=$( { hash_tree "$DEPLOY/frontend-src"; hash_tree "$DEPLOY/frontend-static"; printf '%s' "$FE_CFG"; } | sha256sum | awk '{print $1}' )
BE_HASH=$( { hash_tree "$DEPLOY/app"; hash_tree "$DEPLOY/alembic"; hash_tree "$DEPLOY/scripts"; } | sha256sum | awk '{print $1}' )
OLD_FE=$(state_get FE_HASH)
OLD_BE=$(state_get BE_HASH)
SAME_FE=0
SAME_BE=0
[ -n "$OLD_FE" ] && [ "$FE_HASH" = "$OLD_FE" ] && SAME_FE=1
[ -n "$OLD_BE" ] && [ "$BE_HASH" = "$OLD_BE" ] && SAME_BE=1
echo "hashes: fe=$FE_HASH be=$BE_HASH same_fe=$SAME_FE same_be=$SAME_BE"

if [ "$FORCE" = 0 ] && [ "$SAME_FE" = 1 ] && [ "$SAME_BE" = 1 ]; then
  echo "site files unchanged in $SHA; no rebuild or restart"
  printf 'SHA=%s\nBRANCH=%s\nTIME=%s\nPREV=%s\nBUILD_SECONDS=0\nFE_HASH=%s\nBE_HASH=%s\n' \
    "$SHA" "$BRANCH" "$(date -u +%FT%TZ)" "$PREV" "$FE_HASH" "$BE_HASH" > "$STATE.tmp"
  mv "$STATE.tmp" "$STATE"
  exit 0
fi

TS=$(date -u +%Y%m%dT%H%M%SZ)
BK="$DEPLOY/backups/$TS"
mkdir -p "$BK"
echo "== backup -> $BK =="
BK_FILES=""
for f in package.json package-lock.json svelte.config.js vite.config.ts tsconfig.json; do
  [ -f "$FRONT/$f" ] && BK_FILES="$BK_FILES $f"
done
# shellcheck disable=SC2086
tar -czf "$BK/frontend.tgz" -C "$FRONT" src static $BK_FILES 2>/dev/null || echo "frontend backup partial"
docker exec "$API" tar -czf - -C /app app alembic scripts > "$BK/api.tgz" 2>/dev/null || echo "api backup failed"
ls -1dt "$DEPLOY/backups"/* 2>/dev/null | tail -n +4 | xargs -r rm -rf || true

API_MIGRATED=0
BUILD_SWAPPED=0

rollback() {
  echo "== rollback to ${PREV:-previous} =="
  if [ "$BUILD_SWAPPED" = 1 ] && [ -d "$FRONT/build.prev" ]; then
    rm -rf "$FRONT/build"
    mv "$FRONT/build.prev" "$FRONT/build" || true
  fi
  if [ -s "$BK/frontend.tgz" ]; then
    rm -rf "$FRONT/src" "$FRONT/static"
    tar -xzf "$BK/frontend.tgz" -C "$FRONT" || true
  fi
  # Never put the old backend back once alembic upgrade succeeded: the database
  # is already on the new revision and the old alembic tree does not know it
  # (this is what left the API in a crash loop after the 0081 rollback).
  if [ "$API_MIGRATED" = 0 ] && [ -s "$BK/api.tgz" ]; then
    docker exec -i "$API" tar -xzf - -C /app < "$BK/api.tgz" || true
  elif [ "$API_MIGRATED" = 1 ]; then
    echo "keeping new backend code: database migrations were already applied"
  fi
  docker restart "$API" "$WEB" </dev/null >/dev/null 2>&1 || true
  echo "rollback done"
}

# Frontend config files (deps) from the repo.
CFG_CHANGED=0
if [ "$SAME_FE" = 0 ]; then
  for f in package.json package-lock.json svelte.config.js vite.config.ts tsconfig.json; do
    if [ -f "$REPO_FE/$f" ]; then
      if ! cmp -s "$REPO_FE/$f" "$FRONT/$f"; then
        cp -a "$REPO_FE/$f" "$FRONT/$f"
        CFG_CHANGED=1
      fi
    fi
  done
  if [ "$CFG_CHANGED" = 1 ] && [ -f "$FRONT/package.json" ]; then
    echo "== npm install (frontend config changed) =="
    if ! timeout 600 docker run --rm -v "$FRONT":/app -w /app node:20-alpine sh -c "npm install --no-audit --no-fund" </dev/null >/tmp/ritro-npm.log 2>&1; then
      tail -n 30 /tmp/ritro-npm.log || true
      rollback
      exit 1
    fi
    tail -n 3 /tmp/ritro-npm.log || true
  fi
fi

if [ "$SAME_BE" = 0 ]; then
  echo "== backend =="
  docker cp "$DEPLOY/app/." "$API:/app/app/"
  docker cp "$DEPLOY/alembic/." "$API:/app/alembic/"
  docker cp "$DEPLOY/scripts/." "$API:/app/scripts/"
  if ! docker exec "$API" alembic upgrade head </dev/null >/tmp/ritro-alembic.log 2>&1; then
    echo "alembic upgrade failed"
    tail -n 30 /tmp/ritro-alembic.log || true
    rollback
    exit 1
  fi
  API_MIGRATED=1
  tail -n 3 /tmp/ritro-alembic.log || true
  docker restart "$API" </dev/null >/dev/null 2>&1
else
  echo "== backend unchanged; skipping copy/alembic/restart =="
fi

BUILDS=0
if [ "$SAME_FE" = 0 ]; then
  # Release 131: build in a staging directory (node_modules bind-mounted) so the live
  # build/ the running server serves from is never half-rewritten during a build
  # (missing dynamic chunks -> 500s, and the old process could die -> nginx 502).
  # Only a complete successful build is swapped in, then the web container restarts.
  echo "== frontend build (staging) =="
  T0=$(date +%s)
  STAGE="$DEPLOY/frontend-build"
  rm -rf "$STAGE"
  mkdir -p "$STAGE/node_modules"
  for f in package.json package-lock.json svelte.config.js vite.config.ts tsconfig.json; do
    [ -f "$REPO_FE/$f" ] && cp -a "$REPO_FE/$f" "$STAGE/$f"
  done
  cp -a "$DEPLOY/frontend-src" "$STAGE/src"
  cp -a "$DEPLOY/frontend-static" "$STAGE/static"
  if ! timeout 900 docker run --rm \
        -v "$STAGE":/app -v "$FRONT/node_modules":/app/node_modules \
        -w /app node:20-alpine sh -c "npm run build" </dev/null >"$BUILD_LOG" 2>&1; then
    echo "frontend build failed"
    tail -n 60 "$BUILD_LOG" || true
    rm -rf "$STAGE"
    rollback
    exit 1
  fi
  if [ ! -f "$STAGE/build/index.js" ]; then
    echo "frontend build produced no build/index.js"
    tail -n 60 "$BUILD_LOG" || true
    rm -rf "$STAGE"
    rollback
    exit 1
  fi
  BUILDS=$(( $(date +%s) - T0 ))
  tail -n 4 "$BUILD_LOG" || true
  rm -rf "$FRONT/build.prev"
  if [ -d "$FRONT/build" ]; then mv "$FRONT/build" "$FRONT/build.prev"; fi
  mv "$STAGE/build" "$FRONT/build"
  BUILD_SWAPPED=1
  rm -rf "$FRONT/src" "$FRONT/static"
  cp -a "$DEPLOY/frontend-src" "$FRONT/src"
  cp -a "$DEPLOY/frontend-static" "$FRONT/static"
  rm -rf "$STAGE"
  docker restart "$WEB" </dev/null >/dev/null 2>&1
else
  echo "== frontend unchanged; skipping build/restart =="
fi

API_CODE=000
for i in $(seq 1 45); do
  API_CODE=$(curl -s -m 3 -o /dev/null -w '%{http_code}' http://127.0.0.1:8010/api/health 2>/dev/null || true)
  [ "$API_CODE" = "200" ] && break
  sleep 2
done
WEB_CODE=000
for i in $(seq 1 30); do
  WEB_CODE=$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://127.0.0.1:3010/ 2>/dev/null || true)
  [ -n "$WEB_CODE" ] && [ "$WEB_CODE" != "000" ] && break
  sleep 2
done
echo "health: api=$API_CODE web=$WEB_CODE"
if [ "$API_CODE" != "200" ]; then
  echo "API did not come back healthy"
  rollback
  exit 1
fi
if [ "$WEB_CODE" = "000" ]; then
  echo "WEB did not respond after restart"
  rollback
  exit 1
fi

printf 'SHA=%s\nBRANCH=%s\nTIME=%s\nPREV=%s\nBUILD_SECONDS=%s\nFE_HASH=%s\nBE_HASH=%s\n' \
  "$SHA" "$BRANCH" "$(date -u +%FT%TZ)" "$PREV" "$BUILDS" "$FE_HASH" "$BE_HASH" > "$STATE.tmp"
mv "$STATE.tmp" "$STATE"
echo "SELF_UPDATE_OK sha=$SHA prev=$PREV build=${BUILDS}s api_health=$API_CODE web_http=$WEB_CODE"
