#!/usr/bin/env python3
"""Relevance fix for the Ritro فارسی‌ساز bot (owner 23:15).

1. Live channel results must be real فارسی‌ساز download posts: news/analysis
   posts (تفاوت، تاثیر، بررسی، DLSS، مقایسه…) are dropped, the title itself must
   match the query (not a mention somewhere in the body), and downloads rank
   above plain mentions. No match -> "چیزی پیدا نشد" instead of news.
2. Telegram update offset is persisted, so a restarted run doesn't answer the
   same message again.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sub(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if label.startswith("all:"):
        if count < 1:
            raise SystemExit("patch %s: no match" % label)
        return text.replace(old, new)
    if count != 1:
        raise SystemExit("patch %s: expected 1 match, found %d" % (label, count))
    return text.replace(old, new)


AR = []

# ------------------------------------------------ news / download classification
AR.append((
    "noise-helpers",
    """fn re_size() -> &'static Regex {""",
    """fn re_news_hard() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)تفاوت|تأثیر|تاثیر|بررسی|دلیل|اخبار|خبرگزاری|تریلر|تیزر|مقایسه|بهترین|بدترین|بنچمارک|benchmark|dlss|fsr|ray\\s*tracing|ری\\s*تریسینگ|گیم\\s*پلی|گیم‌پلی|تغییرات").unwrap())
}
fn re_news_soft() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)حجم|تبدیل|نظرسنجی").unwrap())
}
fn re_download() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)دانلود|فایل|لینک|نسخه|\\.(?:rar|zip|7z|part\\d)|پیوست|دریافت").unwrap())
}

/// پست خبری یا تحلیلی (تفاوت، بررسی، DLSS…) فارسی‌ساز قابل دانلود نیست.
pub fn is_noise_post(title: &str, full: &str, has_file: bool) -> bool {
    if re_news_hard().is_match(title) || re_news_hard().is_match(full) {
        return true;
    }
    if has_file || re_download().is_match(full) {
        return false;
    }
    re_news_soft().is_match(full) || re_news_soft().is_match(title)
}

/// عنوان پست باید خودِ بازی را صدا بزند، نه یک اشاره در وسط متن.
pub fn title_matches(needle: &str, title: &str, game: &str) -> bool {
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
}

fn re_size() -> &'static Regex {""",
))

# ------------------------------------------------------- score only title + game
AR.append((
    "score-title-only",
    """        let game = game_hint(&post.text);
        let candidates = [game.clone(), post.text.clone()];
        let mut score = best_score(&needle, &candidates);
        if !game.is_empty() {
            score = score.max(similarity(&needle, &game));
        }
        if score < MATCH_THRESHOLD { continue; }
        let has_rel = has_localization_marker(&post.text);
        if !has_rel && score < 0.85 { continue; }
        if post.has_file { score += 0.03; }
        if has_rel { score += 0.02; }""",
    """        let title = post
            .text
            .lines()
            .map(|l| l.trim())
            .find(|l| !l.is_empty())
            .unwrap_or("")
            .to_string();
        if is_noise_post(&title, &post.text, post.has_file) {
            continue;
        }
        let game = game_hint(&post.text);
        let candidates = [game.clone(), title.clone()];
        let mut score = best_score(&needle, &candidates);
        if !game.is_empty() {
            score = score.max(similarity(&needle, &game));
        }
        if score < MATCH_THRESHOLD {
            continue;
        }
        if !title_matches(&needle, &title, &game) {
            continue;
        }
        let has_rel = has_localization_marker(&post.text);
        let download = post.has_file || re_download().is_match(&post.text);
        if !has_rel && !download && score < 0.85 {
            continue;
        }
        if download {
            score += 0.12;
        }
        if has_rel {
            score += 0.03;
        }""",
))

