use crate::archive::{is_noise_post, preview_url_from_body, live_search_priority, LiveHit};
use crate::auth::BotAuth;
use crate::config::Config;
use crate::insights::{clean_text, now_secs, Event, Log};
use crate::telegram::Api;
use crate::text::{analyse_message, best_score, clip_first, extract_game, fa_digits, has_query_letters, has_topic_mention, is_edition_noise, normalize, parse_command, similarity, small_talk_answer, strip_bot_mention, MATCH_THRESHOLD};
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};
use std::fs;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::time::Duration;

const BOT_USERNAME: &str = "Ritro_peak_bot";
const RETRY: [u64; 5] = [5, 10, 20, 40, 60];
const POLL: u64 = 30;
const PROMO_EVERY: i64 = 10;
const PROMO_FA: &str = "📢 تبلیغ: فارسی‌سازهای بیشتر در https://ritrohub.ir و کانال https://t.me/Ritro_peak";

fn js(v: Option<&Value>) -> String {
    match v {
        Some(Value::String(s)) => s.clone(),
        Some(Value::Number(n)) => n.to_string(),
        Some(Value::Bool(b)) => b.to_string(),
        _ => String::new(),
    }
}
fn ji(v: Option<&Value>) -> Option<i64> {
    match v {
        Some(Value::Number(n)) => n.as_i64().or_else(|| n.as_f64().map(|f| f as i64)),
        Some(Value::String(s)) => s.trim().parse().ok(),
        _ => None,
    }
}
fn jb(v: Option<&Value>) -> bool {
    match v {
        Some(Value::Bool(b)) => *b,
        Some(Value::Number(n)) => n.as_i64().unwrap_or(0) != 0,
        Some(Value::String(s)) => matches!(s.as_str(), "1" | "true" | "yes"),
        _ => false,
    }
}
fn fl(v: &Value) -> String {
    match v {
        Value::String(s) => s.trim().to_string(),
        Value::Number(n) => n.to_string(),
        _ => String::new(),
    }
}

/// Channel username from a t.me post link (https://t.me/NexusGamesIR/123 -> NexusGamesIR).
fn channel_from_link(link: &str) -> String {
    let l = link.trim();
    let lower = l.to_ascii_lowercase();
    for prefix in [
        "https://t.me/", "http://t.me/", "https://telegram.me/", "http://telegram.me/",
        "t.me/", "telegram.me/",
    ] {
        if lower.starts_with(prefix) {
            let rest = &l[prefix.len()..];
            let name = rest.split(|c| c == '/' || c == '?' || c == '#').next().unwrap_or("");
            return name.trim().trim_start_matches('@').to_string();
        }
    }
    String::new()
}

/// Persian source labels used in the site DB -> Telegram channel username.
fn source_handle_alias(source: &str) -> Option<&'static str> {
    match source.trim() {
        "نکسوس گیم" | "نکسوس" | "Nexus Games" => Some("NexusGamesIR"),
        "ارچاتک" | "Archatech" => Some("Archatech_farsisaz"),
        "پارسی زیرو" => Some("ParsiZero"),
        "نکویامی" => Some("NekoYamiVN"),
        _ => None,
    }
}

/// True when a hit came from one of the preferred source channels.
fn source_channel_matches(h: &Hit, priority: &[String]) -> bool {
    if priority.is_empty() {
        return false;
    }
    let channel = channel_from_link(&hit_link(h));
    let source = h.source.trim().trim_start_matches('@').to_string();
    for p in priority {
        let p = p.trim().trim_start_matches('@');
        if p.is_empty() {
            continue;
        }
        if !channel.is_empty() && p.eq_ignore_ascii_case(&channel) {
            return true;
        }
        if !source.is_empty() && p.eq_ignore_ascii_case(&source) {
            return true;
        }
        if source_handle_alias(&source)
            .map(|a| a.eq_ignore_ascii_case(p))
            .unwrap_or(false)
        {
            return true;
        }
    }
    false
}

#[derive(Clone, Debug, Default)]
pub struct Record {
    pub action: String,
    pub chat_id: Option<String>,
    pub ok: bool,
    pub file_sent: bool,
    pub error: String,
    pub game: Option<String>,
    pub retry_after: i64,
}
impl Record {
    pub fn ignored(_: &str) -> Record { Record { action: "ignored".into(), ..Default::default() } }
    pub fn failed() -> Record { Record { action: "failed".into(), ..Default::default() } }
}

#[derive(Clone, Debug, Default)]
pub struct SyncReport {
    pub ok: bool,
    pub error: String,
    pub archive: usize,
    pub library: usize,
    pub listings: usize,
    pub server_time: f64,
}

#[derive(Clone, Debug)]
pub struct Hit {
    pub id: i64,
    pub title: String,
    pub game: String,
    pub link: String,
    pub site_url: String,
    pub source: String,
    pub cover: String,
    pub size: String,
    pub version: String,
    pub score: f64,
    pub has_file: bool,
}

pub struct App {
    pub cfg: Config,
    library: Mutex<Vec<Value>>,
    lib_loaded: AtomicBool,
    listings: Mutex<Vec<Value>>,
    list_loaded: AtomicBool,
    counts: Mutex<HashMap<String, i64>>,
    insights: Mutex<Log>,
}

impl App {
    pub fn new(cfg: Config) -> Arc<Self> {
        let counts = Self::load_counts(&cfg);
        let insights = Log::new(cfg.insights_path(), !cfg.insights_disabled());
        Arc::new(App {
            cfg,
            library: Mutex::new(Vec::new()),
            lib_loaded: AtomicBool::new(false),
            listings: Mutex::new(Vec::new()),
            list_loaded: AtomicBool::new(false),
            counts: Mutex::new(counts),
            insights: Mutex::new(insights),
        })
    }

