//! Friends, chat, invites, private play party and voice room screen (v1.0.21).

use crate::api;
use crate::button;
use crate::ft;
use crate::gamecfg;
use crate::netplay;
use crate::social;
use crate::voice;
use crate::BtnStyle;
use crate::Screen;
use eframe::egui::{self, pos2, vec2, Align2, Color32, Rect, Sense};
use std::path::Path;
use std::sync::mpsc::channel;
use std::time::{Duration, Instant};

pub enum SocialEvent {
    State(Result<social::SocialState, String>),
    Added(Result<(String, String), String>),
    FriendsChanged(Result<String, String>),
    Chat(Result<(i64, Vec<social::ChatMsg>), String>),
    Sent(Result<String, String>),
    InviteSent(Result<(i64, String, String), String>),
    InviteAnswered(Result<serde_json::Value, String>),
    Party(Result<serde_json::Value, String>),
    Left(Result<String, String>),
    Voice(voice::VoiceEvent),
    Avatar(Option<Vec<u8>>),
}

impl crate::App {
    pub fn current_presence(&self) -> (String, String, i64, String) {
        if let Some(run) = self.running.first() {
            let item = self
                .installed
                .iter()
                .find(|i| !i.path.is_empty() && run.path.starts_with(i.path.as_str()));
            let (appid, slug) = match item {
                Some(i) => (i.steam_appid, i.slug.clone()),
                None => (0, String::new()),
            };
            ("playing".to_string(), run.title.clone(), appid, slug)
        } else {
            ("online".to_string(), String::new(), 0, String::new())
        }
    }

    pub fn tick_social(&mut self) {
        if self.user.is_none() || !social::has_auth(&self.api) {
            return;
        }
        // v1.0.24: offline mode — no server polling while there is no internet.
        if self.offline {
            return;
        }
        let now = Instant::now();
        if !self.social_inflight && now >= self.social_poll_at {
            self.social_inflight = true;
            self.social_poll_at = now + Duration::from_secs(4);
            let api_c = self.api.clone();
            let tx = self.tx.clone();
            let ctx = self.ctx.clone();
            std::thread::spawn(move || {
                let res = social::fetch_state(&api_c);
                let _ = tx.send(crate::Msg::Social(SocialEvent::State(res)));
                ctx.request_repaint();
            });
        }
        if now >= self.presence_at {
            self.presence_at = now + Duration::from_secs(20);
            let (status, title, appid, slug) = self.current_presence();
            let api_c = self.api.clone();
            let tx = self.tx.clone();
            let ctx = self.ctx.clone();
            std::thread::spawn(move || {
                if let Err(e) = social::set_presence(&api_c, &status, &title, appid, &slug) {
                    let _ = tx.send(crate::Msg::Social(SocialEvent::FriendsChanged(Err(e))));
                    ctx.request_repaint();
                }
            });
        }
        // v1.0.25: report this machine's virtual LAN IP to the Ritro site (friends/LAN list).
        if self.lan.connected() && now >= self.lan_report_at {
            self.lan_report_at = now + Duration::from_secs(60);
            self.lan_reported = format!("{} {}", self.lan.network_id, self.lan.ip);
            let api_c = self.api.clone();
            let nwid = self.lan.network_id.clone();
            let cidr = self.lan.ip_cidr.clone();
            let bc = self.lan.broadcast.clone();
            std::thread::spawn(move || {
                let _ = social::lan_report(&api_c, &nwid, &cidr, &bc);
            });
        }
        if self.chat_with > 0 && !self.chat_inflight && now >= self.chat_poll_at {
            self.chat_inflight = true;
            self.chat_poll_at = now + Duration::from_secs(2);
            let uid = self.chat_with;
            let after = self.chat_msgs.last().map(|m| m.id).unwrap_or(0);
            let api_c = self.api.clone();
            let tx = self.tx.clone();
            let ctx = self.ctx.clone();
            std::thread::spawn(move || {
                let res = social::chat_history(&api_c, uid, after).map(|m| (uid, m));
                let _ = tx.send(crate::Msg::Social(SocialEvent::Chat(res)));
                ctx.request_repaint();
            });
        }
        if !self.party_code.is_empty() && now >= self.party_poll_at {
            self.party_poll_at = now + Duration::from_secs(4);
            let code = self.party_code.clone();
            let api_c = self.api.clone();
            let tx = self.tx.clone();
            let ctx = self.ctx.clone();
            std::thread::spawn(move || {
                let res = social::party_state(&api_c, &code);
                let _ = tx.send(crate::Msg::Social(SocialEvent::Party(res)));
                ctx.request_repaint();
            });
        }
    }

