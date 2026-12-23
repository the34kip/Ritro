#!/usr/bin/env python3
from pathlib import Path

old_up = '''              if base64 -w0 "$src" | timeout 300 ssh -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519 "$SSH_USER@$SSH_HOST" "base64 -d > '$dest'"; then return 0; fi'''
new_up = '''              if gzip -c "$src" | base64 -w0 | timeout 300 ssh -o ConnectTimeout=15 -o ServerAliveInterval=30 -o ServerAliveCountMax=10 -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519 "$SSH_USER@$SSH_HOST" "base64 -d | gunzip > '$dest'"; then return 0; fi'''

p = Path('.github/workflows/crawl-telegram.yml')
s = p.read_text(encoding='utf-8')
assert s.count(old_up) == 2, ('crawl up', s.count(old_up))
s = s.replace(old_up, new_up)
old_rem = '''          docker exec -w /app "$API" python /tmp/telegram_releases_sync.py $FLAGS > /tmp/tg_summary.json
          docker exec "$API" cat /tmp/tg_summary.json'''
new_rem = '''          docker exec -w /app "$API" python /tmp/telegram_releases_sync.py $FLAGS'''
assert s.count(old_rem) == 1, ('crawl rem', s.count(old_rem))
s = s.replace(old_rem, new_rem, 1)
p.write_text(s, encoding='utf-8')

p = Path('.github/workflows/bot.yml')
s = p.read_text(encoding='utf-8')
assert s.count(old_up) == 1, ('bot up', s.count(old_up))
s = s.replace(old_up, new_up, 1)
old_rem2 = '''          docker exec -w /app "$API" python /tmp/telegram_releases_sync.py --input /tmp/tg_pages.json --publish-pending > /tmp/tg_summary.json
          docker exec "$API" cat /tmp/tg_summary.json'''
new_rem2 = '''          docker exec -w /app "$API" python /tmp/telegram_releases_sync.py --input /tmp/tg_pages.json --publish-pending'''
assert s.count(old_rem2) == 1, ('bot rem', s.count(old_rem2))
s = s.replace(old_rem2, new_rem2, 1)
p.write_text(s, encoding='utf-8')
print('sync fix applied')
