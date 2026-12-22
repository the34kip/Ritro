#!/usr/bin/env bash
# Weekly database backup for Ritro (release 75).
#
# Owner's rule: no daily backup. Once a week: pg_dump the PostgreSQL database, gzip it,
# keep the last 4 weekly dumps on this server under /opt/ritro1/backups/db (chmod 600),
# and with --weekly send the newest dump to the Telegram backup chat through the bot's
# sendDocument (Telegram's bot limit for a document is 50 MB).
#
# Nothing secret is written in this file:
#   RIT_BOT_TOKEN      the bot token; read from the environment or from the 600 env file
#   RIT_BACKUP_CHAT    the destination chat id; defaults to the owner's chat 5793733628
#   RIT_BACKUP_ENV     optional env file (default /opt/ritro1/backups/backup.env, chmod 600)
#
# Where the dump comes from, in order:
#   1. `docker exec <db container> pg_dump` (no password needed on the host), or
#   2. `pg_dump "$DATABASE_URL"` when pg_dump is installed and DATABASE_URL is set.
#
# Usage:
#   backup_db.sh              dump + rotate locally (manual run; nothing is sent)
#   backup_db.sh --weekly     dump + rotate + send the newest dump to Telegram
#
# Cron (weekly, Friday 03:00 Tehran time — Tehran is UTC+3:30 with no DST, so that is
# Thursday 23:30 UTC; use whichever line your cron understands):
#   30 23 * * 4  /opt/ritro1/ritrohub/Ritro_backend/R.i.s.h/scripts/backup_db.sh --weekly >> /var/log/ritro-backup.log 2>&1
#   CRON_TZ=Asia/Tehran
#   0 3 * * 5    /opt/ritro1/ritrohub/Ritro_backend/R.i.s.h/scripts/backup_db.sh --weekly >> /var/log/ritro-backup.log 2>&1
set -Eeuo pipefail
umask 077

ENV_FILE="${RIT_BACKUP_ENV:-/opt/ritro1/backups/backup.env}"
if [ -r "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a
fi

DB_CONTAINER="${RIT_DB_CONTAINER:-ritro1-db-1}"
DB_USER="${RIT_DB_USER:-ritro}"
DB_NAME="${RIT_DB_NAME:-ritro}"
BACKUP_DIR="${RIT_BACKUP_DIR:-/opt/ritro1/backups/db}"
KEEP="${RIT_BACKUP_KEEP:-4}"
BACKUP_CHAT="${RIT_BACKUP_CHAT:-5793733628}"
BOT_TOKEN="${RIT_BOT_TOKEN:-}"
TELEGRAM_LIMIT=$((50 * 1024 * 1024))

WEEKLY=0
for arg in "$@"; do
  case "$arg" in
    --weekly) WEEKLY=1 ;;
    -h|--help) sed -n '1,30p' "$0"; exit 0 ;;
    *) echo "unknown argument: $arg (only --weekly is supported)" >&2; exit 2 ;;
  esac
done

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR" 2>/dev/null || true

stamp="$(date +%Y%m%d-%H%M%S)"
out="$BACKUP_DIR/ritro-db-$stamp.sql.gz"
tmp="$BACKUP_DIR/.ritro-db-$stamp.sql.gz.part"
trap 'rm -f "$tmp"' EXIT

dump_with_docker() {
  command -v docker >/dev/null 2>&1 || return 1
  docker ps --format '{{.Names}}' 2>/dev/null | grep -qx "$DB_CONTAINER" || return 1
  docker exec "$DB_CONTAINER" pg_dump -U "$DB_USER" -d "$DB_NAME" --no-owner --no-privileges
}

dump_with_url() {
  [ -n "${DATABASE_URL:-}" ] || return 1
  command -v pg_dump >/dev/null 2>&1 || return 1
  pg_dump "$DATABASE_URL" --no-owner --no-privileges
}

echo "[$(date -Is)] starting weekly-safe dump of $DB_NAME"
if dump_with_docker | gzip -9 > "$tmp"; then
  mode="docker exec $DB_CONTAINER"
elif dump_with_url | gzip -9 > "$tmp"; then
  mode="pg_dump DATABASE_URL"
else
  echo "[$(date -Is)] backup failed: neither the db container '$DB_CONTAINER' nor DATABASE_URL + pg_dump is usable" >&2
  exit 1
fi

if [ ! -s "$tmp" ] || ! gzip -t "$tmp"; then
  echo "[$(date -Is)] backup failed: the dump is empty or not valid gzip" >&2
  exit 1
fi

