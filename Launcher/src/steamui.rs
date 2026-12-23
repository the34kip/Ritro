//! Steam-like shell and pages for the Ritro launcher (matte Glass Dusk look):
//! top tab bar, left vertical dock, Library home, Store hero, game page hero/extras,
//! profile and community pages. All screens draw with the same painter primitives the
//! rest of the launcher uses (square corners, #000/#0b0b0b/#121212, accent #EAEAEA).

use crate::achievements::AchRow;
use crate::api;
use crate::api::Detail;
use crate::covers::CoverLoader;
use crate::gamecfg;
use crate::{
    button, ellipsis_line, ellipsis_line_bold, fa, font, ft, ftb, kind_icon, library, mix,
    open_folder, open_url, BtnStyle, Palette, Screen,
};
use eframe::egui::{self, pos2, vec2, Align2, Color32, Rect, Sense, Stroke};
use std::path::{Path, PathBuf};
use std::time::Instant;

// v1.0.22: Steam art served from the site's own jsDelivr image repo
// (the34kip/ritro-images): covers/steam, heroes/steam, logos/steam.
const RITRO_IMAGES: &str = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main";

pub fn steam_hero(appid: i64) -> String {
    format!("{}/heroes/steam/{}.webp", RITRO_IMAGES, appid)
}
pub fn steam_header(appid: i64) -> String {
    format!("{}/covers/steam/{}.webp", RITRO_IMAGES, appid)
}
pub fn steam_logo(appid: i64) -> String {
    format!("{}/logos/steam/{}.webp", RITRO_IMAGES, appid)
}
pub fn steam_capsule(appid: i64) -> String {
    format!("{}/covers/steam/{}.webp", RITRO_IMAGES, appid)
}

/// v1.0.23: an appid can be read out of a site cover path (covers/steam/<appid>.webp).
pub fn appid_from_cover(cover: &str) -> Option<i64> {
    let lower = cover.to_lowercase();
    let marker = "covers/steam/";
    let idx = lower.find(marker)?;
    let rest = &lower[idx + marker.len()..];
    let digits: String = rest.chars().take_while(|c| c.is_ascii_digit()).collect();
    if digits.is_empty() {
        None
    } else {
        digits.parse::<i64>().ok().filter(|id| *id > 0)
    }
}

/// v1.0.23: a small shelf card painted with the site hover transform (scale 1.045,
/// tilt 1.2 degrees, 190ms) — painted only, so the row never shifts.
#[allow(clippy::too_many_arguments)]
fn shelf_card(
    ui: &egui::Ui,
    p: &egui::Painter,
    clip: Rect,
    r: Rect,
    cover_h: f32,
    url: &str,
    title: &str,
    id: egui::Id,
    covers: &CoverLoader,
    pal: &Palette,
) -> bool {
    let resp = ui.interact(r, id, Sense::click());
    let ht = ui.ctx().animate_bool_with_time(id.with("hov"), resp.hovered(), 0.19);
    let scale = 1.0 + 0.045 * ht;
    let angle = 1.2_f32.to_radians() * ht;
    let center = r.center();
    let cpx = p.with_clip_rect(clip.expand(10.0));
    crate::hover_quad(&cpx, r, center, scale, angle, mix(pal.surface2, pal.hover, ht));
    let cover_r = Rect::from_min_size(r.min, vec2(r.width(), cover_h));
    crate::hover_quad(&cpx, cover_r, center, scale, angle, pal.surface);
    if let Some(tex) = covers.textures.get(url) {
        let u = covers.uv_for(url, cover_r.width() / cover_r.height().max(1.0));
        let mut mesh = egui::Mesh::with_texture(tex.id());
        mesh.add_rect_with_uv(cover_r, u, Color32::WHITE);
        for v in &mut mesh.vertices {
            v.pos = crate::rot_scale_pt(v.pos, center, scale, angle);
        }
        cpx.add(mesh);
    }
    let cp = p.with_clip_rect(r.intersect(clip));
    ellipsis_line(
        &cp,
        Rect::from_min_size(pos2(r.left() + 8.0, cover_r.bottom() + 8.0), vec2(r.width() - 16.0, 18.0)),
        title,
        12.0,
        mix(pal.title, pal.accent, ht),
        Align2::RIGHT_TOP,
    );
    resp.clicked()
}

fn paint_cov(covers: &CoverLoader, p: &egui::Painter, url: &str, rect: Rect, tint: Color32) {
    if url.is_empty() || rect.width() <= 1.0 || rect.height() <= 1.0 {
        return;
    }
    if let Some(t) = covers.textures.get(url) {
        let u = covers.uv_for(url, rect.width() / rect.height().max(1.0));
        p.with_clip_rect(rect).image(t.id(), rect, u, tint);
    }
}

fn bottom_gradient(p: &egui::Painter, rect: Rect, frac: f32, max_alpha: f32) {
    let bands = 12;
    let zone = (rect.height() * frac).max(1.0);
    let bh = zone / bands as f32;
    for i in 0..bands {
        let fr = i as f32 / bands as f32;
        let alpha = (max_alpha * (1.0 - fr)).round().clamp(0.0, 255.0) as u8;
        let top_y = rect.bottom() - (i as f32 + 1.0) * bh;
        p.rect_filled(
            Rect::from_min_size(pos2(rect.left(), top_y), vec2(rect.width(), bh + 0.5)),
            0.0,
            Color32::from_black_alpha(alpha),
        );
    }
}

impl crate::App {
    pub fn go_screen(&mut self, s: Screen) {
        if s != self.screen {
            self.screen = s;
            self.scroll = 0.0;
            self.content_height = 0.0;
        }
        if s == Screen::Store {
            self.search_mode = false;
            self.query.clear();
            self.kind.clear();
        }
    }

    /// v1.0.23: favourites prefer the Steam cover on jsDelivr (covers/steam/<appid>.webp)
    /// and fall back to the site cover, so «اخیراً باز شده» cards never stay black.
    fn fav_cover_url(&self, f: &crate::store::FavItem) -> String {
        if f.steam_appid > 0 {
            return steam_capsule(f.steam_appid);
        }
        if let Some(appid) = appid_from_cover(&f.cover) {
            return steam_capsule(appid);
        }
        if let Some(it) = self.installed.iter().find(|it| {
            (it.id > 0 && it.id == f.id)
                || (!f.slug.is_empty() && it.slug == f.slug)
                || (!f.title.is_empty() && it.title == f.title)
        }) {
            if it.steam_appid > 0 {
                return steam_capsule(it.steam_appid);
            }
        }
        if let Some(card) = self.feed.as_ref().and_then(|fd| {
            fd.rows.iter().flat_map(|r| r.items.iter()).find(|c| {
                (f.id > 0 && c.id == f.id)
                    || (!f.slug.is_empty() && c.slug == f.slug)
                    || (!f.title.is_empty() && c.title == f.title)
            })
        }) {
            if card.steam_appid > 0 {
                return steam_capsule(card.steam_appid);
            }
        }
        api::abs_url(&self.cfg.base_url, &f.cover)
    }

    /// Scan the local emulator files for achievements on a background thread.
    pub fn scan_ach_rows(&mut self) {
        let tx = self.tx.clone();
        let ctx = self.ctx.clone();
        let dirs: Vec<String> = self
            .installed
            .iter()
            .filter_map(|item| {
                let p = Path::new(&item.path);
                p.parent().map(|parent| parent.to_string_lossy().to_string())
            })
            .collect();
        std::thread::spawn(move || {
            let rows = crate::achievements::scan(&dirs);
            let _ = tx.send(crate::Msg::AchScan(rows));
            ctx.request_repaint();
        });
    }

    pub fn load_game_cfg(&mut self, d: &Detail) {
        let key = gamecfg::key_for(&d.slug, d.steam_appid);
        let mut cfg = gamecfg::load(&key);
        if cfg.title.trim().is_empty() {
            cfg.title = d.title.clone();
        }
        if cfg.slug.trim().is_empty() {
            cfg.slug = d.slug.clone();
        }
        if cfg.appid == 0 {
            cfg.appid = d.steam_appid;
        }
        self.gc_key = key;
        self.gc = cfg;
        self.gc_msg.clear();
    }

