#!/usr/bin/env python3
"""Call the persisted-offset helpers through App (they live in its impl block)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EDITS = [
    (
        "    let mut offset: i64 = load_offset(&app.cfg);",
        "    let mut offset: i64 = App::load_offset(&app.cfg);",
    ),
    (
        "            save_offset(&app.cfg, offset);",
        "            App::save_offset(&app.cfg, offset);",
    ),
]


def main() -> int:
    path = ROOT / "Bot/src/bot.rs"
    text = path.read_text(encoding="utf-8")
    for old, new in EDITS:
        if text.count(old) != 1:
            raise SystemExit("offset fix: expected 1 match, found %d for %r" % (text.count(old), old[:40]))
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print("offset helpers qualified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
