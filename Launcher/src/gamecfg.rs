//! Per-game config files, crack/patch management, Steam emulator account and GitHub
//! save backups. Everything lives as small JSON files under the launcher's app-data
//! folder (`games/<key>.json`), so the launcher never touches the game files unless
//! the user presses a button.

use serde::{Deserialize, Serialize};
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};

#[derive(Clone, Serialize, Deserialize, Default)]
pub struct GameConfig {
    #[serde(default)]
    pub appid: i64,
    #[serde(default)]
    pub slug: String,
    #[serde(default)]
    pub title: String,
    /// Executable override relative to the game folder (empty = automatic).
    #[serde(default)]
    pub exe: String,
    /// Extra arguments passed when the game is started.
    #[serde(default)]
    pub args: String,
    /// Steam emulator used for this game (Goldberg, OnlineFix, RUNE, CODEX...).
    #[serde(default)]
    pub emulator: String,
    /// Account name written to the emulator's `steam_settings/account_name.txt`.
    #[serde(default)]
    pub emulator_account: String,
    /// Saves folder for this game (local path).
    #[serde(default)]
    pub save_dir: String,
    /// GitHub repo (`owner/name`) the saves are backed up to.
    #[serde(default)]
    pub saves_repo: String,
    /// Path inside that repo (default `saves/<key>`).
    #[serde(default)]
    pub saves_path: String,
    /// Free note about applied cracks/patches.
    #[serde(default)]
    pub patch_note: String,
    /// Whether the user marked the crack/patch as applied.
    #[serde(default)]
    pub patch_applied: bool,
    /// Last time saves were uploaded to GitHub (unix seconds, 0 = never).
    #[serde(default)]
    pub last_sync: i64,
}

pub fn games_dir() -> PathBuf {
    crate::store::app_data_dir().join("games")
}

pub fn key_for(slug: &str, appid: i64) -> String {
    let base = if appid > 0 {
        format!("appid-{}", appid)
    } else {
        slug.trim().to_lowercase()
    };
    let cleaned: String = base
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() || c == '-' || c == '_' { c } else { '_' })
        .collect();
    if cleaned.is_empty() {
        "game".to_string()
    } else {
        cleaned
    }
}

fn cfg_path(key: &str) -> PathBuf {
    games_dir().join(format!("{}.json", key))
}

pub fn load(key: &str) -> GameConfig {
    let path = cfg_path(key);
    match fs::read_to_string(&path) {
        Ok(text) => serde_json::from_str(&text).unwrap_or_default(),
        Err(_) => GameConfig::default(),
    }
}

pub fn save(key: &str, cfg: &GameConfig) {
    let path = cfg_path(key);
    if let Some(parent) = path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    if let Ok(text) = serde_json::to_string_pretty(cfg) {
        let _ = fs::write(path, text);
    }
}

// --- crack / patch detection ---------------------------------------------------------

#[derive(Clone, Default)]
pub struct CrackInfo {
    pub names: Vec<String>,
    pub files: usize,
}

const CRACK_MARKERS: [(&str, &str); 14] = [
    ("Goldberg", "steam_api.dll"),
    ("Goldberg", "steam_settings"),
    ("Goldberg", "steam_emu.ini"),
    ("OnlineFix", "onlinefix.ini"),
    ("OnlineFix", "onlinefix64.dll"),
    ("RUNE", "rune.ini"),
    ("CODEX", "codex.ini"),
    ("CODEX", "steam_emu.ini"),
    ("ElAmigos", "elamigos"),
    ("FitGirl", "fitgirl"),
    ("DODI", "dodi"),
    ("TENOKE", "tenoke.ini"),
    ("Empress", "empress"),
    ("Goldberg", "configs.user.ini"),
];

