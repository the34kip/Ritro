//! Minimal archive helpers for the Persian-localization finder bot.
//!
//! The local archive index and built-in/extra archive listings were removed from
//! replies on 2026-12-21: replies now only show real results found in the site listings
//! (or delivered from the Telegram file library).

use crate::config::Config;
use regex::Regex;
use std::sync::OnceLock;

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

pub struct Archive {
    pub cfg: Config,
}

impl Archive {
    pub fn new(cfg: Config) -> Self {
        Archive { cfg }
    }
}
