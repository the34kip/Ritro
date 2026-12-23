//! v1.0.24: games already installed on the PC (Steam libraries and the user's
//! download folder), so they show up in the library and launch offline with
//! Goldberg — even when they were not downloaded through the launcher.

use std::fs;
use std::path::{Path, PathBuf};

#[derive(Clone, Default)]
pub struct FoundGame {
    pub title: String,
    pub appid: i64,
    pub path: String,
    pub exe: String,
    pub source: String,
}

/// Lines of `<root>/steamapps/libraryfolders.vdf` ("path" "D:\\SteamLibrary").
pub fn parse_library_folders(text: &str) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    for line in text.lines() {
        if let Some(v) = vdf_value(line, "path") {
            let cleaned = v.replace("\\\\", "\\");
            if !cleaned.is_empty() && !out.iter().any(|x| x.eq_ignore_ascii_case(&cleaned)) {
                out.push(cleaned);
            }
        }
    }
    out
}

fn vdf_value(line: &str, key: &str) -> Option<String> {
    let l = line.trim();
    let low = l.to_lowercase();
    let prefix = format!("\"{}\"", key.to_lowercase());
    if !low.starts_with(&prefix) {
        return None;
    }
    let rest = l[prefix.len()..].trim();
    let unq = rest.trim_matches('"').trim();
    if unq.is_empty() {
        None
    } else {
        Some(unq.trim_matches('"').trim().to_string())
    }
}

/// appmanifest_<id>.acf: (appid, name, installdir).
pub fn parse_appmanifest(text: &str) -> Option<(i64, String, String)> {
    let mut appid: i64 = 0;
    let mut name = String::new();
    let mut installdir = String::new();
    for line in text.lines() {
        if appid == 0 {
            if let Some(v) = vdf_value(line, "appid") {
                appid = v.trim().parse::<i64>().unwrap_or(0);
            }
        }
        if name.is_empty() {
            if let Some(v) = vdf_value(line, "name") {
                name = v;
            }
        }
        if installdir.is_empty() {
            if let Some(v) = vdf_value(line, "installdir") {
                installdir = v;
            }
        }
    }
    if installdir.is_empty() {
        return None;
    }
    Some((appid, name, installdir))
}

#[cfg(windows)]
fn registry_steam_path() -> Option<String> {
    use std::os::windows::process::CommandExt;
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    let probes = [
        ("HKCU\\Software\\Valve\\Steam", "SteamPath"),
        ("HKLM\\SOFTWARE\\WOW6432Node\\Valve\\Steam", "InstallPath"),
    ];
    for (key, val) in probes {
        if let Ok(out) = std::process::Command::new("reg")
            .args(["query", key, "/v", val])
            .creation_flags(CREATE_NO_WINDOW)
            .output()
        {
            let text = String::from_utf8_lossy(&out.stdout);
            for line in text.lines() {
                if let Some(i) = line.find("REG_SZ") {
                    let v = line[i + 6..].trim();
                    if !v.is_empty() {
                        return Some(v.replace('/', "\\"));
                    }
                }
            }
        }
    }
    None
}

/// Every Steam library root on this PC (the Steam install plus libraryfolders.vdf).
pub fn steam_roots() -> Vec<PathBuf> {
    let mut roots: Vec<PathBuf> = Vec::new();
    fn add(p: PathBuf, roots: &mut Vec<PathBuf>) {
        if p.is_dir() && !roots.iter().any(|x| x == &p) {
            roots.push(p);
        }
    }
    #[cfg(windows)]
    {
        if let Some(p) = registry_steam_path() {
            add(PathBuf::from(p), &mut roots);
        }
    }
    if let Ok(pf) = std::env::var("ProgramFiles(x86)") {
        add(PathBuf::from(pf).join("Steam"), &mut roots);
    }
    if let Ok(pf) = std::env::var("ProgramFiles") {
        add(PathBuf::from(pf).join("Steam"), &mut roots);
    }
    add(PathBuf::from("C:/Program Files (x86)/Steam"), &mut roots);
    let base = roots.clone();
    for root in base {
        for rel in ["steamapps/libraryfolders.vdf", "config/libraryfolders.vdf"] {
            if let Ok(text) = fs::read_to_string(root.join(rel)) {
                for p in parse_library_folders(&text) {
                    add(PathBuf::from(p), &mut roots);
                }
            }
        }
    }
    roots
}

const STEAM_SKIP: [&str; 9] = [
    "redistributable",
    "steamworks",
    "proton",
    "runtime",
    "steam sdk",
    "steamvr",
    "steam linux",
    "wallpaper engine",
    "soundpad",
];