    pub fn handle_social_event(&mut self, ev: SocialEvent) {
        match ev {
            SocialEvent::State(res) => {
                self.social_inflight = false;
                match res {
                    Ok(state) => {
                        let old_invites: Vec<i64> = self.social.invites.iter().map(|i| i.id).collect();
                        if let Some(newest) = state.invites.iter().find(|i| !old_invites.contains(&i.id)) {
                            if self.social_user_loaded {
                                let who = newest.from.name();
                                self.say(&format!("{} تو را به بازی «{}» دعوت کرد.", who, newest.title));
                            }
                        }
                        let avatar_changed = state.me.avatar != self.avatar_url;
                        self.social = state;
                        self.social_user_loaded = true;
                        self.social_err.clear();
                        if avatar_changed {
                            self.avatar_url = self.social.me.avatar.clone();
                            self.avatar_bytes = None;
                            if !self.avatar_url.is_empty() {
                                let url = api::abs_url(&self.api.base(), &self.avatar_url);
                                let tx = self.tx.clone();
                                let ctx = self.ctx.clone();
                                std::thread::spawn(move || {
                                    let bytes = api::download_http()
                                        .get(&url)
                                        .send()
                                        .ok()
                                        .and_then(|r| if r.status().is_success() { r.bytes().ok() } else { None })
                                        .map(|b| b.to_vec())
                                        .filter(|b| b.len() > 100);
                                    let _ = tx.send(crate::Msg::Social(SocialEvent::Avatar(bytes)));
                                    ctx.request_repaint();
                                });
                            }
                        }
                    }
                    Err(e) => {
                        self.social_err = e;
                    }
                }
            }
            SocialEvent::Added(res) => match res {
                Ok((status, name)) => {
                    self.social_add_code.clear();
                    if status == "accepted" {
                        self.social_add_msg = format!("با {} دوست شدی.", name);
                    } else {
                        self.social_add_msg = format!("درخواست دوستی برای {} فرستاده شد.", name);
                    }
                    self.social_poll_at = Instant::now();
                }
                Err(e) => self.social_add_msg = format!("خطا: {}", e),
            },
            SocialEvent::FriendsChanged(res) => {
                if let Err(e) = res {
                    if !e.trim().is_empty() {
                        self.say(&format!("دوستان: {}", e));
                    }
                } else {
                    self.social_poll_at = Instant::now();
                }
            }
            SocialEvent::Chat(res) => {
                self.chat_inflight = false;
                match res {
                    Ok((uid, msgs)) => {
                        if uid == self.chat_with {
                            for m in msgs {
                                if !self.chat_msgs.iter().any(|x| x.id == m.id) {
                                    self.chat_msgs.push(m);
                                }
                            }
                            if self.chat_msgs.len() > 200 {
                                let drop_n = self.chat_msgs.len() - 200;
                                self.chat_msgs.drain(0..drop_n);
                            }
                        }
                    }
                    Err(e) => {
                        if self.screen == Screen::Friends && !e.trim().is_empty() {
                            self.social_err = e;
                        }
                    }
                }
            }
            SocialEvent::Sent(res) => match res {
                Ok(_) => {
                    self.chat_input.clear();
                    self.chat_poll_at = Instant::now();
                }
                Err(e) => self.say(&format!("پیام فرستاده نشد: {}", e)),
            },
            SocialEvent::InviteSent(res) => match res {
                Ok((_id, code, _note)) => {
                    self.party_code = code.clone();
                    self.party_poll_at = Instant::now();
                    self.say(&format!("دعوت فرستاده شد؛ کد اتاق {}", code));
                }
                Err(e) => self.say(&format!("دعوت فرستاده نشد: {}", e)),
            },
            SocialEvent::InviteAnswered(res) => match res {
                Ok(v) => {
                    let status = api::vs(&v, "status");
                    if status == "accepted" {
                        let code = api::vs(&v, "room_code");
                        let nwid = api::vs(&v, "network_id");
                        let host_ip = api::vs(&v, "host_zt_ip");
                        self.party_code = code.clone();
                        self.party_title = api::vs(&v, "title");
                        self.party_poll_at = Instant::now();
                        // v1.0.25: the invite carries the host's ZeroTier network — join it
                        // automatically, no manual network id or IP entry.
                        if netplay::valid_network_id(&nwid) {
                            self.lan_target = nwid.to_lowercase();
                            self.connect_lan_to(nwid.to_lowercase());
                        }
                        if netplay::valid_ipv4(&host_ip) {
                            self.set_lan_peers(vec![host_ip.clone()]);
                        }
                        self.voice_room_input = code.clone();
                        self.say(&format!("دعوت قبول شد؛ به اتاق {} و شبکه مجازی وصل می‌شوی.", code));
                        self.go_screen(Screen::Friends);
                        // v1.0.24: join the virtual LAN and start the game in Goldberg LAN mode.
                        let inv_title = self.party_title.clone();
                        self.on_invite_accepted(&inv_title, 0, 0);
                        // v1.0.25: voice room on the party code, relayed by Ritro.
                        if !code.is_empty() {
                            self.start_voice(code.clone());
                        }
                    }
                    self.social_poll_at = Instant::now();
                }
                Err(e) => self.say(&format!("پاسخ به دعوت ممکن نشد: {}", e)),
            },
            SocialEvent::Party(res) => match res {
                Ok(v) => {
                    let members = social::party_members(&v);
                    let title = social::party_title(&v);
                    if !title.is_empty() {
                        self.party_title = title;
                    }
                    // v1.0.25: follow the party host's ZeroTier network and feed
                    // every member's reported ZeroTier IP into Goldberg's config.
                    let pnet = social::party_network(&v);
                    if netplay::valid_network_id(&pnet) {
                        let pnet = pnet.to_lowercase();
                        if pnet != self.lan_target {
                            self.lan_target = pnet.clone();
                            if !self.lan_busy {
                                self.connect_lan_to(pnet);
                            }
                        }
                    }
                    if self.voice_room_input.is_empty() && !self.party_code.is_empty() {
                        self.voice_room_input = self.party_code.clone();
                    }
                    let peers: Vec<String> = members
                        .iter()
                        .map(|m| m.zt_ip.clone())
                        .filter(|s| !s.trim().is_empty())
                        .collect();
                    self.set_lan_peers(peers);
                    self.party_members = members;
                }
                Err(e) => {
                    if e.contains("پیدا نشد") {
                        self.party_code.clear();
                        self.party_members.clear();
                    }
                }
            },
            SocialEvent::Left(res) => match res {
                Ok(_) => {
                    self.party_code.clear();
                    self.party_members.clear();
                    self.party_title.clear();
                }
                Err(e) => self.say(&format!("خروج از اتاق ممکن نشد: {}", e)),
            },
            SocialEvent::Voice(ev) => match ev {
                voice::VoiceEvent::Status(s) => {
                    self.voice_status = s.clone();
                    if s.contains("خارج") || s.contains("بسته") {
                        self.voice_on = false;
                        self.voice_handle = None;
                    }
                }
                voice::VoiceEvent::Error(e) => {
                    self.voice_status = e.clone();
                    self.voice_on = false;
                    self.voice_handle = None;
                    self.say(&format!("تماس صوتی: {}", e));
                }
                voice::VoiceEvent::PeerCount(n) => {
                    self.voice_status = if n == 0 {
                        "در اتاق صوتی (فقط خودت)".to_string()
                    } else {
                        format!("در اتاق صوتی با {} نفر دیگر", n)
                    };
                }
            },
            SocialEvent::Avatar(bytes) => {
                self.avatar_bytes = bytes;
            }
        }
    }

