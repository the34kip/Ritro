//! Lightweight, privacy-light usage insights for the Rit bot.
//!
//! Every incoming query that reaches the bot is appended to a rolling JSONL file
//! (`data/insights.jsonl` by default). A record holds only the chat kind, the
//! question/game text, whether the bot matched a result, how it replied and how
//! many results it found. No user ids, usernames or chat ids are stored.
//!
//! To keep the log small the writer drops an identical event repeated inside a
//! one-minute window, caps events per minute and per run, and rotates the file
//! (newest lines are kept, oldest dropped). Writing is local only; the bot
//! never calls Telegram just to log.

use crate::text::{fa_digits, normalize};
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

pub const MAX_KEEP_LINES: usize = 4000;
pub const TRIM_TO_LINES: usize = 2500;
pub const MAX_FILE_BYTES: u64 = 512 * 1024;
pub const DEDUPE_WINDOW_SECS: i64 = 60;
pub const MAX_EVENTS_PER_RUN: usize = 3000;
pub const MAX_PER_MINUTE: usize = 60;
pub const MAX_TEXT_CHARS: usize = 160;

/// Words people wrap their game questions in; counted to see what still needs
/// stripping before matching.
pub const FILLER_WORDS: [&str; 30] = [
    "فارسی", "ساز", "فارسیساز", "ترجمه", "داری", "داره", "دارید", "دارین", "دارن", "دارند",
    "رو", "را", "میخوام", "میخوای", "هست", "نیست", "کسی", "بازی", "لطفا", "ممنون", "کجا",
    "پیدا", "بده", "بفرست", "سلام", "خوبی", "چطوری", "مرسی", "و", "از",
];

#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct Event {
    pub ts: i64,
    #[serde(rename = "chat", default)]
    pub chat: String,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub text: String,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub game: String,
    #[serde(default)]
    pub answered: bool,
    #[serde(default)]
    pub matched: bool,
    #[serde(rename = "reply", default)]
    pub reply: String,
    #[serde(default, skip_serializing_if = "is_zero")]
    pub results: usize,
}

fn is_zero(n: &usize) -> bool {
    *n == 0
}

pub fn now_secs() -> i64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or(0)
}

/// Collapses whitespace, drops control characters and cuts to MAX_TEXT_CHARS.
pub fn clean_text(text: &str) -> String {
    let mut out = String::new();
    let mut space = false;
    for ch in text.trim().chars().take(MAX_TEXT_CHARS) {
        if ch.is_whitespace() || ch.is_control() {
            if !out.is_empty() && !space {
                out.push(' ');
                space = true;
            }
        } else {
            out.push(ch);
            space = false;
        }
    }
    out.trim_end().to_string()
}

fn count_lines(path: &Path) -> usize {
    fs::read_to_string(path)
        .map(|s| s.lines().count())
        .unwrap_or(0)
}

fn file_size(path: &Path) -> u64 {
    fs::metadata(path).map(|m| m.len()).unwrap_or(0)
}

fn append_line(path: &Path, line: &str) -> bool {
    if let Some(parent) = path.parent() {
        if !parent.as_os_str().is_empty() {
            let _ = fs::create_dir_all(parent);
        }
    }
    match OpenOptions::new().create(true).append(true).open(path) {
        Ok(mut file) => file.write_all(line.as_bytes()).is_ok(),
        Err(_) => false,
    }
}

/// Keeps only the newest `keep` lines, written atomically.
fn rotate(path: &Path, keep: usize) {
    let raw = match fs::read_to_string(path) {
        Ok(r) => r,
        Err(_) => return,
    };
    let lines: Vec<&str> = raw.lines().collect();
    if lines.len() <= keep {
        return;
    }
    let start = lines.len() - keep;
    let mut out = lines[start..].join("\n");
    out.push('\n');
    let mut tmp = path.as_os_str().to_os_string();
    tmp.push(".tmp");
    let tmp = PathBuf::from(tmp);
    if fs::write(&tmp, out).is_ok() {
        let _ = fs::rename(&tmp, path);
    }
}

pub struct Log {
    path: PathBuf,
    enabled: bool,
    recent: HashMap<String, i64>,
    lines: usize,
    written: usize,
    minute: i64,
    per_minute: usize,
}

impl Log {
    pub fn new(path: PathBuf, enabled: bool) -> Log {
        let lines = count_lines(&path);
        Log {
            path,
            enabled,
            recent: HashMap::new(),
            lines,
            written: 0,
            minute: 0,
            per_minute: 0,
        }
    }

    pub fn enabled(&self) -> bool {
        self.enabled
    }

    pub fn path(&self) -> &Path {
        &self.path
    }

