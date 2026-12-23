#!/usr/bin/env python3
"""Make the Ritro فارسی‌ساز bot answer with text only.

Owner 23:07: the bot must stop posting images/cards. Every result is one text
line: title, size/version, direct t.me link.

Applies exact patches to Bot/src/bot.rs, Bot/src/telegram.rs, Bot/src/archive.rs.
Labels starting with "all:" replace every match instead of exactly one.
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


BOT = []

# ---------------------------------------------------------------- Hit struct
BOT.append((
    "hit-size-fields",
    """    pub cover: String,
    pub score: f64,
    pub has_file: bool,
}""",
    """    pub cover: String,
    pub size: String,
    pub version: String,
    pub score: f64,
    pub has_file: bool,
}""",
))

# ------------------------------------------------- search_hits: read size/version
BOT.append((
    "search-hits-size-value",
    """            let cover = item_cover(&v);
            let hit = Hit {""",
    """            let cover = item_cover(&v);
            let size = js(v.get("size")).trim().to_string();
            let version = js(v.get("version")).trim().to_string();
            let hit = Hit {""",
))

BOT.append((
    "search-hits-hit-fields",
    """                source,
                cover,
                score: final_score,
                has_file,
            };""",
    """                source,
                cover,
                size,
                version,
                score: final_score,
                has_file,
            };""",
))

# --------------------------------------------------------- hit_from_live fields
BOT.append((
    "hit-from-live-fields",
    """    let cover = if h.photo.trim().is_empty() { FALLBACK_COVER.to_string() } else { h.photo.clone() };
    Hit {
        id: h.id,
        title,
        game,
        link: h.url,
        site_url: String::new(),
        source,
        cover,
        score: 0.8,
        has_file: false,
    }
}""",
    """    let cover = if h.photo.trim().is_empty() { FALLBACK_COVER.to_string() } else { h.photo.clone() };
    Hit {
        id: h.id,
        title,
        game,
        link: h.url,
        site_url: String::new(),
        source,
        cover,
        size: h.size.trim().to_string(),
        version: h.version.trim().to_string(),
        score: 0.8,
        has_file: false,
    }
}""",
))

# ------------------------------------------------------------- drop hit_caption
BOT.append((
    "drop-hit-caption",
    """fn hit_caption(h: &Hit) -> String {
    let title = clip_first(h.title.trim(), 90);
    let source = if h.source.trim().is_empty() { "کانال تلگرام".to_string() } else { h.source.trim().to_string() };
    let link = hit_link(h);
    let mut cap = title;
    if !source.is_empty() {
        cap.push_str(&format!("\\nاز {}", source));
    }
    if !link.is_empty() {
        cap.push_str(&format!("\\n{}", link));
    }
    cap
}

""",
    "",
))

# --------------------------------------------------------------- drop send_cards
BOT.append((
    "drop-send-cards",
    """fn send_cards(api: &Api, chat: &str, hits: &[Hit], mid: Option<i64>) -> bool {
    if hits.is_empty() {
        return false;
    }
    let cards: Vec<(String, String)> = hits
        .iter()
        .map(|h| {
            let cover = if h.cover.trim().is_empty() { FALLBACK_COVER.to_string() } else { h.cover.clone() };
            (cover, hit_caption(h))
        })
        .collect();
    if cards.len() == 1 {
        let (photo, cap) = &cards[0];
        let o = api.send_photo(chat, photo, cap, mid);
        if o.ok {
            return true;
        }
        if photo != FALLBACK_COVER {
            let o2 = api.send_photo(chat, FALLBACK_COVER, cap, mid);
            if o2.ok {
                return true;
            }
        }
        return false;
    }
    let o = api.send_media_group(chat, &cards, mid);
    if o.ok {
        return true;
    }
    let mut any = false;
    for (photo, cap) in cards.iter() {
        let mut r = api.send_photo(chat, photo, cap, None);
        if !r.ok && photo != FALLBACK_COVER {
            r = api.send_photo(chat, FALLBACK_COVER, cap, None);
        }
        if r.ok {
            any = true;
        }
        if r.retry_after > 0 {
            std::thread::sleep(Duration::from_secs(r.retry_after as u64 + 1));
        }
    }
    any
}