mv "$tmp" "$out"
chmod 600 "$out"
trap - EXIT
size="$(stat -c %s "$out" 2>/dev/null || wc -c < "$out")"
echo "[$(date -Is)] wrote $out ($size bytes, via $mode)"

# Keep only the newest $KEEP weekly dumps on this server.
if [ "$KEEP" -gt 0 ] 2>/dev/null; then
  ls -1t "$BACKUP_DIR"/ritro-db-*.sql.gz 2>/dev/null | tail -n +"$((KEEP + 1))" | while read -r old; do
    rm -f -- "$old"
    echo "[$(date -Is)] removed old dump $old"
  done
fi

if [ "$WEEKLY" != "1" ]; then
  echo "[$(date -Is)] done (local dump only; pass --weekly to send it to Telegram)"
  exit 0
fi

if [ -n "$BOT_TOKEN" ] && [ -n "$BACKUP_CHAT" ]; then
  if [ "$size" -gt "$TELEGRAM_LIMIT" ]; then
    echo "[$(date -Is)] dump is $size bytes, above Telegram's 50 MB sendDocument limit; Telegram skipped" >&2
  else
    caption="پشتیبان هفتگی پایگاه داده ریترو - $(date +%Y-%m-%d) - $(numfmt --to=iec "$size" 2>/dev/null || echo "$size bytes")"
    response="$(curl -sS --max-time 300 -X POST "https://api.telegram.org/bot${BOT_TOKEN}/sendDocument" \
      -F "chat_id=${BACKUP_CHAT}" \
      -F "document=@${out};type=application/gzip" \
      -F "caption=${caption}")" || {
      echo "[$(date -Is)] telegram send failed: curl could not reach api.telegram.org" >&2
      response=""
    }
    case "$response" in
      *'"ok":true'*) echo "[$(date -Is)] sent $out to Telegram chat $BACKUP_CHAT" ;;
      "") ;;
      *) echo "[$(date -Is)] telegram refused the document: $response" >&2 ;;
    esac
  fi
else
  echo "[$(date -Is)] RIT_BOT_TOKEN is not set (env or $ENV_FILE); Telegram skipped, dump kept locally"
  caption="پشتیبان هفتگی پایگاه داده ریترو - $(date +%Y-%m-%d) - $(numfmt --to=iec "$size" 2>/dev/null || echo "$size bytes")"
fi

# --- optional mirror: Bale (tapi.bale.ai) and Soroush+ (api.splus.ir) ----------------
# Both speak a Telegram-shaped Bot API. Each has its own token and chat id:
#   BALE_BOT_TOKEN / BALE_BACKUP_CHAT
#   SOROUSH_BOT_TOKEN / SOROUSH_BACKUP_CHAT
# Soroush+ accepts at most 50 MB per document, so a bigger dump is split into parts of
# 45 MB and sent one by one (file 1/N, 2/N, ...).
send_document_api() {
  local label="$1" api="$2" token="$3" chat="$4" file="$5" cap="$6" response
  response="$(curl -sS --max-time 300 -X POST "${api}/bot${token}/sendDocument" \
    -F "chat_id=${chat}" \
    -F "document=@${file};type=application/gzip" \
    -F "caption=${cap}")" || {
    echo "[$(date -Is)] $label send failed: curl could not reach ${api}" >&2
    return 1
  }
  case "$response" in
    *'"ok":true'*) echo "[$(date -Is)] sent $file to $label chat $chat"; return 0 ;;
    *) echo "[$(date -Is)] $label refused the document: $response" >&2; return 1 ;;
  esac
}

send_platform() {
  local label="$1" api="$2" token="$3" chat="$4"
  [ -n "$token" ] && [ -n "$chat" ] || return 0
  local limit=$((46 * 1024 * 1024))
  if [ "$size" -le "$limit" ]; then
    send_document_api "$label" "$api" "$token" "$chat" "$out" "$caption" || true
    return 0
  fi
  local parts_dir parts_count index=1 part
  parts_dir="$(mktemp -d)"
  split -b "$limit" -d -a 3 "$out" "$parts_dir/part-"
  parts_count="$(ls -1 "$parts_dir" | wc -l)"
  for part in "$parts_dir"/part-*; do
    send_document_api "$label" "$api" "$token" "$chat" "$part" \
      "$caption (بخش $index از $parts_count)" || true
    index=$((index + 1))
  done
  rm -rf -- "$parts_dir"
}

send_platform "Bale" "https://tapi.bale.ai" "${BALE_BOT_TOKEN:-}" "${BALE_BACKUP_CHAT:-}"
send_platform "Soroush" "https://api.splus.ir" "${SOROUSH_BOT_TOKEN:-}" "${SOROUSH_BACKUP_CHAT:-}"