    /// Appends one event if it passes throttling and the rolling cap.
    pub fn record(&mut self, mut ev: Event) -> bool {
        if !self.enabled {
            return false;
        }
        if self.written >= MAX_EVENTS_PER_RUN {
            return false;
        }
        ev.text = clean_text(&ev.text);
        ev.game = clean_text(&ev.game);
        if ev.chat.is_empty() {
            ev.chat = "private".to_string();
        }
        if ev.reply.is_empty() {
            ev.reply = "unknown".to_string();
        }
        let now = if ev.ts > 0 { ev.ts } else { now_secs() };
        ev.ts = now;
        let key = format!(
            "{}|{}|{}|{}",
            ev.chat,
            ev.reply,
            ev.game.to_lowercase(),
            ev.text.to_lowercase()
        );
        if let Some(prev) = self.recent.get(&key) {
            if now - *prev < DEDUPE_WINDOW_SECS {
                return false;
            }
        }
        let minute = now.div_euclid(60);
        if minute != self.minute {
            self.minute = minute;
            self.per_minute = 0;
        }
        if self.per_minute >= MAX_PER_MINUTE {
            return false;
        }
        self.recent.insert(key, now);
        if self.recent.len() > 1000 {
            let cutoff = now - DEDUPE_WINDOW_SECS;
            self.recent.retain(|_, t| *t >= cutoff);
        }
        let mut line = match serde_json::to_string(&ev) {
            Ok(l) => l,
            Err(_) => return false,
        };
        line.push('\n');
        if self.lines >= MAX_KEEP_LINES || file_size(&self.path) >= MAX_FILE_BYTES {
            rotate(&self.path, TRIM_TO_LINES);
            self.lines = count_lines(&self.path);
        }
        if !append_line(&self.path, &line) {
            return false;
        }
        self.lines += 1;
        self.written += 1;
        self.per_minute += 1;
        true
    }
}

fn is_query_reply(reply: &str) -> bool {
    matches!(reply, "private_query" | "group_reply" | "command_rit")
}

#[derive(Clone, Debug, Default)]
pub struct Summary {
    pub total: usize,
    pub first_ts: i64,
    pub last_ts: i64,
    pub by_chat: HashMap<String, usize>,
    pub by_reply: HashMap<String, usize>,
    pub answered: usize,
    pub matched: usize,
    pub queries: HashMap<String, (usize, usize)>,
    pub no_match: HashMap<String, usize>,
    pub filler: HashMap<String, usize>,
    pub suspect: HashMap<String, usize>,
    pub silent_group: HashMap<String, usize>,
    pub hours: Vec<usize>,
}

pub fn load_events(path: &Path) -> Vec<Event> {
    let raw = match fs::read_to_string(path) {
        Ok(r) => r,
        Err(_) => return Vec::new(),
    };
    raw.lines()
        .filter_map(|line| serde_json::from_str::<Event>(line).ok())
        .collect()
}

pub fn summarize(events: &[Event]) -> Summary {
    let mut s = Summary {
        hours: vec![0; 24],
        ..Default::default()
    };
    for ev in events {
        s.total += 1;
        if ev.ts > 0 && (s.first_ts == 0 || ev.ts < s.first_ts) {
            s.first_ts = ev.ts;
        }
        if ev.ts > s.last_ts {
            s.last_ts = ev.ts;
        }
        *s.by_chat.entry(ev.chat.clone()).or_insert(0) += 1;
        *s.by_reply.entry(ev.reply.clone()).or_insert(0) += 1;
        if ev.answered {
            s.answered += 1;
        }
        if ev.matched {
            s.matched += 1;
        }
        if ev.ts > 0 {
            // Tehran is UTC+3:30 with no DST.
            let local = ev.ts + 12600;
            let hour = local.div_euclid(3600).rem_euclid(24) as usize;
            if hour < s.hours.len() {
                s.hours[hour] += 1;
            }
        }
        let norm_text = normalize(&ev.text);
        for token in norm_text.split_whitespace() {
            if FILLER_WORDS.contains(&token) {
                *s.filler.entry(token.to_string()).or_insert(0) += 1;
            }
        }
        let qkey = if !ev.game.trim().is_empty() {
            normalize(&ev.game)
        } else {
            norm_text.clone()
        };
        if is_query_reply(&ev.reply) && !qkey.is_empty() {
            {
                let entry = s.queries.entry(qkey.clone()).or_insert((0, 0));
                entry.0 += 1;
                if ev.matched {
                    entry.1 += 1;
                }
            }
            if !ev.matched {
                *s.no_match.entry(qkey).or_insert(0) += 1;
            }
        }
        let in_group = ev.chat == "group" || ev.chat == "supergroup";
        if in_group && !ev.answered && ev.reply == "not_a_request" && !norm_text.is_empty() {
            *s.silent_group.entry(norm_text.clone()).or_insert(0) += 1;
        }
        // Cases where a reply could be out of place: the bot answered a private
        // message it could not read as a game query, answered chit-chat, or
        // answered in a group with no result at all.
        let mut suspicious = false;
        if ev.answered && (ev.reply == "private_help" || ev.reply == "small_talk") {
            suspicious = true;
        }
        if ev.reply == "group_reply" && !ev.matched {
            suspicious = true;
        }
        if suspicious {
            let label = format!("[{}] {} «{}»", ev.chat, ev.reply, clean_text(&ev.text));
            *s.suspect.entry(label).or_insert(0) += 1;
        }
    }
    s
}

