//! Live Telegram channel search for the Persian-localization finder bot.
//!
//! Reads the public preview pages (`https://t.me/s/<channel>?q=<term>`) of the
//! source channels, parses posts (text, direct post URL, attached cover photo) and
//! scores them against the user's game query with the same matcher as the site
//! listings. Used when a query has no match in `Bot/data/rit_bot_site_library.json`.

use crate::config::Config;
use crate::telegram::{build_client, pct_encode};
use crate::text::{best_score, canonical_text, clip_first, extract_game, normalize, similarity, MATCH_THRESHOLD};
use regex::Regex;
use std::collections::{HashMap, HashSet};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

pub const USER_AGENT: &str = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36 RitroBot/1.0";
pub const FETCH_TIMEOUT: u64 = 8;
pub const CACHE_SECONDS: u64 = 300;

fn re_public_post_url() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"https?://t\.me/[A-Za-z][A-Za-z0-9_]{2,64}/\d+(?:[?&#]\S*)?").unwrap())
}

pub fn preview_url_from_body(body: &str, site_hits: &[String]) -> String {
    if let Some(m) = re_public_post_url().find(body) {
        return crate::bot::fix_channel_handle(m.as_str());
    }
    for url in site_hits {
        let u = url.trim();
        if u.starts_with("http://") || u.starts_with("https://") {
            return u.to_string();
        }
    }
    String::new()
}

#[derive(Clone, Debug)]
pub struct LivePost {
    pub id: i64,
    pub url: String,
    pub text: String,
    pub photo: String,
    pub has_file: bool,
    pub has_link: bool,
}

#[derive(Clone, Debug)]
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
}

fn re_post_anchor() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r#"data-post="([A-Za-z0-9_]+)/(\d+)""#).unwrap())
}
fn re_any_tag() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"<[^>]+>").unwrap())
}
fn re_br() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)<\s*br\s*/?\s*>").unwrap())
}
fn re_block_end() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)<\s*/\s*(?:p|div|li|blockquote)\s*>").unwrap())
}
fn re_photo_url() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r#"(?i)background-image:url\(['"]?((?:https?:)?//[^'")\s]+)"#).unwrap())
}
fn re_fa_marker() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)فارسی[\s\u{200b}-\u{200f}\u{0640}]*ساز").unwrap())
}
fn re_doc_mark() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r#"(?i)class="[^"]*tgme_widget_message_document"#).unwrap())
}
fn re_promo_title() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"فهرست|لیست|آرشیو|ارشیو|تریلر|تیزر|اطلاعیه|اخبار|تبلیغ|آموزش|قرعه|نظرسنجی|پیش\s*نمایش").unwrap())
}

