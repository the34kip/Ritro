#!/usr/bin/env python3
"""Owner 23:53:
- results as one connected numbered text list with clickable t.me titles (HTML parse_mode,
  no preview, no «از @channel» line), exact header/footer;
- drop dubbing/news posts (دوبله، ریویو، Ray-Traced…);
- follow-up: «بله/آره/بیشتر» sends more results.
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


# ------------------------------------------------------------------ bot.rs edits
BOT = []

BOT.append((
    "format-reply",
    '''fn format_reply(app: &App, hits: &[Hit]) -> String {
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
}''',
    '''fn escape_html(text: &str) -> String {
    text.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
}

fn result_title(h: &Hit) -> String {
    let g = h.game.trim();
    let t = h.title.trim();
    let base = if !g.is_empty() && g.chars().count() <= 60 {
        format!("فارسی ساز {}", g)
    } else if !t.is_empty() {
        t.to_string()
    } else if !g.is_empty() {
        format!("فارسی ساز {}", g)
    } else {
        "فارسی ساز".to_string()
    };
    clip_first(base.trim(), 70)
}

/// پاسخ نتیجه‌ها: یک لیست متصل و شماره‌دار، هر عنوان لینک مستقیم t.me.
/// HTML parse_mode با <a href> و بدون پیش‌نمایش لینک.
fn format_reply(app: &App, hits: &[Hit]) -> String {
    let _ = app;
    let mut out = String::from("فارسی ساز یاب.\\n\\n");
    if hits.is_empty() {
        out.push_str("چیزی پیدا نشد.\\nاسم بازی رو انگلیسی یا کامل‌تر بنویس؛ مثلاً /rit Red Dead Redemption 2\\n\\n");
    } else {
        out.push_str("چند تا پیدا کردم :\\n\\n");
        for (index, h) in hits.iter().enumerate() {
            let label = escape_html(&result_title(h));
            let link = hit_link(h);
            out.push_str(&format!("{}) <a href=\\"{}\\">{}</a>\\n", index + 1, link, label));
        }
        out.push('\\n');
    }
    out.push_str("فارسی ساز دیگه میخوای ؟");
    out
}''',
))

BOT.append((
    "send-html",
    '''fn send(app: &App, api: &Api, chat: &str, body: &str, mid: Option<i64>, prev: &str, action: &str, game: Option<String>) -> Record {
    let tick = app.next_tick(chat);
    let out = if tick % PROMO_EVERY == 0 {
        format!("{}\\n{}", PROMO_FA, body)
    } else {
        body.to_string()
    };
    let _ = prev;
    let o = api.send_message_plain(chat, &out, mid);
    if o.ok { app.commit_tick(chat, tick); }''',
    '''fn send(app: &App, api: &Api, chat: &str, body: &str, mid: Option<i64>, prev: &str, action: &str, game: Option<String>) -> Record {
    let tick = app.next_tick(chat);
    let out = body.to_string();
    let _ = prev;
    let o = if out.contains("<a href=") {
        api.send_message_html(chat, &out, mid)
    } else {
        api.send_message_plain(chat, &out, mid)
    };
    if o.ok { app.commit_tick(chat, tick); }''',
))

# follow-up state helpers
BOT.append((
    "followup-helpers",
    '''fn query_game(text: &str) -> String {''',
    '''fn followups_path(cfg: &Config) -> std::path::PathBuf {
    cfg.data_dir().join("rit_bot_followups.json")
}

fn load_followups(cfg: &Config) -> HashMap<String, Value> {
    let raw = fs::read_to_string(followups_path(cfg)).unwrap_or_default();
    if raw.trim().is_empty() {
        return HashMap::new();
    }
    serde_json::from_str::<HashMap<String, Value>>(&raw).unwrap_or_default()
}

fn save_followups(cfg: &Config, map: &HashMap<String, Value>) {
    let dir = cfg.data_dir();
    let _ = fs::create_dir_all(&dir);
    if let Ok(text) = serde_json::to_string(map) {
        let _ = fs::write(followups_path(cfg), text);
    }
}

fn remember_followup(cfg: &Config, chat_id: &str, query: &str, hits: &[Hit]) {
    if query.trim().is_empty() || hits.is_empty() {
        return;
    }
    let links: Vec<String> = hits.iter().map(|h| hit_link(h)).filter(|l| !l.is_empty()).collect();
    let mut map = load_followups(cfg);
    map.insert(
        chat_id.to_string(),
        json!({ "query": query.trim(), "links": links, "ts": now_secs() }),
    );
    save_followups(cfg, &map);
}

/// «بله/آره/بیشتر…» بعد از لیست نتیجه‌ها یعنی نتیجه‌های بعدی همان جست‌وجو.
fn is_more_request(text: &str) -> bool {
    let norm = normalize(text);
    if norm.is_empty() {
        return false;
    }
    const WORDS: [&str; 18] = [
        "بله", "اره", "آره", "بیشتر", "بیشتر بده", "بیشتر بفرست", "بفرست", "بعدی",
        "ادامه", "بازم", "باز هم", "بیشترش", "yes", "more", "ok", "okay", "ادامه بده",
        "بیشتر میخوام",
    ];
    WORDS.iter().any(|w| norm == *w)
}

impl App {
    /// برای ادامهٔ لیست: هم نتایج کتابخانه و هم کانال‌ها، بدون تکراری‌های قبلی.
    fn more_hits(&self, query: &str, seen: &[String], limit: usize) -> Vec<Hit> {
        let mut all = self.search_hits(query, 30);
        let live = self.search_live(query, 30);
        for h in live {
            let link = hit_link(&h);
            if !all.iter().any(|x| hit_link(x) == link) {
                all.push(h);
            }
        }
        all.into_iter()
            .filter(|h| !seen.iter().any(|s| s == &hit_link(h)))
            .take(limit.max(1))
            .collect()
    }
}

/// اگر درخواست «بیشتر» باشد و لیست قبلی ذخیره شده باشد، (query، نتیجه‌های بعدی).
fn take_more(cfg: &Config, app: &App, chat_id: &str) -> Option<(String, Vec<Hit>)> {
    let mut map = load_followups(cfg);
    let entry = map.get(chat_id)?.clone();
    let query = entry.get("query").and_then(|v| v.as_str()).unwrap_or("").trim().to_string();
    if query.is_empty() {
        return None;
    }
    let ts = entry.get("ts").and_then(|v| v.as_i64()).unwrap_or(0);
    if ts > 0 && now_secs() - ts > 3600 {
        map.remove(chat_id);
        save_followups(cfg, &map);
        return None;
    }
    let mut seen: Vec<String> = entry
        .get("links")
        .and_then(|v| v.as_array())
        .map(|a| a.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
        .unwrap_or_default();
    let more = app.more_hits(&query, &seen, 5);
    for h in &more {
        let l = hit_link(h);
        if !l.is_empty() && !seen.contains(&l) {
            seen.push(l);
        }
    }
    map.insert(
        chat_id.to_string(),
        json!({ "query": query, "links": seen, "ts": now_secs() }),
    );
    save_followups(cfg, &map);
    Some((query, more))
}

fn query_game(text: &str) -> String {''',
))

# intercept more-request after command parsing
BOT.append((
    "handle-more",
    '''    if !cmd.is_empty() { return Record::ignored("unknown_command"); }
    if text.trim().is_empty() { return Record::ignored("no_text"); }
    if text.chars().count() > 400 { return Record::ignored("too_long"); }
    let clean_msg = strip_bot_mention(&text);''',
    '''    if !cmd.is_empty() { return Record::ignored("unknown_command"); }
    if text.trim().is_empty() { return Record::ignored("no_text"); }
    if text.chars().count() > 400 { return Record::ignored("too_long"); }
    let clean_msg = strip_bot_mention(&text);
    if is_more_request(&text) {
        if let Some((query, more)) = take_more(&app.cfg, app, &chat_id) {
            let results = more.len();
            let body = if more.is_empty() {
                "فارسی ساز یاب.\\n\\nبیشتر از این پیدا نکردم.\\n\\nفارسی ساز دیگه میخوای ؟".to_string()
            } else {
                format_reply(app, &more)
            };
            let rec = send(app, api, &chat_id, &body, mid, "", "followup_more", Some(query.clone()));
            app.note(&ct, &text, &query, rec.ok, results > 0, "followup_more", results);
            return rec;
        }
    }''',
))

# remember results in /rit query branch
BOT.append((
    "remember-rit",
    '''            let hits = app.search_site(q, 5);
            results = hits.len();
            let (line_opt, retry) = deliver(app, api, &chat_id, q, mid);''',
    '''            let hits = app.search_site(q, 5);
            results = hits.len();
            remember_followup(&app.cfg, &chat_id, q, &hits);
            let (line_opt, retry) = deliver(app, api, &chat_id, q, mid);''',
))

# remember results in group branch
BOT.append((
    "remember-group",
    '''        let local_hits = app.search_hits(&game, 3);
        let hits = if local_hits.is_empty() && line_opt.is_none() { app.search_live(&game, 3) } else { local_hits };
        let results = hits.len();''',
    '''        let local_hits = app.search_hits(&game, 3);
        let hits = if local_hits.is_empty() && line_opt.is_none() { app.search_live(&game, 3) } else { local_hits };
        let results = hits.len();
        remember_followup(&app.cfg, &chat_id, &game, &hits);''',
))

# remember results in private branch
BOT.append((
    "remember-private",
    '''    let hits = app.search_site(&game, 5);
    let results = hits.len();
    let sent = line_opt.is_some();''',
    '''    let hits = app.search_site(&game, 5);
    let results = hits.len();
    remember_followup(&app.cfg, &chat_id, &game, &hits);
    let sent = line_opt.is_some();''',
))

# tests update
BOT.append((
    "test-format-groups",
    '''        let body = format_reply(&app, &hits);
        assert!(body.contains("https://t.me/Archatech_farsisaz/56"));
        assert!(body.contains("https://t.me/NexusGamesIR/2393"));
        assert!(body.contains("از ارچاتک:"));
        assert!(body.contains("از نکسوس گیم:"));
    }''',
    '''        let body = format_reply(&app, &hits);
        assert!(body.starts_with("فارسی ساز یاب.\\n\\nچند تا پیدا کردم :\\n\\n"));
        assert!(body.contains("1) <a href=\\"https://t.me/Archatech_farsisaz/56\\">"));
        assert!(body.contains("2) <a href=\\"https://t.me/NexusGamesIR/2393\\">"));
        assert!(body.contains("3) <a href=\\"https://t.me/Archatech_farsisaz/57\\">"));
        assert!(body.ends_with("\\n\\nفارسی ساز دیگه میخوای ؟"));
        assert!(!body.contains("از ارچاتک"));
        assert!(!body.contains("از @"));
    }''',
))

BOT.append((
    "test-search-links-format",
    '''        let body = format_reply(&app, &hits);
        assert!(body.contains("از ارچاتک:"));
        assert!(body.contains("از نکسوس گیم:"));
        let _ = std::fs::remove_file(&path);''',
    '''        let body = format_reply(&app, &hits);
        assert!(body.contains("<a href=\\"https://t.me/Archatech_farsisaz/56\\">"));
        assert!(body.contains("<a href=\\"https://t.me/NexusGamesIR/2393\\">"));
        assert!(!body.contains("از ارچاتک"));
        assert!(!body.contains("از @"));
        let _ = std::fs::remove_file(&path);''',
))

BOT.append((
    "test-plain-format",
    '''        let body = format_reply(&app, &hits);
        assert!(body.contains("• "));
        assert!(body.contains("900 MB"));
        assert!(body.contains("https://t.me/Archatech_farsisaz/56"));
        assert!(!body.contains("]("), "no markdown links");
        assert!(!body.contains("!["));
        let _ = std::fs::remove_file(&path);''',
    '''        let body = format_reply(&app, &hits);
        assert!(body.contains("1) <a href=\\"https://t.me/Archatech_farsisaz/56\\">فارسی ساز Hollow Knight</a>"));
        assert!(body.contains("فارسی ساز دیگه میخوای ؟"));
        assert!(!body.contains("]("), "no markdown links");
        assert!(!body.contains("!["));
        assert!(!body.contains("900 MB"));
        let _ = std::fs::remove_file(&path);''',
))

BOT.append((
    "test-more-request",
    '''    #[test]
    fn offset_roundtrips_through_json() {''',
    '''    #[test]
    fn more_request_words_are_recognised() {
        assert!(is_more_request("بله"));
        assert!(is_more_request("آره"));
        assert!(is_more_request("اره"));
        assert!(is_more_request("بیشتر"));
        assert!(is_more_request("بیشتر بده"));
        assert!(is_more_request("yes"));
        assert!(!is_more_request("فارسی ساز GTA رو داری؟"));
        assert!(!is_more_request("Red Dead Redemption 2"));
    }

    #[test]
    fn offset_roundtrips_through_json() {''',
))

# ------------------------------------------------------------------ telegram.rs
TG = []
TG.append((
    "send-html-method",
    '''    /// متن خالی از فرمت و بدون پیش‌نمایش لینک: هیچ عکس یا کارتی نمی‌رود.
    pub fn send_message_plain(''',
    '''    /// متن HTML با لینک‌های <a href> و بدون پیش‌نمایش لینک؛ اگر تلگرام HTML را نپذیرفت، متن ساده.
    pub fn send_message_html(
        &self,
        chat_id: &str,
        html: &str,
        reply_to: Option<i64>,
    ) -> ApiResult {
        let mut params: Vec<(String, String)> = vec![
            ("chat_id".to_string(), chat_id.to_string()),
            ("text".to_string(), clip_text(html, MESSAGE_LIMIT)),
            ("parse_mode".to_string(), "HTML".to_string()),
            ("disable_web_page_preview".to_string(), "true".to_string()),
        ];
        if let Some(rid) = reply_to {
            params.push(("reply_to_message_id".to_string(), rid.to_string()));
        }
        let outcome = self.call("sendMessage", &params, CALL_TIMEOUT);
        if outcome.ok {
            return outcome;
        }
        let lower = outcome.error.to_lowercase();
        if lower.contains("parse") || lower.contains("entit") || lower.contains("tag") {
            let plain = html
                .replace("<a href=\\"", "")
                .replace("\\">", " ")
                .replace("</a>", "")
                .replace("&amp;", "&")
                .replace("&lt;", "<")
                .replace("&gt;", ">")
                .replace("&quot;", "\\"");
            let mut fallback: Vec<(String, String)> = vec![
                ("chat_id".to_string(), chat_id.to_string()),
                ("text".to_string(), clip_text(&plain, MESSAGE_LIMIT)),
                ("disable_web_page_preview".to_string(), "true".to_string()),
            ];
            if let Some(rid) = reply_to {
                fallback.push(("reply_to_message_id".to_string(), rid.to_string()));
            }
            return self.call("sendMessage", &fallback, CALL_TIMEOUT);
        }
        outcome
    }

    /// متن خالی از فرمت و بدون پیش‌نمایش لینک: هیچ عکس یا کارتی نمی‌رود.
    pub fn send_message_plain(''',
))

# ------------------------------------------------------------------- archive.rs
AR = []
AR.append((
    "noise-regex",
    r'''    R.get_or_init(|| Regex::new(r"(?i)تفاوت|تأثیر|تاثیر|بررسی|دلیل|اخبار|خبرگزاری|تریلر|تیزر|مقایسه|بهترین|بدترین|بنچمارک|benchmark|dlss|fsr|ray\s*tracing|ری\s*تریسینگ|گیم\s*پلی|گیم‌پلی|تغییرات").unwrap())''',
    r'''    R.get_or_init(|| Regex::new(r"(?i)تفاوت|تأثیر|تاثیر|بررسی|دلیل|اخبار|خبرگزاری|تریلر|تیزر|مقایسه|بهترین|بدترین|بنچمارک|benchmark|dlss|fsr|ray[-\s]*trac\w*|raytraced|ری\s*تریسینگ|گیم\s*پلی|گیم‌پلی|تغییرات|دوبله|صداگذاری|ریویو|نقد").unwrap())''',
))

AR.append((
    "noise-test",
    '''        assert!(is_noise_post("بررسی فارسی ساز GTA V", "بررسی کامل", false));''',
    '''        assert!(is_noise_post("بررسی فارسی ساز GTA V", "بررسی کامل", false));
        assert!(is_noise_post("دوبله بازی GTA V", "دوبله بازی GTA V حجم 1 گیگابایت", false));
        assert!(is_noise_post("نسخه GTA V تبدیل به بدترین نسخه", "ریویو های بازی میکس شده", false));
        assert!(is_noise_post("تفاوت قابلیت Ray-Traced Global Illumination", "تفاوت Ray-Traced", false));''',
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
    print("format + followup + noise")
    return 0


if __name__ == "__main__":
    sys.exit(main())