fn sorted_top(map: &HashMap<String, usize>, limit: usize) -> Vec<(String, usize)> {
    let mut rows: Vec<(String, usize)> = map.iter().map(|(k, v)| (k.clone(), *v)).collect();
    rows.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
    rows.truncate(limit);
    rows
}

fn join_counts(map: &HashMap<String, usize>) -> String {
    let rows = sorted_top(map, 12);
    if rows.is_empty() {
        return "-".to_string();
    }
    rows.iter()
        .map(|(k, v)| format!("{}={}", k, fa_digits(&v.to_string())))
        .collect::<Vec<_>>()
        .join("، ")
}

fn fmt_ts(ts: i64) -> String {
    if ts <= 0 {
        return "?".to_string();
    }
    let days = ts.div_euclid(86400);
    let sec = ts.rem_euclid(86400);
    let z = days + 719468;
    let era = (if z >= 0 { z } else { z - 146096 }) / 146097;
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = mp + (if mp < 10 { 3 } else { -9 });
    let y = y + (if m <= 2 { 1 } else { 0 });
    format!(
        "{:04}-{:02}-{:02} {:02}:{:02} UTC",
        y,
        m,
        d,
        sec / 3600,
        (sec % 3600) / 60
    )
}

pub fn report(path: &Path) -> String {
    let events = load_events(path);
    if events.is_empty() {
        return format!("هنوز رویدادی در {} ثبت نشده.", path.display());
    }
    let s = summarize(&events);
    let mut out: Vec<String> = Vec::new();
    out.push("=== گزارش استفاده از ربات ریت (insights) ===".to_string());
    out.push(format!("فایل: {}", path.display()));
    out.push(format!(
        "رویدادها: {} | از {} تا {}",
        fa_digits(&s.total.to_string()),
        fmt_ts(s.first_ts),
        fmt_ts(s.last_ts)
    ));
    out.push(format!("چت: {}", join_counts(&s.by_chat)));
    out.push(format!(
        "پاسخ داده شده: {} | نتیجه پیدا شده: {}",
        fa_digits(&s.answered.to_string()),
        fa_digits(&s.matched.to_string())
    ));
    out.push(format!("انواع پاسخ: {}", join_counts(&s.by_reply)));
    out.push(String::new());
    out.push("پرسش‌های پرتکرار:".to_string());
    let mut qrows: Vec<(String, usize, usize)> = s
        .queries
        .iter()
        .map(|(k, (t, m))| (k.clone(), *t, *m))
        .collect();
    qrows.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
    if qrows.is_empty() {
        out.push("  (هیچ پرسشی ثبت نشده)".to_string());
    }
    for (k, total, matched) in qrows.iter().take(15) {
        out.push(format!(
            "  - {} × {} (پیدا شده {})",
            k,
            fa_digits(&total.to_string()),
            fa_digits(&matched.to_string())
        ));
    }
    out.push(String::new());
    out.push("پرسش‌های بی‌نتیجه:".to_string());
    let no_match = sorted_top(&s.no_match, 15);
    if no_match.is_empty() {
        out.push("  (همه پرسش‌ها جواب داشتند)".to_string());
    }
    for (k, n) in no_match {
        out.push(format!("  - {} × {}", k, fa_digits(&n.to_string())));
    }
    out.push(String::new());
    out.push("کلمات پرکننده:".to_string());
    let filler = sorted_top(&s.filler, 15);
    if filler.is_empty() {
        out.push("  (موردی نیست)".to_string());
    }
    for (k, n) in filler {
        out.push(format!("  - {} × {}", k, fa_digits(&n.to_string())));
    }
    out.push(String::new());
    out.push("موارد مشکوک به پاسخ نامناسب:".to_string());
    let suspect = sorted_top(&s.suspect, 15);
    if suspect.is_empty() {
        out.push("  (موردی پیدا نشد)".to_string());
    }
    for (k, n) in suspect {
        out.push(format!("  - ×{} {}", fa_digits(&n.to_string()), k));
    }
    out.push(String::new());
    out.push("پیام‌های گروه که بی‌جواب ماند (سکوت ربات):".to_string());
    let silent = sorted_top(&s.silent_group, 15);
    if silent.is_empty() {
        out.push("  (موردی نیست)".to_string());
    }
    for (k, n) in silent {
        out.push(format!("  - ×{} «{}»", fa_digits(&n.to_string()), k));
    }
    out.push(String::new());
    out.push("ساعت‌های شلوغ (تهران):".to_string());
    let mut hours: Vec<(usize, usize)> = s
        .hours
        .iter()
        .copied()
        .enumerate()
        .filter(|(_, n)| *n > 0)
        .collect();
    hours.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
    if hours.is_empty() {
        out.push("  (موردی نیست)".to_string());
    } else {
        let line = hours
            .iter()
            .take(8)
            .map(|(h, n)| format!("{:02} → {}", h, fa_digits(&n.to_string())))
            .collect::<Vec<_>>()
            .join("، ");
        out.push(format!("  {}", line));
    }
    out.join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn tmp_path(tag: &str) -> PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0);
        std::env::temp_dir().join(format!(
            "rit_insights_{}_{}_{}.jsonl",
            tag,
            std::process::id(),
            nanos
        ))
    }

    #[test]
    fn clean_text_trims_and_collapses() {
        assert_eq!(clean_text("  hello\n world  "), "hello world");
        let long = "x".repeat(MAX_TEXT_CHARS + 20);
        assert_eq!(clean_text(&long).chars().count(), MAX_TEXT_CHARS);
    }

    #[test]
    fn record_dedupes_and_writes_jsonl() {
        let path = tmp_path("dedupe");
        let mut log = Log::new(path.clone(), true);
        let ev = Event {
            ts: 1_000_000,
            chat: "group".into(),
            text: "فارسی ساز GTA".into(),
            game: "gta".into(),
            answered: true,
            matched: true,
            reply: "group_reply".into(),
            results: 2,
        };
        assert!(log.record(ev.clone()));
        assert!(!log.record(ev.clone()));
        let events = load_events(&path);
        assert_eq!(events.len(), 1);
        assert_eq!(events[0].game, "gta");
        assert_eq!(events[0].reply, "group_reply");
        let _ = fs::remove_file(&path);
    }

    #[test]
    fn rotate_keeps_last_lines() {
        let path = tmp_path("rotate");
        let mut out = String::new();
        for i in 0..(MAX_KEEP_LINES + 10) {
            out.push_str(&format!(
                "{{\"ts\":{},\"chat\":\"private\",\"reply\":\"private_query\"}}\n",
                i + 1
            ));
        }
        fs::write(&path, out).unwrap();
        rotate(&path, TRIM_TO_LINES);
        let lines = fs::read_to_string(&path).unwrap().lines().count();
        assert_eq!(lines, TRIM_TO_LINES);
        let _ = fs::remove_file(&path);
    }

    #[test]
    fn summarize_counts_queries_and_suspects() {
        let events = vec![
            Event {
                ts: 1_767_000_000,
                chat: "group".into(),
                text: "فارسی ساز gta داری".into(),
                game: "gta".into(),
                answered: true,
                matched: true,
                reply: "group_reply".into(),
                results: 2,
            },
            Event {
                ts: 1_767_000_100,
                chat: "group".into(),
                text: "سلام ریت".into(),
                game: String::new(),
                answered: false,
                matched: false,
                reply: "not_a_request".into(),
                results: 0,
            },
            Event {
                ts: 1_767_000_200,
                chat: "private".into(),
                text: "خوبی".into(),
                game: String::new(),
                answered: true,
                matched: false,
                reply: "private_help".into(),
                results: 0,
            },
            Event {
                ts: 1_767_000_300,
                chat: "private".into(),
                text: "فارسی ساز فلان بازی".into(),
                game: "فلان".into(),
                answered: true,
                matched: false,
                reply: "private_query".into(),
                results: 0,
            },
        ];
        let s = summarize(&events);
        assert_eq!(s.total, 4);
        assert_eq!(s.by_chat.get("group").copied(), Some(2));
        assert_eq!(s.queries.get("gta").copied(), Some((1, 1)));
        assert_eq!(s.no_match.get("فلان").copied(), Some(1));
        assert_eq!(s.silent_group.len(), 1);
        assert_eq!(s.suspect.len(), 1);
        assert!(s.filler.get("فارسی").copied().unwrap_or(0) >= 1);
    }
}