""",
    "",
))

# ------------------------------------------------------------- format_reply new
BOT.append((
    "format-reply-text-only",
    """fn format_reply(app: &App, hits: &[Hit]) -> String {
    let mut lines = vec!["[بات فارسی ساز یاب](https://ritrohub.ir/bot)".to_string(), String::new()];
    if hits.is_empty() {
        lines.push("چیزی پیدا نشد.\\nاسم بازی رو انگلیسی یا کامل‌تر بنویس؛ مثلاً /rit Red Dead Redemption 2".into());
    } else {
        lines.push("چند تا جا پیدا کردم ببین کدوم به کارت میاد:".into());
        let mut order: Vec<String> = Vec::new();
        let mut groups: HashMap<String, Vec<&Hit>> = HashMap::new();
        for hit in hits {
            let key = if hit.source.trim().is_empty() { "کانال تلگرام".to_string() } else { hit.source.trim().to_string() };
            if !groups.contains_key(&key) {
                order.push(key.clone());
                groups.insert(key.clone(), Vec::new());
            }
            if let Some(list) = groups.get_mut(&key) {
                list.push(hit);
            }
        }
        for key in order {
            lines.push(format!("از {}:", key));
            if let Some(items) = groups.get(&key) {
                for h in items.iter() {
                    let label = clip_first(&escape_md(&h.title), 75);
                    lines.push(format!("• [{}]({})", label, h.link));
                }
            }
        }
    }
    lines.push(String::new());
    lines.push("🍗 چیز دیگه ای میخوای ؟".into());
    let _ = app;
    lines.join("\\n")
}""",
    """/// حجم و نسخه‌ای که در فهرست یا متن پست آمده، برای همان یک خط متنی.
fn hit_meta(h: &Hit) -> String {
    let mut bits: Vec<String> = Vec::new();
    if !h.size.trim().is_empty() {
        bits.push(h.size.trim().to_string());
    }
    if !h.version.trim().is_empty() {
        bits.push(format!("نسخه {}", h.version.trim()));
    }
    bits.join(" · ")
}

/// یک نتیجه = یک خط متنی: عنوان، حجم/نسخه، لینک مستقیم. بدون عکس و کارت.
fn hit_line(h: &Hit) -> String {
    let mut parts: Vec<String> = vec![clip_first(h.title.trim(), 90)];
    let meta = hit_meta(h);
    if !meta.is_empty() {
        parts.push(meta);
    }
    let link = hit_link(h);
    if !link.is_empty() {
        parts.push(link);
    }
    format!("• {}", parts.join(" — "))
}

