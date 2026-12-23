//! v1.0.25: in-game overlay window (like the Steam / Goldberg overlay).
//!
//! Shift+F9 (global on Windows, also works while the launcher is focused) opens
//! a small always-on-top borderless window over the running game with:
//! friends & invites, ZeroTier/LAN status and peers, the Ritro voice room,
//! a screenshot button, achievements and quick settings.

use crate::button;
use crate::ft;
use crate::ftb;
use crate::store;
use crate::BtnStyle;
use eframe::egui::{self, pos2, vec2, Align2, Rect, Stroke};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::Duration;

#[cfg(windows)]
#[link(name = "user32")]
extern "system" {
    fn GetAsyncKeyState(v_key: i32) -> i16;
}

/// Background thread: global Shift+F9 via GetAsyncKeyState (no extra crate).
pub fn spawn_hotkey(ctx: &egui::Context, flag: Arc<AtomicBool>) {
    let ctx = ctx.clone();
    std::thread::spawn(move || {
        #[cfg(windows)]
        {
            let mut down = false;
            loop {
                let shift = unsafe { GetAsyncKeyState(0x10) } as u16 & 0x8000 != 0;
                let f9 = unsafe { GetAsyncKeyState(0x78) } as u16 & 0x8000 != 0;
                let now = shift && f9;
                if now && !down {
                    flag.store(true, Ordering::SeqCst);
                    ctx.request_repaint();
                }
                down = now;
                std::thread::sleep(Duration::from_millis(80));
            }
        }
        #[cfg(not(windows))]
        {
            let _ = (&ctx, &flag);
            loop {
                std::thread::sleep(Duration::from_secs(3600));
            }
        }
    });
}

/// Capture the primary screen to a PNG under the app-data screenshots folder (Windows).
pub fn capture_screen() -> Result<String, String> {
    #[cfg(windows)]
    {
        let dir = store::app_data_dir().join("screenshots");
        std::fs::create_dir_all(&dir).map_err(|e| format!("ساخت پوشه اسکرین‌شات ممکن نشد: {}", e))?;
        let name = format!("ritro-{}.png", std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0));
        let path = dir.join(name);
        let path_s = path.to_string_lossy().replace('\'', "''");
        let ps = format!(
            "Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing; $b=[System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $bmp=New-Object System.Drawing.Bitmap $b.Width,$b.Height; $g=[System.Drawing.Graphics]::FromImage($bmp); $g.CopyFromScreen($b.Location,[System.Drawing.Point]::Empty,$b.Size); $bmp.Save('{}',[System.Drawing.Imaging.ImageFormat]::Png); $g.Dispose(); $bmp.Dispose()",
            path_s
        );
        let out = std::process::Command::new("powershell")
            .args(["-NoProfile", "-Command", &ps])
            .output()
            .map_err(|e| format!("اجرای اسکرین‌شات ممکن نشد: {}", e))?;
        if !out.status.success() || !path.is_file() {
            return Err("اسکرین‌شات گرفته نشد.".to_string());
        }
        Ok(path.to_string_lossy().to_string())
    }
    #[cfg(not(windows))]
    {
        Err("گرفتن اسکرین‌شات فعلاً فقط روی ویندوز انجام می‌شود.".to_string())
    }
}

impl crate::App {
    pub fn tick_overlay(&mut self, ctx: &egui::Context) {
        if self.overlay_flag.swap(false, Ordering::SeqCst) {
            self.overlay_open = !self.overlay_open;
            ctx.request_repaint();
        }
        if ctx.input(|i| i.key_pressed(egui::Key::F9) && i.modifiers.shift) {
            self.overlay_open = !self.overlay_open;
        }
        if self.overlay_open {
            ctx.request_repaint_after(Duration::from_millis(300));
        }
    }

