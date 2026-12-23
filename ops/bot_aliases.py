#!/usr/bin/env python3
"""Alias/normalization table + miss log for the Ritro فارسی‌ساز bot (owner 23:19).

- one shared alias table used by library and live channel search:
  GTA 5 = GTA V, GTA VI = GTA 6, «گتا» / «جی تی ای» = GTA, roman numerals,
  Persian spellings of English game names.
- plus the size formatting fix (1.8 GB) from the failing test.
- plus a log of queries that found nothing, for later alias additions.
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


OLD_ALIASES = '''const ALIASES: [(&str, &str); 40] = [
    ("رپو", "repo"),
    ("ریپو", "repo"),
    ("ری پو", "repo"),
    ("جی تی آی", "gta"),
    ("جی تی", "gta"),
    ("هالونایت", "hollow knight"),
    ("هالو نایت", "hollow knight"),
    ("کانتر استرایک", "counter strike"),
    ("کانتراسترایک", "counter strike"),
    ("سایبرپانک", "cyberpunk"),
    ("الدن رینگ", "elden ring"),
    ("الدرین رینگ", "elden ring"),
    ("دارک سولز", "dark souls"),
    ("دارکسولز", "dark souls"),
    ("رد دد ریدمپشن", "red dead redemption"),
    ("رد دد", "red dead"),
    ("رد دد ریدمپش", "red dead redemption"),
    ("ماینکرفت", "minecraft"),
    ("ماین کرافت", "minecraft"),
    ("فورتنایت", "fortnite"),
    ("ویچر", "witcher"),
    ("اسکایریم", "skyrim"),
    ("فال اوت", "fallout"),
    ("گاد اف وار", "god of war"),
    ("لست اف اس", "last of us"),
    ("سایلنت هیل", "silent hill"),
    ("رزیدنت اویل", "resident evil"),
    ("کال اف دیوتی", "call of duty"),
    ("والورانت", "valorant"),
    ("پابجی", "pubg"),
    ("اسپایدرمن", "spider man"),
    ("بتمن", "batman"),
    ("سایبر پانک", "cyberpunk"),
    ("کال آو دیوتی", "call of duty"),
    ("کالاف دیوتی", "call of duty"),
    ("کالاف", "call of duty"),
    ("رد دد ریدمپشن 2", "red dead redemption 2"),
    ("گرند دفت اتو", "grand theft auto"),
    ("جی تی ای", "grand theft auto"),
    ("gta", "grand theft auto"),
];'''

NEW_ALIASES = '''// One shared table for library search and live channel search. Keys are matched on
// word boundaries against the normalized text, longest key first.
const ALIASES: &[(&str, &str)] = &[
    ("رپو", "repo"),
    ("ریپو", "repo"),
    ("ری پو", "repo"),
    // GTA: every spelling and abbreviation lands on one canonical name.
    ("جی تی ای وی", "grand theft auto 5"),
    ("جی تی آی وی", "grand theft auto 5"),
    ("جی تی ای 6", "grand theft auto 6"),
    ("جی تی ای 5", "grand theft auto 5"),
    ("جی تی وی", "grand theft auto 5"),
    ("جی تی آی", "grand theft auto"),
    ("جی تی ای", "grand theft auto"),
    ("جی تی", "grand theft auto"),
    ("گتا", "grand theft auto"),
    ("gtav", "grand theft auto 5"),
    ("gta", "grand theft auto"),
    ("گرند دفت اتو", "grand theft auto"),
    // Persian spellings of game names.
    ("هالو نایت سیلکسونگ", "hollow knight silksong"),
    ("هالونایت", "hollow knight"),
    ("هالو نایت", "hollow knight"),
    ("سیلکسونگ", "silksong"),
    ("کانتر استرایک", "counter strike"),
    ("کانتراسترایک", "counter strike"),
    ("کانتر", "counter strike"),
    ("سایبرپانک 2077", "cyberpunk 2077"),
    ("سایبرپانک", "cyberpunk"),
    ("سایبر پانک", "cyberpunk"),
    ("الدن رینگ", "elden ring"),
    ("الدرین رینگ", "elden ring"),
    ("الدن", "elden ring"),
    ("دارک سولز", "dark souls"),
    ("دارکسولز", "dark souls"),
    ("رد دد ریدمپشن 2", "red dead redemption 2"),
    ("رد دد ریدمپشن", "red dead redemption"),
    ("رد دد ریدمپش", "red dead redemption"),
    ("رددید", "red dead"),
    ("ردید", "red dead"),
    ("رد دد", "red dead"),
    ("ماینکرفت", "minecraft"),
    ("ماین کرافت", "minecraft"),
    ("فورتنایت", "fortnite"),
    ("ویچر 3", "witcher 3"),
    ("ویچر", "witcher"),
    ("اسکایریم", "skyrim"),
    ("فال اوت", "fallout"),
    ("گاد اف وار", "god of war"),
    ("گاد آو وار", "god of war"),
    ("لست اف اس", "last of us"),
    ("لست آو آس", "last of us"),
    ("سایلنت هیل", "silent hill"),
    ("رزیدنت اویل", "resident evil"),
    ("کال اف دیوتی", "call of duty"),
    ("کال آو دیوتی", "call of duty"),
    ("کالاف دیوتی", "call of duty"),
    ("کالاف", "call of duty"),
    ("والورانت", "valorant"),
    ("پابجی", "pubg"),
    ("اسپایدرمن", "spider man"),
    ("بتمن", "batman"),
    ("فارکرای", "far cry"),
    ("فار کرای", "far cry"),
    ("فورزا", "forza"),
    ("هیتمن", "hitman"),
    ("اساسین کرید", "assassin creed"),
    ("اساسینز کرید", "assassin creed"),
    ("تومب ریدر", "tomb raider"),
    ("پرینس آف پرشیا", "prince of persia"),
    ("مورتال کامبت", "mortal kombat"),
    ("ایپکس", "apex legends"),
    ("دویل می کرای", "devil may cry"),
    ("دوتا", "dota"),
    ("لیگ آو لجندز", "league of legends"),
];'''

OLD_SORTED = '''        let mut seen: Vec<&'static str> = Vec::new();
        let mut list: Vec<(&'static str, &'static str)> = Vec::new();
        for (k, v) in ALIASES.iter() {
            if seen.contains(k) {
                continue;
            }
            seen.push(k);
            list.push((*k, *v));
        }'''

NEW_SORTED = '''        let mut seen: Vec<&'static str> = Vec::new();
        let mut list: Vec<(&'static str, &'static str)> = Vec::new();
        for &(k, v) in ALIASES.iter() {
            if seen.contains(&k) {
                continue;
            }
            seen.push(k);
            list.push((k, v));
        }'''

TEXT = [
    ("aliases", OLD_ALIASES, NEW_ALIASES),
    ("aliases-sorted", OLD_SORTED, NEW_SORTED),
    (
        "roman-i",
        '''    match token {
        "ii" => Some("2"),''',
        '''    match token {
        "i" => Some("1"),
        "ii" => Some("2"),''',
    ),
]

OLD_SIZE = '''    let mut out = raw.replace(',', ".");
    let lower = out.to_lowercase();
    for unit in ["gb", "mb"] {
        if lower.ends_with(unit) {
            let cut = out.len() - unit.len();
            out = format!("{}{}", out[..cut].trim_end(), unit.to_uppercase());
            break;
        }
    }
    out'''

NEW_SIZE = '''    let flat = raw.split_whitespace().collect::<Vec<_>>().join(" ").replace(',', ".");
    let lower = flat.to_lowercase();
    for unit in ["gb", "mb"] {
        if lower.ends_with(unit) {
            let cut = flat.len() - unit.len();
            return format!("{} {}", flat[..cut].trim_end(), unit.to_uppercase());
        }
    }
    flat'''

ARCHIVE = [("size-space", OLD_SIZE, NEW_SIZE)]

OLD_SEARCH_SITE = '''    pub fn search_site(&self, q: &str, limit: usize) -> Vec<Hit> {
        let hits = self.search_hits(q, limit);
        if !hits.is_empty() {
            return hits;
        }
        self.search_live(q, limit)
    }'''

NEW_SEARCH_SITE = '''    pub fn search_site(&self, q: &str, limit: usize) -> Vec<Hit> {
        let hits = self.search_hits(q, limit);
        if !hits.is_empty() {
            return hits;
        }
        let live = self.search_live(q, limit);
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
    }'''

OLD_REPORT = '''        let used_live = local.is_empty();
        let hits = if used_live { self.search_live(q, 8) } else { local };
        let mut lines = vec![format!("query: {}", q), format!("results: {}", hits.len()), format!("live_channel_search: {}", used_live)];'''

NEW_REPORT = '''        let used_live = local.is_empty();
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
        ];'''

BOT = [
    ("search-site-miss", OLD_SEARCH_SITE, NEW_SEARCH_SITE),
    ("search-report-miss", OLD_REPORT, NEW_REPORT),
    (
        "alias-test",
        '''    #[test]
    fn offset_roundtrips_through_json() {''',
        '''    #[test]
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
            canonical_text(&normalize("کانتر\\u{200c}۲")),
            canonical_text(&normalize("counter strike 2"))
        );
        assert!(similarity("هالو نایت", "Hollow Knight") > 0.8);
        assert!(similarity("رددید", "Red Dead Redemption 2") >= 0.6);
        assert!(similarity("کانتر", "Counter Strike") >= 0.6);
        assert!(similarity("گتا ۵", "GTA V") >= 0.9);
    }

    #[test]
    fn offset_roundtrips_through_json() {''',
    ),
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
    print("aliases + miss log")
    return 0


if __name__ == "__main__":
    sys.exit(main())
