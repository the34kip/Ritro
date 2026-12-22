#!/usr/bin/env python3
"""Apply the Steam-like launcher rework to the Rust sources (idempotent).

Edits Launcher/src/main.rs, Launcher/src/api.rs and Launcher/src/store.rs in place.
Run from the repository root: python3 scripts/apply_steam_ui.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "Launcher" / "src"


def rep(text, old, new, label):
    if new in text:
        print(f"  already applied: {label}")
        return text
    if old not in text:
        print(f"  MISSING anchor: {label}")
        sys.exit(1)
    print(f"  applied: {label}")
    return text.replace(old, new, 1)


def patch_main():
    path = SRC / "main.rs"
    t = path.read_text(encoding="utf-8")

    t = rep(
        t,
        "mod download;\nmod install;",
        "mod download;\nmod gamecfg;\nmod install;",
        "mod gamecfg",
    )
    t = rep(
        t,
        "mod shaping;\nmod steam;\nmod store;",
        "mod shaping;\nmod steam;\nmod steamui;\nmod store;",
        "mod steamui",
    )
    t = rep(
        t,
        "const TOP_H: f32 = 64.0;\nconst DOCK_W: f32 = 72.0;",
        "const TOP_H: f32 = 48.0;\nconst DOCK_W: f32 = 64.0;",
        "shell sizes",
    )
    t = rep(
        t,
        """            // Fluent dark (mica-like) surfaces with the site accent on top.
            bg: Color32::from_rgb(0x0f, 0x0f, 0x0f),
            surface: Color32::from_rgb(0x19, 0x19, 0x19),
            surface2: Color32::from_rgb(0x23, 0x23, 0x23),
            hover: Color32::from_rgb(0x2f, 0x2f, 0x2f),
            title: Color32::from_rgb(255, 255, 255),
            text: Color32::from_rgb(0xd6, 0xd6, 0xd6),
            muted: Color32::from_rgb(0x9c, 0x9c, 0x9c),
            faint: Color32::from_rgb(0x6c, 0x6c, 0x6c),
            line: Color32::from_rgb(0x2c, 0x2c, 0x2c),""",
        """            // Glass Dusk: matte black, #0b0b0b/#121212 surfaces, accent on top.
            bg: Color32::from_rgb(0x00, 0x00, 0x00),
            surface: Color32::from_rgb(0x0b, 0x0b, 0x0b),
            surface2: Color32::from_rgb(0x12, 0x12, 0x12),
            hover: Color32::from_rgb(0x1c, 0x1c, 0x1c),
            title: Color32::from_rgb(255, 255, 255),
            text: Color32::from_rgb(0xc9, 0xc9, 0xc9),
            muted: Color32::from_rgb(0x8f, 0x8f, 0x8f),
            faint: Color32::from_rgb(0x58, 0x58, 0x58),
            line: Color32::from_rgb(0x1e, 0x1e, 0x1e),""",
        "glass dusk palette",
    )
    t = rep(
        t,
        """    vis.window_rounding = egui::Rounding::same(10.0);
    vis.menu_rounding = egui::Rounding::same(8.0);
    vis.widgets.inactive.rounding = egui::Rounding::same(6.0);
    vis.widgets.hovered.rounding = egui::Rounding::same(6.0);
    vis.widgets.active.rounding = egui::Rounding::same(6.0);
    vis.widgets.noninteractive.rounding = egui::Rounding::same(6.0);
    vis.widgets.open.rounding = egui::Rounding::same(6.0);""",
        """    vis.window_rounding = egui::Rounding::same(0.0);
    vis.menu_rounding = egui::Rounding::same(0.0);
    vis.widgets.inactive.rounding = egui::Rounding::same(0.0);
    vis.widgets.hovered.rounding = egui::Rounding::same(0.0);
    vis.widgets.active.rounding = egui::Rounding::same(0.0);
    vis.widgets.noninteractive.rounding = egui::Rounding::same(0.0);
    vis.widgets.open.rounding = egui::Rounding::same(0.0);""",
        "square corners in style",
    )
    t = rep(
        t,
        """    p.rect_filled(rect, 6.0, fill);
    if style == BtnStyle::Ghost {
        p.rect_stroke(rect, 6.0, Stroke::new(1.0, pal.line));
    }""",
        """    p.rect_filled(rect, 0.0, fill);""",
        "square borderless buttons",
    )
    t = rep(
        t,
        """fn progress_bar(p: &egui::Painter, rect: Rect, frac: f32, pal: &Palette) {
    p.rect_filled(rect, 3.0, pal.surface2);
    let f = frac.clamp(0.0, 1.0);
    if f > 0.0 {
        p.rect_filled(Rect::from_min_size(rect.min, vec2((rect.width() * f).max(2.0), rect.height())), 3.0, pal.accent);
    }
}""",
        """fn progress_bar(p: &egui::Painter, rect: Rect, frac: f32, pal: &Palette) {
    p.rect_filled(rect, 0.0, pal.surface2);
    let f = frac.clamp(0.0, 1.0);
    if f > 0.0 {
        p.rect_filled(Rect::from_min_size(rect.min, vec2((rect.width() * f).max(2.0), rect.height())), 0.0, pal.accent);
    }
}""",
        "square progress bar",
    )
    t = rep(
        t,
        """    cp.rect_filled(rect, 8.0, bg);
    if hovered {
        cp.rect_stroke(rect, 8.0, Stroke::new(1.0, pal.line));
    }""",
        """    cp.rect_filled(rect, 0.0, bg);""",
        "square cards",
    )
    t = rep(
        t,
        """#[derive(Clone, Copy, PartialEq)]