/// Games installed in the Steam libraries (steamapps/common/<installdir>).
pub fn scan_steam_libraries() -> Vec<FoundGame> {
    let mut out: Vec<FoundGame> = Vec::new();
    for lib in steam_roots() {
        let apps = lib.join("steamapps");
        let rd = match fs::read_dir(&apps) {
            Ok(r) => r,
            Err(_) => continue,
        };
        for ent in rd.flatten() {
            let fname = ent.file_name().to_string_lossy().to_lowercase();
            if !fname.starts_with("appmanifest_") || !fname.ends_with(".acf") {
                continue;
            }
            let text = match fs::read_to_string(ent.path()) {
                Ok(t) => t,
                Err(_) => continue,
            };
            let parsed = match parse_appmanifest(&text) {
                Some(v) => v,
                None => continue,
            };
            let mut appid = parsed.0;
            let name = parsed.1;
            let installdir = parsed.2;
            if appid <= 0 {
                appid = fname
                    .trim_start_matches("appmanifest_")
                    .trim_end_matches(".acf")
                    .parse::<i64>()
                    .unwrap_or(0);
            }
            let low = name.to_lowercase();
            if STEAM_SKIP.iter().any(|x| low.contains(x)) {
                continue;
            }
            let dir = apps.join("common").join(&installdir);
            if !dir.is_dir() {
                continue;
            }
            let dir_s = dir.to_string_lossy().to_string();
            let exe = match crate::library::find_launch_exe(&dir_s, "", &name) {
                Some(e) => e,
                None => continue,
            };
            let rel = exe
                .strip_prefix(&dir)
                .map(|p| p.to_string_lossy().replace('\\', "/"))
                .unwrap_or_else(|_| exe.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default());
            if out.iter().any(|g| g.path.eq_ignore_ascii_case(&dir_s)) {
                continue;
            }
            let title = if name.trim().is_empty() { installdir.clone() } else { name };
            out.push(FoundGame {
                title,
                appid,
                path: dir_s,
                exe: rel,
                source: "steam".to_string(),
            });
        }
    }
    out
}

/// Standalone games sitting as one folder per game under `root` (download folder etc.).
pub fn scan_folder_games(root: &Path) -> Vec<FoundGame> {
    let mut out: Vec<FoundGame> = Vec::new();
    if !root.is_dir() {
        return out;
    }
    let rd = match fs::read_dir(root) {
        Ok(r) => r,
        Err(_) => return out,
    };
    for ent in rd.flatten() {
        let path = ent.path();
        if !path.is_dir() {
            continue;
        }
        let fname = ent.file_name().to_string_lossy().to_string();
        let low = fname.to_lowercase();
        if low.starts_with("_staging") || low == "backups" {
            continue;
        }
        let title = fname.replace('_', " ").replace('-', " ").split_whitespace().collect::<Vec<_>>().join(" ");
        if title.is_empty() {
            continue;
        }
        let dir_s = path.to_string_lossy().to_string();
        if let Some(exe) = crate::library::find_launch_exe(&dir_s, "", &title) {
            let rel = exe
                .strip_prefix(&path)
                .map(|p| p.to_string_lossy().replace('\\', "/"))
                .unwrap_or_else(|_| exe.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default());
            out.push(FoundGame {
                title,
                appid: 0,
                path: dir_s,
                exe: rel,
                source: "folder".to_string(),
            });
        }
    }
    out
}

/// All detectable local games: Steam libraries first, then folders in `download_dir`.
pub fn scan_all(download_dir: &str) -> Vec<FoundGame> {
    let mut out = scan_steam_libraries();
    let extra = scan_folder_games(Path::new(download_dir.trim()));
    for g in extra {
        if !out.iter().any(|x| x.path.eq_ignore_ascii_case(&g.path)) {
            out.push(g);
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn libraryfolders_parse() {
        let vdf = "{\n\t\"libraryfolders\"\n\t{\n\t\t\"0\"\n\t\t{\n\t\t\t\"path\"\t\t\"C:\\\\Program Files (x86)\\\\Steam\"\n\t\t}\n\t\t\"1\"\n\t\t{\n\t\t\t\"path\"\t\t\"D:\\\\SteamLibrary\"\n\t\t}\n\t}\n}";
        let paths = parse_library_folders(vdf);
        assert_eq!(paths.len(), 2);
        assert_eq!(paths[0], "C:\\Program Files (x86)\\Steam");
        assert_eq!(paths[1], "D:\\SteamLibrary");
    }

    #[test]
    fn manifest_parse() {
        let acf = "\"AppState\"\n{\n\t\"appid\"\t\t\"570\"\n\t\"name\"\t\t\"Dota 2\"\n\t\"installdir\"\t\t\"dota 2 beta\"\n}";
        let (id, name, dir) = parse_appmanifest(acf).unwrap();
        assert_eq!(id, 570);
        assert_eq!(name, "Dota 2");
        assert_eq!(dir, "dota 2 beta");
        assert!(parse_appmanifest("\"AppState\"\n{\n\t\"appid\" \"1\"\n}").is_none());
    }
}
