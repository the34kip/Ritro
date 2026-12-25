"""Second half of the 2026-12-25 bot title match fix: a game whose words are written joined
in a channel file name (HollowKnight-Farsi.rar) still counts as a whole-title match, while
a query token never matches a fragment of a longer hay word (ori vs victoria/origins).
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "Bot" / "src"


def patch(path: Path, edits: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in edits:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{path.name}: expected 1 match, found {count} for:\n{old[:120]}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print(f"patched {path.relative_to(ROOT)}")


ARCHIVE_EDITS = [
    (
        '''    let hits = tokens.iter().filter(|t| hay_words.contains(t.as_str())).count();
    if tokens.len() == 1 {
        return hits == 1 || similarity(needle, &hay) >= 0.75;
    }
    hits * 2 >= tokens.len()''',
        '''    let hits = tokens.iter().filter(|t| hay_words.contains(t.as_str())).count();
    let compact_needle = crate::text::compact(&crate::text::canonical_text(needle));
    if !compact_needle.is_empty() && hay_words.contains(compact_needle.as_str()) {
        return true;
    }
    if tokens.len() == 1 {
        return hits == 1 || similarity(needle, &hay) >= 0.75;
    }
    hits * 2 >= tokens.len()''',
    ),
]

BOT_EDITS = [
    (
        '''            let token_hits = tokens.iter().filter(|w| hay_words.contains(w.as_str())).count();
            let token_ok = tokens.is_empty() || token_hits * 2 >= tokens.len();
            if !token_ok { continue; }''',
        '''            let token_hits = tokens.iter().filter(|w| hay_words.contains(w.as_str())).count();
            let compact_needle = crate::text::compact(&canonical_needle);
            let phrase_hit = !compact_needle.is_empty() && hay_words.contains(compact_needle.as_str());
            let token_ok = tokens.is_empty() || phrase_hit || token_hits * 2 >= tokens.len();
            if !token_ok { continue; }''',
    ),
]


def main() -> int:
    patch(SRC / "archive.rs", ARCHIVE_EDITS)
    patch(SRC / "bot.rs", BOT_EDITS)
    print("bot title match fix2 applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