fn format_reply(app: &App, hits: &[Hit]) -> String {
    let base = app.cfg.site_base.trim_end_matches('/');
    let mut lines = vec![format!("بات فارسی ساز یاب: {}/bot", base), String::new()];
    if hits.is_empty() {
        lines.push("چیزی پیدا نشد.".into());
        lines.push("اسم بازی رو انگلیسی یا کامل‌تر بنویس؛ مثلاً /rit Red Dead Redemption 2".into());
    } else {
        lines.push("چند تا جا پیدا کردم ببین کدوم به کارت میاد:".into());
        let mut order: Vec<String> = Vec::new();
        let mut groups: HashMap<String, Vec<&Hit>> = HashMap::new();
        for hit in hits {
            let key = if hit.source.trim().is_empty() { "کانال تلگرام".to_string() } else { hit.source.trim().to_string() };
            if !groups.contains_key(&key) {
                order.push(key.clone());
                groups.insert(key.clone(), Vec::new());
            }
            if let Some(list) = groups.get_mut(&key) {
                list.push(hit);
            }
        }
        for key in order {
            lines.push(format!("از {}:", key));
            if let Some(items) = groups.get(&key) {
                for h in items.iter() {
                    lines.push(hit_line(h));
                }
            }
        }
    }
    lines.push(String::new());
    lines.push("🍗 چیز دیگه ای میخوای ؟".into());
    lines.join("\\n")
}""",
))

# ---------------------------------------------------------- escape_md now unused
BOT.append((
    "escape-md-dead-code",
    """fn escape_md(text: &str) -> String {""",
    """#[allow(dead_code)]
fn escape_md(text: &str) -> String {""",
))

# --------------------------------------------------- send(): plain text, no md
BOT.append((
    "send-plain",
    """    let o = api.send_message(chat, &out, mid, prev);""",
    """    let _ = prev;
    let o = api.send_message_plain(chat, &out, mid);""",
))

# ------------------------------------------------------------- /rit query branch
BOT.append((
    "rit-branch",
    """            let hits = app.search_site(q, 5);
            results = hits.len();
            let mut body = format_reply(app, &hits);
            let mut preview = String::new();
            let mut sent = false;
            let (line_opt, retry) = deliver(app, api, &chat_id, q, mid);
            retry_after = retry;
            if let Some(line) = line_opt { body = line; sent = true; }
            if !hits.is_empty() {
                send_cards(api, &chat_id, &hits, mid);
            } else if sent {
                let _ = api.send_photo(&chat_id, FALLBACK_COVER, &body, mid);
            }
            (body, preview, sent)""",
    """            let hits = app.search_site(q, 5);
            results = hits.len();
            let (line_opt, retry) = deliver(app, api, &chat_id, q, mid);
            retry_after = retry;
            let sent = line_opt.is_some();
            let body = match line_opt {
                Some(line) if hits.is_empty() => line,
                Some(line) => format!("{}\\n\\n{}", line, format_reply(app, &hits)),
                None => format_reply(app, &hits),
            };
            (body, String::new(), sent)""",
))

# ---------------------------------------------------------------- group branch
BOT.append((
    "group-branch",
    """        let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
        let local_hits = app.search_hits(&game, 3);
        let hits = if local_hits.is_empty() && line_opt.is_none() { app.search_live(&game, 3) } else { local_hits };
        let results = hits.len();
        if !hits.is_empty() {
            send_cards(api, &chat_id, &hits, mid);
        } else if let Some(ref line) = line_opt {
            let _ = api.send_photo(&chat_id, FALLBACK_COVER, line, mid);
        }
        let (body, preview, sent) = if let Some(line) = line_opt { (line, String::new(), true) } else {
            let body = format_reply(app, &hits);
            (body, String::new(), false)
        };""",
    """        let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
        let local_hits = app.search_hits(&game, 3);
        let hits = if local_hits.is_empty() && line_opt.is_none() { app.search_live(&game, 3) } else { local_hits };
        let results = hits.len();
        let sent = line_opt.is_some();
        let (body, preview) = match line_opt {
            Some(line) if hits.is_empty() => (line, String::new()),
            Some(line) => (format!("{}\\n\\n{}", line, format_reply(app, &hits)), String::new()),
            None => (format_reply(app, &hits), String::new()),
        };""",
))

# --------------------------------------------------------------- private branch
BOT.append((
    "private-branch",
    """    let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
    if let Some(line) = line_opt {
        let cover = app.search_hits(&game, 1).first().map(|h| h.cover.clone()).unwrap_or_else(|| FALLBACK_COVER.to_string());
        if !api.send_photo(&chat_id, &cover, &line, mid).ok && cover != FALLBACK_COVER {
            let _ = api.send_photo(&chat_id, FALLBACK_COVER, &line, mid);
        }
        let mut rec = send(app, api, &chat_id, &line, mid, "", "private_query", Some(game.clone()));
        rec.file_sent = true;
        rec.retry_after = rec.retry_after.max(retry_after);
        app.note(&ct, &text, &game, rec.ok, true, "private_query", 1);
        return rec;
    }
    let hits = app.search_site(&game, 5);
    let results = hits.len();
    let body = format_reply(app, &hits);
    if !hits.is_empty() {
        send_cards(api, &chat_id, &hits, mid);
    }
    let rec = send(app, api, &chat_id, &body, mid, "", "private_query", Some(game.clone()));
    app.note(&ct, &text, &game, rec.ok, results > 0, "private_query", results);
    rec
}""",
    """    let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
    let hits = app.search_site(&game, 5);
    let results = hits.len();
    let sent = line_opt.is_some();
    let body = match line_opt {
        Some(line) if hits.is_empty() => line,
        Some(line) => format!("{}\\n\\n{}", line, format_reply(app, &hits)),
        None => format_reply(app, &hits),
    };
    let mut rec = send(app, api, &chat_id, &body, mid, "", "private_query", Some(game.clone()));
    rec.file_sent = sent;
    rec.retry_after = rec.retry_after.max(retry_after);
    app.note(&ct, &text, &game, rec.ok, results > 0 || sent, "private_query", results);
    rec
}""",
))

# ------------------------------------------------------------------ bot tests
BOT.append((
    "all:test-hit-literals",
    """cover: FALLBACK_COVER.into(), score:""",
    """cover: FALLBACK_COVER.into(), size: String::new(), version: String::new(), score:""",
))

BOT.append((
    "test-live-hit",
    """    #[test]
    fn live_hit_has_direct_link_and_cover() {
        let hit = hit_from_live(LiveHit {
            id: 56,
            url: "https://t.me/Archatech_farsisaz/56".into(),
            game: "Hollow Knight".into(),
            channel: "Archatech_farsisaz".into(),
            photo: "https://cdn4.telegram-cdn.org/file/a.jpg".into(),
        });
        assert_eq!(hit.link, "https://t.me/Archatech_farsisaz/56");
        assert_eq!(hit.source, "@Archatech_farsisaz");
        assert_eq!(hit.cover, "https://cdn4.telegram-cdn.org/file/a.jpg");
        let cap = hit_caption(&hit);
        assert!(cap.contains("https://t.me/Archatech_farsisaz/56"));
        assert!(cap.contains("از @Archatech_farsisaz"));
        let no_photo = hit_from_live(LiveHit {
            id: 7,
            url: "https://t.me/NexusGamesIR/7".into(),
            game: "".into(),
            channel: "".into(),
            photo: "".into(),
        });
        assert_eq!(no_photo.cover, FALLBACK_COVER);
        assert!(hit_caption(&no_photo).contains("https://t.me/NexusGamesIR/7"));
    }""",
    """    #[test]
    fn live_hit_is_one_text_line_with_link_size_and_version() {
        let hit = hit_from_live(LiveHit {
            id: 56,
            url: "https://t.me/Archatech_farsisaz/56".into(),
            game: "Hollow Knight".into(),
            channel: "Archatech_farsisaz".into(),
            photo: "https://cdn4.telegram-cdn.org/file/a.jpg".into(),
            size: "1.2 GB".into(),
            version: "1.4.3".into(),
        });
        assert_eq!(hit.link, "https://t.me/Archatech_farsisaz/56");
        assert_eq!(hit.source, "@Archatech_farsisaz");
        let line = hit_line(&hit);
        assert!(line.starts_with("• "));
        assert!(line.contains("https://t.me/Archatech_farsisaz/56"));
        assert!(line.contains("1.2 GB"));
        assert!(line.contains("1.4.3"));
        assert!(!line.contains('\\n'));
        let bare = hit_from_live(LiveHit {
            id: 7,
            url: "https://t.me/NexusGamesIR/7".into(),
            game: "".into(),
            channel: "".into(),
            photo: "".into(),
            size: "".into(),
            version: "".into(),
        });
        let plain = hit_line(&bare);
        assert!(plain.contains("https://t.me/NexusGamesIR/7"));
        assert!(!plain.contains("—  —"));
        assert!(!plain.contains(" — — "));
    }""",
))

BOT.append((
    "test-every-hit",
    """    #[test]
    fn every_hit_has_cover_and_link() {
        let path = std::env::temp_dir().join(format!("ritro_bot_covers_{}.json", std::process::id()));
        let data = json!({"items": [
            {"id": 1, "title": "فارسی ساز Far Cry 5", "game": "Far Cry 5", "url": "https://ritrohub.ir/far-cry-5/Localization/1", "cover": "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/steam/552520.webp", "source": "بازی پارس", "is_release": true},
            {"id": 2, "title": "فارسی ساز Far Cry 4", "game": "Far Cry 4", "url": "https://ritrohub.ir/far-cry-4/Localization/2", "source": "ارچاتک", "is_release": true}
        ]});
        std::fs::write(&path, data.to_string()).unwrap();
        let app = App::new(test_config(&path));
        let hits = app.search_hits("Far Cry", 5);
        assert_eq!(hits.len(), 2);
        for h in &hits {
            assert!(hit_link(h).starts_with("https://"));
            assert!(h.cover.starts_with("https://cdn.jsdelivr.net/"));
            assert!(hit_caption(h).contains(&hit_link(h)));
        }
        let _ = std::fs::remove_file(&path);
    }""",
    """    #[test]
    fn every_hit_line_has_link_and_size() {
        let path = std::env::temp_dir().join(format!("ritro_bot_covers_{}.json", std::process::id()));
        let data = json!({"items": [
            {"id": 1, "title": "فارسی ساز Far Cry 5", "game": "Far Cry 5", "url": "https://ritrohub.ir/far-cry-5/Localization/1", "size": "1.2 GB", "cover": "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/steam/552520.webp", "source": "بازی پارس", "is_release": true},
            {"id": 2, "title": "فارسی ساز Far Cry 4", "game": "Far Cry 4", "url": "https://ritrohub.ir/far-cry-4/Localization/2", "source": "ارچاتک", "is_release": true}
        ]});
        std::fs::write(&path, data.to_string()).unwrap();
        let app = App::new(test_config(&path));
        let hits = app.search_hits("Far Cry", 5);
        assert_eq!(hits.len(), 2);
        for h in &hits {
            assert!(hit_link(h).starts_with("https://"));
            let line = hit_line(h);
            assert!(line.starts_with("• "));
            assert!(line.contains(&hit_link(h)));
            assert!(!line.contains('\\n'));
        }
        let sized = hits.iter().find(|h| h.size == "1.2 GB").expect("listing size is kept");
        assert!(hit_line(sized).contains("1.2 GB"));
        let _ = std::fs::remove_file(&path);
    }

    #[test]
    fn reply_is_plain_text_without_photo_or_markdown() {
        let path = std::env::temp_dir().join(format!("ritro_bot_plain_{}.json", std::process::id()));
        let data = json!({"items": [
            {"id": 1, "title": "فارسی ساز Hollow Knight", "game": "Hollow Knight", "post_url": "https://t.me/Archatech_farsisaz/56", "size": "900 MB", "source": "ارچاتک", "has_link": true, "is_release": true}
        ]});
        std::fs::write(&path, data.to_string()).unwrap();
        let app = App::new(test_config(&path));
        let hits = app.search_hits("Hollow Knight", 5);
        assert_eq!(hits.len(), 1);
        let body = format_reply(&app, &hits);
        assert!(body.contains("• "));
        assert!(body.contains("900 MB"));
        assert!(body.contains("https://t.me/Archatech_farsisaz/56"));
        assert!(!body.contains("]("), "no markdown links");
        assert!(!body.contains("!["));
        let _ = std::fs::remove_file(&path);
    }""",
))

# ------------------------------------------------------------------ telegram.rs
TG = []
TG.append((
    "send-message-plain",
    """        if markdown_rejected(&outcome.error) {
            return self.call("sendMessage", &params, CALL_TIMEOUT);
        }
        outcome
    }

    pub fn copy_message(""",
    """        if markdown_rejected(&outcome.error) {
            return self.call("sendMessage", &params, CALL_TIMEOUT);
        }
        outcome
    }

    /// متن خالی از فرمت و بدون پیش‌نمایش لینک: هیچ عکس یا کارتی نمی‌رود.
    pub fn send_message_plain(
        &self,
        chat_id: &str,
        text: &str,
        reply_to: Option<i64>,
    ) -> ApiResult {
        let mut params: Vec<(String, String)> = vec![
            ("chat_id".to_string(), chat_id.to_string()),
            ("text".to_string(), clip_text(text, MESSAGE_LIMIT)),
            ("disable_web_page_preview".to_string(), "true".to_string()),
        ];
        if let Some(rid) = reply_to {
            params.push(("reply_to_message_id".to_string(), rid.to_string()));
        }
        self.call("sendMessage", &params, CALL_TIMEOUT)
    }

    pub fn copy_message(""",
))

# ------------------------------------------------------------------- archive.rs
AR = []
AR.append((
    "live-hit-fields",
    """#[derive(Clone, Debug)]
pub struct LiveHit {
    pub id: i64,
    pub url: String,
    pub game: String,
    pub channel: String,
    pub photo: String,
}""",
    """#[derive(Clone, Debug)]
pub struct LiveHit {
    pub id: i64,
    pub url: String,
    pub game: String,
    pub channel: String,
    pub photo: String,
    /// «1.2 GB» یا «850 MB» اگر در متن پست آمده باشد.
    pub size: String,
    /// نسخه بازی اگر در متن پست آمده باشد.
    pub version: String,
}""",
))

AR.append((
    "size-version-helpers",
    """fn html_unescape(s: &str) -> String {""",
    """fn re_size() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)(\\d+(?:[.,]\\d+)?\\s*(?:گیگابایت|مگابایت|گیگ|مگ|GB|MB))").unwrap())
}
fn re_version() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)(?:نسخه|version|ver\\.?|v)\\s*[:：]?\\s*(\\d+(?:\\.\\d+){1,3})").unwrap())
}