    // --- shell: top tab bar ------------------------------------------------------------

    pub fn draw_steam_top(&mut self, ui: &mut egui::Ui) {
        // v1.0.22 site header: pure black bar, one quiet hairline, brand -> search -> account.
        let area = ui.max_rect();
        let p = ui.painter().clone();
        let c = self.pal.clone();
        let top = Rect::from_min_size(area.min, vec2(area.width(), crate::TOP_H));
        p.rect_filled(top, 0.0, c.bg);
        p.line_segment(
            [pos2(area.left(), crate::TOP_H), pos2(area.right(), crate::TOP_H)],
            Stroke::new(1.0, c.line),
        );

        // Brand on the right: the site's white-on-transparent cat + RITROHUB logotype.
        let cat_h = 32.0;
        let cat_w = cat_h * (512.0 / 396.0);
        let cat_rect = Rect::from_min_size(
            pos2(area.right() - crate::PAD - cat_w, (crate::TOP_H - cat_h) / 2.0),
            vec2(cat_w, cat_h),
        );
        p.image(self.icons.cat.id(), cat_rect, crate::uv(), Color32::WHITE);
        let logo_h = 22.0;
        let logo_w = logo_h * (519.0 / 161.0);
        let logo_rect = Rect::from_min_size(
            pos2(cat_rect.left() - 10.0 - logo_w, (crate::TOP_H - logo_h) / 2.0),
            vec2(logo_w, logo_h),
        );
        p.image(self.icons.logo.id(), logo_rect, crate::uv(), Color32::WHITE);

        // Search field sits right beside the brand, the same order as the site header.
        let search_w = (area.width() * 0.22).clamp(180.0, 300.0);
        let field_rect = Rect::from_min_size(
            pos2(logo_rect.left() - 18.0 - search_w, (crate::TOP_H - 34.0) / 2.0),
            vec2(search_w, 34.0),
        );
        if field_rect.left() > area.left() + 190.0 {
            p.rect_filled(field_rect, 0.0, c.surface2);
            p.rect_stroke(field_rect, 0.0, Stroke::new(1.0, c.line));
            let icon_rect = Rect::from_center_size(pos2(field_rect.right() - 18.0, field_rect.center().y), vec2(16.0, 16.0));
            let edit_rect = Rect::from_min_max(field_rect.min, pos2(field_rect.right() - 34.0, field_rect.bottom()));
            let resp = ui.put(
                edit_rect.shrink2(vec2(8.0, 5.0)),
                egui::TextEdit::singleline(&mut self.search_input)
                    .frame(false)
                    .desired_width((edit_rect.width() - 16.0).max(40.0))
                    .hint_text(fa("دنبال بازی، مود یا فارسی ساز بگرد")),
            );
            let btn_resp = ui.interact(icon_rect, egui::Id::new("steam_top_search"), Sense::click());
            self.icons.draw(&p, "search", icon_rect, if btn_resp.hovered() { c.accent } else { c.muted });
            if (resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter))) || btn_resp.clicked() {
                self.start_search();
            }
        }

        // Account chip on the far left (the site places it last, after search).
        let chip_w = 150.0;
        let chip_rect = Rect::from_min_size(pos2(area.left() + crate::PAD, (crate::TOP_H - 34.0) / 2.0), vec2(chip_w, 34.0));
        let chip_label = match &self.user {
            Some(u) => {
                let name = if u.display_name.trim().is_empty() { u.username.clone() } else { u.display_name.clone() };
                format!("{}  ·  سطح {}", name, u.level)
            }
            None => "ورود / ثبت نام".to_string(),
        };
        if button(ui, &p, top, chip_rect, &chip_label, Some("user"), BtnStyle::Ghost, &c, &self.icons, "steam_account") {
            self.go_screen(Screen::Account);
        }
        // v1.0.24: clear offline indicator (click to retry the connection).
        if self.offline {
            let off = Rect::from_min_size(pos2(chip_rect.right() + 8.0, (crate::TOP_H - 34.0) / 2.0), vec2(150.0, 34.0));
            let amber = Color32::from_rgb(230, 170, 70);
            let or = ui.interact(off, egui::Id::new("top_offline_chip"), Sense::click());
            p.rect_filled(off, 0.0, if or.hovered() { c.hover } else { c.surface2 });
            p.circle_filled(pos2(off.right() - 14.0, off.center().y), 4.0, amber);
            ellipsis_line(
                &p,
                Rect::from_min_size(pos2(off.left() + 8.0, off.top() + 9.0), vec2(off.width() - 36.0, 18.0)),
                "حالت آفلاین",
                12.0,
                amber,
                Align2::RIGHT_TOP,
            );
            if or.clicked() {
                self.online_check_at = Instant::now();
                self.feed_loading = false;
                self.load_feed();
                self.say("در حال بررسی اتصال اینترنت...");
            }
        }
    }

    // --- shell: left vertical dock -----------------------------------------------------

    pub fn draw_steam_dock(&mut self, ui: &mut egui::Ui, area: Rect) {
        // v1.0.22 site dock: vertical column of 44x44 square tiles, accent fill when active.
        let p = ui.painter().clone();
        let c = self.pal.clone();
        let dock = Rect::from_min_max(pos2(area.left(), area.top() + crate::TOP_H), pos2(area.left() + crate::DOCK_W, area.bottom()));
        p.rect_filled(dock, 0.0, c.bg);
        p.line_segment(
            [pos2(dock.right(), dock.top()), pos2(dock.right(), dock.bottom())],
            Stroke::new(1.0, c.line),
        );
        let tabs: [(&str, Screen, &'static str); 6] = [
            ("کتابخانه", Screen::LibraryHome, "gamepad"),
            ("فروشگاه", Screen::Store, "home"),
            ("دانلودها", Screen::Library, "download"),
            ("انجمن", Screen::Community, "heart"),
            ("دوستان", Screen::Friends, "link"),
            ("پروفایل", Screen::Profile, "user"),
        ];
        let mut y = dock.top() + 12.0;
        for (i, (label, screen, icon)) in tabs.iter().enumerate() {
            let rect = Rect::from_min_size(pos2(dock.center().x - 22.0, y), vec2(44.0, 44.0));
            y += 44.0 + 8.0;
            let active = self.screen == *screen
                || (*screen == Screen::LibraryHome && self.screen == Screen::Detail);
            let did = egui::Id::new(("steam_dock", i));
            let resp = ui.interact(rect, did, Sense::click()).on_hover_text(fa(label));
            let hover_t = ui.ctx().animate_bool_with_time(did.with("hov"), resp.hovered(), 0.15);
            let bg = if active { c.accent } else { mix(c.surface, c.surface2, hover_t) };
            let fg = if active { c.accent_ink } else { mix(c.muted, c.title, hover_t) };
            let press = if resp.is_pointer_button_down_on() { 0.94_f32 } else { 1.0 };
            let tr = Rect::from_center_size(rect.center(), rect.size() * press);
            p.rect_filled(tr, 0.0, bg);
            let ir = Rect::from_center_size(tr.center(), vec2(20.0, 20.0) * press);
            self.icons.draw(&p, icon, ir, fg);
            if resp.clicked() {
                if *screen == Screen::Library {
                    self.lib_tab = crate::LibTab::Downloading;
                }
                self.go_screen(*screen);
            }
        }
        // Settings pinned to the bottom of the dock, same square tile.
        let srect = Rect::from_min_size(pos2(dock.center().x - 22.0, dock.bottom() - 56.0), vec2(44.0, 44.0));
        let active = self.screen == Screen::Settings;
        let sid = egui::Id::new("steam_dock_settings");
        let resp = ui.interact(srect, sid, Sense::click()).on_hover_text(fa("تنظیمات"));
        let hover_t = ui.ctx().animate_bool_with_time(sid.with("hov"), resp.hovered(), 0.15);
        let bg = if active { c.accent } else { mix(c.surface, c.surface2, hover_t) };
        let fg = if active { c.accent_ink } else { mix(c.muted, c.title, hover_t) };
        let press = if resp.is_pointer_button_down_on() { 0.94_f32 } else { 1.0 };
        let tr = Rect::from_center_size(srect.center(), srect.size() * press);
        p.rect_filled(tr, 0.0, bg);
        let ir = Rect::from_center_size(tr.center(), vec2(20.0, 20.0) * press);
        self.icons.draw(&p, "settings", ir, fg);
        if resp.clicked() {
            self.go_screen(Screen::Settings);
        }
    }

    // --- Steam store hero --------------------------------------------------------------

    pub fn draw_store_hero(
        &mut self,
        ui: &egui::Ui,
        p: &egui::Painter,
        clip: Rect,
        left: f32,
        right: f32,
        y: f32,
        pal: &Palette,
        base: &str,
    ) -> (f32, Option<(i64, String)>) {
        let mut y = y;
        if self.search_mode {
            return (y, None);
        }
        let cards: Vec<api::Card> = {
            let mut out: Vec<api::Card> = Vec::new();
            if let Some(feed) = &self.feed {
                if let Some(first) = feed.top_picks.first() {
                    out.push(first.clone());
                }
                for row in &feed.rows {
                    for c in &row.items {
                        if out.len() < 8 {
                            out.push(c.clone());
                        }
                    }
                }
            }
            out
        };
        if cards.is_empty() {
            return (y, None);
        }
        let width = right - left;
        let hero = &cards[0];
        let hero_url = if hero.steam_appid > 0 {
            steam_hero(hero.steam_appid)
        } else {
            api::abs_url(base, &hero.cover)
        };
        self.covers.want(&hero_url);
        let hero_h = 300.0;
        let rect = Rect::from_min_size(pos2(left, y), vec2(width, hero_h));
        let mut clicked: Option<(i64, String)> = None;
        if rect.bottom() > clip.top() && rect.top() < clip.bottom() {
            let cp = p.with_clip_rect(rect.intersect(clip));
            cp.rect_filled(rect, 0.0, pal.surface2);
            paint_cov(&self.covers, &cp, &hero_url, rect, Color32::WHITE);
            if self.covers.textures.get(&hero_url).is_none() {
                cp.rect_filled(rect, 0.0, mix(pal.surface2, pal.accent, 0.06));
            }
            bottom_gradient(&cp, rect, 0.75, 220.0);
            ft(&cp, pos2(rect.right() - 22.0, rect.top() + 18.0), Align2::RIGHT_TOP, "ویژه", 11.5, pal.accent);
            let title = if hero.title.trim().is_empty() { "پیشنهاد ویژه".to_string() } else { hero.title.clone() };
            ellipsis_line_bold(
                &cp,
                Rect::from_min_size(pos2(rect.left() + 24.0, rect.bottom() - 96.0), vec2(width * 0.6, 40.0)),
                &title,
                28.0,
                pal.title,
                Align2::LEFT_BOTTOM,
            );
            ellipsis_line(
                &cp,
                Rect::from_min_size(pos2(rect.left() + 24.0, rect.bottom() - 50.0), vec2(width * 0.55, 22.0)),
                &hero.summary,
                13.0,
                pal.text,
                Align2::LEFT_BOTTOM,
            );
            let b_open = Rect::from_min_size(pos2(rect.left() + 24.0, rect.bottom() - 34.0), vec2(150.0, 28.0));
            if button(ui, &cp, rect, b_open, "مشاهده", Some("eye"), BtnStyle::Primary, pal, &self.icons, ("store_hero_open", hero.id)) {
                clicked = Some((hero.id, hero.slug.clone()));
            }
        }
        y += hero_h + 16.0;

        // Special picks row under the hero.
        let picks: Vec<api::Card> = cards.iter().skip(1).take(6).cloned().collect();
        if !picks.is_empty() {
            ftb(p, pos2(right, y), Align2::RIGHT_TOP, "پیشنهاد ویژه", 17.0, pal.title);
            y += 28.0;
            let mut px = right;
            let cw = 132.0;
            let ch = 198.0;
            for (i, card) in picks.iter().enumerate() {
                if px - cw < left {
                    break;
                }
                let r = Rect::from_min_size(pos2(px - cw, y), vec2(cw, ch));
                px -= cw + 10.0;
                if r.bottom() < clip.top() || r.top() > clip.bottom() {
                    continue;
                }
                let url = if card.steam_appid > 0 {
                    steam_capsule(card.steam_appid)
                } else if let Some(appid) = appid_from_cover(&card.cover) {
                    steam_capsule(appid)
                } else {
                    api::abs_url(base, &card.cover)
                };
                self.covers.want(&url);
                if shelf_card(
                    ui,
                    p,
                    clip,
                    r,
                    ch - 40.0,
                    &url,
                    &card.title,
                    egui::Id::new(("pick", i, card.id)),
                    &self.covers,
                    pal,
                ) {
                    clicked = Some((card.id, card.slug.clone()));
                }
            }
            y += ch + 18.0;
        }
        (y, clicked)
    }

    // --- Library home ------------------------------------------------------------------

    pub fn draw_library_home(&mut self, ui: &mut egui::Ui, content: Rect) {
        let pal = self.pal.clone();
        let p = ui.painter().with_clip_rect(content);
        let clip = content;
        let base = self.cfg.base_url.clone();
        let left = content.left() + crate::PAD;
        let right = content.right() - crate::PAD;
        let pane_w = 292.0_f32.min((content.width() * 0.34).max(240.0));
        let list_left = right - pane_w;
        let main_right = list_left - 18.0;
        let mut y = content.top() + crate::PAD - self.scroll;

        // ----- right pane: installed games list -----
        let pane = Rect::from_min_max(pos2(list_left, content.top()), pos2(right, content.bottom()));
        p.rect_filled(pane, 0.0, pal.surface);
        let mut ly = content.top() + 14.0;
        ftb(&p, pos2(right - 14.0, ly), Align2::RIGHT_TOP, &format!("کتابخانه ({})", self.installed.len()), 15.0, pal.title);
        ly += 30.0;
        let s_rect = Rect::from_min_size(pos2(pane.left() + 12.0, ly), vec2(pane.width() - 24.0, 30.0));
        p.rect_filled(s_rect, 0.0, pal.surface2);
        ui.put(
            Rect::from_min_max(s_rect.min, pos2(s_rect.right() - 8.0, s_rect.bottom())).shrink2(vec2(8.0, 4.0)),
            egui::TextEdit::singleline(&mut self.lib_query)
                .frame(false)
                .desired_width((s_rect.width() - 22.0).max(40.0))
                .hint_text(fa("جستجو در کتابخانه")),
        );
        ly += 40.0;
        let q = self.lib_query.trim().to_lowercase();
        let mut open: Option<i64> = None;
        let mut play_idx: Option<usize> = None;
        let installed = self.installed.clone();
        for (idx, item) in installed.iter().enumerate() {
            if !q.is_empty() && !item.title.to_lowercase().contains(&q) {
                continue;
            }
            let row = Rect::from_min_size(pos2(pane.left() + 8.0, ly), vec2(pane.width() - 16.0, 54.0));
            ly += 58.0;
            if row.bottom() < pane.top() || row.top() > pane.bottom() {
                continue;
            }
            let resp = ui.interact(row, egui::Id::new(("librow", idx, item.id)), Sense::click());
            if resp.hovered() {
                p.rect_filled(row, 0.0, pal.surface2);
            }
            let thumb = Rect::from_min_size(pos2(row.right() - 40.0, row.top() + 5.0), vec2(34.0, 44.0));
            p.rect_filled(thumb, 0.0, pal.surface2);
            let cover_url = self.installed_cover(item);
            if !cover_url.is_empty() {
                self.covers.want(&cover_url);
                paint_cov(&self.covers, &p, &cover_url, thumb, Color32::WHITE);
            } else {
                let letter = item.title.chars().next().map(|c| c.to_string()).unwrap_or_else(|| "?".to_string());
                let g = p.layout_no_wrap(letter, font(18.0), pal.accent);
                p.galley(pos2(thumb.center().x - g.size().x / 2.0, thumb.center().y - g.size().y / 2.0), g, pal.accent);
            }
            ellipsis_line(
                &p,
                Rect::from_min_size(pos2(row.left() + 42.0, row.top() + 8.0), vec2(row.width() - 92.0, 20.0)),
                &item.title,
                12.5,
                pal.title,
                Align2::RIGHT_TOP,
            );
            let secs = library::seconds_for(&self.playtime, &item.path);
            let running = self.running.iter().any(|r| r.title == item.title || r.path == item.path);
            let sub = if running {
                "در حال اجرا".to_string()
            } else if secs > 0 {
                library::format_playtime(secs)
            } else {
                item.kind_label.clone()
            };
            ft(&p, pos2(row.right() - 46.0, row.top() + 30.0), Align2::RIGHT_TOP, &sub, 10.5, if running { pal.accent } else { pal.muted });
            let pb = Rect::from_min_size(pos2(row.left() + 6.0, row.top() + 13.0), vec2(28.0, 28.0));
            if button(ui, &p, row, pb, "", Some("play"), BtnStyle::Ghost, &pal, &self.icons, ("librow_play", idx)) {
                play_idx = Some(idx);
            }
            if resp.clicked() && item.id > 0 {
                open = Some(item.id);
            }
        }
        if installed.is_empty() {
            ft(&p, pos2(right - 14.0, ly), Align2::RIGHT_TOP, "بازی نصب شده‌ای پیدا نشد.", 12.0, pal.muted);
            ly += 24.0;
            let b = Rect::from_min_size(pos2(right - 14.0 - 150.0, ly), vec2(150.0, 32.0));
            if button(ui, &p, pane, b, "جستجوی بازی‌ها", Some("folder"), BtnStyle::Ghost, &pal, &self.icons, "libhome_scan") {
                self.scan_default_dir();
            }
            let b2 = Rect::from_min_size(pos2(b.left() - 8.0 - 176.0, ly), vec2(176.0, 32.0));
            if b2.left() >= pane.left() + 8.0 {
                if button(ui, &p, pane, b2, "بازی‌های استیم و سیستم", Some("gamepad"), BtnStyle::Ghost, &pal, &self.icons, "libhome_sys") {
                    self.scan_system_games();
                }
            }
            ly += 40.0;
        }
        let _ = ly;

        // ----- main area -----
        let name = match &self.user {
            Some(u) if !u.display_name.trim().is_empty() => u.display_name.clone(),
            Some(u) => u.username.clone(),
            None => String::new(),
        };
        let greet = if name.is_empty() { "خوش برگشتی".to_string() } else { format!("خوش برگشتی، {}", name) };
        ftb(&p, pos2(main_right, y), Align2::RIGHT_TOP, &greet, 24.0, pal.title);
        y += 38.0;
        let total_secs: u64 = self.playtime.iter().map(|r| r.seconds).sum();
        let unlocked = self
            .ach_rows
            .iter()
            .filter(|r| r.unlocked && !crate::achievements::is_meta_name(&r.api_name))
            .count();
        let stats: [(String, String); 3] = [
            ("بازی‌های نصب شده".to_string(), format!("{}", self.installed.len())),
            ("زمان بازی".to_string(), if total_secs > 0 { library::format_playtime(total_secs) } else { "بدون سابقه".to_string() }),
            ("اچیومنت باز شده".to_string(), format!("{}", unlocked)),
        ];
        let card_w = ((main_right - left) - 20.0) / 3.0;
        let mut sx = main_right;
        for (i, (label, value)) in stats.iter().enumerate() {
            let r = Rect::from_min_size(pos2(sx - card_w, y), vec2(card_w, 64.0));
            sx -= card_w + 10.0;
            if r.bottom() > clip.top() && r.top() < clip.bottom() {
                p.rect_filled(r, 0.0, pal.surface);
                ftb(&p, pos2(r.right() - 12.0, r.top() + 10.0), Align2::RIGHT_TOP, value, 19.0, pal.title);
                ft(&p, pos2(r.right() - 12.0, r.top() + 38.0), Align2::RIGHT_TOP, label, 11.0, pal.muted);
            }
            let _ = i;
        }
        y += 78.0;

        // Two-week bar chart.
        let chart_h = 96.0;
        let chart = Rect::from_min_size(pos2(left, y), vec2(main_right - left, chart_h));
        if chart.bottom() > clip.top() && chart.top() < clip.bottom() {
            p.rect_filled(chart, 0.0, pal.surface);
            ft(&p, pos2(chart.right() - 12.0, chart.top() + 8.0), Align2::RIGHT_TOP, "۱۴ روز گذشته", 11.0, pal.muted);
            let now = library::now_unix();
            let mut days = [0u64; 14];
            for rec in &self.playtime {
                if rec.last_played > 0 {
                    let ago = (now - rec.last_played) / 86400;
                    if (0..14).contains(&ago) {
                        days[(13 - ago) as usize] += rec.seconds;
                    }
                }
            }
            for run in &self.running {
                days[13] += run.started.elapsed().as_secs();
            }
            let max_v = days.iter().copied().max().unwrap_or(0).max(1);
            let inner_w = chart.width() - 28.0;
            let bw = ((inner_w - 13.0 * 4.0) / 14.0).max(3.0);
            let base_y = chart.bottom() - 10.0;
            let max_bar = chart_h - 42.0;
            let mut bx = chart.right() - 14.0 - bw;
            for d in days.iter() {
                let h = (max_bar * (*d as f32 / max_v as f32)).max(2.0);
                let r = Rect::from_min_size(pos2(bx, base_y - h), vec2(bw, h));
                p.rect_filled(r, 0.0, if *d > 0 { pal.accent } else { pal.surface2 });
                bx -= bw + 4.0;
            }
        }
        y += chart_h + 16.0;

        // Continue card: the most recently played installed game.
        let mut cont_idx: Option<usize> = None;
        let mut best_ts = -1i64;
        for (idx, item) in self.installed.iter().enumerate() {
            let ts = library::last_played_for(&self.playtime, &item.path);
            if ts > best_ts {
                best_ts = ts;
                cont_idx = Some(idx);
            }
        }
        if let Some(ci) = cont_idx {
            let item = self.installed[ci].clone();
            let ch = 150.0;
            let cr = Rect::from_min_size(pos2(left, y), vec2(main_right - left, ch));
            if cr.bottom() > clip.top() && cr.top() < clip.bottom() {
                p.rect_filled(cr, 0.0, pal.surface2);
                let url = self.installed_cover(&item);
                if !url.is_empty() {
                    self.covers.want(&url);
                    paint_cov(&self.covers, &p, &url, cr, Color32::from_rgb(150, 150, 150));
                }
                bottom_gradient(&p, cr, 0.9, 210.0);
                ft(&p, pos2(cr.right() - 18.0, cr.top() + 14.0), Align2::RIGHT_TOP, "ادامه بده", 11.0, pal.accent);
                ellipsis_line(
                    &p,
                    Rect::from_min_size(pos2(cr.left() + 150.0, cr.bottom() - 76.0), vec2(cr.width() - 190.0, 30.0)),
                    &item.title,
                    22.0,
                    pal.title,
                    Align2::RIGHT_BOTTOM,
                );
                let secs = library::seconds_for(&self.playtime, &item.path);
                let running = self.running.iter().any(|r| r.title == item.title || r.path == item.path);
                let meta = if running {
                    "در حال اجرا".to_string()
                } else if secs > 0 {
                    format!("کل زمان بازی: {}", library::format_playtime(secs))
                } else {
                    "هنوز اجرا نشده".to_string()
                };
                ft(&p, pos2(cr.right() - 18.0, cr.bottom() - 40.0), Align2::RIGHT_BOTTOM, &meta, 11.5, pal.text);
                let pb = Rect::from_min_size(pos2(cr.left() + 18.0, cr.bottom() - 54.0), vec2(118.0, 38.0));
                let plabel = if running { "در حال اجرا" } else { "بازی" };
                if button(ui, &p, cr, pb, plabel, Some("play"), BtnStyle::Primary, &pal, &self.icons, ("cont_play", ci)) {
                    self.launch_installed(&item);
                }
                let fb = Rect::from_min_size(pos2(pb.left() - 8.0 - 110.0, cr.bottom() - 54.0), vec2(110.0, 38.0));
                if button(ui, &p, cr, fb, "با دوستان", Some("link"), BtnStyle::Ghost, &pal, &self.icons, ("cont_friends", ci)) {
                    self.play_with_friends(&item);
                }
                if item.id > 0 {
                    let ob = Rect::from_min_size(pos2(pb.right() + 8.0, cr.bottom() - 54.0), vec2(96.0, 38.0));
                    if button(ui, &p, cr, ob, "صفحه", Some("eye"), BtnStyle::Ghost, &pal, &self.icons, ("cont_open", ci)) {
                        self.open_detail(item.id);
                    }
                }
            }
            y += ch + 18.0;
        }

        // Recently played / favourites shelf.
        let favs = self.favs.clone();
        if !favs.is_empty() {
            ftb(&p, pos2(main_right, y), Align2::RIGHT_TOP, "اخیراً باز شده", 17.0, pal.title);
            y += 28.0;
            let cw = 132.0;
            let ch = 198.0;
            let mut fx = main_right;
            let mut open_fav: Option<i64> = None;
            for (i, f) in favs.iter().take(12).enumerate() {
                if fx - cw < left {
                    break;
                }
                let r = Rect::from_min_size(pos2(fx - cw, y), vec2(cw, ch));
                fx -= cw + 10.0;
                if r.bottom() < clip.top() || r.top() > clip.bottom() {
                    continue;
                }
                let url = self.fav_cover_url(f);
                self.covers.want(&url);
                if shelf_card(
                    ui,
                    &p,
                    clip,
                    r,
                    ch - 40.0,
                    &url,
                    &f.title,
                    egui::Id::new(("recent", i, f.id)),
                    &self.covers,
                    &pal,
                ) {
                    open_fav = Some(f.id);
                }
            }
            if let Some(id) = open_fav {
                self.open_detail(id);
            }
            y += ch + 16.0;
        }

        if let Some(idx) = play_idx {
            let item = self.installed[idx].clone();
            self.launch_installed(&item);
        }
        if let Some(id) = open {
            self.open_detail(id);
        }

        self.content_height = (y + self.scroll - content.top() + crate::PAD).max(0.0);
    }

    fn installed_cover(&self, item: &crate::store::InstalledItem) -> String {
        if item.steam_appid > 0 {
            return steam_header(item.steam_appid);
        }
        if let Some(f) = self.favs.iter().find(|f| f.id == item.id && item.id > 0) {
            return api::abs_url(&self.cfg.base_url, &f.cover);
        }
        if let Some(f) = self.favs.iter().find(|f| f.slug == item.slug && !item.slug.is_empty()) {
            return api::abs_url(&self.cfg.base_url, &f.cover);
        }
        if let Some(f) = self.favs.iter().find(|f| f.title == item.title) {
            return api::abs_url(&self.cfg.base_url, &f.cover);
        }
        String::new()
    }

    // --- game page hero ----------------------------------------------------------------

    pub fn draw_game_hero(
        &mut self,
        ui: &egui::Ui,
        p: &egui::Painter,
        clip: Rect,
        left: f32,
        right: f32,
        y: f32,
        pal: &Palette,
        base: &str,
    ) -> f32 {
        let detail = match &self.detail {
            Some(d) => d.clone(),
            None => return 0.0,
        };
        let width = right - left;
        let hero_h = 300.0;
        let rect = Rect::from_min_size(pos2(left, y), vec2(width, hero_h));
        if rect.bottom() > clip.top() && rect.top() < clip.bottom() {
            let url = if detail.steam_appid > 0 {
                steam_hero(detail.steam_appid)
            } else {
                api::abs_url(base, &detail.cover)
            };
            self.covers.want(&url);
            let cp = p.with_clip_rect(rect.intersect(clip));
            cp.rect_filled(rect, 0.0, pal.surface2);
            paint_cov(&self.covers, &cp, &url, rect, Color32::WHITE);
            if self.covers.textures.get(&url).is_none() {
                cp.rect_filled(rect, 0.0, mix(pal.surface2, pal.accent, 0.06));
            }
            bottom_gradient(&cp, rect, 0.8, 230.0);
            if detail.steam_appid > 0 {
                let logo_url = steam_logo(detail.steam_appid);
                self.covers.want(&logo_url);
                if let Some(tex) = self.covers.textures.get(&logo_url) {
                    let lw = 220.0;
                    let lh = 84.0;
                    let lr = Rect::from_min_size(pos2(rect.left() + 24.0, rect.bottom() - 120.0), vec2(lw, lh));
                    cp.with_clip_rect(lr.intersect(rect)).image(tex.id(), lr, crate::uv(), Color32::WHITE);
                }
            }
            let title_y = rect.bottom() - 46.0;
            ellipsis_line_bold(
                &cp,
                Rect::from_min_size(pos2(rect.left() + 24.0, title_y), vec2(width * 0.62, 30.0)),
                &detail.title,
                23.0,
                pal.title,
                Align2::LEFT_BOTTOM,
            );
            let mut meta: Vec<String> = Vec::new();
            if !detail.kind_label.is_empty() {
                meta.push(detail.kind_label.clone());
            }
            if !detail.version.is_empty() {
                meta.push(format!("نسخه {}", detail.version));
            }
            if !detail.size_label.is_empty() {
                meta.push(detail.size_label.clone());
            }
            if detail.steam_appid > 0 {
                meta.push(format!("App ID {}", detail.steam_appid));
            }
            ft(&cp, pos2(rect.left() + 24.0, rect.top() + 16.0), Align2::LEFT_TOP, &meta.join("  ·  "), 11.5, pal.text);

            // Play bar: Play when installed, otherwise install.
            let inst_idx = self
                .installed
                .iter()
                .position(|it| (detail.id > 0 && it.id == detail.id) || it.title == detail.title);
            if let Some(ii) = inst_idx {
                let item = self.installed[ii].clone();
                let running = self.running.iter().any(|r| r.title == item.title || r.path == item.path);
                let pb = Rect::from_min_size(pos2(rect.right() - 158.0, rect.bottom() - 50.0), vec2(134.0, 36.0));
                if button(ui, &cp, rect, pb, if running { "در حال اجرا" } else { "بازی" }, Some("play"), BtnStyle::Primary, pal, &self.icons, ("hero_play", ii)) {
                    self.launch_installed(&item);
                }
                // v1.0.24: Play with friends — virtual LAN (ZeroTier) + Goldberg LAN.
                let fb = Rect::from_min_size(pos2(pb.left() - 8.0 - 148.0, rect.bottom() - 50.0), vec2(148.0, 36.0));
                if button(ui, &cp, rect, fb, "بازی با دوستان", Some("link"), BtnStyle::Ghost, pal, &self.icons, ("hero_friends", ii)) {
                    self.play_with_friends(&item);
                }
            } else {
                let pb = Rect::from_min_size(pos2(rect.right() - 158.0, rect.bottom() - 50.0), vec2(134.0, 36.0));
                let is_game = detail.kind == "game" || detail.kind_label.contains("بازی");
                if button(ui, &cp, rect, pb, "نصب", Some("download"), BtnStyle::Primary, pal, &self.icons, ("hero_install", detail.id)) {
                    self.begin_install(&detail, if is_game { 1 } else { 2 });
                }
            }
        }
        hero_h + 18.0
    }

    // --- game page extras: achievements, config, crack/patch, saves --------------------

    pub fn draw_game_extras(
        &mut self,
        ui: &mut egui::Ui,
        p: &egui::Painter,
        clip: Rect,
        left: f32,
        right: f32,
        y: f32,
        pal: &Palette,
        detail: &Detail,
    ) -> f32 {
        let width = right - left;
        let mut y = y;

        // Achievements of this game (from the local emulator files).
        if detail.steam_appid > 0 {
            ftb(p, pos2(right, y), Align2::RIGHT_TOP, "اچیومنت‌ها", 16.0, pal.title);
            y += 28.0;
            let rows: Vec<AchRow> = self
                .ach_rows
                .iter()
                .filter(|r| r.appid == detail.steam_appid)
                .cloned()
                .collect();
            if rows.is_empty() {
                ft(p, pos2(right, y), Align2::RIGHT_TOP, "اچیومنتی برای این بازی روی سیستم پیدا نشد.", 12.0, pal.muted);
                y += 24.0;
            } else {
                let total = rows.len();
                let unlocked = rows.iter().filter(|r| r.unlocked).count();
                ft(
                    p,
                    pos2(right, y),
                    Align2::RIGHT_TOP,
                    &format!("{} از {} باز شده", unlocked, total),
                    12.0,
                    pal.text,
                );
                y += 22.0;
                let bar = Rect::from_min_size(pos2(left, y), vec2(width, 6.0));
                crate::progress_bar(p, bar, unlocked as f32 / total.max(1) as f32, pal);
                y += 16.0;
                for row in rows.iter().take(24) {
                    let name = if row.api_name.trim().is_empty() { "اچیومنت" } else { row.api_name.as_str() };
                    ft(
                        p,
                        pos2(right, y),
                        Align2::RIGHT_TOP,
                        &format!("{}  {}", if row.unlocked { "✓" } else { "•" }, name),
                        12.0,
                        if row.unlocked { pal.accent } else { pal.muted },
                    );
                    y += 20.0;
                }
                if total > 24 {
                    ft(p, pos2(right, y), Align2::RIGHT_TOP, &format!("و {} اچیومنت دیگر", total - 24), 11.0, pal.faint);
                    y += 20.0;
                }
            }
            y += 8.0;
        }

        // Per-game config, crack/patch management, emulator account, saves.
        ftb(p, pos2(right, y), Align2::RIGHT_TOP, "تنظیمات بازی، کرک و سیو", 16.0, pal.title);
        y += 28.0;
        let box_rect = Rect::from_min_size(pos2(left, y), vec2(width, 420.0));
        let box_h;
        if box_rect.top() < clip.bottom() && box_rect.bottom() > clip.top() {
            let cp = p.with_clip_rect(clip);
            cp.rect_filled(box_rect, 0.0, pal.surface);
        }
        let inst = self
            .installed
            .iter()
            .find(|it| (detail.id > 0 && it.id == detail.id) || it.title == detail.title)
            .cloned();
        let mut iy = y + 12.0;
        let field_w = ((width - 36.0) * 0.48).max(160.0);
        let field_x = left + 12.0;
        // Row 1: exe override + args
        ft(p, pos2(field_x + field_w, iy), Align2::RIGHT_TOP, "فایل اجرایی (اختیاری)", 11.0, pal.muted);
        ft(p, pos2(right - 12.0, iy), Align2::RIGHT_TOP, "آرگومان‌های اجرا", 11.0, pal.muted);
        iy += 20.0;
        let exe_rect = Rect::from_min_size(pos2(field_x, iy), vec2(field_w, 30.0));
        ui.put(
            exe_rect,
            egui::TextEdit::singleline(&mut self.gc.exe).desired_width(field_w).hint_text(fa("مثلاً bin/game.exe")),
        );
        let args_rect = Rect::from_min_size(pos2(right - 12.0 - field_w, iy), vec2(field_w, 30.0));
        ui.put(
            args_rect,
            egui::TextEdit::singleline(&mut self.gc.args).desired_width(field_w).hint_text(fa("-windowed ...")),
        );
        iy += 40.0;
        // Row 2: emulator account + saves dir
        ft(p, pos2(field_x + field_w, iy), Align2::RIGHT_TOP, "حساب شبیه‌ساز استیم", 11.0, pal.muted);
        ft(p, pos2(right - 12.0, iy), Align2::RIGHT_TOP, "پوشه سیو بازی", 11.0, pal.muted);
        iy += 20.0;
        let acc_rect = Rect::from_min_size(pos2(field_x, iy), vec2(field_w, 30.0));
        ui.put(
            acc_rect,
            egui::TextEdit::singleline(&mut self.gc.emulator_account).desired_width(field_w).hint_text(fa("مثلاً Ritro")),
        );
        let save_rect = Rect::from_min_size(pos2(right - 12.0 - field_w, iy), vec2(field_w, 30.0));
        ui.put(
            save_rect,
            egui::TextEdit::singleline(&mut self.gc.save_dir).desired_width(field_w).hint_text(fa("مسیر سیو بازی")),
        );
        iy += 40.0;
        // Row 3: GitHub repo + path
        ft(p, pos2(field_x + field_w, iy), Align2::RIGHT_TOP, "مخزن گیت‌هاب برای سیو", 11.0, pal.muted);
        ft(p, pos2(right - 12.0, iy), Align2::RIGHT_TOP, "مسیر داخل مخزن", 11.0, pal.muted);
        iy += 20.0;
        let repo_rect = Rect::from_min_size(pos2(field_x, iy), vec2(field_w, 30.0));
        ui.put(
            repo_rect,
            egui::TextEdit::singleline(&mut self.gc.saves_repo).desired_width(field_w).hint_text(fa("owner/repo")),
        );
        let path_rect = Rect::from_min_size(pos2(right - 12.0 - field_w, iy), vec2(field_w, 30.0));
        ui.put(
            path_rect,
            egui::TextEdit::singleline(&mut self.gc.saves_path).desired_width(field_w).hint_text(fa("saves/game-name")),
        );
        iy += 40.0;

        // Actions row
        let mut ax = right - 12.0;
        let b_save = Rect::from_min_size(pos2(ax - 120.0, iy), vec2(120.0, 32.0));
        if button(ui, p, box_rect, b_save, "ذخیره تنظیمات", Some("check"), BtnStyle::Primary, pal, &self.icons, "gc_save") {
            self.gc.appid = detail.steam_appid;
            self.gc.slug = detail.slug.clone();
            self.gc.title = detail.title.clone();
            gamecfg::save(&self.gc_key, &self.gc);
            self.gc_msg = "تنظیمات بازی ذخیره شد.".to_string();
        }
        ax -= 128.0;
        let b_acc = Rect::from_min_size(pos2(ax - 150.0, iy), vec2(150.0, 32.0));
        if button(ui, p, box_rect, b_acc, "نوشتن حساب شبیه‌ساز", None, BtnStyle::Ghost, pal, &self.icons, "gc_acc") {
            if let Some(it) = &inst {
                let dir = PathBuf::from(&it.path);
                self.gc_msg = self.apply_identity_to(&dir);
            } else {
                self.gc_msg = "اول بازی را نصب یا در کتابخانه پیدا کن.".to_string();
            }
        }
        ax -= 158.0;
        let b_saves = Rect::from_min_size(pos2(ax - 180.0, iy), vec2(180.0, 32.0));
        if button(ui, p, box_rect, b_saves, "فرستادن سیو به گیت‌هاب", Some("download"), BtnStyle::Ghost, pal, &self.icons, "gc_savp") {
            let repo = self.gc.saves_repo.clone();
            let token = self.cfg.github_saves_token.clone();
            let dir = if !self.gc.save_dir.trim().is_empty() {
                self.gc.save_dir.clone()
            } else if let Some(it) = &inst {
                it.path.clone()
            } else {
                String::new()
            };
            let path = if self.gc.saves_path.trim().is_empty() { format!("saves/{}", self.gc_key) } else { self.gc.saves_path.clone() };
            if dir.trim().is_empty() {
                self.gc_msg = "پوشه سیو را مشخص کن.".to_string();
            } else if repo.trim().is_empty() || token.trim().is_empty() {
                self.gc_msg = "مخزن و توکن گیت‌هاب را در تنظیمات مشخص کن.".to_string();
            } else {
                self.gc_msg = "در حال فرستادن سیوها به گیت‌هاب...".to_string();
                let tx = self.tx.clone();
                let ctx = self.ctx.clone();
                std::thread::spawn(move || {
                    let res = gamecfg::github_upload_saves(Path::new(&dir), &repo, &token, &path);
                    let _ = tx.send(crate::Msg::GithubSaves(res));
                    ctx.request_repaint();
                });
            }
        }

        // Installed folder + crack/patch status.
        iy += 44.0;
        if let Some(it) = &inst {
            let dir = PathBuf::from(&it.path);
            let info = gamecfg::detect_crack(&dir);
            let mut line = format!("پوشه: {}", it.path);
            ft(p, pos2(right - 12.0, iy), Align2::RIGHT_TOP, &line.chars().take(90).collect::<String>(), 11.5, pal.muted);
            iy += 20.0;
            if info.names.is_empty() {
                line = "کرک/شبیه‌ساز شناسایی‌شده: چیزی پیدا نشد".to_string();
            } else {
                line = format!("کرک/شبیه‌ساز شناسایی‌شده: {} ({} فایل)", info.names.join("، "), info.files);
            }
            ft(p, pos2(right - 12.0, iy), Align2::RIGHT_TOP, &line, 11.5, pal.text);
            iy += 22.0;
            let b_open = Rect::from_min_size(pos2(right - 12.0 - 110.0, iy), vec2(110.0, 30.0));
            if button(ui, p, box_rect, b_open, "باز کردن پوشه", Some("folder"), BtnStyle::Ghost, pal, &self.icons, "gc_open") {
                open_folder(&dir);
            }
            let b_patch = Rect::from_min_size(pos2(right - 12.0 - 110.0 - 10.0 - 150.0, iy), vec2(150.0, 30.0));
            let plabel = if self.gc.patch_applied { "پچ اعمال شد ✓" } else { "علامت پچ/کرک اعمال شد" };
            if button(ui, p, box_rect, b_patch, plabel, Some("check"), if self.gc.patch_applied { BtnStyle::Primary } else { BtnStyle::Ghost }, pal, &self.icons, "gc_patch") {
                self.gc.patch_applied = !self.gc.patch_applied;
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
            iy += 38.0;
        } else {
            ft(p, pos2(right - 12.0, iy), Align2::RIGHT_TOP, "این آیتم هنوز در کتابخانه (نصب شده‌ها) نیست.", 11.5, pal.muted);
            iy += 22.0;
        }
        // Patch note.
        ft(p, pos2(right - 12.0, iy), Align2::RIGHT_TOP, "یادداشت کرک/پچ", 11.0, pal.muted);
        iy += 18.0;
        let note_rect = Rect::from_min_size(pos2(left + 12.0, iy), vec2(width - 24.0, 30.0));
        ui.put(
            note_rect,
            egui::TextEdit::singleline(&mut self.gc.patch_note).desired_width(width - 24.0).hint_text(fa("مثلاً کرک Goldberg اعمال شد")),
        );
        iy += 38.0;
        if !self.gc_msg.is_empty() {
            ft(p, pos2(right - 12.0, iy), Align2::RIGHT_TOP, &self.gc_msg, 11.5, pal.accent);
            iy += 20.0;
        }
        box_h = (iy - y + 14.0).max(120.0);
        y = y + box_h + 12.0;
        y
    }

    // --- Profile page ------------------------------------------------------------------

    pub fn draw_profile(&mut self, ui: &mut egui::Ui, content: Rect) {
        let pal = self.pal.clone();
        let p = ui.painter().with_clip_rect(content);
        let clip = content;
        let left = content.left() + crate::PAD + 24.0;
        let right = content.right() - crate::PAD - 24.0;
        let width = right - left;
        let mut y = content.top() + crate::PAD - self.scroll;

        let user = self.user.clone();
        let (name, username, level, role) = match &user {
            Some(u) => (
                if u.display_name.trim().is_empty() { u.username.clone() } else { u.display_name.clone() },
                u.username.clone(),
                u.level,
                u.role.clone(),
            ),
            None => ("مهمان".to_string(), String::new(), 0, String::new()),
        };
        let banner = Rect::from_min_size(pos2(left, y), vec2(width, 140.0));
        if banner.bottom() > clip.top() && banner.top() < clip.bottom() {
            p.rect_filled(banner, 0.0, pal.surface2);
            bottom_gradient(&p, banner, 1.0, 160.0);
            let avatar = Rect::from_min_size(pos2(banner.right() - 104.0, banner.top() + 22.0), vec2(80.0, 80.0));
            p.rect_filled(avatar, 0.0, pal.bg);
            let letter = name.chars().next().map(|c| c.to_string()).unwrap_or_else(|| "?".to_string());
            let g = p.layout_no_wrap(letter, font(36.0), pal.accent);
            p.galley(pos2(avatar.center().x - g.size().x / 2.0, avatar.center().y - g.size().y / 2.0), g, pal.accent);
            ftb(&p, pos2(avatar.left() - 18.0, banner.top() + 26.0), Align2::RIGHT_TOP, &name, 22.0, pal.title);
            if !username.is_empty() {
                ft(&p, pos2(avatar.left() - 18.0, banner.top() + 56.0), Align2::RIGHT_TOP, &format!("@{}", username), 12.5, pal.muted);
            }
            let mut badges = format!("سطح {}", level);
            if !role.is_empty() {
                badges.push_str(&format!("  ·  {}", role));
            }
            if let Some(u) = &user {
                if u.is_pro {
                    badges.push_str("  ·  پرو فعال");
                }
            }
            ft(&p, pos2(avatar.left() - 18.0, banner.top() + 82.0), Align2::RIGHT_TOP, &badges, 11.5, pal.accent);
        }
        y += 156.0;

        let total_secs: u64 = self.playtime.iter().map(|r| r.seconds).sum();
        let unlocked = self
            .ach_rows
            .iter()
            .filter(|r| r.unlocked && !crate::achievements::is_meta_name(&r.api_name))
            .count();
        let stats: [(String, String); 4] = [
            ("زمان بازی".to_string(), if total_secs > 0 { library::format_playtime(total_secs) } else { "—".to_string() }),
            ("بازی نصب شده".to_string(), format!("{}", self.installed.len())),
            ("اچیومنت باز شده".to_string(), format!("{}", unlocked)),
            ("بازی‌های محبوب".to_string(), format!("{}", self.favs.len())),
        ];
        let cw = (width - 30.0) / 4.0;
        let mut sx = right;
        for (i, (label, value)) in stats.iter().enumerate() {
            let r = Rect::from_min_size(pos2(sx - cw, y), vec2(cw, 62.0));
            sx -= cw + 10.0;
            if r.bottom() > clip.top() && r.top() < clip.bottom() {
                p.rect_filled(r, 0.0, pal.surface);
                ftb(&p, pos2(r.right() - 12.0, r.top() + 10.0), Align2::RIGHT_TOP, value, 17.0, pal.title);
                ft(&p, pos2(r.right() - 12.0, r.top() + 36.0), Align2::RIGHT_TOP, label, 11.0, pal.muted);
            }
            let _ = i;
        }
        y += 78.0;

        if user.is_none() {
            ft(&p, pos2(right, y), Align2::RIGHT_TOP, "برای دیدن پروفایل وارد حساب ریترو شو.", 13.0, pal.muted);
            y += 26.0;
            let b = Rect::from_min_size(pos2(right - 150.0, y), vec2(150.0, 34.0));
            if button(ui, &p, clip, b, "ورود به حساب", Some("user"), BtnStyle::Primary, &pal, &self.icons, "prof_login") {
                self.go_screen(Screen::Account);
            }
            y += 44.0;
        } else {
            let mut bx = right;
            let b1 = Rect::from_min_size(pos2(bx - 170.0, y), vec2(170.0, 32.0));
            if button(ui, &p, clip, b1, "همگام‌سازی اچیومنت‌ها", Some("check"), BtnStyle::Ghost, &pal, &self.icons, "prof_achsync") {
                self.sync_achievements();
            }
            bx -= 178.0;
            let b2 = Rect::from_min_size(pos2(bx - 140.0, y), vec2(140.0, 32.0));
            if button(ui, &p, clip, b2, "حساب و ورود", Some("user"), BtnStyle::Ghost, &pal, &self.icons, "prof_account") {
                self.go_screen(Screen::Account);
            }
            y += 44.0;
        }

        // Recent activity: recent play sessions.
        ftb(&p, pos2(right, y), Align2::RIGHT_TOP, "فعالیت اخیر", 17.0, pal.title);
        y += 28.0;
        let mut recs: Vec<library::PlayRecord> = self.playtime.clone();
        recs.sort_by(|a, b| b.last_played.cmp(&a.last_played));
        recs.retain(|r| r.last_played > 0);
        if recs.is_empty() {
            ft(&p, pos2(right, y), Align2::RIGHT_TOP, "هنوز بازی‌ای اجرا نشده.", 12.0, pal.muted);
            y += 24.0;
        }
        for rec in recs.iter().take(8) {
            let row = Rect::from_min_size(pos2(left, y), vec2(width, 38.0));
            if row.bottom() > clip.top() && row.top() < clip.bottom() {
                p.rect_filled(row, 0.0, pal.surface);
                ft(&p, pos2(right - 12.0, row.top() + 9.0), Align2::RIGHT_TOP, &format!("{} را بازی کرد", rec.title), 12.5, pal.text);
                let when = rel_day(rec.last_played);
                ft(&p, pos2(left + 12.0, row.top() + 10.0), Align2::LEFT_TOP, &format!("{} · {}", when, library::format_playtime(rec.seconds)), 11.0, pal.muted);
            }
            y += 44.0;
        }
        // v1.0.23: clean achievement stats — only real achievements, grouped per game,
        // and nothing for guests (no raw App/field dump on the profile).
        if user.is_some() {
            let mut unlocked_rows: Vec<AchRow> = self
                .ach_rows
                .iter()
                .filter(|r| r.unlocked && !crate::achievements::is_meta_name(&r.api_name))
                .cloned()
                .collect();
            unlocked_rows.sort_by(|a, b| b.unlocked_at.cmp(&a.unlocked_at));
            let mut groups: Vec<(String, usize)> = Vec::new();
            for row in &unlocked_rows {
                let title = if row.game_title.trim().is_empty() {
                    format!("App {}", row.appid)
                } else {
                    row.game_title.trim().to_string()
                };
                if let Some(g) = groups.iter_mut().find(|(t, _)| *t == title) {
                    g.1 += 1;
                } else {
                    groups.push((title, 1));
                }
            }
            groups.sort_by(|a, b| b.1.cmp(&a.1));
            if !groups.is_empty() {
                y += 6.0;
                ftb(&p, pos2(right, y), Align2::RIGHT_TOP, "اچیومنت‌های باز شده", 15.0, pal.title);
                y += 28.0;
                for (title, count) in groups.iter().take(10) {
                    let row = Rect::from_min_size(pos2(left, y), vec2(width, 40.0));
                    if row.bottom() > clip.top() && row.top() < clip.bottom() {
                        p.rect_filled(row, 0.0, pal.surface);
                        ft(
                            &p,
                            pos2(left + 12.0, row.top() + 12.0),
                            Align2::LEFT_TOP,
                            &format!("{} اچیومنت باز شده", count),
                            11.5,
                            pal.accent,
                        );
                        ellipsis_line_bold(
                            &p,
                            Rect::from_min_size(pos2(row.left() + 190.0, row.top() + 10.0), vec2((width - 202.0).max(80.0), 20.0)),
                            title,
                            13.0,
                            pal.title,
                            Align2::RIGHT_TOP,
                        );
                    }
                    y += 46.0;
                }
            }
        }
        self.content_height = (y + self.scroll - content.top() + crate::PAD).max(0.0);
    }

    // --- Community page ----------------------------------------------------------------

    pub fn draw_community(&mut self, ui: &mut egui::Ui, content: Rect) {
        let pal = self.pal.clone();
        let p = ui.painter().with_clip_rect(content);
        let clip = content;
        let left = content.left() + crate::PAD;
        let right = content.right() - crate::PAD;
        let base = self.cfg.base_url.clone();
        let mut y = content.top() + crate::PAD - self.scroll;

        ftb(&p, pos2(right, y), Align2::RIGHT_TOP, "انجمن ریترو", 24.0, pal.title);
        y += 36.0;
        ft(&p, pos2(right, y), Align2::RIGHT_TOP, "کانال‌ها، ربات فارسی‌ساز‌یاب و بازی‌های محبوب بین کاربران", 12.5, pal.muted);
        y += 28.0;
        let mut bx = right;
        let links: [(&str, &str); 4] = [
            ("کانال تلگرام", "https://t.me/Ritro_peak"),
            ("ربات فارسی‌ساز", "https://t.me/Ritro_peak_bot"),
            ("کانال بله", "https://ble.ir/Ritro"),
            ("سایت ریتروهاب", "https://ritrohub.ir"),
        ];
        for (label, url) in links {
            let w = 150.0;
            let r = Rect::from_min_size(pos2(bx - w, y), vec2(w, 34.0));
            bx -= w + 8.0;
            if button(ui, &p, clip, r, label, Some("external"), BtnStyle::Ghost, &pal, &self.icons, ("comm_link", label)) {
                open_url(url);
            }
        }
        y += 52.0;

        let picks: Vec<api::Card> = self
            .feed
            .as_ref()
            .map(|f| f.top_picks.clone())
            .unwrap_or_default();
        if !picks.is_empty() {
            ftb(&p, pos2(right, y), Align2::RIGHT_TOP, "محبوب بین کاربران ریترو", 17.0, pal.title);
            y += 28.0;
            let mut cx = right;
            let cw = 132.0;
            let ch = 198.0;
            let mut open: Option<i64> = None;
            for (i, card) in picks.iter().take(10).enumerate() {
                if cx - cw < left {
                    break;
                }
                let r = Rect::from_min_size(pos2(cx - cw, y), vec2(cw, ch));
                cx -= cw + 10.0;
                if r.bottom() < clip.top() || r.top() > clip.bottom() {
                    continue;
                }
                let url = if card.steam_appid > 0 {
                    steam_capsule(card.steam_appid)
                } else if let Some(appid) = appid_from_cover(&card.cover) {
                    steam_capsule(appid)
                } else {
                    api::abs_url(&base, &card.cover)
                };
                self.covers.want(&url);
                if shelf_card(
                    ui,
                    &p,
                    clip,
                    r,
                    ch - 40.0,
                    &url,
                    &card.title,
                    egui::Id::new(("comm_pick", i, card.id)),
                    &self.covers,
                    &pal,
                ) {
                    open = Some(card.id);
                }
            }
            if let Some(id) = open {
                self.open_detail(id);
            }
            y += ch + 20.0;
        }

        let favs = self.favs.clone();
        if !favs.is_empty() {
            ftb(&p, pos2(right, y), Align2::RIGHT_TOP, "بازی‌های پسندیده شما", 17.0, pal.title);
            y += 28.0;
            let mut cx = right;
            let cw = 132.0;
            let ch = 198.0;
            let mut open: Option<i64> = None;
            for (i, f) in favs.iter().take(10).enumerate() {
                if cx - cw < left {
                    break;
                }
                let r = Rect::from_min_size(pos2(cx - cw, y), vec2(cw, ch));
                cx -= cw + 10.0;
                if r.bottom() < clip.top() || r.top() > clip.bottom() {
                    continue;
                }
                let url = self.fav_cover_url(f);
                self.covers.want(&url);
                if shelf_card(
                    ui,
                    &p,
                    clip,
                    r,
                    ch - 40.0,
                    &url,
                    &f.title,
                    egui::Id::new(("comm_fav", i, f.id)),
                    &self.covers,
                    &pal,
                ) {
                    open = Some(f.id);
                }
            }
            if let Some(id) = open {
                self.open_detail(id);
            }
            y += ch + 16.0;
        }
        let _ = kind_icon;
        self.content_height = (y + self.scroll - content.top() + crate::PAD).max(0.0);
    }
}

fn rel_day(ts: i64) -> String {
    let now = library::now_unix();
    let diff = (now - ts).max(0);
    if diff < 3600 {
        "چند دقیقه پیش".to_string()
    } else if diff < 86400 {
        format!("{} ساعت پیش", diff / 3600)
    } else {
        format!("{} روز پیش", diff / 86400)
    }
}