enum Screen {
    Store,
    Detail,
    Library,
    Account,
    Settings,
}""",
        """#[derive(Clone, Copy, PartialEq)]
enum Screen {
    Store,
    Detail,
    LibraryHome,
    Library,
    Community,
    Profile,
    Account,
    Settings,
}""",
        "Screen variants",
    )
    t = rep(
        t,
        """    InstallDone(u64, Result<(String, String), String>),
    Restore(Result<String, String>, String),
}""",
        """    InstallDone(u64, Result<(String, String), String>),
    Restore(Result<String, String>, String),
    AchScan(Vec<achievements::AchRow>),
    GithubSaves(Result<String, String>),
}""",
        "Msg variants",
    )
    t = rep(
        t,
        """    install_jobs: Vec<InstallJob>,
    job_seq: u64,
}""",
        """    install_jobs: Vec<InstallJob>,
    job_seq: u64,
    ach_rows: Vec<achievements::AchRow>,
    gc: gamecfg::GameConfig,
    gc_key: String,
    gc_msg: String,
}""",
        "App fields",
    )
    t = rep(
        t,
        """            cfg,
            screen: Screen::Store,""",
        """            cfg,
            screen: Screen::LibraryHome,""",
        "default screen",
    )
    t = rep(
        t,
        """            install_jobs: Vec::new(),
            job_seq: 0,
        };""",
        """            install_jobs: Vec::new(),
            job_seq: 0,
            ach_rows: Vec::new(),
            gc: gamecfg::GameConfig::default(),
            gc_key: String::new(),
            gc_msg: String::new(),
        };""",
        "App init",
    )
    t = rep(
        t,
        """        app.load_feed();
        app.handle_ritro_args();
        app.check_update();""",
        """        app.load_feed();
        app.handle_ritro_args();
        app.check_update();
        app.scan_ach_rows();""",
        "scan achievements on start",
    )
    t = rep(
        t,
        """                            self.load_extra(&slug);
                        }""",
        """                            self.load_extra(&slug);
                            if let Some(d) = self.detail.clone() {
                                self.load_game_cfg(&d);
                            }
                        }""",
        "load game config on detail",
    )
    t = rep(
        t,
        """                        Ok(text) => {
                            self.ach_note = text.clone();
                            self.say(&text);
                            self.install_aw_preset();
                        }""",
        """                        Ok(text) => {
                            self.ach_note = text.clone();
                            self.say(&text);
                            self.install_aw_preset();
                            self.scan_ach_rows();
                        }""",
        "rescan achievements after sync",
    )
    t = rep(
        t,
        """                Msg::Restore(res, backup) => match res {""",
        """                Msg::AchScan(rows) => {
                    self.ach_rows = rows;
                }
                Msg::GithubSaves(res) => match res {
                    Ok(msg) => {
                        self.gc_msg = msg.clone();
                        self.gc.last_sync = library::now_unix();
                        gamecfg::save(&self.gc_key, &self.gc);
                        self.say(&msg);
                    }
                    Err(e) => {
                        self.gc_msg = format!("خطا: {}", e);
                        self.say(&format!("فرستادن سیو نشد: {}", e));
                    }
                },
                Msg::Restore(res, backup) => match res {""",
        "new poll arms",
    )
    t = rep(
        t,
        "        // filter chips row\n        let chips: [(&str, &str); 5] = [",
        """        // Steam-style store hero (featured game + special picks) above the rows.
        let (hy, hclick) = self.draw_store_hero(ui, &p, clip, left, right, y, &pal, &base);
        y = hy;
        if let Some(c) = hclick {
            self.pending_open = Some(c);
        }

        // filter chips row
        let chips: [(&str, &str); 5] = [""",
        "store hero",
    )
    t = rep(
        t,
        """        // Back button (right side, RTL back arrow points right)
        let back = Rect::from_min_size(pos2(right - 108.0, y), vec2(108.0, 34.0));""",
        """        // Steam-style full-bleed hero art on top of the game page.
        y += self.draw_game_hero(ui, &p, clip, left, right, y, &pal, &base);

        // Back button (right side, RTL back arrow points right)
        let back = Rect::from_min_size(pos2(right - 108.0, y), vec2(108.0, 34.0));""",
        "game hero",
    )
    t = rep(
        t,
        """        if !self.comments_loading && self.comments.items.is_empty() {
            ft(&p, pos2(right, y), Align2::RIGHT_TOP, "هنوز نظری ثبت نشده.", 12.0, pal.muted);
            y += 24.0;
        }

        self.content_height = (y + self.scroll - content.top() + PAD).max(0.0);
    }

    // --- library screen""",
        """        if !self.comments_loading && self.comments.items.is_empty() {
            ft(&p, pos2(right, y), Align2::RIGHT_TOP, "هنوز نظری ثبت نشده.", 12.0, pal.muted);
            y += 24.0;
        }

        // Achievements, per-game config, crack/patch management and GitHub saves.
        y = self.draw_game_extras(ui, &p, clip, left, right, y, &pal, &detail);

        self.content_height = (y + self.scroll - content.top() + PAD).max(0.0);
    }

    // --- library screen""",
        "game extras",
    )
    t = rep(
        t,
        """        ui.put(
            chk_rect,
            egui::Checkbox::new(&mut self.cfg.auto_extract, fa("بعد از دانلود، فایل زیپ خودکار استخراج شود")),
        );
        y += 40.0;""",
        """        ui.put(
            chk_rect,
            egui::Checkbox::new(&mut self.cfg.auto_extract, fa("بعد از دانلود، فایل زیپ خودکار استخراج شود")),
        );
        y += 40.0;

        ft(&p, pos2(right, y), Align2::RIGHT_TOP, "توکن گیت‌هاب برای پشتیبان سیو بازی‌ها", 13.0, pal.muted);
        y += 22.0;
        ui.put(
            Rect::from_min_size(pos2(right - fw, y), vec2(fw, 34.0)),
            egui::TextEdit::singleline(&mut self.cfg.github_saves_token).desired_width(fw).password(true),
        );
        y += 44.0;""",
        "settings github token",
    )
    t = rep(
        t,
        """        let content = Rect::from_min_max(pos2(screen_rect.left(), screen_rect.top() + TOP_H), pos2(screen_rect.right() - DOCK_W, screen_rect.bottom()));""",
        """        let content = Rect::from_min_max(pos2(screen_rect.left() + DOCK_W, screen_rect.top() + TOP_H), pos2(screen_rect.right(), screen_rect.bottom()));""",
        "scroll rect",
    )
    t = rep(
        t,
        """                self.draw_top(ui);
                let area = ui.max_rect();
                self.draw_dock(ui, area);
                let content = self.draw_update_bar(ui, Rect::from_min_max(pos2(area.left(), area.top() + TOP_H), pos2(area.right() - DOCK_W, area.bottom())));
                match self.screen {
                    Screen::Store => self.draw_store(ui, content),
                    Screen::Detail => self.draw_detail(ui, content),
                    Screen::Library => self.draw_library(ui, content),
                    Screen::Account => self.draw_account(ui, content),
                    Screen::Settings => self.draw_settings(ui, content),
                }""",
        """                self.draw_steam_top(ui);
                let area = ui.max_rect();
                self.draw_steam_dock(ui, area);
                let content = self.draw_update_bar(ui, Rect::from_min_max(pos2(area.left() + DOCK_W, area.top() + TOP_H), pos2(area.right(), area.bottom())));
                match self.screen {
                    Screen::Store => self.draw_store(ui, content),
                    Screen::Detail => self.draw_detail(ui, content),
                    Screen::LibraryHome => self.draw_library_home(ui, content),
                    Screen::Library => self.draw_library(ui, content),
                    Screen::Community => self.draw_community(ui, content),
                    Screen::Profile => self.draw_profile(ui, content),
                    Screen::Account => self.draw_account(ui, content),
                    Screen::Settings => self.draw_settings(ui, content),
                }""",
        "shell in update",
    )
    path.write_text(t, encoding="utf-8")


def patch_api():
    path = SRC / "api.rs"
    t = path.read_text(encoding="utf-8")
    t = rep(
        t,
        """    pub tags: Vec<String>,
    pub download_count: i64,
    pub is_adult: bool,
}

impl Card {""",
        """    pub tags: Vec<String>,
    pub download_count: i64,
    pub steam_appid: i64,
    pub is_adult: bool,
}

impl Card {""",
        "Card.steam_appid field",
    )
    t = rep(
        t,
        """            download_count: vi(v, "download_count"),
            is_adult: vb(v, "is_adult"),
        }
    }
}""",
        """            download_count: vi(v, "download_count"),
            steam_appid: vi(v, "steam_appid"),
            is_adult: vb(v, "is_adult"),
        }
    }
}""",
        "Card.steam_appid parse",
    )
    path.write_text(t, encoding="utf-8")


def patch_store():
    path = SRC / "store.rs"
    t = path.read_text(encoding="utf-8")
    t = rep(
        t,
        """    /// How many parts download at the same time (default 3).
    #[serde(default = "default_parallel")]
    pub parallel_downloads: u8,
}""",
        """    /// How many parts download at the same time (default 3).
    #[serde(default = "default_parallel")]
    pub parallel_downloads: u8,
    /// GitHub personal token for per-game saves backup (kept on this machine).
    #[serde(default)]
    pub github_saves_token: String,
}""",
        "Config github token field",
    )
    t = rep(
        t,
        """            accent_version: 2,
            parallel_downloads: default_parallel(),
        }""",
        """            accent_version: 2,
            parallel_downloads: default_parallel(),
            github_saves_token: String::new(),
        }""",
        "Config default github token",
    )
    path.write_text(t, encoding="utf-8")


if __name__ == "__main__":
    print("main.rs:")
    patch_main()
    print("api.rs:")
    patch_api()
    print("store.rs:")
    patch_store()
    print("done")