fn re_news_hard() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)تفاوت|تأثیر|تاثیر|بررسی|دلیل|اخبار|خبرگزاری|تریلر|تیزر|مقایسه|بهترین|بدترین|بنچمارک|benchmark|dlss|fsr|ray[-\s]*trac\w*|raytraced|ری\s*تریسینگ|گیم\s*پلی|گیم‌پلی|تغییرات|دوبله|صداگذاری|ریویو|نقد").unwrap())
}
/// عنوان خبری (رایگان شد، کرک شد، بزودی، پیش‌فروش…) وقتی فایل همراهش نیست.
fn re_news_title() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)رایگان\s*شد|کرک\s*شد|کرک\s+شده|توسط\s+[A-Za-z0-9_]+\s+کرک|لو\s*رفت|لیک\s*شد|خبر\s*فوری|#خبر|تاریخ\s*انتشار|بزودی|به\s*زودی|پیش[\s\u{200c}]*فروش|تخفیف|حراج|فروشگاه\s*epic|epic\s*games|در\s*کانال\s*قرار\s*دارد|لیکر|شایعه|شایعات|اینسایدر|insider|گفته\s*کاملاً|پورت\s*شده|فروش\s*داشته|میلیون\s*فروش|پرفروش|بیش\s*از\s*\d+\s*میلیون").unwrap())
}
/// ادیت، کلیپ، میم و ویدیوی ساده؛ فارسی‌ساز قابل دانلود نیست.
fn re_edit_hard() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)ادیت|فان[\s\u{200c}]*ادیت|کلیپ|\bمیم\b|\bطنز\b|خنده[\s\u{200c}]*دار|(?:^|[^a-z])(?:edits?|clips?|montage|memes?|funny|reels?|tiktok|short\s+video)(?:[^a-z]|$)|ویدیو|ویدئو").unwrap())
}
/// ویدیوی محض عملکرد/فریم روی گوشی و کنسول، نه پست دانلود.
fn re_perf_hard() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)فریم|frame\s*rate|fps|بنچمارک|benchmark|نرخ\s*فریم|فریم[\s\u{200c}]*ریت|آیفون|iphone|روی\s*(?:موبایل|گوشی|لپ[\s\u{200c}]*تاپ|کنسول|ps[45]|xbox|اندروید)|با\s*\d+\s*فریم|اجرا\s*(?:شد|میشه|می‌شه|در\s*حال)|تست\s*(?:گرافیک|عملکرد|بازی)|گرافیک\s*روی|(?:ultra|low|high)\s*\d+\s*fps").unwrap())
}
/// آموزش و راهنمای نصب/استفاده؛ خود فایل فارسی‌ساز نیست.
fn re_tutorial_hard() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)آموزش|اموزش|tutorial|how\s*to|راهنمای\s*(?:نصب|دانلود|استفاده|کامل)|چطور|طریقه\s*(?:نصب|دانلود|استفاده)|نصب\s*و\s*راه[\s\u{200c}]*اندازی").unwrap())
}
fn re_news_soft() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)حجم|تبدیل|نظرسنجی|لو\s*رفت|\bلیک\b|leak|crack|تاریخ\s*انتشار|پیش[\s\u{200c}]*فروش|pre[\s-]*order|تخفیف|حراج|discount|بزودی|به\s*زودی|رایگان|epic\s*games|فروشگاه").unwrap())
}
fn re_download() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)دانلود|فایل|لینک|نسخه|\.(?:rar|zip|7z|part\d)|پیوست|دریافت").unwrap())
}

/// پست خبری، ادیت/کلیپ، ویدیوی فریم‌گیری، آموزشی یا میم، فارسی‌ساز قابل دانلود نیست.
pub fn is_noise_post(title: &str, full: &str, has_file: bool) -> bool {
    if re_news_hard().is_match(title)
        || re_edit_hard().is_match(title)
        || re_perf_hard().is_match(title)
        || re_tutorial_hard().is_match(title)
    {
        return true;
    }
    if re_news_title().is_match(title) && !has_file {
        return true;
    }
    if has_file || re_download().is_match(full) {
        return false;
    }
    // بدون هیچ نشانه دانلود در متن، متن خبری/ادیتی/آموزشی هم پذیرفته نیست.
    if re_news_hard().is_match(full)
        || re_edit_hard().is_match(full)
        || re_perf_hard().is_match(full)
        || re_tutorial_hard().is_match(full)
    {
        return true;
    }
    re_news_soft().is_match(full) || re_news_soft().is_match(title)
}

/// عنوان پست باید خودِ بازی را صدا بزند، نه یک اشاره در وسط متن.
/// اعداد جستجو و عنوان باید یکی باشند؛ GTA 5 با پست GTA IV جور نیست.
fn digits_of(text: &str) -> String {
    crate::text::version_digits(text)
}

pub fn title_matches(needle: &str, title: &str, game: &str) -> bool {
    let hay = normalize(&format!("{} {}", title, game));
    let query_digits = digits_of(needle);
    if !query_digits.is_empty() && query_digits != digits_of(&hay) {
        return false;
    }
    let hay_canon = crate::text::canonical_text(&hay);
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
    let compact_needle = crate::text::compact(&crate::text::canonical_text(needle));
    if !compact_needle.is_empty() && hay_words.contains(compact_needle.as_str()) {
        return true;
    }
    if tokens.len() == 1 {
        return hits == 1 || similarity(needle, &hay) >= 0.75;
    }
    hits * 2 >= tokens.len()
}

fn re_size() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)(\d+(?:[.,]\d+)?\s*(?:گیگابایت|مگابایت|گیگ|مگ|GB|MB))").unwrap())
}
fn re_version() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)(?:نسخه|version|ver\.?|v)[^\d\n]{0,16}(\d+(?:\.\d+){1,3})").unwrap())
}

