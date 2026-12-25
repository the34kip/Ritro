#!/usr/bin/env python3
"""Per-group source priority for the bot: in t.me/farsisazgap search NexusGamesIR first, fall back to other channels."""
import pathlib

ROOT = pathlib.Path(".")
CONFIG = ROOT / "Bot/src/config.rs"
BOT = ROOT / "Bot/src/bot.rs"
ARCHIVE = ROOT / "Bot/src/archive.rs"
WORKFLOW = ROOT / ".github/workflows/bot.yml"


def rep(s, old, new, count=1):
    if s.count(old) != count:
        raise SystemExit(f"pattern count {s.count(old)} != {count}: {old[:80]!r}")
    return s.replace(old, new)


# ---------------- config.rs ----------------
s = CONFIG.read_text(encoding="utf-8")
if "group_sources" not in s:
    s = rep(s, 'pub const DEFAULT_CHANNEL: &str = "Archatech_farsisaz";\n',
            '''pub const DEFAULT_CHANNEL: &str = "Archatech_farsisaz";

/// Chat (group username or chat id) -> source channels to search first.
/// In the group t.me/farsisazgap, NexusGamesIR is searched first and the
/// other channels are used only when NexusGamesIR has no match.
pub const DEFAULT_GROUP_SOURCES: [(&str, &[&str]); 1] = [("farsisazgap", &["NexusGamesIR"])];
''')
    s = rep(s, '''    pub groups_file: String,
''', '''    pub groups_file: String,
    pub group_sources: Vec<(String, Vec<String>)>,
''')
    s = rep(s, '''pub fn valid_channel(name: &str) -> bool {''',
            '''fn parse_group_sources(raw: &str) -> Vec<(String, Vec<String>)> {
    let mut out: Vec<(String, Vec<String>)> = DEFAULT_GROUP_SOURCES
        .iter()
        .map(|(k, v)| (k.to_string(), v.iter().map(|s| s.to_string()).collect()))
        .collect();
    for entry in raw.split(';') {
        let entry = entry.trim();
        if entry.is_empty() {
            continue;
        }
        let (key, value) = match entry.split_once('=') {
            Some((k, v)) => (k.trim().trim_start_matches('@').to_lowercase(), v.trim()),
            None => continue,
        };
        if key.is_empty() {
            continue;
        }
        let mut chans: Vec<String> = Vec::new();
        for item in value.split(|c| c == ',' || c == '+') {
            let raw_name = item.trim();
            let name = raw_name
                .trim_start_matches("https://t.me/")
                .trim_start_matches("http://t.me/")
                .trim_start_matches("t.me/")
                .trim_start_matches('@');
            if name.is_empty() || !valid_channel(name) {
                continue;
            }
            if !chans.iter().any(|x| x.eq_ignore_ascii_case(name)) {
                chans.push(name.to_string());
            }
        }
        if chans.is_empty() {
            continue;
        }
        if let Some(existing) = out.iter_mut().find(|(k, _)| k.eq_ignore_ascii_case(&key)) {
            existing.1 = chans;
        } else {
            out.push((key, chans));
        }
    }
    out
}

pub fn valid_channel(name: &str) -> bool {''')
    s = rep(s, '''            groups_file: env_trim("RIT_BOT_GROUPS_FILE"),
''', '''            groups_file: env_trim("RIT_BOT_GROUPS_FILE"),
            group_sources: parse_group_sources(&env_trim("RIT_BOT_GROUP_SOURCES")),
''')
    s = rep(s, '''    pub fn sync_enabled(&self) -> bool {''',
            '''    /// Priority source channels for a chat (group username without @ or its
    /// numeric chat id). Empty when the chat uses the normal order.
    pub fn priority_sources_for(&self, chat_username: &str, chat_id: &str) -> Vec<String> {
        let uname = chat_username.trim().trim_start_matches('@').to_lowercase();
        let cid = chat_id.trim();
        let cid_short = cid.strip_prefix("-100").unwrap_or(cid);
        for (key, channels) in &self.group_sources {
            let k = key.trim().trim_start_matches('@').to_lowercase();
            if k.is_empty() {
                continue;
            }
            if !uname.is_empty() && k == uname {
                return channels.clone();
            }
            if !cid.is_empty() && (k == cid || k == cid_short) {
                return channels.clone();
            }
        }
        Vec::new()
    }

    pub fn sync_enabled(&self) -> bool {''')
    CONFIG.write_text(s, encoding="utf-8")
    print("config.rs patched")