    pub fn add_friend_code(&mut self) {
        let code = self.social_add_code.trim().to_string();
        if code.is_empty() {
            self.social_add_msg = "کد دوستی یا نام کاربری را بنویس.".to_string();
            return;
        }
        self.social_add_msg = "در حال فرستادن درخواست...".to_string();
        let api_c = self.api.clone();
        let tx = self.tx.clone();
        let ctx = self.ctx.clone();
        std::thread::spawn(move || {
            let res = social::add_friend(&api_c, &code).map(|(st, u)| (st, u.name()));
            let _ = tx.send(crate::Msg::Social(SocialEvent::Added(res)));
            ctx.request_repaint();
        });
    }

    pub fn respond_friend_req(&mut self, user_id: i64, accept: bool) {
        let api_c = self.api.clone();
        let tx = self.tx.clone();
        let ctx = self.ctx.clone();
        std::thread::spawn(move || {
            let res = social::respond_friend(&api_c, user_id, accept)
                .map(|_| "درخواست دوستی پاسخ داده شد.".to_string());
            let _ = tx.send(crate::Msg::Social(SocialEvent::FriendsChanged(res)));
            ctx.request_repaint();
        });
    }

    pub fn remove_friend(&mut self, user_id: i64) {
        let api_c = self.api.clone();
        let tx = self.tx.clone();
        let ctx = self.ctx.clone();
        std::thread::spawn(move || {
            let res = social::remove_friend(&api_c, user_id).map(|_| String::new());
            let _ = tx.send(crate::Msg::Social(SocialEvent::FriendsChanged(res)));
            ctx.request_repaint();
        });
    }

    pub fn open_chat(&mut self, user_id: i64) {
        if self.chat_with != user_id {
            self.chat_with = user_id;
            self.chat_msgs.clear();
            self.chat_poll_at = Instant::now();
            self.chat_inflight = false;
        }
    }

    pub fn send_chat(&mut self) {
        let text = self.chat_input.trim().to_string();
        if text.is_empty() || self.chat_with <= 0 {
            return;
        }
        let uid = self.chat_with;
        let api_c = self.api.clone();
        let tx = self.tx.clone();
        let ctx = self.ctx.clone();
        self.chat_input.clear();
        std::thread::spawn(move || {
            let res = social::chat_send(&api_c, uid, &text).map(|_| String::new());
            let _ = tx.send(crate::Msg::Social(SocialEvent::Sent(res)));
            ctx.request_repaint();
        });
    }