    pub fn draw_overlay(&mut self, ctx: &egui::Context) {
        if !self.overlay_open {
            return;
        }
        let builder = egui::ViewportBuilder::default()
            .with_title("Ritro Overlay")
            .with_inner_size([460.0, 640.0])
            .with_min_inner_size([380.0, 420.0])
            .with_always_on_top()
            .with_decorations(false)
            .with_resizable(true);
        ctx.show_viewport_immediate(egui::ViewportId::from_hash_of("ritro-overlay"), builder, |ctx2, _class| {
            let pal = self.pal.clone();
            egui::CentralPanel::default()
                .frame(egui::Frame {
                    fill: pal.bg,
                    inner_margin: egui::Margin::ZERO,
                    ..Default::default()
                })
                .show(ctx2, |ui| {
                    let rect = ui.max_rect();
                    let p = ui.painter().with_clip_rect(rect);
                    let left = rect.left() + 12.0;
                    let right = rect.right() - 12.0;
                    let mut y = rect.top() + 10.0;
                    ftb(&p, pos2(right, y), Align2::RIGHT_TOP, "اورلی ریترو · Shift+F9", 15.0, pal.title);
                    let close = Rect::from_min_size(pos2(left, y - 2.0), vec2(70.0, 26.0));
                    if button(ui, &p, rect, close, "بستن", Some("x"), BtnStyle::Ghost, &pal, &self.icons, "ov_close") {
                        self.overlay_open = false;
                    }
                    y += 32.0;
                    let tabs = ["دوستان", "شبکه", "صدا", "اسکرین‌شات", "دستاوردها", "تنظیمات"];
                    let tw = (right - left) / tabs.len() as f32;
                    for (i, t) in tabs.iter().enumerate() {
                        let r = Rect::from_min_size(pos2(left + i as f32 * tw, y), vec2((tw - 4.0).max(10.0), 28.0));
                        let st = if self.overlay_tab == i as u8 { BtnStyle::Primary } else { BtnStyle::Ghost };
                        if button(ui, &p, rect, r, t, None, st, &pal, &self.icons, ("ov_tab", i)) {
                            self.overlay_tab = i as u8;
                        }
                    }
                    y += 38.0;
                    p.line_segment([pos2(left, y - 6.0), pos2(right, y - 6.0)], Stroke::new(1.0, pal.line));
                    let body = Rect::from_min_max(pos2(left, y), pos2(right, rect.bottom() - 8.0));
                    let bp = ui.painter().with_clip_rect(body);
                    match self.overlay_tab {
                        0 => self.overlay_friends(ui, &bp, body, &pal),
                        1 => self.overlay_lan(ui, &bp, body, &pal),
                        2 => self.overlay_voice(ui, &bp, body, &pal),
                        3 => self.overlay_shots(ui, &bp, body, &pal),
                        4 => self.overlay_achievements(&bp, body, &pal),
                        _ => self.overlay_settings(ui, &bp, body, &pal),
                    }
                });
        });
    }