# ---------------- archive.rs ----------------
s = ARCHIVE.read_text(encoding="utf-8")
if "live_search_priority" not in s:
    s = rep(s, '''pub fn live_search(cfg: &Config, query: &str, limit: usize) -> Vec<LiveHit> {
    let key = format!("{}|{}", normalize(query), limit);
''', '''fn channel_in_priority(channel: &str, priority: &[String]) -> bool {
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
''')
    s = rep(s, '''    let channels = cfg.archive_channels();
''', '''    let mut channels = cfg.archive_channels();
    for p in &prio_key {
        if !channels.iter().any(|x| x.eq_ignore_ascii_case(p)) {
            channels.insert(0, p.clone());
        }
    }
''')
    s = rep(s, '''    collected.sort_by(|a, b| {
        let sa = similarity(query, &a.game);
''', '''    let mut collected = apply_channel_priority(collected, &prio_key);
    collected.sort_by(|a, b| {
        let sa = similarity(query, &a.game);
''')
    s = rep(s, '''mod tests {
    use super::*;
''', '''mod tests {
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
''')
    ARCHIVE.write_text(s, encoding="utf-8")
    print("archive.rs patched")

# ---------------- bot.rs ----------------
s = BOT.read_text(encoding="utf-8")
if "search_hits_for" not in s:
    s = rep(s, "use crate::archive::{is_noise_post, preview_url_from_body, live_search, LiveHit};",
            "use crate::archive::{is_noise_post, preview_url_from_body, live_search_priority, LiveHit};")
    s = rep(s, '''fn fl(v: &Value) -> String {
    match v {
        Value::String(s) => s.trim().to_string(),
        Value::Number(n) => n.to_string(),
        _ => String::new(),
    }
}
''', '''fn fl(v: &Value) -> String {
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
''')
    s = rep(s, '''    pub fn search_hits(&self, q: &str, limit: usize) -> Vec<Hit> {
        let needle = normalize(q);''', '''    pub fn search_hits(&self, q: &str, limit: usize) -> Vec<Hit> {
        self.search_hits_for(q, limit, &[])
    }
    /// Local listing search. If one of the `priority` channels has a match for
    /// this query, only those are returned; when none matches, every channel is
    /// returned as before (fallback).
    pub fn search_hits_for(&self, q: &str, limit: usize, priority: &[String]) -> Vec<Hit> {
        let needle = normalize(q);''')
    s = rep(s, '''        scored.sort_by(|a, b| {
            b.0.partial_cmp(&a.0).unwrap_or(std::cmp::Ordering::Equal)
                .then(b.1.cmp(&a.1))
                .then(b.2.cmp(&a.2))
        });
        let mut seen: HashMap<String, ()> = HashMap::new();
        let mut out: Vec<Hit> = Vec::new();
        for (_, _, _, hit) in scored {''', '''        scored.sort_by(|a, b| {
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
        for hit in ranked {''')
    s = rep(s, '''    pub fn search_live(&self, q: &str, limit: usize) -> Vec<Hit> {
        live_search(&self.cfg, q, limit.max(1)).into_iter().map(hit_from_live).collect()
    }
    pub fn search_site(&self, q: &str, limit: usize) -> Vec<Hit> {
        let hits = self.search_hits(q, limit);
        if !hits.is_empty() {
            return hits;
        }
        let live = self.search_live(q, limit);
        if live.is_empty() {
            self.log_miss(q, "library+live");
        }
        live
    }''', '''    pub fn search_live(&self, q: &str, limit: usize) -> Vec<Hit> {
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
    }''')
    s = rep(s, '''    fn more_hits(&self, query: &str, seen: &[String], limit: usize) -> Vec<Hit> {
        let mut all = self.search_hits(query, 30);
        let live = self.search_live(query, 30);''', '''    fn more_hits(&self, query: &str, seen: &[String], limit: usize, priority: &[String]) -> Vec<Hit> {
        let mut all = self.search_hits_for(query, 30, priority);
        let live = self.search_live_for(query, 30, priority);''')
    s = rep(s, '''fn take_more(cfg: &Config, app: &App, chat_id: &str) -> Option<(String, Vec<Hit>)> {''',
            '''fn take_more(cfg: &Config, app: &App, chat_id: &str, priority: &[String]) -> Option<(String, Vec<Hit>)> {''')
    s = rep(s, '''    let more = app.more_hits(&query, &seen, 5);''',
            '''    let more = app.more_hits(&query, &seen, 5, priority);''')
    s = rep(s, '''    let chat_id = match chat.get("id") { Some(v) if !v.is_null() => fl(v), _ => return Record::ignored("no_chat") };
''', '''    let chat_id = match chat.get("id") { Some(v) if !v.is_null() => fl(v), _ => return Record::ignored("no_chat") };
    let chat_username = js(chat.get("username")).trim().trim_start_matches('@').to_string();
    let priority = app.cfg.priority_sources_for(&chat_username, &chat_id);
''')
    s = rep(s, '''        if let Some((query, more)) = take_more(&app.cfg, app, &chat_id) {''',
            '''        if let Some((query, more)) = take_more(&app.cfg, app, &chat_id, &priority) {''')
    s = rep(s, '''            let hits = app.search_site(q, 5);
            results = hits.len();
            remember_followup(&app.cfg, &chat_id, q, &hits);''', '''            let hits = app.search_site_for(q, 5, &priority);
            results = hits.len();
            remember_followup(&app.cfg, &chat_id, q, &hits);''')
    s = rep(s, '''        let local_hits = app.search_hits(&game, 3);
        let hits = if local_hits.is_empty() && line_opt.is_none() { app.search_live(&game, 3) } else { local_hits };''',
            '''        let local_hits = app.search_hits_for(&game, 3, &priority);
        let hits = if local_hits.is_empty() && line_opt.is_none() { app.search_live_for(&game, 3, &priority) } else { local_hits };''')
    s = rep(s, '''    let hits = app.search_site(&game, 5);
    let results = hits.len();
    remember_followup(&app.cfg, &chat_id, &game, &hits);''', '''    let hits = app.search_site_for(&game, 5, &priority);
    let results = hits.len();
    remember_followup(&app.cfg, &chat_id, &game, &hits);''')
    s = rep(s, '''            groups_file: String::new(),
            insights_file: String::new(),''', '''            groups_file: String::new(),
            group_sources: vec![("farsisazgap".to_string(), vec!["NexusGamesIR".to_string()])],
            insights_file: String::new(),''')
    marker = '''        assert!(!body.contains("900 MB"));
        let _ = std::fs::remove_file(&path);
    }
}
'''
    new_tests = '''        assert!(!body.contains("900 MB"));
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
'''
    if not s.endswith(marker):
        raise SystemExit("unexpected bot.rs ending")
    s = s[: -len(marker)] + new_tests
    BOT.write_text(s, encoding="utf-8")
    print("bot.rs patched")

# ---------------- workflow env ----------------
s = WORKFLOW.read_text(encoding="utf-8")
if "RIT_BOT_GROUP_SOURCES" not in s:
    s = rep(s, "      RIT_BOT_ARCHIVE_CHANNELS: ${{ vars.RIT_BOT_ARCHIVE_CHANNELS }}\n",
            "      RIT_BOT_ARCHIVE_CHANNELS: ${{ vars.RIT_BOT_ARCHIVE_CHANNELS }}\n"
            "      RIT_BOT_GROUP_SOURCES: ${{ vars.RIT_BOT_GROUP_SOURCES || 'farsisazgap=NexusGamesIR' }}\n")
    WORKFLOW.write_text(s, encoding="utf-8")
    print("bot.yml patched")

print("done")