/// حجم فایل از متن پست، با واحد یکدست (1.2 GB).
pub fn size_from_text(text: &str) -> String {
    let Some(cap) = re_size().captures(text) else { return String::new(); };
    let raw = cap.get(1).map(|m| m.as_str()).unwrap_or("").trim();
    if raw.is_empty() {
        return String::new();
    }
    let mut out = raw.replace(',', ".");
    let lower = out.to_lowercase();
    for unit in ["gb", "mb"] {
        if lower.ends_with(unit) {
            let cut = out.len() - unit.len();
            out = format!("{}{}", out[..cut].trim_end(), unit.to_uppercase());
            break;
        }
    }
    out
}

/// نسخه بازی از متن پست، مثل «1.4.3».
pub fn version_from_text(text: &str) -> String {
    re_version()
        .captures(text)
        .and_then(|c| c.get(1).map(|m| m.as_str().trim().to_string()))
        .unwrap_or_default()
}

fn html_unescape(s: &str) -> String {""",
))

AR.append((
    "score-posts-fields",
    """        let hit = LiveHit {
            id: post.id,
            url: post.url.clone(),
            game: if game.is_empty() { query.trim().to_string() } else { game },
            channel: channel.to_string(),
            photo: post.photo.clone(),
        };""",
    """        let hit = LiveHit {
            id: post.id,
            url: post.url.clone(),
            game: if game.is_empty() { query.trim().to_string() } else { game },
            channel: channel.to_string(),
            photo: post.photo.clone(),
            size: size_from_text(&post.text),
            version: version_from_text(&post.text),
        };""",
))

AR.append((
    "size-version-test",
    """    #[test]
    fn query_url_encodes_space_and_persian() {""",
    """    #[test]
    fn size_and_version_read_from_post_text() {
        let text = "فارسی ساز Hollow Knight\\nحجم: 1.8 GB\\nنسخه بازی: 1.5.78";
        assert_eq!(size_from_text(text), "1.8 GB");
        assert_eq!(version_from_text(text), "1.5.78");
        assert_eq!(size_from_text("بدون حجم"), "");
        assert_eq!(version_from_text("بدون نسخه"), "");
    }

    #[test]
    fn query_url_encodes_space_and_persian() {""",
))

TARGETS = {
    "Bot/src/bot.rs": BOT,
    "Bot/src/telegram.rs": TG,
    "Bot/src/archive.rs": AR,
}


def main() -> int:
    for rel, patches in TARGETS.items():
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        for label, old, new in patches:
            text = sub(text, old, new, label)
        path.write_text(text, encoding="utf-8")
        print("patched %s (%d edits)" % (rel, len(patches)))
    bot = (ROOT / "Bot/src/bot.rs").read_text(encoding="utf-8")
    for bad in ["send_cards", "api.send_photo", "hit_caption"]:
        if bad in bot:
            raise SystemExit("still present in bot.rs: %s" % bad)
    print("text-only")
    return 0


if __name__ == "__main__":
    sys.exit(main())