    fn overlay_friends(&mut self, ui: &mut egui::Ui, p: &egui::Painter, area: Rect, pal: &crate::Palette) {
        let right = area.right();
        let left = area.left();
        let mut y = area.top();
        if self.user.is_none() {
            ft(p, pos2(right, y + 8.0), Align2::RIGHT_TOP, "برای دوستان، دعوت‌ها و چت اول وارد حساب ریترو شو.", 13.0, pal.text);
            return;
        }
        ftb(p, pos2(right, y), Align2::RIGHT_TOP, "دعوت‌های بازی", 13.0, pal.title);
        y += 24.0;
        let invites = self.social.invites.clone();
        if invites.is_empty() {
            ft(p, pos2(right, y), Align2::RIGHT_TOP, "دعوتی نیست.", 12.0, pal.muted);
            y += 24.0;
        }
        for inv in invites.iter().take(3) {
            let line = format!("{} تو را به «{}» دعوت کرد", inv.from.name(), inv.title);
            crate::ellipsis_line(p, Rect::from_min_size(pos2(left + 132.0, y + 4.0), vec2((right - left - 136.0).max(60.0), 18.0)), &line, 12.0, pal.text, Align2::RIGHT_TOP);
            let ok = Rect::from_min_size(pos2(left, y), vec2(62.0, 26.0));
            if button(ui, p, area, ok, "قبول", Some("check"), BtnStyle::Primary, pal, &self.icons, ("ov_inv_ok", inv.id)) {
                self.answer_invite(inv.id, true);
            }
            let no = Rect::from_min_size(pos2(left + 66.0, y), vec2(56.0, 26.0));
            if button(ui, p, area, no, "رد", Some("x"), BtnStyle::Ghost, pal, &self.icons, ("ov_inv_no", inv.id)) {
                self.answer_invite(inv.id, false);
            }
            y += 32.0;
        }
        y += 6.0;
        ftb(p, pos2(right, y), Align2::RIGHT_TOP, "درخواست دوستی", 13.0, pal.title);
        y += 24.0;
        let incoming = self.social.incoming.clone();
        if incoming.is_empty() {
            ft(p, pos2(right, y), Align2::RIGHT_TOP, "درخواستی نیست.", 12.0, pal.muted);
            y += 24.0;
        }
        for f in incoming.iter().take(3) {
            crate::ellipsis_line(p, Rect::from_min_size(pos2(left + 132.0, y + 4.0), vec2((right - left - 136.0).max(60.0), 18.0)), &f.name(), 12.0, pal.text, Align2::RIGHT_TOP);
            let ok = Rect::from_min_size(pos2(left, y), vec2(62.0, 26.0));
            if button(ui, p, area, ok, "قبول", Some("check"), BtnStyle::Primary, pal, &self.icons, ("ov_fr_ok", f.user_id)) {
                self.respond_friend_req(f.user_id, true);
            }
            let no = Rect::from_min_size(pos2(left + 66.0, y), vec2(56.0, 26.0));
            if button(ui, p, area, no, "رد", Some("x"), BtnStyle::Ghost, pal, &self.icons, ("ov_fr_no", f.user_id)) {
                self.respond_friend_req(f.user_id, false);
            }
            y += 32.0;
        }
        y += 6.0;
        ftb(p, pos2(right, y), Align2::RIGHT_TOP, "دوستان", 13.0, pal.title);
        y += 24.0;
        let friends = self.social.friends.clone();
        if friends.is_empty() {
            ft(p, pos2(right, y), Align2::RIGHT_TOP, "هنوز دوستی اضافه نکردی.", 12.0, pal.muted);
            return;
        }
        for f in friends.iter() {
            if y > area.bottom() - 32.0 {
                break;
            }
            let line = format!("{} · {}", f.name(), f.status_label());
            crate::ellipsis_line(p, Rect::from_min_size(pos2(left + 84.0, y + 4.0), vec2((right - left - 88.0).max(60.0), 18.0)), &line, 12.0, if f.playing() { pal.accent } else { pal.text }, Align2::RIGHT_TOP);
            if f.playing() {
                let b = Rect::from_min_size(pos2(left, y), vec2(78.0, 26.0));
                if button(ui, p, area, b, "دعوت", Some("gamepad"), BtnStyle::Primary, pal, &self.icons, ("ov_fr_inv", f.user_id)) {
                    self.invite_friend(f);
                }
            }
            y += 30.0;
        }
    }

    fn overlay_lan(&mut self, ui: &mut egui::Ui, p: &egui::Painter, area: Rect, pal: &crate::Palette) {
        let right = area.right();
        let left = area.left();
        let mut y = area.top();
        let connected = self.lan.connected();
        ftb(p, pos2(right, y), Align2::RIGHT_TOP, "شبکه مجازی ZeroTier / LAN", 13.0, pal.title);
        y += 26.0;
        let status = if self.lan_busy {
            "در حال اتصال...".to_string()
        } else if connected {
            format!("متصل · IP {} · broadcast {}", self.lan.ip, self.lan.broadcast)
        } else if !self.lan_err.is_empty() {
            self.lan_err.clone()
        } else if !self.lan.message.is_empty() {
            self.lan.message.clone()
        } else {
            "بررسی نشده".to_string()
        };
        crate::ellipsis_line(p, Rect::from_min_size(pos2(left, y), vec2(right - left, 18.0)), &status, 12.0, if connected { pal.accent } else { pal.text }, Align2::RIGHT_TOP);
        y += 24.0;
        let net = if self.lan.network_id.is_empty() { self.lan_target.clone() } else { self.lan.network_id.clone() };
        ft(p, pos2(right, y), Align2::RIGHT_TOP, &format!("شبکه: {} · {} همتاسه", net, self.lan.peers), 12.0, pal.muted);
        y += 22.0;
        let rep = if self.lan_reported.is_empty() { "گزارش IP به سایت: هنوز".to_string() } else { format!("گزارش IP به سایت: {}", self.lan_reported) };
        ft(p, pos2(right, y), Align2::RIGHT_TOP, &rep, 11.5, pal.muted);
        y += 26.0;
        let b1 = Rect::from_min_size(pos2(right - 150.0, y), vec2(150.0, 28.0));
        if connected {
            if button(ui, p, area, b1, "قطع شبکه", Some("logout"), BtnStyle::Ghost, pal, &self.icons, "ov_lan_leave") {
                self.leave_lan();
            }
        } else if button(ui, p, area, b1, if self.lan_busy { "در حال اتصال" } else { "اتصال شبکه" }, Some("link"), BtnStyle::Primary, pal, &self.icons, "ov_lan_conn") {
            if !self.lan_busy {
                self.connect_lan();
            }
        }
        let b2 = Rect::from_min_size(pos2(b1.left() - 8.0 - 150.0, y), vec2(150.0, 28.0));
        if button(ui, p, area, b2, "بازی با دوستان", Some("gamepad"), BtnStyle::Ghost, pal, &self.icons, "ov_lan_play") {
            match self.most_recent_installed() {
                Some(it) => self.play_with_friends(&it),
                None => self.overlay_note = "اول یک بازی نصب کن.".to_string(),
            }
        }
        y += 38.0;
        ftb(p, pos2(right, y), Align2::RIGHT_TOP, "IP هم‌بازی‌ها (از گزارش لانچر به سایت)", 13.0, pal.title);
        y += 24.0;
        let peers = self.lan_peers.clone();
        if peers.is_empty() {
            ft(p, pos2(right, y), Align2::RIGHT_TOP, "در اتاق بازی کسی نیست یا IP گزارش نشده.", 12.0, pal.muted);
            return;
        }
        for ip in peers.iter() {
            if y > area.bottom() - 22.0 {
                break;
            }
            ft(p, pos2(right, y), Align2::RIGHT_TOP, ip, 12.5, pal.text);
            y += 22.0;
        }
    }