# --------------------------------------------------------------------- live tests
AR.append((
    "relevance-tests",
    """    #[test]
    fn size_and_version_read_from_post_text() {""",
    """    const NEWS_PAGE: &str = r#"
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="FarsiSazWorld/900">
<div class="tgme_widget_message_text js-message_text">GTA V؛ تفاوت حجم نسخه‌ها و تاثیر DLSS روی کارت‌های قدیمی</div>
</div></div>
"#;

    const DL_PAGE: &str = r#"
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="FarsiSazWorld/901">
<div class="tgme_widget_message_text js-message_text">فارسی ساز GTA V<br>نسخه 1.2 — حجم 6.5 GB<br>لینک دانلود: https://t.me/FarsiSazWorld/901</div>
</div></div>
"#;

    #[test]
    fn news_posts_are_not_answers() {
        let posts = parse_posts(NEWS_PAGE, "FarsiSazWorld");
        assert_eq!(posts.len(), 1);
        let hits = score_posts("GTA V", "FarsiSazWorld", &posts, 5);
        assert!(hits.is_empty(), "news post must not be a result");
        assert!(is_noise_post("تفاوت حجم نسخه‌ها", "تفاوت حجم نسخه‌ها", false));
        assert!(is_noise_post("بررسی فارسی ساز GTA V", "بررسی کامل", false));
        assert!(!is_noise_post("فارسی ساز GTA V", "نسخه 1.2 فایل", false));
    }

    #[test]
    fn download_post_beats_plain_mention() {
        let posts = parse_posts(DL_PAGE, "FarsiSazWorld");
        assert_eq!(posts.len(), 1);
        let hits = score_posts("gta v", "FarsiSazWorld", &posts, 5);
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].url, "https://t.me/FarsiSazWorld/901");
        assert!(hits[0].size.starts_with("6.5"));
    }

    #[test]
    fn body_mention_is_not_a_title_match() {
        assert!(!title_matches("gta v", "اخبار هفته: راکستار و gta", "اخبار هفته"));
        assert!(title_matches("gta v", "فارسی ساز gta v", "gta v"));
        assert!(title_matches("هالو نایت", "فارسی ساز hollow knight", "hollow knight"));
    }

    #[test]
    fn size_and_version_read_from_post_text() {""",
))

BOT = []

# ------------------------------------------------------------- persisted offset
BOT.append((
    "offset-helpers",
    """    fn counts_path(cfg: &Config) -> std::path::PathBuf {""",
    """    fn offset_path(cfg: &Config) -> std::path::PathBuf {
        cfg.data_dir().join("telegram_offset.json")
    }

    fn load_offset(cfg: &Config) -> i64 {
        offset_from_json(&fs::read_to_string(Self::offset_path(cfg)).unwrap_or_default())
    }

    fn save_offset(cfg: &Config, offset: i64) {
        if offset <= 0 {
            return;
        }
        let dir = cfg.data_dir();
        let _ = fs::create_dir_all(&dir);
        let path = Self::offset_path(cfg);
        if let Ok(text) = serde_json::to_string(&json!({ "offset": offset })) {
            let _ = fs::write(path, text);
        }
    }

    fn counts_path(cfg: &Config) -> std::path::PathBuf {""",
))

BOT.append((
    "offset-load",
    """    let mut offset: i64 = 0;""",
    """    let mut offset: i64 = load_offset(&app.cfg);
    println!("[rit-bot] resuming from update offset {}", offset);""",
))

BOT.append((
    "offset-save",
    """                if rec.retry_after > 0 {
                    let wait = rec.retry_after as u64 + 1;
                    println!("[rit-bot] FloodWait: sleeping {}s", wait);
                    std::thread::sleep(Duration::from_secs(wait));
                }
            }
        }
    }
}""",
    """                if rec.retry_after > 0 {
                    let wait = rec.retry_after as u64 + 1;
                    println!("[rit-bot] FloodWait: sleeping {}s", wait);
                    std::thread::sleep(Duration::from_secs(wait));
                }
            }
            save_offset(&app.cfg, offset);
        }
    }
}""",
))

BOT.append((
    "offset-test",
    """    #[test]
    fn query_game_strips_fillers() {""",
    """    #[test]
    fn offset_roundtrips_through_json() {
        assert_eq!(offset_from_json(""), 0);
        assert_eq!(offset_from_json("not json"), 0);
        assert_eq!(offset_from_json(&json!({"offset": 4242}).to_string()), 4242);
        assert_eq!(offset_from_json(&json!({"offset": "77"}).to_string()), 77);
    }

    #[test]
    fn query_game_strips_fillers() {""",
))

# free function used by the tests and the loop
BOT.append((
    "offset-from-json",
    """pub fn fix_channel_handle(url: &str) -> String {""",
    """/// آخرین offset ذخیره‌شده؛ تا یک ری‌استارت، همان پیام‌ها دوباره جواب نگیرند.
fn offset_from_json(raw: &str) -> i64 {
    let text = raw.trim();
    if text.is_empty() {
        return 0;
    }
    let value: Value = serde_json::from_str(text).unwrap_or(Value::Null);
    match value.get("offset") {
        Some(Value::Number(n)) => n.as_i64().unwrap_or(0),
        Some(Value::String(s)) => s.trim().parse().unwrap_or(0),
        _ => 0,
    }
}

pub fn fix_channel_handle(url: &str) -> String {""",
))

TARGETS = {
    "Bot/src/archive.rs": AR,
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
    print("relevance + offset")
    return 0


if __name__ == "__main__":
    sys.exit(main())
