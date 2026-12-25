#!/usr/bin/env python3
"""Bot search fix (owner 2026-12-25 13:45): /rit "Ori and the Blind Forest" must not
answer Victoria 3 / Assassins Creed Origins / Factorio / Forest. Keeps and/of/the in the
game title, matches whole title words only, and drops substring/containment shortcuts
that turned "ori" into victoria/origins/factorio and "forest" into a full-title match.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOT = ROOT / "Bot" / "src"


def patch(path: Path, edits: list[tuple[str, str]]) -> None:
    text = path.read_text(encoding="utf-8")
    for old, new in edits:
        count = text.count(old)
        if count != 1:
            raise SystemExit(f"{path.name}: expected 1 match, found {count} for:\n{old[:120]}")
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print(f"patched {path.relative_to(ROOT)}")


TEXT_EDITS = [
    (
        '''const EDITION_NOISE: [&str; 57] = [
    "anniversary", "bundle", "codex", "collection", "complete", "coop", "crack", "cut",
    "definitive", "deluxe", "digital", "director", "directors", "dlc", "dodi", "edition",
    "editions", "elamigos", "enhanced", "fa", "farsi", "fitgirl", "game", "gold", "goty",
    "localisation", "localization", "multiplayer", "of", "online", "ost", "patch", "pc",
    "persian", "persianization", "plaza", "reloaded", "remade", "remake", "remaster",
    "remastered", "repack", "soundtrack", "special", "standard", "steam", "subtitle",
    "subtitles", "the", "trainer", "ultimate", "update", "ver", "version", "windows", "year",
    "آخرین",
];''',
        '''const EDITION_NOISE: [&str; 55] = [
    "anniversary", "bundle", "codex", "collection", "complete", "coop", "crack", "cut",
    "definitive", "deluxe", "digital", "director", "directors", "dlc", "dodi", "edition",
    "editions", "elamigos", "enhanced", "fa", "farsi", "fitgirl", "game", "gold", "goty",
    "localisation", "localization", "multiplayer", "online", "ost", "patch", "pc",
    "persian", "persianization", "plaza", "reloaded", "remade", "remake", "remaster",
    "remastered", "repack", "soundtrack", "special", "standard", "steam", "subtitle",
    "subtitles", "trainer", "ultimate", "update", "ver", "version", "windows", "year",
    "آخرین",
];''',
    ),
    (
        '''fn token_match(query_token: &str, candidate_token: &str) -> f64 {
    if query_token == candidate_token {
        return 1.0;
    }
    if query_token.chars().count() < 3 || candidate_token.chars().count() < 3 {
        if query_token.chars().count() >= 2
            && candidate_token.chars().count() >= 2
            && (candidate_token.starts_with(query_token) || query_token.starts_with(candidate_token))
        {
            return 0.7;
        }
        return 0.0;
    }
    if candidate_token.contains(query_token) || query_token.contains(candidate_token) {
        return 0.82;
    }
    let ratio = seq_ratio(query_token, candidate_token);
    if ratio >= 0.8 {
        0.75 * ratio
    } else {
        0.0
    }
}''',
        '''fn token_match(query_token: &str, candidate_token: &str) -> f64 {
    if query_token == candidate_token {
        return 1.0;
    }
    let q_len = query_token.chars().count();
    let c_len = candidate_token.chars().count();
    let shorter = q_len.min(c_len);
    if q_len < 3 || c_len < 3 {
        if q_len >= 2
            && c_len >= 2
            && (candidate_token.starts_with(query_token) || query_token.starts_with(candidate_token))
        {
            return 0.7;
        }
        return 0.0;
    }
    // A token matches another only when it is a real prefix of a clearly longer word;
    // short tokens like "ori" stay whole-word only ("ori" must not land on victoria/origins/factorio).
    if shorter >= 4
        && (candidate_token.starts_with(query_token) || query_token.starts_with(candidate_token))
    {
        return 0.82;
    }
    if shorter >= 5
        && (candidate_token.contains(query_token) || query_token.contains(candidate_token))
    {
        return 0.75;
    }
    let ratio = seq_ratio(query_token, candidate_token);
    if ratio >= 0.8 {
        0.75 * ratio
    } else {
        0.0
    }
}''',
    ),
    (
        '''    if flat_a.chars().count() >= 2 && flat_b.contains(&flat_a) {
        return 0.94;
    }
    if flat_b.chars().count() >= 2 && flat_a.contains(&flat_b) {
        return 0.9;
    }
    let tokens_a: Vec<&str> = a.split_whitespace().collect();''',
        '''    // No raw substring shortcut here: a fragment inside the query ("Forest" inside
    // "Ori and the Blind Forest") is not a match. Tokens and coverage decide below.
    let tokens_a: Vec<&str> = a.split_whitespace().collect();''',
    ),
]

ARCHIVE_EDITS = [
    (
        '''    let hay_canon = crate::text::canonical_text(&hay);
    let tokens: Vec<String> = crate::text::canonical_text(needle)
        .split_whitespace()
        .filter(|w| w.chars().count() >= 2)
        .map(|w| w.to_string())
        .collect();
    if tokens.is_empty() {
        return true;
    }
    let hits = tokens.iter().filter(|t| hay_canon.contains(t.as_str())).count();
    if tokens.len() == 1 {
        return hits == 1 || similarity(needle, &hay) >= 0.75;
    }
    hits * 2 >= tokens.len()''',
        '''    let hay_canon = crate::text::canonical_text(&hay);
    let hay_words: HashSet<&str> = hay_canon.split_whitespace().collect();
    let tokens: Vec<String> = crate::text::canonical_text(needle)
        .split_whitespace()
        .filter(|w| w.chars().count() >= 2)
        .map(|w| w.to_string())
        .collect();
    if tokens.is_empty() {
        return true;
    }
    let hits = tokens.iter().filter(|t| hay_words.contains(t.as_str())).count();
    if tokens.len() == 1 {
        return hits == 1 || similarity(needle, &hay) >= 0.75;
    }
    hits * 2 >= tokens.len()''',
    ),
    (
        '''    #[test]
    fn live_search_skips_edits_and_keeps_download_post() {''',
        '''    #[test]
    fn ori_query_is_not_matched_by_other_titles() {
        assert!(!title_matches("Ori and the Blind Forest", "فارسی ساز Forest", "Forest"));
        assert!(!title_matches("Ori", "فارسی ساز Victoria 3", "Victoria 3"));
        assert!(!title_matches("Ori", "فارسی ساز Assassins Creed Origins", "Assassins Creed Origins"));
        assert!(!title_matches("Ori", "فارسی ساز Factorio", "Factorio"));
        assert!(title_matches("Ori and the Blind Forest", "فارسی ساز Ori and the Blind Forest", "Ori and the Blind Forest"));
        assert!(title_matches("Ori", "فارسی ساز Ori and the Blind Forest", "Ori and the Blind Forest"));
    }

    #[test]
    fn live_search_skips_edits_and_keeps_download_post() {''',
    ),
]

BOT_EDITS = [
    (
        "use std::collections::HashMap;",
        "use std::collections::{HashMap, HashSet};",
    ),
    (
        '''        let needle = normalize(q);
        if needle.is_empty() || !has_query_letters(q) { return Vec::new(); }
        let tokens: Vec<&str> = needle.split_whitespace().filter(|w| w.chars().count() >= 2).collect();''',
        '''        let needle = normalize(q);
        if needle.is_empty() || !has_query_letters(q) { return Vec::new(); }
        let canonical_needle = crate::text::canonical_text(&needle);
        let tokens: Vec<String> = canonical_needle
            .split_whitespace()
            .filter(|w| w.chars().count() >= 2)
            .map(|w| w.to_string())
            .collect();''',
    ),
    (
        '''            let hay = normalize(&format!("{} {}", game, title));
            let token_ok = tokens.is_empty() || tokens.iter().any(|w| hay.contains(w));
            if !token_ok && score < 0.8 { continue; }''',
        '''            let hay_canon = crate::text::canonical_text(&normalize(&format!("{} {}", game, title)));
            let hay_words: HashSet<&str> = hay_canon.split_whitespace().collect();
            let token_hits = tokens.iter().filter(|w| hay_words.contains(w.as_str())).count();
            let token_ok = tokens.is_empty() || token_hits * 2 >= tokens.len();
            if !token_ok { continue; }''',
    ),
    (
        '''    #[test]
    fn query_game_drops_sale_word() {''',
        '''    #[test]
    fn ori_query_keeps_full_title_and_rejects_partial_matches() {
        assert_eq!(
            crate::text::core_text("ori and the blind forest"),
            "ori and the blind forest"
        );
        assert!(crate::text::match_forms("Ori and the Blind Forest")
            .iter()
            .any(|f| f == "ori and the blind forest"));
        assert!(similarity("Ori and the Blind Forest", "Ori and the Blind Forest") >= 0.99);
        assert!(similarity("Ori", "Ori and the Blind Forest") >= 0.8);
        assert!(similarity("Ori and the Blind Forest", "Forest") < crate::text::MATCH_THRESHOLD);
        assert!(similarity("Ori", "Victoria 3") < crate::text::MATCH_THRESHOLD);
        assert!(similarity("Ori", "Assassins Creed Origins") < crate::text::MATCH_THRESHOLD);
        assert!(similarity("Ori", "Factorio") < crate::text::MATCH_THRESHOLD);
        let path = std::env::temp_dir().join(format!("ritro_bot_ori_{}.json", std::process::id()));
        let data = json!({"items": [
            {"id": 1, "title": "فارسی‌ساز Victoria 3", "game": "Victoria 3", "post_url": "https://t.me/Archatech_farsisaz/10", "source": "ارچاتک", "has_link": true, "is_release": true},
            {"id": 2, "title": "فارسی‌ساز Assassins Creed Origins", "game": "Assassins Creed Origins", "post_url": "https://t.me/Archatech_farsisaz/81", "source": "ارچاتک", "has_link": true, "is_release": true},
            {"id": 3, "title": "فارسی‌ساز Factorio", "game": "Factorio", "post_url": "https://t.me/ParsiQuest/1", "source": "پارسی کوئست", "has_link": true, "is_release": true},
            {"id": 4, "title": "فارسی‌ساز Forest", "game": "Forest", "post_url": "https://t.me/Archatech_farsisaz/71", "source": "ارچاتک", "has_link": true, "is_release": true}
        ]});
        std::fs::write(&path, data.to_string()).unwrap();
        let app = App::new(test_config(&path));
        let hits = app.search_hits("Ori and the Blind Forest", 5);
        assert!(hits.is_empty(), "partial matches must not answer Ori: {:?}", hits.iter().map(|h| h.title.clone()).collect::<Vec<_>>());
        let hits_short = app.search_hits("Ori", 5);
        assert!(hits_short.is_empty());
        let data2 = json!({"items": [
            {"id": 5, "title": "فارسی‌ساز Ori and the Blind Forest", "game": "Ori and the Blind Forest", "post_url": "https://t.me/SomeChan/5", "source": "کانال", "has_link": true, "is_release": true}
        ]});
        std::fs::write(&path, data2.to_string()).unwrap();
        let app2 = App::new(test_config(&path));
        let hits2 = app2.search_hits("Ori and the Blind Forest", 5);
        assert_eq!(hits2.len(), 1);
        assert_eq!(hits2[0].game, "Ori and the Blind Forest");
        let hits3 = app2.search_hits("Ori", 5);
        assert_eq!(hits3.len(), 1);
        let _ = std::fs::remove_file(&path);
    }

    #[test]
    fn query_game_drops_sale_word() {''',
    ),
]


def main() -> int:
    patch(BOT / "text.rs", TEXT_EDITS)
    patch(BOT / "archive.rs", ARCHIVE_EDITS)
    patch(BOT / "bot.rs", BOT_EDITS)
    print("bot title match patch applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