    fn overlay_voice(&mut self, ui: &mut egui::Ui, p: &egui::Painter, area: Rect, pal: &crate::Palette) {
        let right = area.right();
        let left = area.left();
        let mut y = area.top();
        ftb(p, pos2(right, y), Align2::RIGHT_TOP, "صدای ریترو (رله سرور ریترو)", 13.0, pal.title);
        y += 26.0;
        let room = if self.party_code.is_empty() { "کد اتاق صوتی".to_string() } else { format!("اتاق بازی: {}", self.party_code) };
        let inp = Rect::from_min_size(pos2(right - 200.0, y), vec2(200.0, 30.0));
        ui.put(inp, egui::TextEdit::singleline(&mut self.voice_room_input).desired_width(200.0).hint_text(crate::shaping::fa(&room)));
        let b = Rect::from_min_size(pos2(inp.left() - 8.0 - 120.0, y), vec2(120.0, 30.0));
        if self.voice_on {
            if button(ui, p, area, b, "قطع تماس", Some("x"), BtnStyle::Danger, pal, &self.icons, "ov_voice_off") {
                self.stop_voice();
                self.voice_status.clear();
            }
        } else if button(ui, p, area, b, "ورود به صدا", Some("play"), BtnStyle::Primary, pal, &self.icons, "ov_voice_on") {
            let r = self.voice_room_input.clone();
            self.start_voice(r);
        }
        y += 40.0;
        let st = if self.voice_status.is_empty() { "در تماس صوتی نیستی.".to_string() } else { self.voice_status.clone() };
        crate::ellipsis_line(p, Rect::from_min_size(pos2(left, y), vec2(right - left, 18.0)), &st, 12.0, if self.voice_on { pal.accent } else { pal.muted }, Align2::RIGHT_TOP);
        y += 26.0;
        ft(p, pos2(right, y), Align2::RIGHT_TOP, "صدا فقط از رله خود سرور ریترو رد می‌شود.", 11.5, pal.muted);
    }

    fn overlay_shots(&mut self, ui: &mut egui::Ui, p: &egui::Painter, area: Rect, pal: &crate::Palette) {
        let right = area.right();
        let left = area.left();
        let mut y = area.top();
        ftb(p, pos2(right, y), Align2::RIGHT_TOP, "اسکرین‌شات از بازی", 13.0, pal.title);
        y += 26.0;
        let b = Rect::from_min_size(pos2(right - 190.0, y), vec2(190.0, 32.0));
        if button(ui, p, area, b, "گرفتن اسکرین‌شات", Some("image"), BtnStyle::Primary, pal, &self.icons, "ov_shot") {
            match capture_screen() {
                Ok(path) => self.overlay_note = format!("اسکرین‌شات ذخیره شد: {}", path),
                Err(e) => self.overlay_note = e,
            }
        }
        y += 42.0;
        if !self.overlay_note.is_empty() {
            let note = self.overlay_note.clone();
            crate::ellipsis_line(p, Rect::from_min_size(pos2(left, y), vec2(right - left, 40.0)), &note, 12.0, pal.text, Align2::RIGHT_TOP);
            y += 46.0;
        }
        ft(p, pos2(right, y), Align2::RIGHT_TOP, "پوشه ذخیره: پوشه داده لانچر / screenshots", 11.5, pal.muted);
    }