    fn note(&self, chat: &str, text: &str, game: &str, answered: bool, matched: bool, reply: &str, results: usize) {
        let ev = Event {
            ts: now_secs(),
            chat: chat.to_string(),
            text: clean_text(text),
            game: clean_text(game),
            answered,
            matched,
            reply: reply.to_string(),
            results,
        };
        let mut guard = self.insights.lock().unwrap();
        let _ = guard.record(ev);
    }
    fn offset_path(cfg: &Config) -> std::path::PathBuf {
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

    fn counts_path(cfg: &Config) -> std::path::PathBuf {
        cfg.data_dir().join("chat_counts.json")
    }
    fn load_counts(cfg: &Config) -> HashMap<String, i64> {
        let raw = fs::read_to_string(Self::counts_path(cfg)).unwrap_or_default();
        if raw.trim().is_empty() { return HashMap::new(); }
        serde_json::from_str::<HashMap<String, i64>>(&raw).unwrap_or_default()
    }
    fn save_counts(&self, map: &HashMap<String, i64>) {
        let dir = self.cfg.data_dir();
        let _ = fs::create_dir_all(&dir);
        let path = Self::counts_path(&self.cfg);
        let tmp = path.with_extension("json.tmp");
        if let Ok(text) = serde_json::to_string(map) {
            if fs::write(&tmp, text).is_ok() {
                let _ = fs::rename(&tmp, &path);
            }
        }
    }
    fn next_tick(&self, chat: &str) -> i64 {
        let guard = self.counts.lock().unwrap();
        guard.get(chat).copied().unwrap_or(0) + 1
    }
    fn commit_tick(&self, chat: &str, value: i64) -> bool {
        let mut guard = self.counts.lock().unwrap();
        guard.insert(chat.to_string(), value);
        let snapshot = guard.clone();
        drop(guard);
        self.save_counts(&snapshot);
        value % PROMO_EVERY == 0
    }
    fn items(path: &std::path::Path) -> Vec<Value> {
        let raw = match fs::read_to_string(path) { Ok(r) => r, Err(_) => return Vec::new() };
        let parsed: Value = match serde_json::from_str(&raw) { Ok(v) => v, Err(_) => return Vec::new() };
        let arr = if parsed.is_array() { parsed.as_array() } else { parsed.get("items").and_then(|v| v.as_array()) };
        arr.cloned().unwrap_or_default()
    }
    pub fn load_library(&self, force: bool) -> usize {
        if self.lib_loaded.load(Ordering::SeqCst) && !force { return self.library.lock().unwrap().len(); }
        let items: Vec<Value> = Self::items(&self.cfg.library_path())
            .into_iter()
            .filter(|v| !js(v.get("file_id")).trim().is_empty())
            .take(5000)
            .collect();
        let mut g = self.library.lock().unwrap();
        if !items.is_empty() || g.is_empty() { *g = items; }
        self.lib_loaded.store(true, Ordering::SeqCst);
        g.len()
    }
    fn match_library(&self, q: &str) -> Option<Value> {
        let needle = normalize(q);
        if needle.is_empty() { return None; }
        let mut best: Option<(f64, i64, Value)> = None;
        for v in self.library.lock().unwrap().iter() {
            let mut c: Vec<String> = v.get("names").and_then(|n| n.as_array())
                .map(|a| a.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
                .unwrap_or_default();
            for k in ["file_name", "caption"] {
                let s = js(v.get(k));
                if !s.trim().is_empty() { c.push(s); }
            }
            let score = best_score(&needle, &c);
            if score < MATCH_THRESHOLD { continue; }
            let at = ji(v.get("added_at")).unwrap_or(0);
            let better = best.as_ref().map(|(s, t, _)| score > *s + 0.0001 || ((score - *s).abs() < 0.0001 && at > *t)).unwrap_or(true);
            if better { best = Some((score, at, v.clone())); }
        }
        best.map(|(_, _, v)| v)
    }
    fn synced(&self, force: bool) -> Vec<Value> {
        if self.list_loaded.load(Ordering::SeqCst) && !force { return self.listings.lock().unwrap().clone(); }
        let items: Vec<Value> = Self::items(&self.cfg.listings_path())
            .into_iter()
            .filter(|v| !js(v.get("title")).trim().is_empty())
            .take(5000)
            .collect();
        let mut g = self.listings.lock().unwrap();
        *g = items.clone();
        self.list_loaded.store(true, Ordering::SeqCst);
        items
    }
    fn listing_url(&self, v: &Value) -> String {
        let u = js(v.get("url")).trim().to_string();
        let base = self.cfg.site_base.trim_end_matches('/');
        if u.starts_with("http://") || u.starts_with("https://") {
            let rest = u.split("://").nth(1).unwrap_or("");
            let has_path = rest.split('/').nth(1).map(|p| !p.is_empty()).unwrap_or(false);
            if has_path { return u; }
        }
        format!("{}/{}", base, ji(v.get("id")).unwrap_or(0))
    }
    fn post_url(&self, v: &Value) -> String {
        for key in ["post_url", "link"] {
            let raw = fix_channel_handle(js(v.get(key)).trim());
            if raw.is_empty() { continue; }
            if raw.starts_with("https://") || raw.starts_with("http://") { return raw; }
            if raw.starts_with("t.me/") || raw.starts_with("telegram.me/") { return format!("https://{}", raw); }
        }
        self.listing_url(v)
    }
    fn is_promo_title(title: &str) -> bool {
        let n = normalize(title);
        const BAD: [&str; 21] = [
            "فهرست", "لیست", "ارشیو", "تریلر", "تیزر", "معرفی", "اطلاعیه", "اخبار",
            "تبلیغ", "اموزش", "قرعه", "نظرسنجی", "پیش نمایش", "ادیت", "کلیپ", "فریم",
            "آیفون", "iphone", "میم", "ویدیو", "ویدئو",
        ];
        BAD.iter().any(|w| n.contains(w))
    }
    pub fn search_hits(&self, q: &str, limit: usize) -> Vec<Hit> {
        self.search_hits_for(q, limit, &[])
    }
    /// Local listing search. If one of the `priority` channels has a match for
    /// this query, only those are returned; when none matches, every channel is
    /// returned as before (fallback).
    pub fn search_hits_for(&self, q: &str, limit: usize, priority: &[String]) -> Vec<Hit> {
        let needle = normalize(q);
        if needle.is_empty() || !has_query_letters(q) { return Vec::new(); }
        let canonical_needle = crate::text::canonical_text(&needle);
        let tokens: Vec<String> = canonical_needle
            .split_whitespace()
            .filter(|w| w.chars().count() >= 2)
            .map(|w| w.to_string())
            .collect();
        let mut scored: Vec<(f64, bool, i64, Hit)> = Vec::new();
        for v in self.synced(false).into_iter() {
            if v.get("is_release").is_some() && !jb(v.get("is_release")) { continue; }
            let title = js(v.get("title")).trim().to_string();
            if title.is_empty() || Self::is_promo_title(&title) { continue; }
            let has_file = jb(v.get("has_file"));
            let has_link_flag = jb(v.get("has_link"));
            let post_url_raw = js(v.get("post_url")).trim().to_string();
            let has_post = has_file || has_link_flag || !post_url_raw.is_empty() || !js(v.get("url")).trim().is_empty();
            if !has_post { continue; }
            if is_noise_post(&title, &title, has_file) { continue; }
            let mut game = js(v.get("game")).trim().to_string();
            if game.is_empty() {
                let g = extract_game(&title);
                game = if g.is_empty() { title.clone() } else { g };
            }
            let candidates = [game.clone(), title.clone()];
            let mut score = best_score(&needle, &candidates);
            let ts = similarity(&needle, &title);
            let gs = similarity(&needle, &game);
            if ts >= 0.9 { score = score.max(ts); }
            if gs >= 0.9 { score = score.max(gs); }
            if score < MATCH_THRESHOLD { continue; }
            let hay_canon = crate::text::canonical_text(&normalize(&format!("{} {}", game, title)));
            let hay_words: HashSet<&str> = hay_canon.split_whitespace().collect();
            let token_hits = tokens.iter().filter(|w| hay_words.contains(w.as_str())).count();
            let compact_needle = crate::text::compact(&canonical_needle);
            let phrase_hit = !compact_needle.is_empty() && hay_words.contains(compact_needle.as_str());
            let token_ok = tokens.is_empty() || phrase_hit || token_hits * 2 >= tokens.len();
            if !token_ok { continue; }
            let has_link = has_link_flag || !post_url_raw.is_empty();
            let has_cracked = jb(v.get("has_cracked"));
            let mut final_score = score;
            if has_file { final_score += 0.06; } else if has_link { final_score += 0.03; }
            if has_cracked { final_score += 0.03; }
            if title.contains("فارسی") || title.contains("ترجمه") || title.contains("زیرنویس") || title.contains("بومی") {
                final_score += 0.02;
            }
            let site_url = self.listing_url(&v);
            let link = { let l = self.post_url(&v); if l.trim().is_empty() { site_url.clone() } else { l } };
            let source = js(v.get("source")).trim().to_string();
            let id = ji(v.get("id")).unwrap_or(0);
            let cover = item_cover(&v);
            let size = js(v.get("size")).trim().to_string();
            let version = js(v.get("version")).trim().to_string();
            let hit = Hit {
                id,
                title: title.clone(),
                game: game.clone(),
                link,
                site_url,
                source,
                cover,
                size,
                version,
                score: final_score,
                has_file,
            };
            scored.push((final_score, has_file, id, hit));
        }
        scored.sort_by(|a, b| {
            b.0.partial_cmp(&a.0).unwrap_or(std::cmp::Ordering::Equal)
                .then(b.1.cmp(&a.1))
                .then(b.2.cmp(&a.2))
        });
        let mut ranked: Vec<Hit> = scored.into_iter().map(|(_, _, _, hit)| hit).collect();
        if !priority.is_empty() {
            let preferred: Vec<Hit> = ranked
                .iter()
                .filter(|h| source_channel_matches(h, priority))
                .cloned()
                .collect();
            if !preferred.is_empty() {
                ranked = preferred;
            }
        }
        let mut seen: HashMap<String, ()> = HashMap::new();
        let mut out: Vec<Hit> = Vec::new();
        for hit in ranked {
            let game_key = normalize(&hit.game);
            let game_key = if game_key.is_empty() { normalize(&hit.title) } else { game_key };
            let source_key = normalize(&hit.source);
            let key = format!("{}|{}", game_key, source_key);
            if seen.contains_key(&key) { continue; }
            seen.insert(key, ());
            out.push(hit);
            if out.len() >= limit.max(1) { break; }
        }
        out
    }
    pub fn search_live(&self, q: &str, limit: usize) -> Vec<Hit> {
        self.search_live_for(q, limit, &[])
    }
    pub fn search_live_for(&self, q: &str, limit: usize, priority: &[String]) -> Vec<Hit> {
        live_search_priority(&self.cfg, q, limit.max(1), priority)
            .into_iter()
            .map(hit_from_live)
            .collect()
    }
    pub fn search_site(&self, q: &str, limit: usize) -> Vec<Hit> {
        self.search_site_for(q, limit, &[])
    }
    pub fn search_site_for(&self, q: &str, limit: usize, priority: &[String]) -> Vec<Hit> {
        let hits = self.search_hits_for(q, limit, priority);
        if !hits.is_empty() {
            return hits;
        }
        let live = self.search_live_for(q, limit, priority);
        if live.is_empty() {
            self.log_miss(q, "library+live");
        }
        live
    }

    /// پرس‌وجوی بی‌نتیجه ذخیره می‌شود تا بعداً به جدول نام‌های جایگزین اضافه شود.
    fn log_miss(&self, query: &str, where_: &str) {
        use std::io::Write;
        let q = query.trim();
        if q.is_empty() {
            return;
        }
        let dir = self.cfg.data_dir();
        if fs::create_dir_all(&dir).is_err() {
            return;
        }
        let line = json!({
            "ts": now_secs(),
            "query": q,
            "normalized": normalize(q),
            "canonical": crate::text::canonical_text(&normalize(q)),
            "where": where_,
        })
        .to_string();
        if let Ok(mut f) = fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(dir.join("rit_bot_misses.jsonl"))
        {
            let _ = writeln!(f, "{}", line);
        }
    }
    pub fn search_report(&self, q: &str) -> (usize, String) {
        let local = self.search_hits(q, 8);
        let used_live = local.is_empty();
        let hits = if used_live { self.search_live(q, 8) } else { local };
        if hits.is_empty() {
            self.log_miss(q, "search_report");
        }
        let canonical = crate::text::canonical_text(&normalize(q));
        let mut lines = vec![
            format!("query: {}", q),
            format!("canonical: {}", canonical),
            format!("results: {}", hits.len()),
            format!("live_channel_search: {}", used_live),
        ];
        for h in &hits {
            lines.push(format!("- {} | {} | source={} | score={:.3} | file={}", h.title, h.link, h.source, h.score, h.has_file));
        }
        lines.push("reply:".to_string());
        lines.push(format_reply(self, &hits));
        (hits.len(), lines.join("\n"))
    }
    pub fn sync_with_site(&self) -> SyncReport {
        SyncReport { error: "همگام‌سازی در نسخه فارسی‌ساز یاب غیرفعال است؛ فهرست‌ها از فایل محلی خوانده می‌شوند.".into(), ..Default::default() }
    }
}

/// Fixes old Archatech channel links (t.me/Archatechfarsisaz/... -> t.me/Archatech_farsisaz/...).
/// آخرین offset ذخیره‌شده؛ تا یک ری‌استارت، همان پیام‌ها دوباره جواب نگیرند.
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

pub fn fix_channel_handle(url: &str) -> String {
    let mut out = url.to_string();
    loop {
        let lower = out.to_ascii_lowercase();
        let (pos, token_len) = match (lower.find("archatehfarsisaz"), lower.find("archatechfarsisaz")) {
            (Some(a), Some(b)) => if a <= b { (a, "archatehfarsisaz".len()) } else { (b, "archatechfarsisaz".len()) },
            (Some(a), None) => (a, "archatehfarsisaz".len()),
            (None, Some(b)) => (b, "archatechfarsisaz".len()),
            (None, None) => break,
        };
        let prefix_start = match lower[..pos].rfind("t.me/") {
            Some(p) => Some(p + 5),
            None => lower[..pos].rfind("telegram.me/").map(|p| p + 12),
        };
        let inside_link = match prefix_start {
            Some(start) => !lower[start..pos].contains('/'),
            None => false,
        };
        if !inside_link { break; }
        out.replace_range(pos..pos + token_len, "Archatech_farsisaz");
    }
    out
}

#[allow(dead_code)]
fn escape_md(text: &str) -> String {
    text.replace('[', "(").replace(']', ")").replace('(', "(").replace(')', ")")
}
fn listing_link(app: &App, v: &Value) -> String {
    app.post_url(v)
}
/// حجم و نسخه‌ای که در فهرست یا متن پست آمده، برای همان یک خط متنی.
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

fn escape_html(text: &str) -> String {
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
    let mut out = String::from("فارسی ساز یاب.\n\n");
    if hits.is_empty() {
        out.push_str("چیزی پیدا نشد.\nاسم بازی رو انگلیسی یا کامل‌تر بنویس؛ مثلاً /rit Red Dead Redemption 2\n\n");
    } else {
        out.push_str("چند تا پیدا کردم :\n\n");
        for (index, h) in hits.iter().enumerate() {
            let label = escape_html(&result_title(h));
            let link = hit_link(h);
            out.push_str(&format!("{}) <a href=\"{}\">{}</a>\n", index + 1, link, label));
        }
        out.push('\n');
    }
    out.push_str("فارسی ساز دیگه میخوای ؟");
    out
}
fn overview(app: &App) -> String {
    let rows = app.synced(false);
    let mut out = if rows.is_empty() { vec!["فهرست فارسی‌سازها هنوز بارگذاری نشده؛ چند لحظه بعد دوباره امتحان کن.".to_string()] } else {
        rows.iter().take(20).map(|v| format!("• {} — {}", clip_first(js(v.get("title")).trim(), 90), listing_link(app, v))).collect()
    };
    let lib = app.library.lock().unwrap();
    if !lib.is_empty() {
        out.push(String::new());
        out.push("در کتابخانه تلگرام:".into());
        for v in lib.iter().rev().take(20) {
            let name = js(v.get("file_name"));
            let first = v.get("names").and_then(|n| n.get(0)).and_then(|x| x.as_str()).unwrap_or("");
            let title = if name.trim().is_empty() { if first.is_empty() { "فایل".to_string() } else { first.to_string() } } else { name };
            out.push(format!("• {}", clip_first(title.trim(), 90)));
        }
    }
    drop(lib);
    out.join("\n")
}
fn deliver(app: &App, api: &Api, chat: &str, game: &str, mid: Option<i64>) -> (Option<String>, i64) {
    let e = match app.match_library(game) {
        Some(e) => e,
        None => return (None, 0),
    };
    let fid = js(e.get("file_id"));
    if fid.trim().is_empty() { return (None, 0); }
    let cap = js(e.get("caption"));
    let first = cap.split('\n').next().unwrap_or("").trim();
    let src = if !first.is_empty() { first.to_string() } else { js(e.get("file_name")) };
    let line = format!("فارسی‌ساز «{}»: {}", clip_first(game, 60), clip_first(src.trim(), 90));
    let from = e.get("chat_id").map(fl).unwrap_or_default();
    let id = e.get("message_id").map(fl).unwrap_or_default();
    if !from.is_empty() && !id.is_empty() {
        let o = api.copy_message(chat, &from, &id, &line, mid);
        if o.ok { return (Some(line), 0); }
        if o.retry_after > 0 { return (None, o.retry_after); }
    }
    let o = api.send_document(chat, fid.trim(), &line, mid);
    if o.ok { return (Some(line), 0); }
    (None, o.retry_after)
}
#[allow(dead_code)]
fn reply_bot(msg: &Value) -> bool {
    let r = match msg.get("reply_to_message") { Some(x) if x.is_object() => x, _ => return false };
    let a = match r.get("from") { Some(x) => x, None => return false };
    if !a.get("is_bot").and_then(|v| v.as_bool()).unwrap_or(false) { return false; }
    let u = js(a.get("username")).trim().to_lowercase();
    u.is_empty() || u == BOT_USERNAME.to_lowercase()
}
fn send(app: &App, api: &Api, chat: &str, body: &str, mid: Option<i64>, prev: &str, action: &str, game: Option<String>) -> Record {
    let tick = app.next_tick(chat);
    let out = body.to_string();
    let _ = prev;
    let o = if out.contains("<a href=") {
        api.send_message_html(chat, &out, mid)
    } else {
        api.send_message_plain(chat, &out, mid)
    };
    if o.ok {
        if app.commit_tick(chat, tick) {
            // تبلیغ خودکار سایت بعد از هر ۱۰ استفاده (PROMO_EVERY) در همان چت
            let _ = api.send_message_plain(chat, PROMO_FA, None);
        }
    }
    Record {
        action: action.into(),
        chat_id: Some(chat.to_string()),
        ok: o.ok,
        error: o.error,
        game,
        retry_after: o.retry_after,
        ..Default::default()
    }
}

// نام بازی را از هر پیام متنی بیرون می‌کشد؛ کلمات پرکننده مثل «فارسی ساز»، «رو داری»، «هست؟»،
// «ترجمه فارسی» و «میخوام» حذف می‌شوند و اگر عبارت فارسی‌ساز بعد از نام بازی آمده باشد هم پیدا می‌شود.
const FALLBACK_COVER: &str = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/fallback.webp";

fn item_cover(v: &Value) -> String {
    for key in ["cover", "image", "cover_url"] {
        let u = js(v.get(key)).trim().to_string();
        if u.starts_with("https://") || u.starts_with("http://") {
            return u;
        }
    }
    if let Some(images) = v.get("images").and_then(|x| x.as_array()) {
        for image in images {
            let u = image.as_str().unwrap_or("").trim();
            if u.starts_with("https://") || u.starts_with("http://") {
                return u.to_string();
            }
        }
    }
    if let Some(appid) = ji(v.get("steam_appid")) {
        if appid > 0 {
            return format!("https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/steam/{}.webp", appid);
        }
    }
    FALLBACK_COVER.to_string()
}

fn hit_from_live(h: LiveHit) -> Hit {
    let channel = h.channel.trim().trim_start_matches('@').to_string();
    let game = h.game.trim().to_string();
    let title = if game.is_empty() {
        format!("فارسی‌ساز {}", if channel.is_empty() { "کانال تلگرام" } else { &channel })
    } else {
        format!("فارسی‌ساز {}", game)
    };
    let source = if channel.is_empty() { "کانال تلگرام".to_string() } else { format!("@{}", channel) };
    let cover = if h.photo.trim().is_empty() { FALLBACK_COVER.to_string() } else { h.photo.clone() };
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
}

fn hit_link(h: &Hit) -> String {
    if !h.link.trim().is_empty() {
        h.link.trim().to_string()
    } else if !h.site_url.trim().is_empty() {
        h.site_url.trim().to_string()
    } else {
        String::new()
    }
}

fn followups_path(cfg: &Config) -> std::path::PathBuf {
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
    fn more_hits(&self, query: &str, seen: &[String], limit: usize, priority: &[String]) -> Vec<Hit> {
        let mut all = self.search_hits_for(query, 30, priority);
        let live = self.search_live_for(query, 30, priority);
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
fn take_more(cfg: &Config, app: &App, chat_id: &str, priority: &[String]) -> Option<(String, Vec<Hit>)> {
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
    let more = app.more_hits(&query, &seen, 5, priority);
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

fn query_game(text: &str) -> String {
    let clean = strip_bot_mention(text);
    if clean.is_empty() {
        return String::new();
    }
    let g = extract_game(&clean);
    if !g.is_empty() && has_query_letters(&g) {
        return g;
    }
    let (req, g2) = analyse_message(&clean);
    if req && !g2.is_empty() && has_query_letters(&g2) {
        return g2;
    }
    if has_topic_mention(&clean) {
        const FILLERS: [&str; 24] = [
            "رو", "را", "داری", "دارد", "داره", "دارید", "دارین", "دارن", "دارند", "داشته",
            "باشه", "هست", "نیست", "وجود", "میخوام", "میخوای", "میخواستم", "لطفا", "ممنون",
            "بفرست", "بده", "بدید", "بدم", "کن",
        ];
        let norm = normalize(&clean);
        let tokens: Vec<&str> = norm
            .split_whitespace()
            .filter(|t| !t.is_empty() && !is_edition_noise(t) && !FILLERS.contains(t))
            .collect();
        let candidate = tokens.join(" ");
        if has_query_letters(&candidate) {
            return candidate;
        }
    }
    String::new()
}

pub fn is_group_finder_request(text: &str) -> bool {
    let clean = strip_bot_mention(text);
    let (req, g) = analyse_message(&clean);
    req && !g.is_empty() && has_query_letters(&g)
}


fn qr_pending_path(cfg: &Config) -> std::path::PathBuf {
    cfg.data_dir().join("rit_bot_qr_pending.json")
}

fn load_qr_pending(cfg: &Config) -> HashMap<String, Value> {
    let raw = fs::read_to_string(qr_pending_path(cfg)).unwrap_or_default();
    if raw.trim().is_empty() {
        return HashMap::new();
    }
    serde_json::from_str::<HashMap<String, Value>>(&raw).unwrap_or_default()
}

fn save_qr_pending(cfg: &Config, map: &HashMap<String, Value>) {
    let dir = cfg.data_dir();
    let _ = fs::create_dir_all(&dir);
    if let Ok(text) = serde_json::to_string(map) {
        let _ = fs::write(qr_pending_path(cfg), text);
    }
}

fn remember_qr_pending(cfg: &Config, chat_id: &str, token: &str) {
    let now = now_secs();
    let mut map = load_qr_pending(cfg);
    map.retain(|_, v| now - v.get("ts").and_then(|x| x.as_i64()).unwrap_or(0) <= 900);
    map.insert(chat_id.to_string(), json!({ "token": token, "ts": now }));
    save_qr_pending(cfg, &map);
}

fn take_qr_pending(cfg: &Config, chat_id: &str) -> Option<String> {
    let now = now_secs();
    let mut map = load_qr_pending(cfg);
    let entry = map.remove(chat_id);
    save_qr_pending(cfg, &map);
    let e = entry?;
    let ts = e.get("ts").and_then(|x| x.as_i64()).unwrap_or(0);
    if now - ts > 600 {
        return None;
    }
    let tok = e.get("token").and_then(|x| x.as_str()).unwrap_or("").trim().to_string();
    if tok.is_empty() { None } else { Some(tok) }
}

fn qr_purpose_fa(purpose: &str) -> &'static str {
    if purpose == "launcher" { "لانچر ریترو" } else { "سایت ریترو" }
}

fn send_contact_request(api: &Api, chat_id: &str, text: &str, reply_to: Option<i64>) -> crate::telegram::ApiResult {
    let markup = json!({
        "keyboard": [[{ "text": "فرستادن شماره موبایل", "request_contact": true }]],
        "resize_keyboard": true,
        "one_time_keyboard": true
    }).to_string();
    let mut params: Vec<(String, String)> = vec![
        ("chat_id".to_string(), chat_id.to_string()),
        ("text".to_string(), text.to_string()),
        ("reply_markup".to_string(), markup),
        ("disable_web_page_preview".to_string(), "true".to_string()),
    ];
    if let Some(rid) = reply_to {
        params.push(("reply_to_message_id".to_string(), rid.to_string()));
    }
    api.call("sendMessage", &params, 20)
}

fn handle_qr_token(app: &Arc<App>, api: &Api, chat_id: &str, ct: &str, mid: Option<i64>, token: &str) -> Record {
    let auth = BotAuth::new(&app.cfg.site_base, &app.cfg.token, &app.cfg.proxy);
    let info = auth.qr_info(token, chat_id);
    if !info.ok {
        let msg = if info.status == 404 {
            "این درخواست ورود پیدا نشد یا منقضی شده؛ از دستگاه یک QR تازه بگیر.".to_string()
        } else if info.error.is_empty() {
            "بررسی درخواست ورود انجام نشد؛ یک بار دیگه QR رو اسکن کن.".to_string()
        } else {
            info.error.clone()
        };
        let rec = send(app, api, chat_id, &msg, mid, "", "auth_qr_info_failed", None);
        app.note(ct, "", "", rec.ok, false, "auth_qr_info_failed", 0);
        return rec;
    }
    let status = crate::auth::body_str(&info.body, "status");
    if status != "pending" {
        let msg = if status == "expired" {
            "این QR منقضی شده؛ از دستگاه یک QR تازه بگیر."
        } else {
            "این QR قبلاً استفاده شده یا لغو شده؛ از دستگاه یک QR تازه بگیر."
        };
        let rec = send(app, api, chat_id, msg, mid, "", "auth_qr_stale", None);
        app.note(ct, "", "", rec.ok, false, "auth_qr_stale", 0);
        return rec;
    }
    let purpose = crate::auth::body_str(&info.body, "purpose");
    let device = qr_purpose_fa(purpose);
    if crate::auth::body_bool(&info.body, "linked") {
        let confirm = auth.qr_confirm(token, chat_id, "");
        if confirm.ok {
            let user = crate::auth::body_str(&confirm.body, "username");
            let created = crate::auth::body_bool(&confirm.body, "created");
            let msg = if created {
                format!("حساب ریترو ساخته شد ({}) و ورود به {} تأیید شد. حالا به دستگاهت برگرد.", user, device)
            } else if !user.is_empty() {
                format!("ورود به {} با حساب {} تأیید شد. حالا به دستگاهت برگرد.", device, user)
            } else {
                format!("ورود به {} تأیید شد. حالا به دستگاهت برگرد.", device)
            };
            let rec = send(app, api, chat_id, &msg, mid, "", "auth_qr_confirm", None);
            app.note(ct, "", "", rec.ok, true, "auth_qr_confirm", 0);
            return rec;
        }
        if crate::auth::detail_code(&confirm.body) == "phone_required" {
            remember_qr_pending(&app.cfg, chat_id, token);
            let msg = format!("برای تأیید ورود به {}، شماره موبایلت رو با دکمهٔ زیر بفرست.", device);
            let outcome = send_contact_request(api, chat_id, &msg, mid);
            let rec = Record {
                action: "auth_qr_need_phone".into(),
                chat_id: Some(chat_id.to_string()),
                ok: outcome.ok,
                error: outcome.error,
                retry_after: outcome.retry_after,
                ..Default::default()
            };
            app.note(ct, "", "", rec.ok, false, "auth_qr_need_phone", 0);
            return rec;
        }
        let msg = if confirm.error.is_empty() {
            "تأیید ورود انجام نشد؛ از دستگاه یک QR تازه بگیر.".to_string()
        } else {
            confirm.error.clone()
        };
        let rec = send(app, api, chat_id, &msg, mid, "", "auth_qr_confirm_failed", None);
        app.note(ct, "", "", rec.ok, false, "auth_qr_confirm_failed", 0);
        return rec;
    }
    remember_qr_pending(&app.cfg, chat_id, token);
    let msg = format!("برای تأیید ورود به {}، شماره موبایلت رو با دکمهٔ زیر بفرست.", device);
    let outcome = send_contact_request(api, chat_id, &msg, mid);
    let rec = Record {
        action: "auth_qr_need_phone".into(),
        chat_id: Some(chat_id.to_string()),
        ok: outcome.ok,
        error: outcome.error,
        retry_after: outcome.retry_after,
        ..Default::default()
    };
    app.note(ct, "", "", rec.ok, false, "auth_qr_need_phone", 0);
    rec
}

fn handle_contact(app: &Arc<App>, api: &Api, msg: &Value, chat_id: &str, ct: &str, mid: Option<i64>) -> Record {
    let contact = match msg.get("contact").filter(|v| v.is_object()) {
        Some(c) => c,
        None => return Record::ignored("no_contact"),
    };
    let from = msg.get("from").cloned().unwrap_or(Value::Null);
    let from_id = ji(from.get("id")).unwrap_or(0);
    let contact_uid = ji(contact.get("user_id")).unwrap_or(0);
    if contact_uid != 0 && from_id != 0 && contact_uid != from_id {
        let rec = send(app, api, chat_id, "فقط شمارهٔ خودت رو با دکمهٔ زیر بفرست.", mid, "", "auth_contact_wrong_user", None);
        app.note(ct, "", "", rec.ok, false, "auth_contact_wrong_user", 0);
        return rec;
    }
    let phone = js(contact.get("phone_number")).trim().to_string();
    if phone.is_empty() {
        return Record::ignored("no_phone");
    }
    let user_id_str = if from_id > 0 { from_id.to_string() } else { String::new() };
    let username = js(from.get("username"));
    let first_name = js(from.get("first_name"));
    let auth = BotAuth::new(&app.cfg.site_base, &app.cfg.token, &app.cfg.proxy);
    let link = auth.telegram_link(chat_id, &user_id_str, &username, &first_name, &phone);
    if !link.ok {
        let msg = if link.error.is_empty() {
            "ثبت شماره انجام نشد؛ یک بار دیگه با دکمهٔ زیر بفرست.".to_string()
        } else {
            link.error.clone()
        };
        let rec = send(app, api, chat_id, &msg, mid, "", "auth_contact_failed", None);
        app.note(ct, "", "", rec.ok, false, "auth_contact_failed", 0);
        return rec;
    }
    let masked = crate::auth::body_str(&link.body, "phone_masked").to_string();
    let has_account = crate::auth::body_bool(&link.body, "has_account");
    let linked_user = crate::auth::body_str(&link.body, "username").to_string();
    if let Some(token) = take_qr_pending(&app.cfg, chat_id) {
        let confirm = auth.qr_confirm(&token, chat_id, &phone);
        if confirm.ok {
            let user = crate::auth::body_str(&confirm.body, "username");
            let created = crate::auth::body_bool(&confirm.body, "created");
            let shown = if user.is_empty() { linked_user.as_str() } else { user };
            let msg = if created {
                format!("حساب ریترو ساخته شد ({}) و ورود تأیید شد. حالا به دستگاهت برگرد.", shown)
            } else if !shown.is_empty() {
                format!("شماره‌ت ثبت شد و ورود با حساب {} تأیید شد. حالا به دستگاهت برگرد.", shown)
            } else {
                "شماره‌ت ثبت شد و ورود تأیید شد. حالا به دستگاهت برگرد.".to_string()
            };
            let rec = send(app, api, chat_id, &msg, mid, "", "auth_qr_confirm", None);
            app.note(ct, "", "", rec.ok, true, "auth_qr_confirm", 0);
            return rec;
        }
        let msg = format!(
            "شماره‌ت ثبت شد ({}). ولی این QR منقضی شده؛ از دستگاه یک QR تازه بگیر و دوباره اسکن کن.",
            masked
        );
        let rec = send(app, api, chat_id, &msg, mid, "", "auth_contact_linked_qr_stale", None);
        app.note(ct, "", "", rec.ok, false, "auth_contact_linked_qr_stale", 0);
        return rec;
    }
    let msg = if has_account && !linked_user.is_empty() {
        format!("شماره‌ت ثبت شد ({}). حالا توی سایت شماره رو بزن تا کد ورود توی همین چت برات بیاد. این شماره به حساب {} وصله.", masked, linked_user)
    } else {
        format!("شماره‌ت ثبت شد ({}). حالا توی سایت شماره رو بزن تا کد ورود توی همین چت برات بیاد؛ اولین ورود حساب ریترو رو می‌سازه.", masked)
    };
    let rec = send(app, api, chat_id, &msg, mid, "", "auth_contact_linked", None);
    app.note(ct, "", "", rec.ok, true, "auth_contact_linked", 0);
    rec
}

pub fn handle_update(app: &Arc<App>, api: &Api, update: &Value) -> Record {
    if update.get("channel_post").map(|v| v.is_object()).unwrap_or(false) { return Record::ignored("channel_post_disabled"); }
    if update.get("chat_member").map(|v| v.is_object()).unwrap_or(false) || update.get("my_chat_member").map(|v| v.is_object()).unwrap_or(false) { return Record::ignored("group_admin_disabled"); }
    let msg = match update.get("message").filter(|v| v.is_object()) { Some(m) => m, None => return Record::ignored("no_message") };
    let chat = match msg.get("chat") { Some(c) if c.is_object() => c, _ => return Record::ignored("no_chat") };
    let chat_id = match chat.get("id") { Some(v) if !v.is_null() => fl(v), _ => return Record::ignored("no_chat") };
    let chat_username = js(chat.get("username")).trim().trim_start_matches('@').to_string();
    let priority = app.cfg.priority_sources_for(&chat_username, &chat_id);
    if msg.get("from").and_then(|s| s.get("is_bot")).and_then(|v| v.as_bool()).unwrap_or(false) { return Record::ignored("from_bot"); }
    let text = js(msg.get("text"));
    let ct = { let t = js(chat.get("type")); if t.is_empty() { "private".into() } else { t } };
    let in_group = ct == "group" || ct == "supergroup";
    let mid = msg.get("message_id").and_then(|v| ji(Some(v)));
    let (cmd, args) = parse_command(&text);
    if ct == "private" && msg.get("contact").map(|v| v.is_object()).unwrap_or(false) {
        return handle_contact(app, api, msg, &chat_id, &ct, mid);
    }
    if cmd == "start" {
        let a = args.trim();
        let qr_token = crate::auth::qr_token_from_arg(a);
        if !qr_token.is_empty() {
            return handle_qr_token(app, api, &chat_id, &ct, mid, &qr_token);
        }
        if a.eq_ignore_ascii_case("phone") {
            let outcome = send_contact_request(
                api,
                &chat_id,
                "برای ورود با شماره موبایل، شماره‌ت رو با دکمهٔ زیر بفرست؛ بعد توی سایت همون شماره رو بزن تا کد ورود توی همین چت برات بیاد.",
                mid,
            );
            let rec = Record {
                action: "auth_phone_link_prompt".into(),
                chat_id: Some(chat_id.clone()),
                ok: outcome.ok,
                error: outcome.error,
                retry_after: outcome.retry_after,
                ..Default::default()
            };
            app.note(&ct, &text, "", rec.ok, false, "auth_phone_link_prompt", 0);
            return rec;
        }
    }
    if cmd == "start" || cmd == "help" {
        let body = if cmd == "start" {
            format!("سلام! من «ریت» هستم، ربات ریترو.\n\nفارسی‌ساز بازی‌ها رو برات پیدا می‌کنم. کافیه اسم بازی رو بنویسی یا سوالت رو بپرسی؛ مثلاً «فارسی ساز GTA رو داری؟»\n\n/rit — فهرست فارسی‌سازها\n/rit نام بازی — فارسی‌ساز رو با لینک پست کانالش می‌ده\n\nسایت: {}", app.cfg.site_base)
        } else {
            format!("کار ریت فقط فارسی‌ساز پیدا کردنه:\nاسم بازی رو بنویس یا سوالت رو بپرس (مثلاً «ترجمه فارسی Hollow Knight رو داری؟») تا بین فارسی‌سازها بگردم و لینک پست کانال رو بدم.\n/rit — فهرست فارسی‌سازهای منتشرشده\n/rit نام بازی — بین فارسی‌سازها می‌گرده و لینک پست کانال رو می‌ده\n\nسایت: {}", app.cfg.site_base)
        };
        let rec = send(app, api, &chat_id, &body, mid, "", &format!("command_{}", cmd), None);
        app.note(&ct, "", "", rec.ok, false, &rec.action, 0);
        return rec;
    }
    if cmd == "rit" {
        if args.trim().to_lowercase() == "reload" {
            let n = app.load_library(true);
            let m = app.synced(true).len();
            let body = format!("فهرست‌ها دوباره خونده شد: {} فایل کتابخانه و {} مورد سایت.", fa_digits(&n.to_string()), fa_digits(&m.to_string()));
            let rec = send(app, api, &chat_id, &body, mid, "", "command_rit_reload", None);
            app.note(&ct, &text, "", rec.ok, false, "command_rit_reload", 0);
            return rec;
        }
        let q = args.trim();
        let mut results = 0usize;
        let mut retry_after = 0i64;
        let (body, preview, sent) = if !q.is_empty() {
            let hits = app.search_site_for(q, 5, &priority);
            results = hits.len();
            remember_followup(&app.cfg, &chat_id, q, &hits);
            let (line_opt, retry) = deliver(app, api, &chat_id, q, mid);
            retry_after = retry;
            let sent = line_opt.is_some();
            let body = match line_opt {
                Some(line) if hits.is_empty() => line,
                Some(line) => format!("{}\n\n{}", line, format_reply(app, &hits)),
                None => format_reply(app, &hits),
            };
            (body, String::new(), sent)
        } else { (overview(app), String::new(), false) };
        let mut rec = send(app, api, &chat_id, &body, mid, &preview, "command_rit", if q.is_empty() { None } else { Some(q.to_string()) });
        rec.file_sent = sent;
        rec.retry_after = rec.retry_after.max(retry_after);
        if q.is_empty() {
            app.note(&ct, "", "", rec.ok, false, "command_rit_list", 0);
        } else {
            app.note(&ct, &text, q, rec.ok, results > 0 || sent, "command_rit", results);
        }
        return rec;
    }
    if !cmd.is_empty() { return Record::ignored("unknown_command"); }
    if text.trim().is_empty() { return Record::ignored("no_text"); }
    if text.chars().count() > 400 { return Record::ignored("too_long"); }
    let clean_msg = strip_bot_mention(&text);
    if is_more_request(&text) {
        if let Some((query, more)) = take_more(&app.cfg, app, &chat_id, &priority) {
            let results = more.len();
            let body = if more.is_empty() {
                "فارسی ساز یاب.\n\nبیشتر از این پیدا نکردم.\n\nفارسی ساز دیگه میخوای ؟".to_string()
            } else {
                format_reply(app, &more)
            };
            let rec = send(app, api, &chat_id, &body, mid, "", "followup_more", Some(query.clone()));
            app.note(&ct, &text, &query, rec.ok, results > 0, "followup_more", results);
            return rec;
        }
    }
    if in_group {
        // Groups: only a clear finder request about فارسی‌ساز gets an answer; reply/@mention alone stays private-chat only.
        let requested = {
            let (req, g) = analyse_message(&clean_msg);
            req && !g.is_empty() && has_query_letters(&g)
        };
        if !requested { return Record::ignored("not_addressed"); }
        let game = query_game(&text);
        if game.is_empty() || !has_query_letters(&game) {
            let talk = small_talk_answer(&text);
            if !talk.is_empty() {
                let rec = send(app, api, &chat_id, talk, mid, "", "small_talk", None);
                app.note(&ct, &text, "", rec.ok, false, "small_talk", 0);
                return rec;
            }
            app.note(&ct, &text, "", false, false, "not_a_request", 0);
            return Record::ignored("not_a_request");
        }
        let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
        let local_hits = app.search_hits_for(&game, 3, &priority);
        let hits = if local_hits.is_empty() && line_opt.is_none() { app.search_live_for(&game, 3, &priority) } else { local_hits };
        let results = hits.len();
        remember_followup(&app.cfg, &chat_id, &game, &hits);
        let sent = line_opt.is_some();
        let (body, preview) = match line_opt {
            Some(line) if hits.is_empty() => (line, String::new()),
            Some(line) => (format!("{}\n\n{}", line, format_reply(app, &hits)), String::new()),
            None => (format_reply(app, &hits), String::new()),
        };
        let mut rec = send(app, api, &chat_id, &body, mid, &preview, "group_reply", Some(game.clone()));
        rec.file_sent = sent;
        rec.retry_after = rec.retry_after.max(retry_after);
        app.note(&ct, &text, &game, rec.ok, results > 0 || sent, "group_reply", results);
        return rec;
    }
    // چت خصوصی: هر پیام متنی معمولی (حتی بدون /rit) پرس‌وجوی فارسی‌ساز حساب می‌شود
    let game = query_game(&text);
    if game.is_empty() || !has_query_letters(&game) {
        let body = "اسم بازی رو بنویس تا فارسی‌سازش رو پیدا کنم؛ مثلاً «فارسی ساز GTA رو داری؟» یا /rit Red Dead Redemption 2";
        let rec = send(app, api, &chat_id, body, mid, "", "private_help", None);
        app.note(&ct, &text, "", rec.ok, false, "private_help", 0);
        return rec;
    }
    let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
    let hits = app.search_site_for(&game, 5, &priority);
    let results = hits.len();
    remember_followup(&app.cfg, &chat_id, &game, &hits);
    let sent = line_opt.is_some();
    let body = match line_opt {
        Some(line) if hits.is_empty() => line,
        Some(line) => format!("{}\n\n{}", line, format_reply(app, &hits)),
        None => format_reply(app, &hits),
    };
    let mut rec = send(app, api, &chat_id, &body, mid, "", "private_query", Some(game.clone()));
    rec.file_sent = sent;
    rec.retry_after = rec.retry_after.max(retry_after);
    app.note(&ct, &text, &game, rec.ok, results > 0 || sent, "private_query", results);
    rec
}

pub fn register_commands(api: &Api) -> bool {
    let commands = json!([
        {"command": "start", "description": "شروع و معرفی ریت"},
        {"command": "rit", "description": "فهرست فارسی‌سازها؛ با نام بازی هم می‌گردد"},
        {"command": "help", "description": "راهنمای ریت"}
    ]).to_string();
    let steps = vec![
        ("setMyCommands", vec![("commands".to_string(), commands)]),
        ("setMyDescription", vec![("description".to_string(), "ریت، ربات فارسی‌ساز یاب ریترو: فارسی‌ساز بازی‌ها را در کانال‌های تلگرام و سایت ریترو پیدا می‌کند.".to_string())]),
        ("setMyShortDescription", vec![("short_description".to_string(), "پیداکننده‌ی فارسی‌ساز بازی‌ها".to_string())]),
    ];
    let mut ok = true;
    for (m, p) in steps {
        let o = api.call(m, &p, 15);
        if !o.ok { ok = false; println!("[rit-bot] {} failed: {}", m, o.error); }
    }
    println!("[rit-bot] registered commands: start, rit, help");
    ok
}
pub fn delete_webhook(api: &Api) -> bool {
    let o = api.call("deleteWebhook", &[("drop_pending_updates".to_string(), "false".to_string())], 15);
    if !o.ok { println!("[rit-bot] deleteWebhook failed: {}", o.error); }
    o.ok
}
fn webhook_conflict(e: &str) -> bool {
    let t = e.to_lowercase();
    t.contains("webhook") && (t.contains("getupdates") || t.contains("conflict") || t.contains("delete"))
}
pub fn run_poll_loop(app: Arc<App>) {
    let token = app.cfg.token.trim().to_string();
    if token.is_empty() { println!("[rit-bot] no token"); return; }
    let api = Api::new(&token, &app.cfg.proxy);
    let _ = delete_webhook(&api);
    let me = api.call("getMe", &[], 15);
    if me.ok {
        let un = me.result.as_ref().and_then(|r| r.get("username")).and_then(|v| v.as_str()).unwrap_or(BOT_USERNAME);
        println!("[rit-bot] polling as @{}", un);
    } else { println!("[rit-bot] getMe failed: {}", me.error); }
    let _ = register_commands(&api);
    println!("[rit-bot] library: {} file(s) indexed", app.load_library(false));
    println!("[rit-bot] listings loaded: {}", app.synced(false).len());
    let mut offset: i64 = App::load_offset(&app.cfg);
    println!("[rit-bot] resuming from update offset {}", offset);
    let mut failures = 0usize;
    loop {
        let mut p: Vec<(String, String)> = vec![("timeout".into(), POLL.to_string()), ("allowed_updates".into(), "[\"message\"]".into())];
        if offset > 0 { p.push(("offset".into(), offset.to_string())); }
        let o = api.call("getUpdates", &p, POLL + 15);
        if !o.ok {
            if webhook_conflict(&o.error) && delete_webhook(&api) { continue; }
            let wait = if o.retry_after > 0 { o.retry_after as u64 } else { RETRY[failures.min(4)] };
            failures += 1;
            println!("[rit-bot] getUpdates failed: {} (retry in {}s)", o.error, wait);
            std::thread::sleep(Duration::from_secs(wait));
            continue;
        }
        failures = 0;
        if let Some(arr) = o.result.as_ref().and_then(|r| r.as_array()) {
            for u in arr {
                if let Some(id) = u.get("update_id").and_then(|v| ji(Some(v))) { if id + 1 > offset { offset = id + 1; } }
                let rec = match std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| handle_update(&app, &api, u))) {
                    Ok(rec) => rec,
                    Err(_) => {
                        println!("[rit-bot] handler panicked; continuing");
                        Record::failed()
                    }
                };
                if rec.action != "ignored" && rec.action != "failed" {
                    println!("[rit-bot] {} chat={:?} ok={} game={:?} file_sent={}", rec.action, rec.chat_id, rec.ok, rec.game, rec.file_sent);
                }
                if rec.retry_after > 0 {
                    let wait = rec.retry_after as u64 + 1;
                    println!("[rit-bot] FloodWait: sleeping {}s", wait);
                    std::thread::sleep(Duration::from_secs(wait));
                }
            }
            App::save_offset(&app.cfg, offset);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn test_config(path: &std::path::Path) -> Config {
        Config {
            token: String::new(),
            enabled: false,
            proxy: String::new(),
            site_base: "https://ritrohub.ir".to_string(),
            library_chat: String::new(),
            library_file: String::new(),
            index_file: String::new(),
            index_off: true,
            extra_file: String::new(),
            channels_extra: Vec::new(),
            sync_url: String::new(),
            sync_key: String::new(),
            sync_interval: 300,
            listings_file: path.to_string_lossy().to_string(),
            groups_file: String::new(),
            group_sources: vec![("farsisazgap".to_string(), vec!["NexusGamesIR".to_string()])],
            insights_file: String::new(),
            insights_off: true,
        }
    }

    #[test]
    fn aliases_normalise_gta_and_persian_spellings() {
        use crate::text::{canonical_text, normalize, similarity};
        assert_eq!(canonical_text("gta v"), canonical_text("gta 5"));
        assert_eq!(canonical_text("GTA VI"), canonical_text("GTA 6"));
        assert_eq!(canonical_text("gta iii"), canonical_text("gta 3"));
        assert_eq!(canonical_text("gta i"), canonical_text("gta 1"));
        assert!(canonical_text("گتا").contains("grand theft auto"));
        assert!(canonical_text("جی تی ای").contains("grand theft auto"));
        assert_eq!(canonical_text("gtav"), canonical_text("gta 5"));
        assert_eq!(canonical_text("هالو نايت"), canonical_text("هالو نایت"));
        assert_eq!(
            canonical_text(&normalize("کانتر\u{200c}۲")),
            canonical_text(&normalize("counter strike 2"))
        );
        assert!(similarity("هالو نایت", "Hollow Knight") > 0.8);
        assert!(similarity("رددید", "Red Dead Redemption 2") >= 0.6);
        assert!(similarity("کانتر", "Counter Strike") >= 0.6);
        assert!(similarity("گتا ۵", "GTA V") >= 0.9);
    }

    #[test]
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
    fn offset_roundtrips_through_json() {
        assert_eq!(offset_from_json(""), 0);
        assert_eq!(offset_from_json("not json"), 0);
        assert_eq!(offset_from_json(&json!({"offset": 4242}).to_string()), 4242);
        assert_eq!(offset_from_json(&json!({"offset": "77"}).to_string()), 77);
    }

    #[test]
    fn query_game_strips_fillers() {
        assert_eq!(query_game("فارسی ساز فلان بازی رو داری؟"), "فلان");
        assert_eq!(query_game("فارسی ساز GTA رو داری؟"), "gta");
        assert_eq!(query_game("GTA فارسی ساز داری؟"), "gta");
        assert_eq!(query_game("ترجمه فارسی Hollow Knight رو میخوام"), "hollow knight");
        assert_eq!(query_game("Red Dead Redemption 2 فارسی ساز هست؟"), "red dead redemption 2");
        assert_eq!(query_game("Hollow Knight فارسی ساز رو داری"), "hollow knight");
        assert_eq!(query_game("فارسی ساز سایبرپانک رو داری"), "سایبرپانک");
        assert_eq!(query_game("Red Dead Redemption 2"), "red dead redemption 2");
        assert_eq!(query_game("@Ritro_peak_bot فارسی ساز GTA رو داری؟"), "gta");
        assert_eq!(query_game("سلام"), "");
    }

    #[test]
    fn format_reply_groups_sources_without_panicking() {
        let hits = vec![
            Hit { id: 1, title: "فارسی ساز Hollow Knight".into(), game: "Hollow Knight".into(), link: "https://t.me/Archatech_farsisaz/56".into(), site_url: "https://ritrohub.ir".into(), source: "ارچاتک".into(), cover: FALLBACK_COVER.into(), size: String::new(), version: String::new(), score: 0.9, has_file: false },
            Hit { id: 2, title: "فارسی ساز Hollow Knight".into(), game: "Hollow Knight".into(), link: "https://t.me/NexusGamesIR/2393".into(), site_url: "https://ritrohub.ir".into(), source: "نکسوس گیم".into(), cover: FALLBACK_COVER.into(), size: String::new(), version: String::new(), score: 0.88, has_file: false },
            Hit { id: 3, title: "فارسی ساز Hollow Knight".into(), game: "Hollow Knight".into(), link: "https://t.me/Archatech_farsisaz/57".into(), site_url: "https://ritrohub.ir".into(), source: "ارچاتک".into(), cover: FALLBACK_COVER.into(), size: String::new(), version: String::new(), score: 0.85, has_file: false },
        ];
        let path = std::env::temp_dir().join(format!("ritro_bot_empty_{}.json", std::process::id()));
        let app = App::new(test_config(&path));
        let body = format_reply(&app, &hits);
        assert!(body.starts_with("فارسی ساز یاب.\n\nچند تا پیدا کردم :\n\n"));
        assert!(body.contains("1) <a href=\"https://t.me/Archatech_farsisaz/56\">"));
        assert!(body.contains("2) <a href=\"https://t.me/NexusGamesIR/2393\">"));
        assert!(body.contains("3) <a href=\"https://t.me/Archatech_farsisaz/57\">"));
        assert!(body.ends_with("\n\nفارسی ساز دیگه میخوای ؟"));
        assert!(!body.contains("از ارچاتک"));
        assert!(!body.contains("از @"));
    }

    #[test]
    fn search_returns_direct_links_from_every_source() {
        let path = std::env::temp_dir().join(format!("ritro_bot_listings_{}.json", std::process::id()));
        let data = json!({"items": [
            {"id": 1, "title": "فارسی ساز Hollow Knight", "game": "Hollow Knight", "post_url": "https://t.me/Archatech_farsisaz/56", "source": "ارچاتک", "has_link": true, "is_release": true},
            {"id": 2, "title": "فارسی ساز Hollow Knight", "game": "Hollow Knight", "post_url": "https://t.me/NexusGamesIR/2393", "source": "نکسوس گیم", "has_link": true, "is_release": true},
            {"id": 3, "title": "فارسی ساز Stray", "game": "Stray", "post_url": "https://t.me/Archatech_farsisaz/140", "source": "ارچاتک", "has_link": true, "is_release": true}
        ]});
        std::fs::write(&path, data.to_string()).unwrap();
        let app = App::new(test_config(&path));
        let hits = app.search_hits("هالونایت", 5);
        assert_eq!(hits.len(), 2);
        let links: Vec<&str> = hits.iter().map(|h| h.link.as_str()).collect();
        assert!(links.contains(&"https://t.me/Archatech_farsisaz/56"));
        assert!(links.contains(&"https://t.me/NexusGamesIR/2393"));
        let body = format_reply(&app, &hits);
        assert!(body.contains("<a href=\"https://t.me/Archatech_farsisaz/56\">"));
        assert!(body.contains("<a href=\"https://t.me/NexusGamesIR/2393\">"));
        assert!(!body.contains("از ارچاتک"));
        assert!(!body.contains("از @"));
        let _ = std::fs::remove_file(&path);
    }

    #[test]
    fn archatech_channel_links_are_canonical() {
        assert_eq!(fix_channel_handle("https://t.me/Archatechfarsisaz/109"), "https://t.me/Archatech_farsisaz/109");
        assert_eq!(fix_channel_handle("https://t.me/Archatech_farsisaz/109"), "https://t.me/Archatech_farsisaz/109");
        assert_eq!(fix_channel_handle("t.me/archatehfarsisaz/56"), "t.me/Archatech_farsisaz/56");
    }

    #[test]
    fn group_only_answers_finder_requests() {
        assert!(is_group_finder_request("فارسی ساز GTA رو داری؟"));
        assert!(is_group_finder_request("@Ritro_peak_bot فارسی ساز Far Cry رو داری؟"));
        assert!(!is_group_finder_request("سلام"));
        assert!(!is_group_finder_request("باشه ممنون"));
        assert!(!is_group_finder_request("عجب بازی خوبی بود"));
    }

    #[test]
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
    fn query_game_drops_sale_word() {
        assert_eq!(query_game("فروش Far Cry"), "far cry");
        assert_eq!(query_game("فروش فارسی‌ساز Far Cry 5"), "far cry 5");
    }

    #[test]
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

    #[test]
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
        assert!(!line.contains('\n'));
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
    }

    #[test]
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
            assert!(!line.contains('\n'));
        }
        let sized = hits.iter().find(|h| h.size == "1.2 GB").expect("listing size is kept");
        assert!(hit_line(sized).contains("1.2 GB"));
        let _ = std::fs::remove_file(&path);
    }


    #[test]
    fn search_filter_drops_edits_performance_and_news_posts() {
        let path = std::env::temp_dir().join(format!("ritro_bot_noise_{}.json", std::process::id()));
        let data = json!({"items": [
            {"id": 101, "title": "ادیت از Red Dead Redemption 2", "game": "Red Dead Redemption 2", "post_url": "https://t.me/x/1", "source": "x", "is_release": true},
            {"id": 102, "title": "Red Dead Redemption 2 روی iphone 18 با 30 فریم اجرا", "game": "Red Dead Redemption 2", "post_url": "https://t.me/x/2", "source": "x", "is_release": true},
            {"id": 103, "title": "فارسی‌ساز Red Dead Redemption 2 در فروشگاه Epic Games رایگان شد!", "game": "Red Dead Redemption 2", "post_url": "https://t.me/x/3", "source": "x", "is_release": true},
            {"id": 104, "title": "فارسی ساز Red Dead Redemption 2", "game": "Red Dead Redemption 2", "post_url": "https://t.me/x/4", "source": "x", "has_link": true, "has_file": true, "is_release": true},
            {"id": 201, "title": "ادیت از GTA 5", "game": "GTA 5", "post_url": "https://t.me/y/1", "source": "y", "is_release": true},
            {"id": 202, "title": "فارسی ساز GTA V", "game": "GTA V", "post_url": "https://t.me/y/2", "source": "y", "has_file": true, "is_release": true},
            {"id": 301, "title": "فارسی ساز Hollow Knight روی iphone با 60 فریم", "game": "Hollow Knight", "post_url": "https://t.me/z/1", "source": "z", "is_release": true},
            {"id": 302, "title": "آموزش نصب فارسی ساز Hollow Knight", "game": "Hollow Knight", "post_url": "https://t.me/z/2", "source": "z", "is_release": true},
            {"id": 303, "title": "فارسی ساز Hollow Knight", "game": "Hollow Knight", "post_url": "https://t.me/z/3", "source": "z", "has_file": true, "is_release": true}
        ]});
        std::fs::write(&path, data.to_string()).unwrap();
        let app = App::new(test_config(&path));
        let rdr = app.search_hits("Red Dead Redemption 2", 8);
        assert_eq!(rdr.len(), 1);
        assert_eq!(rdr[0].id, 104);
        let gta = app.search_hits("Gta 5", 8);
        assert_eq!(gta.len(), 1);
        assert_eq!(gta[0].id, 202);
        let hk = app.search_hits("Hollow Knight", 8);
        assert_eq!(hk.len(), 1);
        assert_eq!(hk[0].id, 303);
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
        assert!(body.contains("1) <a href=\"https://t.me/Archatech_farsisaz/56\">فارسی ساز Hollow Knight</a>"));
        assert!(body.contains("فارسی ساز دیگه میخوای ؟"));
        assert!(!body.contains("]("), "no markdown links");
        assert!(!body.contains("!["));
        assert!(!body.contains("900 MB"));
        let _ = std::fs::remove_file(&path);
    }

    #[test]
    fn channel_parsing_and_priority_match() {
        assert_eq!(channel_from_link("https://t.me/NexusGamesIR/9411"), "NexusGamesIR");
        assert_eq!(channel_from_link("https://telegram.me/NexusGamesIR/9?x=1"), "NexusGamesIR");
        assert_eq!(channel_from_link("https://ritrohub.ir/12"), "");
        let h = Hit {
            id: 37,
            title: "فارسی ساز ULTRAKILL".into(),
            game: "ULTRAKILL".into(),
            link: "https://t.me/NexusGamesIR/9411".into(),
            site_url: "https://ritrohub.ir".into(),
            source: "نکسوس گیم".into(),
            cover: FALLBACK_COVER.into(),
            size: String::new(),
            version: String::new(),
            score: 0.9,
            has_file: false,
        };
        assert!(source_channel_matches(&h, &["NexusGamesIR".to_string()]));
        assert!(!source_channel_matches(&h, &["Archatech_farsisaz".to_string()]));
        let alias_only = Hit { link: "https://ritrohub.ir/1".into(), ..h.clone() };
        assert!(source_channel_matches(&alias_only, &["nexusgamesir".to_string()]));
    }

    #[test]
    fn farsisazgap_prefers_nexus_and_falls_back() {
        let path = std::env::temp_dir().join(format!("ritro_bot_nexus_{}.json", std::process::id()));
        let data = json!({"items": [
            {"id": 1, "title": "فارسی ساز Hollow Knight", "game": "Hollow Knight", "post_url": "https://t.me/Archatech_farsisaz/56", "source": "ارچاتک", "has_link": true, "is_release": true},
            {"id": 2, "title": "فارسی ساز Hollow Knight", "game": "Hollow Knight", "post_url": "https://t.me/NexusGamesIR/2393", "source": "نکسوس گیم", "has_link": true, "is_release": true},
            {"id": 3, "title": "فارسی ساز Stray", "game": "Stray", "post_url": "https://t.me/Archatech_farsisaz/140", "source": "ارچاتک", "has_link": true, "is_release": true}
        ]});
        std::fs::write(&path, data.to_string()).unwrap();
        let app = App::new(test_config(&path));
        let prio = app.cfg.priority_sources_for("farsisazgap", "-1001234567890");
        assert_eq!(prio, vec!["NexusGamesIR".to_string()]);
        assert!(app.cfg.priority_sources_for("othergroup", "-100999").is_empty());
        let by_id = app.cfg.priority_sources_for("", "-1001234567890");
        assert!(by_id.is_empty(), "id not configured");
        let hk = app.search_hits_for("Hollow Knight", 5, &prio);
        assert_eq!(hk.len(), 1);
        assert!(hk[0].link.contains("t.me/NexusGamesIR/2393"));
        let stray = app.search_hits_for("Stray", 5, &prio);
        assert_eq!(stray.len(), 1);
        assert!(stray[0].link.contains("t.me/Archatech_farsisaz/140"));
        let no_prio = app.search_hits("Hollow Knight", 5);
        assert_eq!(no_prio.len(), 2);
        let _ = std::fs::remove_file(&path);
    }
}