fn walk_markers(dir: &Path, depth: usize, names: &mut Vec<String>, files: &mut usize) {
    let rd = match fs::read_dir(dir) {
        Ok(r) => r,
        Err(_) => return,
    };
    for ent in rd.flatten() {
        let path = ent.path();
        let low = path
            .file_name()
            .map(|s| s.to_string_lossy().to_lowercase())
            .unwrap_or_default();
        for &(crack, marker) in CRACK_MARKERS.iter() {
            if low == marker || (low.contains(marker) && low.ends_with(".ini") && marker.contains('.')) {
                if !names.iter().any(|n| n == crack) {
                    names.push(crack.to_string());
                }
                *files += 1;
            }
        }
        let ft = match ent.file_type() {
            Ok(t) => t,
            Err(_) => continue,
        };
        if ft.is_dir() && depth > 0 && low != "steamapps" && low != "__pycache__" {
            walk_markers(&path, depth - 1, names, files);
        }
    }
}

/// Look for a crack/emulator inside an installed game folder (two levels deep).
pub fn detect_crack(dir: &Path) -> CrackInfo {
    let mut info = CrackInfo::default();
    if !dir.is_dir() {
        return info;
    }
    walk_markers(dir, 2, &mut info.names, &mut info.files);
    info
}

/// Write the account name into Goldberg's `steam_settings/account_name.txt` (and the
/// `AccountName=` key of `configs.user.ini` when that file exists).
pub fn apply_emulator_account(game_dir: &Path, account: &str) -> Result<String, String> {
    let name = account.trim();
    if name.is_empty() {
        return Err("نام حساب خالی است.".to_string());
    }
    if !game_dir.is_dir() {
        return Err("پوشه بازی پیدا نشد.".to_string());
    }
    let settings = game_dir.join("steam_settings");
    let _ = fs::create_dir_all(&settings);
    let acc_file = settings.join("account_name.txt");
    fs::write(&acc_file, name.as_bytes()).map_err(|e| format!("نوشتن فایل حساب ممکن نشد: {}", e))?;
    let ini = settings.join("configs.user.ini");
    if ini.is_file() {
        if let Ok(text) = fs::read_to_string(&ini) {
            let mut out: Vec<String> = Vec::new();
            let mut found = false;
            for line in text.lines() {
                if line.trim_start().starts_with("AccountName") {
                    out.push(format!("AccountName={}", name));
                    found = true;
                } else {
                    out.push(line.to_string());
                }
            }
            if !found {
                out.push(format!("AccountName={}", name));
            }
            let _ = fs::write(&ini, out.join("\n"));
        }
    }
    Ok(format!("نام حساب «{}» برای شبیه‌ساز استیم نوشته شد.", name))
}

// --- GitHub saves backup -------------------------------------------------------------

pub fn base64_encode(data: &[u8]) -> String {
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity((data.len() + 2) / 3 * 4);
    let mut i = 0;
    while i + 3 <= data.len() {
        let n = ((data[i] as u32) << 16) | ((data[i + 1] as u32) << 8) | data[i + 2] as u32;
        out.push(TABLE[((n >> 18) & 63) as usize] as char);
        out.push(TABLE[((n >> 12) & 63) as usize] as char);
        out.push(TABLE[((n >> 6) & 63) as usize] as char);
        out.push(TABLE[(n & 63) as usize] as char);
        i += 3;
    }
    let rem = data.len() - i;
    if rem == 1 {
        let n = (data[i] as u32) << 16;
        out.push(TABLE[((n >> 18) & 63) as usize] as char);
        out.push(TABLE[((n >> 12) & 63) as usize] as char);
        out.push('=');
        out.push('=');
    } else if rem == 2 {
        let n = ((data[i] as u32) << 16) | ((data[i + 1] as u32) << 8);
        out.push(TABLE[((n >> 18) & 63) as usize] as char);
        out.push(TABLE[((n >> 12) & 63) as usize] as char);
        out.push(TABLE[((n >> 6) & 63) as usize] as char);
        out.push('=');
    }
    out
}