/// حجم فایل از متن پست، با واحد یکدست (1.2 GB).
pub fn size_from_text(text: &str) -> String {
    let Some(cap) = re_size().captures(text) else { return String::new(); };
    let raw = cap.get(1).map(|m| m.as_str()).unwrap_or("").trim();
    if raw.is_empty() {
        return String::new();
    }
    let flat = raw.split_whitespace().collect::<Vec<_>>().join(" ").replace(',', ".");
    let lower = flat.to_lowercase();
    for unit in ["gb", "mb"] {
        if lower.ends_with(unit) {
            let cut = flat.len() - unit.len();
            return format!("{} {}", flat[..cut].trim_end(), unit.to_uppercase());
        }
    }
    flat
}

/// نسخه بازی از متن پست، مثل «1.4.3».
pub fn version_from_text(text: &str) -> String {
    re_version()
        .captures(text)
        .and_then(|c| c.get(1).map(|m| m.as_str().trim().to_string()))
        .unwrap_or_default()
}

fn html_unescape(s: &str) -> String {
    s.replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&quot;", "\"")
        .replace("&#39;", "'")
        .replace("&apos;", "'")
        .replace("&nbsp;", " ")
        .replace("&zwnj;", "\u{200c}")
}

pub fn strip_tags(fragment: &str) -> String {
    let text = re_br().replace_all(fragment, "\n");
    let text = re_block_end().replace_all(&text, "\n");
    let text = re_any_tag().replace_all(&text, "");
    let text = html_unescape(&text).replace('\r', "");
    let mut out: Vec<String> = Vec::new();
    for line in text.split('\n') {
        let norm = line.split_whitespace().collect::<Vec<_>>().join(" ");
        if norm.is_empty() && (out.is_empty() || out.last().map(|s| s.is_empty()).unwrap_or(false)) {
            continue;
        }
        out.push(norm);
    }
    out.join("\n").trim().to_string()
}

fn div_inner(block: &str, marker: &str) -> String {
    let Some(start) = block.find(marker) else { return String::new(); };
    let Some(open_end) = block[start..].find('>') else { return String::new(); };
    let body_start = start + open_end + 1;
    let body = &block[body_start..];
    let mut depth = 1usize;
    for cap in Regex::new(r"(?i)<\s*(/?)\s*div\b[^>]*>").unwrap().captures_iter(body) {
        let closing = cap.get(1).map(|m| !m.as_str().is_empty()).unwrap_or(false);
        if closing {
            depth = depth.saturating_sub(1);
        } else {
            depth += 1;
        }
        if depth == 0 {
            if let Some(m0) = cap.get(0) {
                return body[..m0.start()].to_string();
            }
        }
    }
    body.to_string()
}

pub fn message_text(block: &str) -> String {
    for marker in ["class=\"tgme_widget_message_text", "js-message_text"] {
        let inner = div_inner(block, marker);
        if !inner.trim().is_empty() {
            return strip_tags(&inner);
        }
    }
    String::new()
}

/// File name of the attached document in a channel preview post.
pub fn document_title(block: &str) -> String {
    let inner = div_inner(block, "tgme_widget_message_document_title");
    strip_tags(&inner).trim().to_string()
}

pub fn photo_url(block: &str) -> String {
    let Some(cap) = re_photo_url().captures(block) else { return String::new(); };
    let Some(m) = cap.get(1) else { return String::new(); };
    let raw = html_unescape(m.as_str().trim());
    if raw.starts_with("//") {
        format!("https:{}", raw)
    } else if raw.starts_with("http://") || raw.starts_with("https://") {
        raw
    } else {
        String::new()
    }
}

fn has_localization_marker(text: &str) -> bool {
    re_fa_marker().is_match(&text.replace('ي', "ی").replace('ك', "ک"))
}

