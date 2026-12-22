//! Configuration and paths read from the environment.

use std::env;
use std::path::PathBuf;

pub const PUBLIC_CHANNELS: [&str; 7] = [
    "RitroPeakArchive",
    "Ritro_peak",
    "Archatech_farsisaz",
    "FarsiSazWorld",
    "farsisazgap",
    "NexusGamesIR",
    "bazi_pars",
];

pub const DEFAULT_CHANNEL: &str = "Archatech_farsisaz";

#[derive(Clone, Debug)]
pub struct Config {
    pub token: String,
    pub enabled: bool,
    pub proxy: String,
    pub site_base: String,
    pub library_chat: String,
    pub library_file: String,
    pub index_file: String,
    pub index_off: bool,
    pub extra_file: String,
    pub channels_extra: Vec<String>,
    pub sync_url: String,
    pub sync_key: String,
    pub sync_interval: u64,
    pub listings_file: String,
    pub groups_file: String,
    pub insights_file: String,
    pub insights_off: bool,
}

pub fn env_trim(name: &str) -> String {
    env::var(name).unwrap_or_default().trim().to_string()
}

fn env_off(name: &str) -> bool {
    matches!(
        env_trim(name).to_lowercase().as_str(),
        "0" | "false" | "no" | "off"
    )
}

pub fn valid_channel(name: &str) -> bool {
    let chars: Vec<char> = name.chars().collect();
    if chars.len() < 3 || chars.len() > 65 {
        return false;
    }
    if !chars[0].is_ascii_alphabetic() {
        return false;
    }
    chars
        .iter()
        .all(|c| c.is_ascii_alphanumeric() || *c == '_')
}

impl Config {
    pub fn from_env() -> Self {
        let mut token = env_trim("RIT_BOT_TOKEN");
        if token.is_empty() {
            token = env_trim("RIT_TELEGRAM_TOKEN");
        }
        let enabled = !env_off("RIT_BOT_ENABLED") && !token.is_empty();
        let mut site_base = env_trim("SITE_BASE_URL");
        if site_base.is_empty() {
            site_base = "https://ritrohub.ir".to_string();
        }
        while site_base.ends_with('/') {
            site_base.pop();
        }
        let mut channels_extra: Vec<String> = Vec::new();
        for raw in env_trim("RIT_BOT_ARCHIVE_CHANNELS").split(',') {
            let name = raw.trim().trim_start_matches('@');
            if name.is_empty() || !valid_channel(name) {
                continue;
            }
            if channels_extra
                .iter()
                .any(|x| x.eq_ignore_ascii_case(name))
            {
                continue;
            }
            if PUBLIC_CHANNELS.iter().any(|x| x.eq_ignore_ascii_case(name)) {
                continue;
            }
            channels_extra.push(name.to_string());
        }
        let interval_raw = env_trim("RIT_SYNC_INTERVAL");
        let sync_interval = interval_raw.parse::<u64>().unwrap_or(300).max(30);
        Config {
            token,
            enabled,
            proxy: env_trim("RIT_BOT_PROXY"),
            site_base,
            library_chat: env_trim("RIT_BOT_LIBRARY_CHAT"),
            library_file: env_trim("RIT_BOT_LIBRARY_FILE"),
            index_file: env_trim("RIT_BOT_INDEX_FILE"),
            index_off: env_off("RIT_BOT_INDEX"),
            extra_file: env_trim("RIT_BOT_ARCHIVE_EXTRA"),
            channels_extra,
            sync_url: env_trim("RIT_SYNC_URL"),
            sync_key: env_trim("RIT_SYNC_KEY"),
            sync_interval,
            listings_file: env_trim("RIT_SYNC_LISTINGS_FILE"),
            groups_file: env_trim("RIT_BOT_GROUPS_FILE"),
            insights_file: env_trim("RIT_BOT_INSIGHTS_FILE"),
            insights_off: env_off("RIT_BOT_INSIGHTS"),
        }
    }

    pub fn data_dir(&self) -> PathBuf {
        let front = env_trim("FRONTEND_DIR");
        if !front.is_empty() {
            PathBuf::from(front).join("data")
        } else {
            PathBuf::from("data")
        }
    }

    pub fn library_path(&self) -> PathBuf {
        if !self.library_file.is_empty() {
            PathBuf::from(&self.library_file)
        } else {
            self.data_dir().join("rit_bot_library.json")
        }
    }

    pub fn listings_path(&self) -> PathBuf {
        if !self.listings_file.is_empty() {
            PathBuf::from(&self.listings_file)
        } else {
            let lib = self.library_path();
            match lib.parent() {
                Some(parent) => parent.join("rit_bot_site_library.json"),
                None => PathBuf::from("rit_bot_site_library.json"),
            }
        }
    }

    pub fn index_path(&self) -> PathBuf {
        if !self.index_file.is_empty() {
            PathBuf::from(&self.index_file)
        } else {
            self.data_dir().join("rit_bot_index.json")
        }
    }

    pub fn extra_path(&self) -> PathBuf {
        if !self.extra_file.is_empty() {
            PathBuf::from(&self.extra_file)
        } else {
            self.data_dir().join("rit_bot_archive.json")
        }
    }

    pub fn groups_path(&self) -> PathBuf {
        if !self.groups_file.is_empty() {
            PathBuf::from(&self.groups_file)
        } else {
            self.data_dir().join("groups.json")
        }
    }

    pub fn insights_path(&self) -> PathBuf {
        if !self.insights_file.is_empty() {
            PathBuf::from(&self.insights_file)
        } else {
            self.data_dir().join("insights.jsonl")
        }
    }

    pub fn insights_disabled(&self) -> bool {
        self.insights_off
    }

    pub fn archive_channels(&self) -> Vec<String> {
        let mut out: Vec<String> = PUBLIC_CHANNELS.iter().map(|s| s.to_string()).collect();
        for name in &self.channels_extra {
            if !out.iter().any(|x| x.eq_ignore_ascii_case(name)) {
                out.push(name.clone());
            }
        }
        if out.is_empty() {
            out.push(DEFAULT_CHANNEL.to_string());
        }
        out
    }

    pub fn sync_enabled(&self) -> bool {
        !self.sync_url.is_empty() && !self.sync_key.is_empty()
    }

    pub fn index_disabled(&self) -> bool {
        self.index_off
    }
}