fn collect_files(dir: &Path, base: &Path, out: &mut Vec<(String, PathBuf)>, depth: usize) {
    if depth == 0 || out.len() > 400 {
        return;
    }
    let rd = match fs::read_dir(dir) {
        Ok(r) => r,
        Err(_) => return,
    };
    for ent in rd.flatten() {
        let path = ent.path();
        let ft = match ent.file_type() {
            Ok(t) => t,
            Err(_) => continue,
        };
        if ft.is_dir() {
            collect_files(&path, base, out, depth - 1);
        } else if ft.is_file() {
            let size = fs::metadata(&path).map(|m| m.len()).unwrap_or(0);
            if size > 4 * 1024 * 1024 {
                continue;
            }
            let rel = path
                .strip_prefix(base)
                .map(|p| p.to_string_lossy().replace('\\', "/"))
                .unwrap_or_else(|_| path.file_name().map(|s| s.to_string_lossy().to_string()).unwrap_or_default());
            out.push((rel, path));
        }
    }
}

/// Zip a saves folder (zip path = relative file path inside it).
pub fn zip_dir(dir: &Path) -> Result<Vec<u8>, String> {
    if !dir.is_dir() {
        return Err("پوشه سیو پیدا نشد.".to_string());
    }
    let mut files: Vec<(String, PathBuf)> = Vec::new();
    collect_files(dir, dir, &mut files, 6);
    if files.is_empty() {
        return Err("پوشه سیو خالی است.".to_string());
    }
    let mut buf = std::io::Cursor::new(Vec::new());
    {
        let mut writer = zip::ZipWriter::new(&mut buf);
        let opts = zip::write::SimpleFileOptions::default();
        for (name, path) in &files {
            if let Ok(bytes) = fs::read(path) {
                if writer.start_file(name.as_str(), opts).is_ok() {
                    let _ = writer.write_all(&bytes);
                }
            }
        }
        let _ = writer.finish();
    }
    Ok(buf.into_inner())
}

/// Upload the saves zip to a GitHub repo as `<saves_path>/saves.zip`.
pub fn github_upload_saves(
    dir: &Path,
    repo: &str,
    token: &str,
    path_in_repo: &str,
) -> Result<String, String> {
    let repo = repo.trim().trim_start_matches("https://github.com/").trim_end_matches('/');
    let token = token.trim();
    if repo.is_empty() || !repo.contains('/') {
        return Err("مخزن گیت‌هاب را به شکل owner/repo بنویس.".to_string());
    }
    if token.is_empty() {
        return Err("توکن گیت‌هاب در تنظیمات ثبت نشده.".to_string());
    }
    let bytes = zip_dir(dir)?;
    let b64 = base64_encode(&bytes);
    let path = path_in_repo.trim().trim_matches('/');
    let path = if path.is_empty() { "saves".to_string() } else { path.to_string() };
    let file_path = format!("{}/saves.zip", path);
    let url = format!("https://api.github.com/repos/{}/contents/{}", repo, file_path);
    let client = crate::api::http();
    // Existing file sha (a new file needs none).
    let mut sha = String::new();
    if let Ok(resp) = client.get(&url).header("Authorization", format!("Bearer {}", token)).header("User-Agent", "RitroLauncher").send() {
        if resp.status().is_success() {
            if let Ok(v) = resp.json::<serde_json::Value>() {
                sha = v.get("sha").and_then(|s| s.as_str()).unwrap_or("").to_string();
            }
        }
    }
    let mut body = serde_json::json!({
        "message": "Ritro Launcher saves backup",
        "content": b64,
    });
    if !sha.is_empty() {
        body["sha"] = serde_json::Value::String(sha);
    }
    let resp = client
        .put(&url)
        .header("Authorization", format!("Bearer {}", token))
        .header("User-Agent", "RitroLauncher")
        .json(&body)
        .send()
        .map_err(|e| format!("اتصال به گیت‌هاب برقرار نشد: {}", e))?;
    let status = resp.status();
    if !status.is_success() {
        let text = resp.text().unwrap_or_default();
        return Err(format!("گیت‌هاب قبول نکرد ({}): {}", status.as_u16(), text.chars().take(120).collect::<String>()));
    }
    Ok(format!("سیوها به {}/{} فرستاده شد.", repo, file_path))
}


