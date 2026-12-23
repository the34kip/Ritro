#!/usr/bin/env python3
"""canonical_text must normalize its input, and title tokens must be compared canonically."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sub(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise SystemExit("patch %s: expected 1 match, found %d" % (label, count))
    return text.replace(old, new)


TEXT = [
    (
        "canonical-normalize",
        "pub fn canonical_text(value: &str) -> String {\n    let lowered = value.to_lowercase();\n    let value: &str = lowered.as_str();",
        "pub fn canonical_text(value: &str) -> String {\n    let normalized = normalize(value);\n    let value: &str = normalized.as_str();",
    ),
]

OLD_TITLE = '''    let tokens: Vec<&str> = needle
        .split_whitespace()
        .filter(|w| w.chars().count() >= 2)
        .collect();
    if tokens.is_empty() {
        return true;
    }
    let hits = tokens.iter().filter(|t| hay.contains(**t)).count();'''

NEW_TITLE = '''    let hay_canon = crate::text::canonical_text(&hay);
    let tokens: Vec<String> = crate::text::canonical_text(needle)
        .split_whitespace()
        .filter(|w| w.chars().count() >= 2)
        .map(|w| w.to_string())
        .collect();
    if tokens.is_empty() {
        return true;
    }
    let hits = tokens.iter().filter(|t| hay_canon.contains(t.as_str())).count();'''

ARCHIVE = [("title-canonical-tokens", OLD_TITLE, NEW_TITLE)]

TARGETS = {
    "Bot/src/text.rs": TEXT,
    "Bot/src/archive.rs": ARCHIVE,
}


def main() -> int:
    for rel, patches in TARGETS.items():
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        for label, old, new in patches:
            text = sub(text, old, new, label)
        path.write_text(text, encoding="utf-8")
        print("patched %s (%d edits)" % (rel, len(patches)))
    print("canonical fixes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