pub fn parse_posts(page: &str, channel: &str) -> Vec<LivePost> {
    let anchors: Vec<(usize, String, i64)> = re_post_anchor()
        .captures_iter(page)
        .filter_map(|cap| {
            let m0 = cap.get(0)?;
            let name = cap.get(1)?.as_str().to_string();
            let id = cap.get(2)?.as_str().parse::<i64>().ok()?;
            Some((m0.start(), name, id))
        })
        .collect();
    let mut posts: Vec<LivePost> = Vec::new();
    let mut seen: HashSet<i64> = HashSet::new();
    for index in 0..anchors.len() {
        let (start, name, post_id) = anchors[index].clone();
        if !name.eq_ignore_ascii_case(channel) || seen.contains(&post_id) {
            continue;
        }
        let end = if index + 1 < anchors.len() { anchors[index + 1].0 } else { page.len() };
        let block = &page[start..end];
        let mut text = message_text(block);
        let file_name = document_title(block);
        if !file_name.is_empty() && !text.contains(&file_name) {
            text = if text.is_empty() {
                file_name
            } else {
                format!("{}\n{}", file_name, text)
            };
        }
        if text.is_empty() {
            continue;
        }
        if re_promo_title().is_match(&text) && !re_fa_marker().is_match(&text) {
            continue;
        }
        seen.insert(post_id);
        let photo = photo_url(block);
        posts.push(LivePost {
            id: post_id,
            url: format!("https://t.me/{}/{}", channel, post_id),
            text,
            photo,
            has_file: re_doc_mark().is_match(block),
            has_link: block.contains("http://") || block.contains("https://"),
        });
    }
    posts.sort_by_key(|p| p.id);
    posts
}

pub fn query_url(channel: &str, query: &str) -> String {
    format!("https://t.me/s/{}?q={}", channel, pct_encode(query.trim()))
}

/// Search terms for a query: the normalized original plus its canonical (alias-expanded)
/// form, so «هالونایت» searches both the Persian spelling and "hollow knight".
pub fn search_terms(query: &str) -> Vec<String> {
    let base = normalize(query);
    let mut terms: Vec<String> = Vec::new();
    let mut push = |value: String| {
        let t = value.trim().to_string();
        if t.chars().count() >= 2 && !terms.iter().any(|x: &String| x.to_lowercase() == t.to_lowercase()) {
            terms.push(t);
        }
    };
    push(base.clone());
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

fn re_title_size() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)\d+(?:[.,]\d+)?\s*(?:گیگابایت|مگابایت|گیگ|مگ|gb|mb|kb)").unwrap())
}
fn re_title_part() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)\bpart[\s._-]*\d+\b").unwrap())
}
fn re_title_ext() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)\.(?:zip|rar|7z|exe|apk|iso)").unwrap())
}
fn re_title_decimal() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"\d+\.\d+").unwrap())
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
    let first = text.split('\n').map(|l| l.trim()).find(|l| !l.is_empty()).unwrap_or("");
    let cleaned = strip_title_noise(first);
    let g = extract_game(&cleaned);
    let value = if g.is_empty() { cleaned } else { g };
    let core = crate::text::core_text(&value);
    let value = if core.is_empty() { value } else { core };
    clip_first(value.trim_matches(|c: char| " -–—:،,.•🎮⁺₊⊰⊱".contains(c)), 70)
}

fn score_posts(query: &str, channel: &str, posts: &[LivePost], limit: usize) -> Vec<LiveHit> {
    let needle = normalize(query);
    if needle.is_empty() { return Vec::new(); }
    let mut scored: Vec<(f64, bool, i64, LiveHit)> = Vec::new();
    for post in posts {
        if post.text.trim().is_empty() { continue; }
        let title = post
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
        // فقط پست دانلود/معرفی فارسی‌ساز؛ ادیت، کلیپ و ویدیوی «اجرا روی گوشی» جواب نیست.
        if !has_rel && !download {
            continue;
        }
        if download {
            score += 0.12;
        }
        if has_rel {
            score += 0.03;
        }
        let hit = LiveHit {
            id: post.id,
            url: post.url.clone(),
            game: if game.is_empty() { query.trim().to_string() } else { game },
            channel: channel.to_string(),
            photo: post.photo.clone(),
            size: size_from_text(&post.text),
            version: version_from_text(&post.text),
        };
        scored.push((score, post.has_file, post.id, hit));
    }
    scored.sort_by(|a, b| {
        b.0.partial_cmp(&a.0).unwrap_or(std::cmp::Ordering::Equal)
            .then(b.1.cmp(&a.1))
            .then(b.2.cmp(&a.2))
    });
    let mut seen: HashSet<String> = HashSet::new();
    let mut out: Vec<LiveHit> = Vec::new();
    for (_, _, _, hit) in scored {
        let key = format!("{}|{}", normalize(&hit.game), normalize(&hit.channel));
        if !seen.insert(key) { continue; }
        out.push(hit);
        if out.len() >= limit.max(1) { break; }
    }
    out
}

