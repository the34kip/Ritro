#!/usr/bin/env python3
"""Three matching fixes from the failing tests.

1. canonical_text lowercases its input, so «GTA VI» and «gta 6» land on the same form.
2. version_from_text allows a short label between «نسخه» and the number.
3. title_matches requires the query's number to appear in the title (GTA 5 vs GTA IV).
"""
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
        "canonical-lowercase",
        "pub fn canonical_text(value: &str) -> String {\n    let chars: Vec<char> = value.chars().collect();",
        "pub fn canonical_text(value: &str) -> String {\n    let lowered = value.to_lowercase();\n    let value: &str = lowered.as_str();\n    let chars: Vec<char> = value.chars().collect();",
    ),
]

OLD_VERSION = r'''    R.get_or_init(|| Regex::new(r"(?i)(?:نسخه|version|ver\.?|v)\s*[:：]?\s*(\d+(?:\.\d+){1,3})").unwrap())'''

NEW_VERSION = r'''    R.get_or_init(|| Regex::new(r"(?i)(?:نسخه|version|ver\.?|v)[^\d\n]{0,16}(\d+(?:\.\d+){1,3})").unwrap())'''

OLD_TITLE = '''pub fn title_matches(needle: &str, title: &str, game: &str) -> bool {
    let hay = normalize(&format!("{} {}", title, game));
    let tokens: Vec<&str> = needle
        .split_whitespace()
        .filter(|w| w.chars().count() >= 2)
        .collect();
    if tokens.is_empty() {
        return true;
    }
    let hits = tokens.iter().filter(|t| hay.contains(**t)).count();
    if tokens.len() == 1 {
        return hits == 1 || similarity(needle, &hay) >= 0.75;
    }
    hits * 2 >= tokens.len()
}'''

NEW_TITLE = '''/// اعداد جستجو و عنوان باید یکی باشند؛ GTA 5 با پست GTA IV جور نیست.
fn digits_of(text: &str) -> String {
    let canon = crate::text::canonical_text(&normalize(text));
    let mut digits: Vec<char> = canon.chars().filter(|c| c.is_ascii_digit()).collect();
    digits.sort();
    digits.dedup();
    digits.into_iter().collect()
}

pub fn title_matches(needle: &str, title: &str, game: &str) -> bool {
    let hay = normalize(&format!("{} {}", title, game));
    let query_digits = digits_of(needle);
    if !query_digits.is_empty() && query_digits != digits_of(&hay) {
        return false;
    }
    let tokens: Vec<&str> = needle
        .split_whitespace()
        .filter(|w| w.chars().count() >= 2)
        .collect();
    if tokens.is_empty() {
        return true;
    }
    let hits = tokens.iter().filter(|t| hay.contains(**t)).count();
    if tokens.len() == 1 {
        return hits == 1 || similarity(needle, &hay) >= 0.75;
    }
    hits * 2 >= tokens.len()
}'''

ARCHIVE = [
    ("version-gap", OLD_VERSION, NEW_VERSION),
    ("title-digits", OLD_TITLE, NEW_TITLE),
]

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
    print("alias fixes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
