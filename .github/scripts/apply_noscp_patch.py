#!/usr/bin/env python3
"""Replace scp uploads in bot workflows with ssh + base64 stdin (scp stalls on the server)."""
from pathlib import Path

old_fn_10 = '''          scp_retry() {
            for attempt in 1 2 3; do
              if timeout 180 scp -q -o ConnectTimeout=15 -o ServerAliveInterval=10 -o ServerAliveCountMax=3 -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519 "$@"; then return 0; fi
              echo "scp attempt $attempt failed; retrying in 5s"; sleep 5
            done
            return 1
          }'''
old_fn_12 = old_fn_10.replace('\n          ', '\n            ').replace('          scp_retry', '            scp_retry', 1)
new_fn_10 = '''          send_file_retry() {
            local src="$1" dest="$2"
            for attempt in 1 2 3; do
              if base64 -w0 "$src" | timeout 300 ssh -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=4 -o IdentitiesOnly=yes -i ~/.ssh/id_ed25519 "$SSH_USER@$SSH_HOST" "base64 -d > '$dest'"; then return 0; fi
              echo "send-file $dest attempt $attempt failed; retrying in 5s"; sleep 5
            done
            return 1
          }'''
new_fn_12 = new_fn_10.replace('\n          ', '\n            ').replace('          send_file_retry', '            send_file_retry', 1)

p = Path('.github/workflows/crawl-telegram.yml')
s = p.read_text(encoding='utf-8')
assert s.count(old_fn_10) == 2, s.count(old_fn_10)
s = s.replace(old_fn_10, new_fn_10)
repl = {
    'scp_retry "$BASE/telegram_releases_sync.py" "${SSH_USER}@${SSH_HOST}:/tmp/telegram_releases_sync.py"': 'send_file_retry "$BASE/telegram_releases_sync.py" /tmp/telegram_releases_sync.py',
    'scp_retry "$BASE/telegram_known_posts.json" "${SSH_USER}@${SSH_HOST}:/tmp/telegram_known_posts.json"': 'send_file_retry "$BASE/telegram_known_posts.json" /tmp/telegram_known_posts.json',
    'scp_retry /tmp/tg_pages.json "${SSH_USER}@${SSH_HOST}:/tmp/tg_pages.json"': 'send_file_retry /tmp/tg_pages.json /tmp/tg_pages.json',
    'scp_retry Bot/scripts/export_site_library.py "${SSH_USER}@${SSH_HOST}:/tmp/export_site_library.py"': 'send_file_retry Bot/scripts/export_site_library.py /tmp/export_site_library.py',
}
for old, new in repl.items():
    assert s.count(old) == 1, (old, s.count(old))
    s = s.replace(old, new, 1)
p.write_text(s, encoding='utf-8')

p = Path('.github/workflows/bot.yml')
s = p.read_text(encoding='utf-8')
assert s.count(old_fn_12) == 1, s.count(old_fn_12)
s = s.replace(old_fn_12, new_fn_12)
for old, new in repl.items():
    old12 = '  ' + old
    new12 = '  ' + new
    assert s.count(old12) == 1, (old12, s.count(old12))
    s = s.replace(old12, new12, 1)
p.write_text(s, encoding='utf-8')
print('noscp patch applied')