fn fetch_page(client: &reqwest::blocking::Client, url: &str) -> Option<String> {
    if let Ok(resp) = client
        .get(url)
        .header("User-Agent", USER_AGENT)
        .header("Accept", "text/html,application/xhtml+xml")
        .header("Accept-Language", "fa,en;q=0.8")
        .header("Cache-Control", "no-cache")
        .send()
    {
        if let Ok(text) = resp.text() {
            if !text.trim().is_empty() && text.contains("tgme_widget_message") {
                return Some(text);
            }
        }
    }
    // Fallback mirror when t.me is blocked or slow.
    let mirror = format!("https://r.jina.ai/{}", url);
    if let Ok(resp) = client
        .get(&mirror)
        .header("User-Agent", USER_AGENT)
        .header("Accept", "text/html")
        .header("X-Return-Format", "html")
        .send()
    {
        if let Ok(text) = resp.text() {
            if text.contains("tgme_widget_message") {
                return Some(text);
            }
        }
    }
    None
}

fn cache() -> &'static Mutex<HashMap<String, (Instant, Vec<LiveHit>)>> {
    static C: OnceLock<Mutex<HashMap<String, (Instant, Vec<LiveHit>)>>> = OnceLock::new();
    C.get_or_init(|| Mutex::new(HashMap::new()))
}

pub fn clear_live_cache() {
    if let Ok(mut g) = cache().lock() {
        g.clear();
    }
}

fn channel_in_priority(channel: &str, priority: &[String]) -> bool {
    let ch = channel.trim().trim_start_matches('@');
    if ch.is_empty() {
        return false;
    }
    priority.iter().any(|p| {
        let p = p.trim().trim_start_matches('@');
        !p.is_empty() && p.eq_ignore_ascii_case(ch)
    })
}

/// If the preferred source(s) returned anything, keep only those hits;
/// otherwise fall back to the hits from every other channel.
fn apply_channel_priority(hits: Vec<LiveHit>, priority: &[String]) -> Vec<LiveHit> {
    if priority.is_empty() || hits.is_empty() {
        return hits;
    }
    let preferred: Vec<LiveHit> = hits
        .iter()
        .filter(|h| channel_in_priority(&h.channel, priority))
        .cloned()
        .collect();
    if preferred.is_empty() { hits } else { preferred }
}

pub fn live_search(cfg: &Config, query: &str, limit: usize) -> Vec<LiveHit> {
    live_search_priority(cfg, query, limit, &[])
}