// --- v1.0.21: Goldberg identity, saves restore, automatic crack apply ---------------

/// Write the signed-in Ritro profile into Goldberg's steam_settings: account name,
/// steam id, account id and avatar.png, so the game shows the user's Ritro identity.
pub fn apply_goldberg_identity(
    game_dir: &Path,
    name: &str,
    public_id: &str,
    steam_id: &str,
    avatar_png: Option<&[u8]>,
) -> Result<String, String> {
    let display = if name.trim().is_empty() { "RitroUser".to_string() } else { name.trim().to_string() };
    if !game_dir.is_dir() {
        return Err("پوشه بازی پیدا نشد.".to_string());
    }
    let settings = game_dir.join("steam_settings");
    fs::create_dir_all(&settings).map_err(|e| format!("ساخت پوشه steam_settings ممکن نشد: {}", e))?;
    fs::write(settings.join("account_name.txt"), display.as_bytes()).map_err(|e| e.to_string())?;
    let pid = if public_id.trim().is_empty() { "1" } else { public_id.trim() };
    let _ = fs::write(settings.join("account_id.txt"), pid.as_bytes());
    let sid = if steam_id.trim().is_empty() { "76561197960265729" } else { steam_id.trim() };
    let _ = fs::write(settings.join("user_steam_id.txt"), sid.as_bytes());
    let mut wrote_avatar = false;
    if let Some(bytes) = avatar_png {
        if bytes.len() > 100 {
            if let Ok(img) = image::load_from_memory(bytes) {
                if img.save(settings.join("avatar.png")).is_ok() {
                    wrote_avatar = true;
                }
            } else if fs::write(settings.join("avatar.png"), bytes).is_ok() {
                wrote_avatar = true;
            }
        }
    }
    let _ = apply_emulator_account(game_dir, &display);
    Ok(format!(
        "نام «{}»{} برای شبیه‌ساز بازی نوشته شد.",
        display,
        if wrote_avatar { " و آواتار" } else { "" }
    ))
}

fn base64_decode(input: &str) -> Result<Vec<u8>, String> {
    let mut out = Vec::with_capacity(input.len() * 3 / 4);
    let mut buf = 0u32;
    let mut bits = 0u32;
    for c in input.bytes() {
        let val = match c {
            b'A'..=b'Z' => (c - b'A') as u32,
            b'a'..=b'z' => (c - b'a' + 26) as u32,
            b'0'..=b'9' => (c - b'0' + 52) as u32,
            b'+' | b'-' => 62,
            b'/' | b'_' => 63,
            b'=' => break,
            _ => continue,
        };
        buf = (buf << 6) | val;
        bits += 6;
        if bits >= 8 {
            bits -= 8;
            out.push(((buf >> bits) & 0xff) as u8);
        }
    }
    Ok(out)
}

