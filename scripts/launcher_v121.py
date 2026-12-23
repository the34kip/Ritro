#!/usr/bin/env python3
"""Ritro Launcher v1.0.21 source patch (idempotent).

Adds the friends/chat/presence/invites/voice-room stack, Goldberg profile
writing, GitHub saves restore and automatic crack apply, and registers the
launcher social router on the backend. Run from the repo root.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
L = ROOT / "Launcher"


def read(p):
    return p.read_text(encoding="utf-8")


def write(p, t):
    p.write_text(t, encoding="utf-8")


def replace_once(text, old, new, label):
    if new in text:
        print(f"ok (already): {label}")
        return text
    assert old in text, f"anchor missing: {label}"
    print(f"patched: {label}")
    return text.replace(old, new, 1)


# ---- Cargo.toml: audio (cpal) + WebSocket client for voice rooms
cargo = L / "Cargo.toml"
t = read(cargo)
if "cpal" not in t:
    t = replace_once(
        t,
        'zip = { version = "2", default-features = false, features = ["deflate"] }',
        'zip = { version = "2", default-features = false, features = ["deflate"] }\n'
        'cpal = "0.15"\n'
        'tungstenite = { version = "0.24", default-features = false, features = ["handshake", "rustls-tls-webpki-roots"] }',
        "Cargo.toml deps",
    )
    write(cargo, t)

# ---- main.rs
main = L / "src" / "main.rs"
t = read(main)
t = replace_once(t, "mod download;\n", "mod download;\nmod friends_ui;\nmod social;\nmod voice;\n", "main mods")
t = replace_once(
    t,
    "    Account,\n    Settings,\n}",
    "    Account,\n    Settings,\n    Friends,\n}",
    "Screen::Friends",
)
t = replace_once(
    t,
    "    GithubSaves(Result<String, String>),\n}",
    "    GithubSaves(Result<String, String>),\n    Social(friends_ui::SocialEvent),\n}",
    "Msg::Social",
)
new_fields = """    gc_msg: String,
    social: social::SocialState,
    social_user_loaded: bool,
    social_err: String,
    social_poll_at: Instant,
    social_inflight: bool,
    social_add_code: String,
    social_add_msg: String,
    chat_with: i64,
    chat_msgs: Vec<social::ChatMsg>,
    chat_input: String,
    chat_poll_at: Instant,
    chat_inflight: bool,
    party_code: String,
    party_title: String,
    party_members: Vec<social::SocialUser>,
    party_poll_at: Instant,
    party_join_input: String,
    voice_room_input: String,
    voice_on: bool,
    voice_room: String,
    voice_handle: Option<voice::VoiceHandle>,
    voice_status: String,
    presence_at: Instant,
    avatar_url: String,
    avatar_bytes: Option<Vec<u8>>,
}"""
if "social_poll_at: Instant" not in t:
    old = "    gc_msg: String,\n}"
    assert old in t, "App fields anchor missing"
    t = t.replace(old, new_fields, 1)
    print("patched: App fields")

new_inits = """            gc_msg: String::new(),
            social: social::SocialState::default(),
            social_user_loaded: false,
            social_err: String::new(),
            social_poll_at: Instant::now(),
            social_inflight: false,
            social_add_code: String::new(),
            social_add_msg: String::new(),
            chat_with: 0,
            chat_msgs: Vec::new(),
            chat_input: String::new(),
            chat_poll_at: Instant::now(),
            chat_inflight: false,
            party_code: String::new(),
            party_title: String::new(),
            party_members: Vec::new(),
            party_poll_at: Instant::now(),
            party_join_input: String::new(),
            voice_room_input: String::new(),
            voice_on: false,
            voice_room: String::new(),
            voice_handle: None,
            voice_status: String::new(),
            presence_at: Instant::now(),
            avatar_url: String::new(),
            avatar_bytes: None,
        };"""
if "social_poll_at: Instant::now()" not in t:
    old = "            gc_msg: String::new(),\n        };"
    assert old in t, "App init anchor missing"
    t = t.replace(old, new_inits, 1)
    print("patched: App init")

t = replace_once(
    t,
    "                    Screen::Settings => self.draw_settings(ui, content),\n",
    "                    Screen::Settings => self.draw_settings(ui, content),\n                    Screen::Friends => self.draw_friends(ui, content),\n",
    "update match Friends",
)
t = replace_once(
    t,
    "                    Err(e) => self.say(&format!(\"بازگردانی نشد: {}\", e)),\n                },\n            }\n        }\n",
    "                    Err(e) => self.say(&format!(\"بازگردانی نشد: {}\", e)),\n                },\n                Msg::Social(ev) => self.handle_social_event(ev),\n            }\n        }\n",
    "poll Social arm",
)
t = replace_once(t, "        self.tick_installs();\n    }\n\n    // --- top bar", "        self.tick_social();\n        self.tick_installs();\n    }\n\n    // --- top bar", "poll tick_social")

old_launch = """    fn launch_installed(&mut self, item: &store::InstalledItem) {
        match library::find_launch_exe(&item.path, &item.file, &item.title) {"""
new_launch = """    fn launch_installed(&mut self, item: &store::InstalledItem) {
        // v1.0.21: auto-apply a crack folder when the game still needs one, and
        // write the signed-in Ritro profile (name, avatar, steam id) into Goldberg.
        let game_dir = PathBuf::from(&item.path);
        if game_dir.is_dir() {
            let crack_n = gamecfg::auto_apply_crack(&game_dir);
            if self.user.is_some() {
                let msg = self.apply_identity_to(&game_dir);
                if crack_n > 0 {
                    self.say(&format!("{} فایل کرک خودکار اعمال شد و {}", crack_n, msg));
                }
            } else if crack_n > 0 {
                self.say(&format!("{} فایل کرک خودکار اعمال شد.", crack_n));
            }
        }
        match library::find_launch_exe(&item.path, &item.file, &item.title) {"""
t = replace_once(t, old_launch, new_launch, "launch_installed identity")
t = replace_once(
    t,
    "                Ok(run) => {\n                    self.running.push(run);\n                    self.say(&format!(\"{} اجرا شد.\", item.title));",
    "                Ok(run) => {\n                    self.running.push(run);\n                    self.presence_at = Instant::now();\n                    self.say(&format!(\"{} اجرا شد.\", item.title));",
    "launch presence ping",
)
t = replace_once(
    t,
    "        self.user = None;\n        self.say(\"از حساب خارج شدی.\");",
    "        self.user = None;\n        self.social = social::SocialState::default();\n        self.chat_with = 0;\n        self.chat_msgs.clear();\n        self.party_code.clear();\n        self.party_members.clear();\n        self.stop_voice();\n        self.say(\"از حساب خارج شدی.\");",
    "logout clears social",
)
write(main, t)

# ---- steamui.rs: Friends tab + dock entry, Goldberg identity + restore buttons
sui = L / "src" / "steamui.rs"
t = read(sui)
old_tabs = """        let tabs: [(&str, Screen); 4] = [
            ("فروشگاه", Screen::Store),
            ("کتابخانه", Screen::LibraryHome),
            ("انجمن", Screen::Community),
            ("پروفایل", Screen::Profile),
        ];"""
new_tabs = """        let tabs: [(&str, Screen); 5] = [
            ("فروشگاه", Screen::Store),
            ("کتابخانه", Screen::LibraryHome),
            ("انجمن", Screen::Community),
            ("دوستان", Screen::Friends),
            ("پروفایل", Screen::Profile),
        ];"""
t = replace_once(t, old_tabs, new_tabs, "top tabs Friends")
old_dock = """        let tabs: [(&str, Screen, &'static str); 5] = [
            ("کتابخانه", Screen::LibraryHome, "gamepad"),
            ("فروشگاه", Screen::Store, "home"),
            ("دانلودها", Screen::Library, "download"),
            ("انجمن", Screen::Community, "heart"),
            ("پروفایل", Screen::Profile, "user"),
        ];"""
new_dock = """        let tabs: [(&str, Screen, &'static str); 6] = [
            ("کتابخانه", Screen::LibraryHome, "gamepad"),
            ("فروشگاه", Screen::Store, "home"),
            ("دانلودها", Screen::Library, "download"),
            ("انجمن", Screen::Community, "heart"),
            ("دوستان", Screen::Friends, "link"),
            ("پروفایل", Screen::Profile, "user"),
        ];"""
t = replace_once(t, old_dock, new_dock, "dock Friends")

old_acc = """                let msg = gamecfg::apply_emulator_account(&dir, &self.gc.emulator_account);
                self.gc_msg = match msg {
                    Ok(m) => m,
                    Err(e) => format!("خطا: {}", e),
                };"""
new_acc = """                self.gc_msg = self.apply_identity_to(&dir);"""
t = replace_once(t, old_acc, new_acc, "emulator button uses Goldberg profile")

old_patch_tail = """                self.gc.patch_applied = !self.gc.patch_applied;
                gamecfg::save(&self.gc_key, &self.gc);
            }
            iy += 38.0;"""
new_patch_tail = """                self.gc.patch_applied = !self.gc.patch_applied;
                gamecfg::save(&self.gc_key, &self.gc);
            }
            let b_rest = Rect::from_min_size(pos2(right - 12.0 - 110.0 - 10.0 - 150.0 - 10.0 - 210.0, iy), vec2(210.0, 30.0));
            if button(ui, p, box_rect, b_rest, "بازگردانی سیو از گیت‌هاب", Some("download"), BtnStyle::Ghost, pal, &self.icons, "gc_savr") {
                let repo = self.gc.saves_repo.clone();
                let token = self.cfg.github_saves_token.clone();
                let dir = if !self.gc.save_dir.trim().is_empty() {
                    self.gc.save_dir.clone()
                } else {
                    it.path.clone()
                };
                let path = if self.gc.saves_path.trim().is_empty() { format!("saves/{}", self.gc_key) } else { self.gc.saves_path.clone() };
                if repo.trim().is_empty() || token.trim().is_empty() {
                    self.gc_msg = "مخزن و توکن گیت‌هاب را در تنظیمات مشخص کن.".to_string();
                } else {
                    self.gc_msg = "در حال برگرداندن سیوها از گیت‌هاب...".to_string();
                    let tx = self.tx.clone();
                    let ctx = self.ctx.clone();
                    std::thread::spawn(move || {
                        let res = gamecfg::github_restore_saves(Path::new(&dir), &repo, &token, &path);
                        let _ = tx.send(crate::Msg::GithubSaves(res));
                        ctx.request_repaint();
                    });
                }
            }
            iy += 38.0;"""
t = replace_once(t, old_patch_tail, new_patch_tail, "restore saves button")
write(sui, t)

# ---- gamecfg.rs additions
gc = L / "src" / "gamecfg.rs"
t = read(gc)
if "apply_goldberg_identity" not in t:
    t += '''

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
        let name = file.name().replace('\\', "/");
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
'''
    write(gc, t)
    print("patched: gamecfg additions")

# ---- README-RS-FA.md notes
readme = L / "README-RS-FA.md"
t = read(readme)
if "v1.0.21" not in t:
    t += '''

## نسخه 1.0.21: دوستان، چت، تماس صوتی و پروفایل درون بازی

- دوستان: کد دوستی (شناسه عمومی حساب ریترو)، فرستادن و قبول درخواست، لیست دوستان با وضعیت آنلاین و «در حال بازی».
- چت متنی با دوستان و نمایش پیام‌های نخوانده.
- وضعیت «در حال بازی» روی سرور ریترو ذخیره می‌شود و دوستان و بقیه کاربران می‌بینند.
- دعوت به بازی از لیست دوستان؛ اتاق خصوصی با کد اتاق برای بازی با هم.
- تماس صوتی از طریق اتاق صوتی سرور ریترو (WebSocket روی همان سرور، بدون TeamSpeak و بدون نیاز به رفع بلاک).
- نوشتن خودکار نام، آواتار و شناسه استیم حساب ریترو در steam_settings گلدبرگ هنگام اجرای بازی.
- بازگردانی سیو از گیت‌هاب (در کنار فرستادن سیو) و اعمال خودکار پوشه کرک هنگام اجرا.
'''
    write(readme, t)
    print("patched: README notes")

# ---- backend: register the launcher social router in app/main.py
mp = ROOT / "Ritrohub" / "ritrohub" / "Ritro_backend" / "R.i.s.h" / "app" / "main.py"
if mp.is_file():
    t = read(mp)
    if "launcher_social" not in t:
        t = replace_once(t, "    link_import,\n", "    launcher_social,\n    link_import,\n", "main.py import launcher_social")
        old_inc = "app.include_router(pally_ops.router)"
        assert old_inc in t, "main.py include anchor missing"
        t = t.replace(
            old_inc,
            old_inc + "\ntry:\n    app.include_router(launcher_social.router)\nexcept Exception:  # optional launcher API must never break the site\n    pass",
            1,
        )
        write(mp, t)
        print("patched: main.py router include")
    else:
        print("ok (already): main.py router include")
else:
    print("warn: backend main.py not found (skipped)")

print("launcher v1.0.21 patch complete")