pub fn live_search_priority(cfg: &Config, query: &str, limit: usize, priority: &[String]) -> Vec<LiveHit> {
    let prio_key: Vec<String> = priority
        .iter()
        .map(|p| p.trim().trim_start_matches('@').to_lowercase())
        .filter(|p| !p.is_empty())
        .collect();
    let key = format!("{}|{}|{}", normalize(query), limit, prio_key.join(","));
    if let Ok(g) = cache().lock() {
        if let Some((at, hits)) = g.get(&key) {
            if at.elapsed().as_secs() < CACHE_SECONDS {
                return hits.clone();
            }
        }
    }
    let terms = search_terms(query);
    if terms.is_empty() {
        return Vec::new();
    }
    let mut channels = cfg.archive_channels();
    for p in &prio_key {
        if !channels.iter().any(|x| x.eq_ignore_ascii_case(p)) {
            channels.insert(0, p.clone());
        }
    }
    let client = match build_client(FETCH_TIMEOUT.max(1), &cfg.proxy) {
        Ok(c) => c,
        Err(_) => return Vec::new(),
    };
    let mut tasks: Vec<(String, String)> = Vec::new();
    for channel in &channels {
        for term in &terms {
            tasks.push((channel.clone(), term.clone()));
        }
    }
    let mut collected: Vec<LiveHit> = Vec::new();
    let deadline = Instant::now() + Duration::from_secs(18);
    std::thread::scope(|scope| {
        let mut handles = Vec::new();
        for (channel, term) in tasks.into_iter() {
            let c = client.clone();
            handles.push(scope.spawn(move || {
                let url = query_url(&channel, &term);
                let page = fetch_page(&c, &url)?;
                let posts = parse_posts(&page, &channel);
                if posts.is_empty() { return None; }
                Some(score_posts(query, &channel, &posts, limit.max(4)))
            }));
        }
        for handle in handles {
            let remaining = deadline.saturating_duration_since(Instant::now());
            if remaining.is_zero() {
                continue;
            }
            if let Ok(Some(mut hits)) = handle.join() {
                collected.append(&mut hits);
            }
        }
    });
    let mut collected = apply_channel_priority(collected, &prio_key);
    collected.sort_by(|a, b| {
        let sa = similarity(query, &a.game);
        let sb = similarity(query, &b.game);
        sb.partial_cmp(&sa).unwrap_or(std::cmp::Ordering::Equal)
            .then(a.id.cmp(&b.id))
    });
    let mut seen_url: HashSet<String> = HashSet::new();
    let mut out: Vec<LiveHit> = Vec::new();
    for hit in collected {
        if !seen_url.insert(hit.url.clone()) { continue; }
        out.push(hit);
        if out.len() >= limit.max(1) { break; }
    }
    if let Ok(mut g) = cache().lock() {
        if g.len() > 256 {
            g.clear();
        }
        g.insert(key, (Instant::now(), out.clone()));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn priority_channel_wins_and_others_fallback() {
        let mk = |channel: &str, id: i64| LiveHit {
            id,
            url: format!("https://t.me/{}/{}", channel, id),
            game: "Hollow Knight".into(),
            channel: channel.into(),
            photo: String::new(),
            size: String::new(),
            version: String::new(),
        };
        let hits = vec![mk("Archatech_farsisaz", 56), mk("NexusGamesIR", 2393)];
        let only = apply_channel_priority(hits.clone(), &["NexusGamesIR".to_string()]);
        assert_eq!(only.len(), 1);
        assert_eq!(only[0].channel, "NexusGamesIR");
        let fallback = apply_channel_priority(
            vec![mk("Archatech_farsisaz", 56)],
            &["NexusGamesIR".to_string()],
        );
        assert_eq!(fallback.len(), 1);
        assert_eq!(fallback[0].channel, "Archatech_farsisaz");
        let none = apply_channel_priority(hits, &[]);
        assert_eq!(none.len(), 2);
    }

    const PAGE: &str = r#"
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="Archatech_farsisaz/56">
<a class="tgme_widget_message_photo_wrap" style="background-image:url('https://cdn4.telegram-cdn.org/file/a.jpg')"></a>
<div class="tgme_widget_message_text js-message_text">فارسی ساز Hollow Knight<br>برای PC</div>
<div class="tgme_widget_message_document_wrapper"><div class="tgme_widget_message_document_title">HollowKnight-Farsi.rar</div></div>
</div></div>
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="NexusGamesIR/2393">
<a class="tgme_widget_message_photo_wrap" style="background-image:url('//cdn4.telegram-cdn.org/file/b.jpg')"></a>
<div class="tgme_widget_message_text js-message_text">⁺₊ بازی کاملاً فارسی‌شده ⊰ Angel Engine ⊱<br>دانلود از ربات: https://t.me/NexusGamesIR_bot?start=1</div>
</div></div>
"#;

    #[test]
    fn parse_posts_extracts_direct_link_and_cover() {
        let posts = parse_posts(PAGE, "Archatech_farsisaz");
        assert_eq!(posts.len(), 1);
        assert_eq!(posts[0].id, 56);
        assert_eq!(posts[0].url, "https://t.me/Archatech_farsisaz/56");
        assert!(posts[0].text.contains("Hollow Knight"));
        assert!(posts[0].has_file);
        assert_eq!(posts[0].photo, "https://cdn4.telegram-cdn.org/file/a.jpg");
    }

    #[test]
    fn announcement_with_photo_keeps_link_and_photo() {
        let posts = parse_posts(PAGE, "NexusGamesIR");
        assert_eq!(posts.len(), 1);
        assert_eq!(posts[0].id, 2393);
        assert!(posts[0].has_link);
        assert_eq!(posts[0].photo, "https://cdn4.telegram-cdn.org/file/b.jpg");
        assert!(posts[0].text.contains("Angel Engine"));
    }

    #[test]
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

    #[test]
    fn score_posts_matches_query_with_direct_link() {
        let posts = parse_posts(PAGE, "Archatech_farsisaz");
        let hits = score_posts("Hollow Knight", "Archatech_farsisaz", &posts, 5);
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].url, "https://t.me/Archatech_farsisaz/56");
        assert_eq!(hits[0].photo, "https://cdn4.telegram-cdn.org/file/a.jpg");
    }

    const NEWS_PAGE: &str = r#"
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
        assert!(is_noise_post("دوبله بازی GTA V", "دوبله بازی GTA V حجم 1 گیگابایت", false));
        assert!(is_noise_post("نسخه GTA V تبدیل به بدترین نسخه", "ریویو های بازی میکس شده", false));
        assert!(is_noise_post("تفاوت قابلیت Ray-Traced Global Illumination", "تفاوت Ray-Traced", false));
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
    fn size_and_version_read_from_post_text() {
        let text = "فارسی ساز Hollow Knight\nحجم: 1.8 GB\nنسخه بازی: 1.5.78";
        assert_eq!(size_from_text(text), "1.8 GB");
        assert_eq!(version_from_text(text), "1.5.78");
        assert_eq!(size_from_text("بدون حجم"), "");
        assert_eq!(version_from_text("بدون نسخه"), "");
    }

    #[test]
    fn query_url_encodes_space_and_persian() {
        let u = query_url("NexusGamesIR", "Hollow Knight");
        assert!(u.starts_with("https://t.me/s/NexusGamesIR?q="));
        assert!(u.contains("Hollow"));
        assert!(!u.contains(' '));
    }

    #[test]
    fn edits_performance_tutorials_and_news_are_noise() {
        assert!(is_noise_post("ادیت از Red Dead Redemption", "ادیت از Red Dead Redemption", false));
        assert!(is_noise_post("Red Dead Redemption 2 روی iphone 18 با 30 فریم اجرا", "Red Dead Redemption 2", false));
        assert!(is_noise_post("فارسی‌ساز GTA V روی iPhone 18 با 50 فریم", "دانلود", true));
        assert!(is_noise_post("آموزش نصب فارسی ساز Hollow Knight", "راهنمای نصب", false));
        assert!(is_noise_post("فارسی‌ساز Out of Sight در فروشگاه Epic Games رایگان شد!", "لینک دریافت بازی", false));
        assert!(is_noise_post("فارسی ساز FarCry 5 بزودی منتشر میشود", "خبر", false));
        assert!(is_noise_post("فارسی‌ساز لیکر معروف راکستار natethehate گفته کاملاً از پورت شده", "خبر", false));
        assert!(is_noise_post("فارسی‌ساز gta v بیش از 215 میلیون فروش داشته", "خبر", false));
        assert!(!is_noise_post("فارسی ساز GTA V", "نسخه 1.2 فایل", false));
        assert!(!is_noise_post("فارسی ساز Hollow Knight", "برای PC", true));
        assert!(!is_noise_post("فارسی‌ساز فارسی‌ساز کامل Modern Warfare 4 منتشر شد!", "فارسی‌ساز کامل", true));
        assert!(!is_noise_post("فارسی‌ساز ULTRAKILL", "کانال فارسی ساز رایگان لینک دانلود", false));
    }

    #[test]
    fn ori_query_is_not_matched_by_other_titles() {
        assert!(!title_matches("Ori and the Blind Forest", "فارسی ساز Forest", "Forest"));
        assert!(!title_matches("Ori", "فارسی ساز Victoria 3", "Victoria 3"));
        assert!(!title_matches("Ori", "فارسی ساز Assassins Creed Origins", "Assassins Creed Origins"));
        assert!(!title_matches("Ori", "فارسی ساز Factorio", "Factorio"));
        assert!(title_matches("Ori and the Blind Forest", "فارسی ساز Ori and the Blind Forest", "Ori and the Blind Forest"));
        assert!(title_matches("Ori", "فارسی ساز Ori and the Blind Forest", "Ori and the Blind Forest"));
    }

    #[test]
    fn live_search_skips_edits_and_keeps_download_post() {
        let page = r#"
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="NoiseChan/1">
<div class="tgme_widget_message_text js-message_text">ادیت از Red Dead Redemption 2</div>
</div></div>
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="NoiseChan/2">
<div class="tgme_widget_message_text js-message_text">Red Dead Redemption 2 روی iphone 18 با 30 فریم اجرا</div>
</div></div>
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="NoiseChan/3">
<div class="tgme_widget_message_text js-message_text">فارسی ساز Red Dead Redemption 2<br>دانلود: https://t.me/NoiseChan/3</div>
</div></div>
"#;
        let posts = parse_posts(page, "NoiseChan");
        assert_eq!(posts.len(), 3);
        let hits = score_posts("Red Dead Redemption 2", "NoiseChan", &posts, 5);
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].url, "https://t.me/NoiseChan/3");
    }

}