/// Download `<saves_path>/saves.zip` from the GitHub saves repo and unpack it into dir.
pub fn github_restore_saves(dir: &Path, repo: &str, token: &str, path_in_repo: &str) -> Result<String, String> {
    use std::io::Read;
    let repo = repo.trim().trim_start_matches("https://github.com/").trim_end_matches('/');
    let token = token.trim();
    if repo.is_empty() || !repo.contains('/') {
        return Err("مخزن گیت‌هاب را به شکل owner/repo بنویس.".to_string());
    }
    if token.is_empty() {
        return Err("توکن گیت‌هاب در تنظیمات ثبت نشده.".to_string());
    }
    let path = path_in_repo.trim().trim_matches('/');
    let path = if path.is_empty() { "saves".to_string() } else { path.to_string() };
    let url = format!("https://api.github.com/repos/{}/contents/{}/saves.zip", repo, path);
    let client = crate::api::http();
    let resp = client
        .get(&url)
        .header("Authorization", format!("Bearer {}", token))
        .header("User-Agent", "RitroLauncher")
        .send()
        .map_err(|e| format!("اتصال به گیت‌هاب برقرار نشد: {}", e))?;
    let status = resp.status();
    if !status.is_success() {
        return Err(format!("فایل سیو روی گیت‌هاب پیدا نشد ({})", status.as_u16()));
    }
    let v: serde_json::Value = resp.json().map_err(|e| e.to_string())?;
    let b64 = v.get("content").and_then(|x| x.as_str()).unwrap_or("");
    let clean: String = b64.chars().filter(|c| !c.is_whitespace()).collect();
    let bytes = base64_decode(&clean)?;
    if !dir.is_dir() {
        return Err("پوشه مقصد سیو پیدا نشد.".to_string());
    }
    let mut archive = zip::ZipArchive::new(std::io::Cursor::new(bytes)).map_err(|e| format!("زیپ سیو خوانده نشد: {}", e))?;
    let mut count = 0usize;
    for i in 0..archive.len() {
        let mut file = match archive.by_index(i) {
            Ok(f) => f,
            Err(_) => continue,
        };
        let name = file.name().replace(chr(92), "/");
        if name.contains("..") || name.starts_with('/') {
            continue;
        }
        let out = dir.join(&name);
        if name.ends_with('/') {
            let _ = fs::create_dir_all(&out);
            continue;
        }
        if let Some(parent) = out.parent() {
            let _ = fs::create_dir_all(parent);
        }
        let mut buf = Vec::new();
        if file.read_to_end(&mut buf).is_ok() && fs::write(&out, &buf).is_ok() {
            count += 1;
        }
    }
    Ok(format!("{} فایل سیو از گیت‌هاب برگردانده شد.", count))
}

/// When the game root has no crack yet but a crack/emulator subfolder sits next to it
/// (Crack, CODEX, RUNE, Online-Fix, Goldberg...), copy that folder over the root.
pub fn auto_apply_crack(game_dir: &Path) -> usize {
    if !game_dir.is_dir() {
        return 0;
    }
    if !detect_crack(game_dir).names.is_empty() {
        return 0;
    }
    let names = [
        "crack", "codex", "rune", "online-fix", "onlinefix", "goldberg", "elamigos", "fitgirl",
        "tenoke", "empress", "nodvd", "cracked",
    ];
    let rd = match fs::read_dir(game_dir) {
        Ok(r) => r,
        Err(_) => return 0,
    };
    for ent in rd.flatten() {
        let path = ent.path();
        if !path.is_dir() {
            continue;
        }
        let low = path
            .file_name()
            .map(|s| s.to_string_lossy().to_lowercase())
            .unwrap_or_default();
        let looks_like = names.iter().any(|n| low == *n || low.contains(n)) || !detect_crack(&path).names.is_empty();
        if !looks_like {
            continue;
        }
        let mut copied = 0usize;
        let _ = copy_crack_tree(&path, game_dir, &mut copied);
        if copied > 0 {
            return copied;
        }
    }
    0
}

fn copy_crack_tree(src: &Path, dst: &Path, copied: &mut usize) -> std::io::Result<()> {
    for ent in fs::read_dir(src)?.flatten() {
        let path = ent.path();
        let out = dst.join(ent.file_name());
        if path.is_dir() {
            fs::create_dir_all(&out)?;
            copy_crack_tree(&path, &out, copied)?;
        } else if path.is_file() {
            if let Some(parent) = out.parent() {
                let _ = fs::create_dir_all(parent);
            }
            if fs::copy(&path, &out).is_ok() {
                *copied += 1;
            }
        }
    }
    Ok(())
}