    pub fn invite_friend(&mut self, f: &social::SocialUser) {
        let (title, appid, listing_id) = if let Some(run) = self.running.first() {
            let item = self
                .installed
                .iter()
                .find(|i| !i.path.is_empty() && run.path.starts_with(i.path.as_str()));
            (
                run.title.clone(),
                item.map(|i| i.steam_appid).unwrap_or(0),
                item.map(|i| i.id).unwrap_or(0),
            )
        } else {
            (String::new(), 0, 0)
        };
        if title.is_empty() {
            self.say("برای دعوت به بازی اول یک بازی را اجرا کن.");
            return;
        }
        // v1.0.24: virtual LAN — connect first and write Goldberg LAN settings for
        // the running game so the invited friend can join over ZeroTier.
        self.ensure_lan_for_invite();
        let api_c = self.api.clone();
        let tx = self.tx.clone();
        let ctx = self.ctx.clone();
        let to = f.user_id;
        let name = f.name();
        let t = title.clone();
        std::thread::spawn(move || {
            let res = social::send_invite(&api_c, to, &t, appid, listing_id)
                .map(|(id, code)| (id, code, name));
            let _ = tx.send(crate::Msg::Social(SocialEvent::InviteSent(res)));
            ctx.request_repaint();
        });
    }

    pub fn answer_invite(&mut self, invite_id: i64, accept: bool) {
        let api_c = self.api.clone();
        let tx = self.tx.clone();
        let ctx = self.ctx.clone();
        std::thread::spawn(move || {
            let res = social::respond_invite(&api_c, invite_id, accept);
            let _ = tx.send(crate::Msg::Social(SocialEvent::InviteAnswered(res)));
            ctx.request_repaint();
        });
    }

    pub fn join_party_code(&mut self, code: String) {
        let code = code.trim().to_uppercase();
        if code.is_empty() {
            return;
        }
        let api_c = self.api.clone();
        let tx = self.tx.clone();
        let ctx = self.ctx.clone();
        let c2 = code.clone();
        std::thread::spawn(move || {
            let res = social::party_join(&api_c, &c2);
            let _ = tx.send(crate::Msg::Social(SocialEvent::Party(res)));
            ctx.request_repaint();
        });
        self.party_code = code;
        self.party_poll_at = Instant::now();
    }

    pub fn leave_party(&mut self) {
        let code = self.party_code.clone();
        if code.is_empty() {
            return;
        }
        let api_c = self.api.clone();
        let tx = self.tx.clone();
        let ctx = self.ctx.clone();
        std::thread::spawn(move || {
            let res = social::party_leave(&api_c, &code).map(|_| String::new());
            let _ = tx.send(crate::Msg::Social(SocialEvent::Left(res)));
            ctx.request_repaint();
        });
    }

    pub fn dm_voice_room(&self, friend_id: i64) -> String {
        let me = self.user.as_ref().map(|u| u.id).unwrap_or(0);
        let (a, b) = if me <= friend_id { (me, friend_id) } else { (friend_id, me) };
        format!("DM{}_{}", a, b)
    }

    pub fn start_voice(&mut self, room: String) {
        let room = room.trim().to_uppercase();
        if room.is_empty() {
            self.say("کد اتاق صوتی را بنویس.");
            return;
        }
        self.stop_voice();
        let url = social::voice_ws_url(&self.api, &room);
        let (vtx, vrx) = channel::<voice::VoiceEvent>();
        let tx = self.tx.clone();
        let ctx = self.ctx.clone();
        std::thread::spawn(move || {
            while let Ok(ev) = vrx.recv() {
                let _ = tx.send(crate::Msg::Social(SocialEvent::Voice(ev)));
                ctx.request_repaint();
            }
        });
        let handle = voice::start(url, vtx);
        self.voice_handle = Some(handle);
        self.voice_on = true;
        self.voice_room = room;
        self.voice_status = "در حال اتصال به اتاق صوتی...".to_string();
    }

    pub fn stop_voice(&mut self) {
        if let Some(h) = self.voice_handle.take() {
            h.stop();
        }
        self.voice_on = false;
    }

    /// Write the signed-in Ritro profile into Goldberg's steam_settings for one game folder.
    pub fn apply_identity_to(&mut self, dir: &Path) -> String {
        let u = match &self.user {
            Some(u) => u.clone(),
            None => return "اول وارد حساب ریترو شو.".to_string(),
        };
        let name = if u.display_name.trim().is_empty() { u.username.clone() } else { u.display_name.clone() };
        let public_id = if !self.social.me.public_id.is_empty() {
            self.social.me.public_id.clone()
        } else if !self.social.friend_code.is_empty() {
            self.social.friend_code.clone()
        } else {
            format!("{}", u.id)
        };
        let steam_id = format!("{}", 76561197960265728u64 + (u.id.max(0) as u64));
        match gamecfg::apply_goldberg_identity(dir, &name, &public_id, &steam_id, self.avatar_bytes.as_deref()) {
            Ok(m) => m,
            Err(e) => format!("خطا: {}", e),
        }
    }

