#!/usr/bin/env python3
"""Storage gate decoy watcher (release 78).

Watches nginx's decoy access log (or takes one line with ``--line``) and applies the
same policy as the API copy: the first hit from an IP is a 24-hour temporary block, a
second hit from the same IP is permanent. Blocked IPs are written as ``deny <ip>;`` to
/etc/nginx/blocked-ips.conf (included in nginx's http block, so the whole server refuses
them), then nginx is tested and reloaded. State lives in /var/lib/ritro-gate/blocklist.json
so strikes and blocks survive reboots; a periodic sweep removes expired 24h entries.

Stdlib only. Example:
    python3 decoy_blocker.py --log /var/log/nginx/storage-decoy.log
    python3 decoy_blocker.py --line "1.2.3.4 - - [..] GET /files.zip HTTP/1.1 200"
    python3 decoy_blocker.py --sweep
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import gate_block  # noqa: E402


def handle_line(line: str, *, state_path=None, conf_path=None, reload=True) -> dict | None:
    text = str(line or "").strip()
    if not text:
        return None
    # Common log format starts with the client IP. Skip comments and non-IP lines.
    first = text.split()[0]
    if first.startswith("#") or first in {"-", "unix:"}:
        return None
    try:
        ip = gate_block.normalize_ip(first)
    except ValueError:
        return None
    result = gate_block.register_decoy_hit(
        ip, state_path=state_path, conf_path=conf_path, reload=reload,
    )
    print(f"[gate] {result['ip']} {result['action']} strikes={result['strikes']} "
          f"conf_changed={result['conf_changed']} reloaded={result['reloaded']}", flush=True)
    return result


def tail_log(log_path: Path, *, state_path=None, conf_path=None,
             sweep_seconds: int = 30, poll_seconds: float = 0.5) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not log_path.exists():
        log_path.touch()
    handle = log_path.open("r", encoding="utf-8", errors="replace")
    inode = os.fstat(handle.fileno()).st_ino
    handle.seek(0, os.SEEK_END)
    last_sweep = 0.0
    print(f"[gate] watching {log_path}", flush=True)
    try:
        while True:
            line = handle.readline()
            if line:
                handle_line(line, state_path=state_path, conf_path=conf_path)
                continue
            now = time.time()
            if now - last_sweep >= sweep_seconds:
                gate_block.sweep(state_path=state_path, conf_path=conf_path)
                last_sweep = now
            time.sleep(poll_seconds)
            try:
                current = log_path.stat().st_ino
            except OSError:
                current = inode
            if current != inode:
                handle.close()
                handle = log_path.open("r", encoding="utf-8", errors="replace")
                inode = os.fstat(handle.fileno()).st_ino
    finally:
        handle.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Ritro storage gate decoy blocker")
    parser.add_argument("--log", default="/var/log/nginx/storage-decoy.log")
    parser.add_argument("--line", default="")
    parser.add_argument("--sweep", action="store_true")
    parser.add_argument("--state", default=gate_block.DEFAULT_STATE_PATH)
    parser.add_argument("--conf", default=gate_block.DEFAULT_CONF_PATH)
    parser.add_argument("--no-reload", action="store_true")
    parser.add_argument("--sweep-seconds", type=int, default=30)
    args = parser.parse_args()
    reload = not args.no_reload
    if args.line:
        handle_line(args.line, state_path=args.state, conf_path=args.conf, reload=reload)
        return 0
    if args.sweep:
        result = gate_block.sweep(state_path=args.state, conf_path=args.conf, reload=reload)
        print(f"[gate] sweep active={result['active']} changed={result['conf_changed']} "
              f"reloaded={result['reloaded']}", flush=True)
        return 0
    try:
        tail_log(Path(args.log), state_path=args.state, conf_path=args.conf,
                 sweep_seconds=args.sweep_seconds)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