    fn overlay_achievements(&mut self, p: &egui::Painter, area: Rect, pal: &crate::Palette) {
        let right = area.right();
        let left = area.left();
        let mut y = area.top();
        let total = self.ach_rows.len();
        let unlocked = self.ach_rows.iter().filter(|r| r.unlocked).count();
        ftb(p, pos2(right, y), Align2::RIGHT_TOP, &format!("دستاوردها · {} از {}", unlocked, total), 13.0, pal.title);
        y += 26.0;
        if total == 0 {
            ft(p, pos2(right, y), Align2::RIGHT_TOP, "دستاوردی روی این سیستم پیدا نشد.", 12.0, pal.muted);
            return;
        }
        let mut shown = 0usize;
        for r in self.ach_rows.iter().filter(|r| r.unlocked) {
            if shown >= 14 || y > area.bottom() - 22.0 {
                break;
            }
            let line = if r.game_title.trim().is_empty() { r.api_name.clone() } else { format!("{} · {}", r.game_title, r.api_name) };
            crate::ellipsis_line(p, Rect::from_min_size(pos2(left, y), vec2(right - left, 18.0)), &line, 12.0, pal.text, Align2::RIGHT_TOP);
            y += 22.0;
            shown += 1;
        }
    }

    fn overlay_settings(&mut self, ui: &mut egui::Ui, p: &egui::Painter, area: Rect, pal: &crate::Palette) {
        let right = area.right();
        let left = area.left();
        let mut y = area.top();
        ftb(p, pos2(right, y), Align2::RIGHT_TOP, "تنظیمات سریع", 13.0, pal.title);
        y += 28.0;
        let row = Rect::from_min_size(pos2(left, y), vec2(right - left, 26.0));
        let resp = ui.interact(row, egui::Id::new("ov_auto_row"), egui::Sense::click());
        let bx = Rect::from_min_size(pos2(right - 20.0, y + 3.0), vec2(20.0, 20.0));
        p.rect_filled(bx, 0.0, if self.cfg.lan_auto_connect { pal.accent } else { pal.surface2 });
        p.rect_stroke(bx, 0.0, Stroke::new(1.0, if self.cfg.lan_auto_connect { pal.accent } else { pal.line }));
        if self.cfg.lan_auto_connect {
            self.icons.draw(p, "check", bx.shrink(3.0), pal.accent_ink);
        }
        crate::ellipsis_line(
            p,
            Rect::from_min_size(pos2(left, y + 4.0), vec2(right - left - 30.0, 20.0)),
            "اتصال خودکار به شبکه مجازی با شروع لانچر",
            12.5,
            if resp.hovered() { pal.title } else { pal.text },
            Align2::RIGHT_TOP,
        );
        if resp.clicked() {
            self.cfg.lan_auto_connect = !self.cfg.lan_auto_connect;
            store::save_config(&self.cfg);
        }
        y += 34.0;
        ft(p, pos2(right, y), Align2::RIGHT_TOP, &format!("سرور: {}", self.api.base()), 12.0, pal.muted);
        y += 22.0;
        ft(p, pos2(right, y), Align2::RIGHT_TOP, &format!("نسخه لانچر: {}", crate::APP_VERSION), 12.0, pal.muted);
        y += 22.0;
        let me = match &self.user {
            Some(u) => format!("حساب: @{}", u.username),
            None => "حساب: وارد نشده".to_string(),
        };
        ft(p, pos2(right, y), Align2::RIGHT_TOP, &me, 12.0, pal.muted);
        y += 30.0;
        let b = Rect::from_min_size(pos2(right - 170.0, y), vec2(170.0, 30.0));
        if button(ui, p, area, b, "باز کردن لانچر", Some("home"), BtnStyle::Ghost, pal, &self.icons, "ov_go") {
            self.overlay_open = false;
        }
    }
}