    pub fn draw_friends(&mut self, ui: &mut egui::Ui, content: Rect) {
        let pal = self.pal.clone();
        let p = ui.painter().with_clip_rect(content);
        let right = content.right() - crate::PAD - 12.0;
        let left = content.left() + crate::PAD + 12.0;
        let top = content.top() + crate::PAD;

        ft(&p, pos2(right, top), Align2::RIGHT_TOP, "دوستان و چت", 20.0, pal.title);

        if self.user.is_none() {
            ft(&p, pos2(right, top + 48.0), Align2::RIGHT_TOP, "برای دوستان و چت اول وارد حساب ریترو شو.", 14.0, pal.text);
            let b = Rect::from_min_size(pos2(right - 190.0, top + 82.0), vec2(190.0, 36.0));
            if button(ui, &p, content, b, "رفتن به حساب", Some("user"), BtnStyle::Primary, &pal, &self.icons, "fr_login") {
                self.go_screen(Screen::Account);
            }
            return;
        }

        let mut y = top + 40.0;
        let bar = Rect::from_min_size(pos2(left, y), vec2(right - left, 132.0));
        p.rect_filled(bar, 0.0, pal.surface);
        let mut bx = right - 12.0;
        if self.voice_on {
            let st = if self.voice_status.is_empty() { "در تماس صوتی".to_string() } else { self.voice_status.clone() };
            ft(&p, pos2(bx, y + 12.0), Align2::RIGHT_TOP, &format!("اتاق صوتی {} · {}", self.voice_room, st), 12.5, pal.accent);
            bx -= 330.0;
            let b = Rect::from_min_size(pos2(bx - 110.0, y + 8.0), vec2(110.0, 30.0));
            if button(ui, &p, bar, b, "قطع تماس", Some("x"), BtnStyle::Danger, &pal, &self.icons, "fr_voice_off") {
                self.stop_voice();
                self.voice_status = String::new();
            }
        } else {
            let label = if self.voice_status.is_empty() { "اتاق صوتی".to_string() } else { self.voice_status.clone() };
            ft(&p, pos2(bx, y + 12.0), Align2::RIGHT_TOP, &label, 12.5, pal.muted);
            bx -= 200.0;
            let b = Rect::from_min_size(pos2(bx - 110.0, y + 8.0), vec2(110.0, 30.0));
            if button(ui, &p, bar, b, "ورود به صدا", Some("play"), BtnStyle::Ghost, &pal, &self.icons, "fr_voice_on") {
                let room = self.voice_room_input.clone();
                self.start_voice(room);
            }
            bx -= 120.0;
            let inp = Rect::from_min_size(pos2(bx - 190.0, y + 8.0), vec2(190.0, 30.0));
            ui.put(
                inp,
                egui::TextEdit::singleline(&mut self.voice_room_input).desired_width(190.0).hint_text(crate::shaping::fa("کد اتاق صوتی")),
            );
        }

        let py = y + 46.0;
        if !self.party_code.is_empty() {
            let names: Vec<String> = self.party_members.iter().map(|m| m.name()).collect();
            let ttl = if self.party_title.is_empty() { "بازی خصوصی".to_string() } else { self.party_title.clone() };
            let line = format!(
                "اتاق بازی {} — {} ({})",
                self.party_code,
                ttl,
                if names.is_empty() { "بدون بازیکن".to_string() } else { names.join("، ") }
            );
            crate::ellipsis_line(&p, Rect::from_min_size(pos2(left + 124.0, py), vec2((right - left) - 136.0, 20.0)), &line, 12.5, pal.text, Align2::RIGHT_TOP);
            let b = Rect::from_min_size(pos2(left + 12.0, py - 4.0), vec2(104.0, 28.0));
            if button(ui, &p, bar, b, "خروج از اتاق", Some("logout"), BtnStyle::Ghost, &pal, &self.icons, "fr_party_leave") {
                self.leave_party();
                self.stop_voice();
            }
        } else {
            let inp = Rect::from_min_size(pos2(right - 12.0 - 190.0, py - 4.0), vec2(190.0, 28.0));
            ui.put(
                inp,
                egui::TextEdit::singleline(&mut self.party_join_input).desired_width(190.0).hint_text(crate::shaping::fa("کد اتاق بازی دوستت")),
            );
            let b = Rect::from_min_size(pos2(inp.left() - 8.0 - 118.0, py - 4.0), vec2(118.0, 28.0));
            if button(ui, &p, bar, b, "ورود به اتاق", Some("link"), BtnStyle::Ghost, &pal, &self.icons, "fr_party_joinbtn") {
                let code = self.party_join_input.clone();
                self.party_join_input.clear();
                self.join_party_code(code);
            }
        }
        // v1.0.24: virtual LAN (ZeroTier) status + controls for private multiplayer.
        {
            let lr = Rect::from_min_size(pos2(left + 12.0, y + 78.0), vec2((right - left) - 24.0, 44.0));
            p.rect_filled(lr, 0.0, pal.surface2);
            let connected = self.lan.connected();
            let (dot, mut st_line) = if self.lan_busy {
                (pal.accent, "شبکه مجازی: در حال اتصال...".to_string())
            } else if connected {
                (
                    Color32::from_rgb(120, 200, 130),
                    if self.lan_peers.is_empty() {
                        format!("شبکه مجازی متصل است · IP {} · {} همتاسه", self.lan.ip, self.lan.peers)
                    } else {
                        format!("شبکه مجازی متصل است · IP {} · {} آی‌پی هم‌بازی", self.lan.ip, self.lan_peers.len())
                    },
                )
            } else if !self.lan_err.is_empty() {
                (Color32::from_rgb(220, 170, 90), format!("شبکه مجازی: {}", self.lan_err))
            } else if self.lan.message.is_empty() {
                (pal.faint, "شبکه مجازی: بررسی نشده".to_string())
            } else {
                (Color32::from_rgb(220, 170, 90), format!("شبکه مجازی: {}", self.lan.message))
            };
            if self.lan_err.is_empty() && !self.lan_busy && connected && !self.lan_note.is_empty() {
                st_line = self.lan_note.clone();
            }
            p.circle_filled(pos2(lr.right() - 12.0, lr.center().y), 4.5, dot);
            crate::ellipsis_line(
                &p,
                Rect::from_min_size(pos2(lr.left() + 240.0, lr.top() + 13.0), vec2((lr.width() - 264.0).max(60.0), 18.0)),
                &st_line,
                12.0,
                if connected { pal.accent } else { pal.text },
                Align2::RIGHT_TOP,
            );
            let b_conn = Rect::from_min_size(pos2(lr.left() + 10.0, lr.top() + 8.0), vec2(110.0, 28.0));
            if connected {
                if button(ui, &p, content, b_conn, "قطع شبکه", Some("logout"), BtnStyle::Ghost, &pal, &self.icons, "lan_leave") {
                    self.leave_lan();
                }
            } else if button(
                ui,
                &p,
                content,
                b_conn,
                if self.lan_busy { "در حال اتصال" } else { "اتصال شبکه" },
                Some("link"),
                BtnStyle::Primary,
                &pal,
                &self.icons,
                "lan_connect",
            ) {
                if !self.lan_busy {
                    self.connect_lan();
                }
            }
            let b_room = Rect::from_min_size(pos2(b_conn.right() + 8.0, lr.top() + 8.0), vec2(118.0, 28.0));
            if button(ui, &p, content, b_room, "بازی با دوستان", Some("gamepad"), BtnStyle::Ghost, &pal, &self.icons, "lan_play") {
                match self.most_recent_installed() {
                    Some(it) => self.play_with_friends(&it),
                    None => self.say("اول یک بازی نصب کن."),
                }
            }
        }
        y += 146.0;

        let col_w = 360.0f32.min((right - left) * 0.42);
        let col_left = right - col_w;
        let mut ry = y;
        let fc = if self.social.friend_code.is_empty() { "—".to_string() } else { self.social.friend_code.clone() };
        ft(&p, pos2(right, ry), Align2::RIGHT_TOP, &format!("کد دوستی تو: {}", fc), 13.0, pal.title);
        let copy_rect = Rect::from_min_size(pos2(col_left, ry - 4.0), vec2(64.0, 26.0));
        if button(ui, &p, content, copy_rect, "کپی", Some("copy"), BtnStyle::Ghost, &pal, &self.icons, "fr_copy_code") {
            ui.ctx().copy_text(self.social.friend_code.clone());
            self.say("کد دوستی کپی شد.");
        }
        ry += 32.0;
        let add_inp = Rect::from_min_size(pos2(right - 220.0, ry), vec2(220.0, 32.0));
        ui.put(
            add_inp,
            egui::TextEdit::singleline(&mut self.social_add_code).desired_width(220.0).hint_text(crate::shaping::fa("کد دوستی یا نام کاربری")),
        );
        let add_btn = Rect::from_min_size(pos2(add_inp.left() - 8.0 - 110.0, ry), vec2(110.0, 32.0));
        if button(ui, &p, content, add_btn, "افزودن دوست", Some("plus"), BtnStyle::Primary, &pal, &self.icons, "fr_add") {
            self.add_friend_code();
        }
        ry += 38.0;
        if !self.social_add_msg.is_empty() {
            ft(&p, pos2(right, ry), Align2::RIGHT_TOP, &self.social_add_msg, 11.5, pal.muted);
            ry += 22.0;
        }
        if !self.social_err.is_empty() {
            let err = self.social_err.chars().take(90).collect::<String>();
            ft(&p, pos2(right, ry), Align2::RIGHT_TOP, &err, 11.5, Color32::from_rgb(255, 140, 140));
            ry += 22.0;
        }

        if !self.social.incoming.is_empty() {
            ft(&p, pos2(right, ry), Align2::RIGHT_TOP, "درخواست‌های دوستی", 13.0, pal.title);
            ry += 24.0;
            let items: Vec<social::SocialUser> = self.social.incoming.clone();
            for (i, u) in items.iter().enumerate() {
                let row = Rect::from_min_size(pos2(col_left + 12.0, ry), vec2(col_w - 24.0, 34.0));
                p.rect_filled(row, 0.0, pal.surface);
                ft(&p, pos2(row.right() - 8.0, row.center().y), Align2::RIGHT_CENTER, &format!("{} (@{})", u.name(), u.username), 12.5, pal.text);
                let b_no = Rect::from_min_size(pos2(row.left() + 6.0, ry + 3.0), vec2(52.0, 28.0));
                if button(ui, &p, content, b_no, "رد", None, BtnStyle::Danger, &pal, &self.icons, ("fr_req_no", i)) {
                    self.respond_friend_req(u.user_id, false);
                }
                let b_ok = Rect::from_min_size(pos2(b_no.right() + 6.0, ry + 3.0), vec2(64.0, 28.0));
                if button(ui, &p, content, b_ok, "قبول", Some("check"), BtnStyle::Primary, &pal, &self.icons, ("fr_req_ok", i)) {
                    self.respond_friend_req(u.user_id, true);
                }
                ry += 40.0;
            }
        }

        if !self.social.invites.is_empty() {
            ft(&p, pos2(right, ry), Align2::RIGHT_TOP, "دعوت‌های بازی", 13.0, pal.title);
            ry += 24.0;
            let invs: Vec<social::InviteItem> = self.social.invites.clone();
            for (i, inv) in invs.iter().enumerate() {
                let row = Rect::from_min_size(pos2(col_left + 12.0, ry), vec2(col_w - 24.0, 48.0));
                p.rect_filled(row, 0.0, pal.surface2);
                let ttl = if inv.title.is_empty() { "بازی" } else { inv.title.as_str() };
                let line = format!("{}: بیا «{}» بازی کنیم", inv.from.name(), ttl);
                crate::ellipsis_line(&p, Rect::from_min_size(pos2(row.left() + 124.0, ry + 6.0), vec2(col_w - 144.0, 18.0)), &line, 12.0, pal.text, Align2::RIGHT_TOP);
                ft(&p, pos2(row.right() - 8.0, ry + 28.0), Align2::RIGHT_TOP, &format!("اتاق {}", inv.room_code), 11.0, pal.muted);
                let b_no = Rect::from_min_size(pos2(row.left() + 6.0, ry + 10.0), vec2(52.0, 28.0));
                if button(ui, &p, content, b_no, "رد", None, BtnStyle::Danger, &pal, &self.icons, ("fr_inv_no", i)) {
                    self.answer_invite(inv.id, false);
                }
                let b_ok = Rect::from_min_size(pos2(b_no.right() + 6.0, ry + 10.0), vec2(64.0, 28.0));
                if button(ui, &p, content, b_ok, "قبول", Some("check"), BtnStyle::Primary, &pal, &self.icons, ("fr_inv_ok", i)) {
                    self.answer_invite(inv.id, true);
                }
                ry += 54.0;
            }
        }

        ft(&p, pos2(right, ry), Align2::RIGHT_TOP, &format!("لیست دوستان ({})", self.social.friends.len()), 13.0, pal.title);
        ry += 24.0;
        let list_bottom = content.bottom() - crate::PAD;
        if self.social.friends.is_empty() {
            ft(&p, pos2(right, ry), Align2::RIGHT_TOP, "هنوز دوستی نداری. کد دوستی‌ات را برای دوستت بفرست.", 12.0, pal.muted);
            ry += 22.0;
        }
        let friends: Vec<social::SocialUser> = self.social.friends.clone();
        for (i, f) in friends.iter().enumerate() {
            if ry + 56.0 > list_bottom {
                break;
            }
            let row = Rect::from_min_size(pos2(col_left + 12.0, ry), vec2(col_w - 24.0, 52.0));
            let selected = self.chat_with == f.user_id;
            p.rect_filled(row, 0.0, if selected { pal.hover } else { pal.surface });
            let dot_color = if f.playing() {
                Color32::from_rgb(120, 200, 130)
            } else if f.status == "online" {
                pal.accent
            } else {
                pal.faint
            };
            p.circle_filled(pos2(row.right() - 14.0, ry + 16.0), 4.5, dot_color);
            ft(&p, pos2(row.right() - 26.0, ry + 7.0), Align2::RIGHT_TOP, &f.name(), 13.0, pal.title);
            let unread = *self.social.unread.get(&f.user_id).unwrap_or(&0);
            let st_line = if unread > 0 {
                format!("{} ({})", f.status_label(), unread)
            } else {
                f.status_label()
            };
            crate::ellipsis_line(&p, Rect::from_min_size(pos2(row.left() + 152.0, ry + 28.0), vec2(col_w - 24.0 - 168.0, 18.0)), &st_line, 11.0, if f.playing() { pal.accent } else { pal.muted }, Align2::RIGHT_TOP);
            let row_resp = ui.interact(row, egui::Id::new(("fr_row", i)), Sense::click());
            if row_resp.clicked() {
                self.open_chat(f.user_id);
            }
            let b_rm = Rect::from_min_size(pos2(row.left() + 6.0, ry + 12.0), vec2(42.0, 28.0));
            if button(ui, &p, content, b_rm, "حذف", Some("trash"), BtnStyle::Ghost, &pal, &self.icons, ("fr_rm", i)) {
                self.remove_friend(f.user_id);
            }
            let b_inv = Rect::from_min_size(pos2(b_rm.right() + 4.0, ry + 12.0), vec2(82.0, 28.0));
            if button(ui, &p, content, b_inv, "دعوت به بازی", Some("gamepad"), BtnStyle::Ghost, &pal, &self.icons, ("fr_inv", i)) {
                self.invite_friend(f);
            }
            let b_v = Rect::from_min_size(pos2(b_inv.right() + 4.0, ry + 12.0), vec2(62.0, 28.0));
            let dm = self.dm_voice_room(f.user_id);
            let in_call = self.voice_on && self.voice_room == dm;
            if button(ui, &p, content, b_v, if in_call { "قطع صدا" } else { "تماس صوتی" }, Some("play"), if in_call { BtnStyle::Danger } else { BtnStyle::Ghost }, &pal, &self.icons, ("fr_voice", i)) {
                if in_call {
                    self.stop_voice();
                } else {
                    self.start_voice(dm);
                }
            }
            ry += 56.0;
        }

        let chat_right = col_left - 16.0;
        if chat_right - left < 220.0 {
            return;
        }
        let friend = self.social.friends.iter().find(|f| f.user_id == self.chat_with).cloned();
        if let Some(f) = friend {
            ft(&p, pos2(chat_right, y), Align2::RIGHT_TOP, &format!("چت با {}", f.name()), 15.0, pal.title);
            let sub = f.status_label();
            ft(&p, pos2(chat_right, y + 24.0), Align2::RIGHT_TOP, &sub, 11.5, if f.playing() { pal.accent } else { pal.muted });
            let msg_top = y + 48.0;
            let input_h = 42.0;
            let msg_bottom = content.bottom() - crate::PAD - input_h - 8.0;
            let area = Rect::from_min_max(pos2(left, msg_top), pos2(chat_right, msg_bottom));
            p.rect_filled(area, 0.0, pal.surface);
            let mut cursor = msg_bottom - 8.0;
            let msgs: Vec<social::ChatMsg> = self.chat_msgs.clone();
            let wrap_w = (area.width() - 24.0).max(60.0);
            for m in msgs.iter().rev() {
                let who = if m.from_me { "تو".to_string() } else { f.name() };
                let text = format!("{}: {}", who, m.body);
                let col = if m.from_me { pal.accent } else { pal.text };
                let shaped = crate::shaping::fa(&text);
                let galley = p.layout(shaped, crate::font(12.5), col, wrap_w);
                let h = galley.size().y;
                if cursor - h - 8.0 < msg_top {
                    break;
                }
                let gw = galley.size().x.min(wrap_w);
                cursor -= h;
                p.with_clip_rect(area).galley(pos2(area.right() - 12.0 - gw, cursor), galley, col);
                cursor -= 8.0;
            }
            if self.chat_msgs.is_empty() {
                ft(&p, pos2(area.right() - 12.0, area.top() + 12.0), Align2::RIGHT_TOP, "هنوز پیامی نیست؛ اولین پیام را بفرست.", 12.0, pal.muted);
            }
            let inp_rect = Rect::from_min_size(pos2(left, msg_bottom + 8.0), vec2((chat_right - left) - 96.0, 34.0));
            let resp = ui.put(
                inp_rect,
                egui::TextEdit::singleline(&mut self.chat_input).desired_width(inp_rect.width()).hint_text(crate::shaping::fa("پیام بنویس...")),
            );
            let sent_enter = resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
            let send_btn = Rect::from_min_size(pos2(chat_right - 88.0, msg_bottom + 8.0), vec2(88.0, 34.0));
            let clicked_send = button(ui, &p, content, send_btn, "فرستادن", Some("arrow-left"), BtnStyle::Primary, &pal, &self.icons, "fr_send");
            if sent_enter || clicked_send {
                self.send_chat();
                if sent_enter {
                    ui.memory_mut(|m| m.request_focus(resp.id));
                }
            }
        } else {
            ft(&p, pos2(chat_right, y), Align2::RIGHT_TOP, "یک دوست را از لیست انتخاب کن تا چت کنی.", 14.0, pal.text);
            let mut py2 = y + 36.0;
            if !self.social.playing.is_empty() {
                ft(&p, pos2(chat_right, py2), Align2::RIGHT_TOP, "الان در حال بازی", 13.0, pal.title);
                py2 += 24.0;
                for u in self.social.playing.iter().take(10) {
                    let line = format!("{} — {}", u.name(), u.game_title);
                    ft(&p, pos2(chat_right, py2), Align2::RIGHT_TOP, &line, 12.0, pal.muted);
                    py2 += 22.0;
                }
            }
        }
    }
}
