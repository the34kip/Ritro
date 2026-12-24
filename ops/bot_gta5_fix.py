#!/usr/bin/env python3
"""«/rit Gta 5» fix: GTA V posts must be found from library and live channel search.

Root causes:
1. search_terms() only sent «gta 5» and «grand theft auto 5» to t.me search; posts write
   «GTA V», so they were never fetched. It now also sends the roman/digit twin and the
   short form of the canonical expansion (gta 5 ↔ gta v).
2. The number guard compared every digit in a post title (sizes like «23 MB», mod versions
   like «1.65», «part 1»), so GTA V posts with a file size/version scored 0. It now only
   compares the game's installment digits (version_digits).
3. Document posts keep the file name only in the document block; the game name in
   «GTA-V-ArchaZernevis.zip» was invisible to the matcher. parse_posts now puts the file
   name into the post text, and the game hint drops file names, sizes and mod versions.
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


OLD_DIGITS_IN = '''fn digits_in(text: &str) -> String {
    let mut digits: Vec<char> = text.chars().filter(|c| c.is_ascii_digit()).collect();
    digits.sort();
    digits.dedup();
    digits.into_iter().collect()
}
'''

NEW_DIGITS_IN = '''/// Installment digits that name the game (GTA 5 → "5"), ignoring numbers that are
/// file sizes, mod versions or part numbers in post titles (23 MB, 1.65, part 1).
pub fn version_digits(text: &str) -> String {
    let canon = canonical_text(&normalize(text));
    let tokens: Vec<&str> = canon.split_whitespace().collect();
    let mut digits: Vec<char> = Vec::new();
    for (index, token) in tokens.iter().enumerate() {
        if token.is_empty() || token.chars().count() > 2 {
            continue;
        }
        if !token.chars().all(|c| c.is_ascii_digit()) {
            continue;
        }
        let prev = if index > 0 { tokens[index - 1] } else { "" };
        if matches!(prev, "part" | "پارت" | "قسمت" | "ورژن") {
            continue;
        }
        let next = if index + 1 < tokens.len() { tokens[index + 1] } else { "" };
        if matches!(
            next,
            "mb" | "gb" | "kb" | "مگ" | "گیگ" | "مگابایت" | "گیگابایت" | "بایت"
        ) {
            continue;
        }
        digits.extend(token.chars());
    }
    digits.sort();
    digits.dedup();
    digits.into_iter().collect()
}

/// The other numeral spelling: "gta 5" → "gta v" and "gta v" → "gta 5".
pub fn numeral_variants(text: &str) -> Vec<String> {
    let tokens: Vec<&str> = text.split_whitespace().collect();
    let mut to_roman: Vec<String> = Vec::with_capacity(tokens.len());
    let mut to_digit: Vec<String> = Vec::with_capacity(tokens.len());
    let mut roman_changed = false;
    let mut digit_changed = false;
    for token in tokens.iter().copied() {
        match digit_as_roman(token) {
            Some(roman) => {
                to_roman.push(roman.to_string());
                to_digit.push(token.to_string());
                roman_changed = true;
            }
            None => match roman_number(token) {
                Some(digit) => {
                    to_digit.push(digit.to_string());
                    to_roman.push(token.to_string());
                    digit_changed = true;
                }
                None => {
                    to_roman.push(token.to_string());
                    to_digit.push(token.to_string());
                }
            },
        }
    }
    let mut out: Vec<String> = Vec::new();
    if roman_changed {
        out.push(to_roman.join(" "));
    }
    if digit_changed {
        out.push(to_digit.join(" "));
    }
    out
}

fn digit_as_roman(token: &str) -> Option<&'static str> {
    match token {
        "1" => Some("i"),
        "2" => Some("ii"),
        "3" => Some("iii"),
        "4" => Some("iv"),
        "5" => Some("v"),
        "6" => Some("vi"),
        "7" => Some("vii"),
        "8" => Some("viii"),
        "9" => Some("ix"),
        _ => None,
    }
}

const SHORT_CANONICAL: [(&str, &str); 1] = [("grand theft auto", "gta")];

/// The short way a canonical expansion is written on channels: «grand theft auto 5» → «gta 5».
pub fn short_form(text: &str) -> String {
    let mut out = text.to_string();
    for (long, short) in SHORT_CANONICAL.iter() {
        out = out.replace(long, short);
    }
    out
}
'''

TEXT = [
    ("digits", OLD_DIGITS_IN, NEW_DIGITS_IN),
    (
        "pair-digits",
        "    let digits_a = digits_in(&flat_a);\n    let digits_b = digits_in(&flat_b);\n",
        "    let digits_a = version_digits(a);\n    let digits_b = version_digits(b);\n",
    ),
    (
        "uncached-digits",
        "    let query_digits = digits_in(&canonical_query);\n    let candidate_digits = digits_in(&canonical_candidate);\n",
        "    let query_digits = version_digits(&canonical_query);\n    let candidate_digits = version_digits(&canonical_candidate);\n",
    ),
]

OLD_DIGITS_OF = '''fn digits_of(text: &str) -> String {
    let canon = crate::text::canonical_text(&normalize(text));
    let mut digits: Vec<char> = canon.chars().filter(|c| c.is_ascii_digit()).collect();
    digits.sort();
    digits.dedup();
    digits.into_iter().collect()
}
'''

NEW_DIGITS_OF = '''fn digits_of(text: &str) -> String {
    crate::text::version_digits(text)
}
'''

OLD_PARSE_TEXT = '''        let mut text = message_text(block);
        if text.is_empty() {
            continue;
        }
'''

NEW_PARSE_TEXT = '''        let mut text = message_text(block);
        let file_name = document_title(block);
        if !file_name.is_empty() && !text.contains(&file_name) {
            text = if text.is_empty() {
                file_name
            } else {
                format!("{}\\n{}", file_name, text)
            };
        }
        if text.is_empty() {
            continue;
        }
'''

OLD_PHOTO_BLOCK = '''pub fn photo_url(block: &str) -> String {
'''

NEW_DOC_FN = '''/// File name of the attached document in a channel preview post.
pub fn document_title(block: &str) -> String {
    let inner = div_inner(block, "tgme_widget_message_document_title");
    strip_tags(&inner).trim().to_string()
}

'''

OLD_SEARCH_TERMS = '''    push(base.clone());
    let canonical = canonical_text(&base);
    push(canonical.clone());
    let core = crate::text::core_text(&canonical);
    push(core);
    terms.truncate(3);
    terms
}
'''

NEW_SEARCH_TERMS = '''    push(base.clone());
    for variant in crate::text::numeral_variants(&base) {
        push(variant);
    }
    let canonical = canonical_text(&base);
    push(canonical.clone());
    let short = crate::text::short_form(&canonical);
    push(short.clone());
    for variant in crate::text::numeral_variants(&short) {
        push(variant);
    }
    let core = crate::text::core_text(&canonical);
    push(core);
    terms.truncate(5);
    terms
}
'''

OLD_GAME_HINT = '''fn game_hint(text: &str) -> String {
    let first = text.split('\\n').map(|l| l.trim()).find(|l| !l.is_empty()).unwrap_or("");
    let g = extract_game(first);
    let value = if g.is_empty() { first.to_string() } else { g };
    clip_first(value.trim_matches(|c: char| " -–—:،,.•🎮⁺₊⊰⊱".contains(c)), 70)
}
'''

NEW_GAME_HINT = '''fn re_title_size() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)\\d+(?:[.,]\\d+)?\\s*(?:گیگابایت|مگابایت|گیگ|مگ|gb|mb|kb)").unwrap())
}
fn re_title_part() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)\\bpart[\\s._-]*\\d+\\b").unwrap())
}
fn re_title_ext() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)\\.(?:zip|rar|7z|exe|apk|iso)").unwrap())
}
fn re_title_decimal() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"\\d+\\.\\d+").unwrap())
}

/// First line of a post with file names, sizes and mod version numbers taken out.
pub fn strip_title_noise(text: &str) -> String {
    let mut s = re_title_size().replace_all(text, " ").into_owned();
    s = re_title_part().replace_all(&s, " ").into_owned();
    s = re_title_ext().replace_all(&s, " ").into_owned();
    s = re_title_decimal().replace_all(&s, " ").into_owned();
    s.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn game_hint(text: &str) -> String {
    let first = text.split('\\n').map(|l| l.trim()).find(|l| !l.is_empty()).unwrap_or("");
    let cleaned = strip_title_noise(first);
    let g = extract_game(&cleaned);
    let value = if g.is_empty() { cleaned } else { g };
    let core = crate::text::core_text(&value);
    let value = if core.is_empty() { value } else { core };
    clip_first(value.trim_matches(|c: char| " -–—:،,.•🎮⁺₊⊰⊱".contains(c)), 70)
}
'''

OLD_TERMS_TEST = '''    #[test]
    fn search_terms_include_persian_alias_expansion() {
        let terms = search_terms("هالونایت");
        assert!(terms.iter().any(|t| t.contains("hollow knight")));
    }
'''

NEW_TERMS_TEST = '''    #[test]
    fn search_terms_include_persian_alias_expansion() {
        let terms = search_terms("هالونایت");
        assert!(terms.iter().any(|t| t.contains("hollow knight")));
    }

    #[test]
    fn search_terms_cover_roman_digit_and_short_forms() {
        let terms = search_terms("Gta 5");
        assert!(terms.iter().any(|t| t == "gta 5"));
        assert!(terms.iter().any(|t| t == "gta v"));
        assert!(terms.iter().any(|t| t == "grand theft auto 5"));
        let terms = search_terms("GTA VI");
        assert!(terms.iter().any(|t| t == "gta 6"));
        assert!(terms.iter().any(|t| t == "gta vi"));
        let terms = search_terms("جی تی ای ۵");
        assert!(terms.iter().any(|t| t == "gta 5"));
        assert!(terms.iter().any(|t| t == "gta v"));
    }

    const GTA_FILE_PAGE: &str = r#"
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="Archatech_farsisaz/301">
<div class="tgme_widget_message_document_wrapper"><div class="tgme_widget_message_document_title">GTA-V-ArchaZernevis.zip</div><div class="tgme_widget_message_document_extra">3.1 MB</div></div>
<div class="tgme_widget_message_text js-message_text">🎮 فایل ۲ 📦 فارسی‌ساز: — 🛠 سازنده: ArchaZernevis 💾 حجم: 3.1 MB | فرمت: zip 🔑 رمز: archatech</div>
</div></div>
"#;

    #[test]
    fn gta_5_query_finds_gta_v_from_file_name_and_skips_other_parts() {
        let posts = parse_posts(GTA_FILE_PAGE, "Archatech_farsisaz");
        assert_eq!(posts.len(), 1);
        assert!(posts[0].text.starts_with("GTA-V-ArchaZernevis.zip"));
        let hits = score_posts("Gta 5", "Archatech_farsisaz", &posts, 5);
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].url, "https://t.me/Archatech_farsisaz/301");
        assert!(hits[0].game.to_lowercase().starts_with("gta v"));
        assert!(!title_matches("Gta 5", "GTA-IV-Sub-ArchaZernevis.zip 15.4 MB", "gta iv"));
        assert!(!title_matches("Gta 5", "Poormaz-GTA6-Farsi.zip 22.2 MB", "gta 6"));
        assert!(title_matches("Gta 5", "GTA V 1.65.zip 23 MB", "gta v"));
    }
'''

ARCHIVE = [
    ("digits-of", OLD_DIGITS_OF, NEW_DIGITS_OF),
    ("parse-doc-name", OLD_PARSE_TEXT, NEW_PARSE_TEXT),
    ("photo-anchor", OLD_PHOTO_BLOCK, NEW_DOC_FN + OLD_PHOTO_BLOCK),
    ("search-terms", OLD_SEARCH_TERMS, NEW_SEARCH_TERMS),
    ("game-hint", OLD_GAME_HINT, NEW_GAME_HINT),
    ("terms-test", OLD_TERMS_TEST, NEW_TERMS_TEST),
]

OLD_BOT_TEST_ANCHOR = '''    #[test]
    fn live_hit_is_one_text_line_with_link_size_and_version() {
'''

NEW_BOT_TESTS = '''    #[test]
    fn gta_5_query_matches_gta_v() {
        assert_eq!(
            parse_command("/rit@Ritro_peak_bot Gta 5"),
            ("rit".to_string(), "Gta 5".to_string())
        );
        assert_eq!(query_game("Gta 5"), "gta 5");
        assert_eq!(query_game("فارسی ساز Gta 5 رو داری؟"), "gta 5");
        use crate::text::{canonical_text, similarity, version_digits};
        assert_eq!(version_digits("Gta 5"), "5");
        assert_eq!(version_digits("GTA V 1.65.zip 23 MB"), "5");
        assert_eq!(version_digits("GTA-IV-Sub-ArchaZernevis.zip 15.4 MB"), "4");
        assert_eq!(canonical_text("Gta 5"), canonical_text("GTA V"));
        assert!(similarity("Gta 5", "GTA V") >= 0.9);
        assert!(similarity("Gta 5", "GTA V 1.65.zip 23 MB") >= 0.9);
    }

    #[test]
    fn search_gta_5_finds_gta_v_listing_not_gta_iv() {
        let path = std::env::temp_dir().join(format!("ritro_bot_gta5_{}.json", std::process::id()));
        let data = json!({"items": [
            {"id": 7, "title": "فارسی ساز GTA V", "game": "GTA V", "post_url": "https://t.me/bazi_pars/10", "source": "بازی پارس", "has_link": true, "is_release": true},
            {"id": 8, "title": "زیرنویس فارسی Grand Theft Auto IV", "game": "grand theft auto iv", "post_url": "https://t.me/other/1", "source": "دیگر", "has_link": true, "is_release": true}
        ]});
        std::fs::write(&path, data.to_string()).unwrap();
        let app = App::new(test_config(&path));
        let hits = app.search_hits("Gta 5", 5);
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].id, 7);
        let _ = std::fs::remove_file(&path);
    }

'''

BOT = [
    ("gta5-tests", OLD_BOT_TEST_ANCHOR, NEW_BOT_TESTS + OLD_BOT_TEST_ANCHOR),
]

TARGETS = {
    "Bot/src/text.rs": TEXT,
    "Bot/src/archive.rs": ARCHIVE,
    "Bot/src/bot.rs": BOT,
}


def main() -> int:
    for rel, patches in TARGETS.items():
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        for label, old, new in patches:
            text = sub(text, old, new, label)
        path.write_text(text, encoding="utf-8")
        print("patched %s (%d edits)" % (rel, len(patches)))
    print("gta5 fix applied")
    return 0


if __name__ == "__main__":
    sys.exit(main())
