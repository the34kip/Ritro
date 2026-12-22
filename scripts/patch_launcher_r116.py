#!/usr/bin/env python3
"""Release 116 launcher patches, applied after apply_launcher.py overlays the r115 source.

Idempotent: when the r116 markers are already in Launcher/src/main.rs it does nothing and
just verifies. Every replacement must match exactly once, otherwise the step fails loudly
before any build runs.

Adds to Launcher/src/main.rs:
  * mod library;
  * playtime + running-game + library search/sort fields on App (loaded in App::new)
  * the poll loop notices a launched game exiting and adds the session to playtime
  * the update loop keeps repainting while a game is running
  * the library screen: a search box and three sort buttons (last played / name / playtime);
    queue controls above the downloading list (pause all / resume all / clear finished);
    a «اجرا» button and a playtime / «در حال اجرا» badge on installed rows; the search
    filters the installed, favourites and wishlist tabs
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAUNCHER = os.path.join(ROOT, "Launcher")
MAIN = os.path.join(LAUNCHER, "src", "main.rs")


def fail(msg):
    print("PATCH_LAUNCHER_FAIL: " + msg, file=sys.stderr)
    sys.exit(1)


def rep(text, old, new, label):
    count = text.count(old)
    if count != 1:
        fail("%s: expected 1 match, found %d" % (label, count))
    return text.replace(old, new, 1)


def patch(text):
    text = rep(
        text,
        "mod install;\nmod shaping;",
        "mod install;\nmod library;\nmod shaping;",
        "mod library",
    )

    text = rep(
        text,
        "    installed: Vec<store::InstalledItem>,\n    downloads: Vec<Arc<DlEntry>>,",
        "    installed: Vec<store::InstalledItem>,\n    playtime: Vec<library::PlayRecord>,\n    running: Vec<library::RunningGame>,\n    lib_query: String,\n    lib_sort: u8,\n    downloads: Vec<Arc<DlEntry>>,",
        "App fields",
    )

    text = rep(
        text,
        "            installed: store::load_installed(),\n            downloads: Vec::new(),",
        "            installed: store::load_installed(),\n            playtime: library::load_playtime(),\n            running: Vec::new(),\n            lib_query: String::new(),\n            lib_sort: 0,\n            downloads: Vec::new(),",
        "App::new fields",
    )

    text = rep(
        text,
        "        for entry in to_start {\n            self.start_entry(&entry);\n        }\n        self.tick_installs();\n    }",
        """        for entry in to_start {
            self.start_entry(&entry);
        }
        // Release 116: a launched game that exited adds its session to the playtime record.
        let now = library::now_unix();
        let mut finished: Vec<library::RunningGame> = Vec::new();
        let mut keep: Vec<library::RunningGame> = Vec::new();
        for mut run in self.running.drain(..) {
            let done = match run.child.try_wait() {
                Ok(Some(_)) => true,
                Ok(None) => false,
                Err(_) => true,
            };
            if done {
                finished.push(run);
            } else {
                keep.push(run);
            }
        }
        self.running = keep;
        if !finished.is_empty() {
            for run in finished {
                let secs = run.started.elapsed().as_secs();
                library::add_playtime(&mut self.playtime, &run.path, &run.title, secs, now);
            }
            library::save_playtime(&self.playtime);
        }
        self.tick_installs();
    }""",
        "poll playtime",
    )

    text = rep(
        text,
        "        let installing = self.install_jobs.iter().any(|j| j.phase <= 1);\n        if active || installing {",
        "        let installing = self.install_jobs.iter().any(|j| j.phase <= 1);\n        if active || installing || !self.running.is_empty() {",
        "update repaint",
    )

    text = rep(
        text,
        "        y += 50.0;\n\n        match self.lib_tab {\n            LibTab::Downloading => {\n                let entries: Vec<Arc<DlEntry>> = self.downloads.clone();\n                if entries.is_empty() {",
        """        y += 50.0;

        // Release 116: library search and sort, shared by installed, favourites and wishlist.
        if self.lib_tab != LibTab::Downloading {
            let search_w = (width * 0.34).clamp(180.0, 320.0);
            let search_rect = Rect::from_min_size(pos2(right - search_w, y), vec2(search_w, 34.0));
            p.rect_filled(search_rect, 0.0, pal.surface2);
            p.rect_stroke(search_rect, 0.0, Stroke::new(1.0, Color32::from_rgb(0x2a, 0x2a, 0x2a)));
            let edit_rect = Rect::from_min_max(search_rect.min, pos2(search_rect.right() - 30.0, search_rect.bottom()));
            ui.put(
                edit_rect.shrink2(vec2(8.0, 5.0)),
                egui::TextEdit::singleline(&mut self.lib_query)
                    .frame(false)
                    .desired_width((edit_rect.width() - 16.0).max(40.0))
                    .hint_text(fa("جستجو در کتابخانه")),
            );
            if !self.lib_query.is_empty() {
                let clear_rect = Rect::from_center_size(pos2(search_rect.right() - 16.0, search_rect.center().y), vec2(16.0, 16.0));
                let c_resp = ui.interact(clear_rect, egui::Id::new("lib_q_clear"), Sense::click());
                self.icons.draw(&p, "x", clear_rect, if c_resp.hovered() { pal.accent } else { pal.muted });
                if c_resp.clicked() {
                    self.lib_query.clear();
                }
            }
            let mut sx = search_rect.left() - 8.0;
            let sort_labels = ["آخرین اجرا", "نام", "بیشترین بازی"];
            for (i, label) in sort_labels.iter().enumerate() {
                let w = 92.0;
                let rect = Rect::from_min_size(pos2(sx - w, y), vec2(w, 34.0));
                sx -= w + 6.0;
                let active = self.lib_sort == (i as u8 + 1);
                if button(ui, &p, clip, rect, label, None, if active { BtnStyle::Primary } else { BtnStyle::Ghost }, &pal, &self.icons, ("libsort", i)) {
                    self.lib_sort = if active { 0 } else { i as u8 + 1 };
                    self.scroll = 0.0;
                    self.content_height = 0.0;
                }
            }
            y += 44.0;
        }

        match self.lib_tab {
            LibTab::Downloading => {
                let entries: Vec<Arc<DlEntry>> = self.downloads.clone();
                // Release 116: queue controls — pause all, resume all, clear finished.
                let mut active_count = 0usize;
                let mut paused_count = 0usize;
                let mut finished_count = 0usize;
                for entry in &entries {
                    let st = entry.status.lock().map(|g| g.clone()).unwrap_or_default();
                    match st.state {
                        DlState::Running | DlState::Queued => active_count += 1,
                        DlState::Paused | DlState::Failed => paused_count += 1,
                        DlState::Done | DlState::Cancelled => finished_count += 1,
                        _ => {}
                    }
                }
                if !entries.is_empty() {
                    let mut qx = right;
                    if finished_count > 0 {
                        let rect = Rect::from_min_size(pos2(qx - 160.0, y), vec2(160.0, 32.0));
                        if button(ui, &p, clip, rect, "پاک کردن تمام شده ها", Some("trash"), BtnStyle::Ghost, &pal, &self.icons, "queue_clear_done") {
                            self.downloads.retain(|e| {
                                let st = e.status.lock().map(|g| g.state).unwrap_or(DlState::Cancelled);
                                !matches!(st, DlState::Done | DlState::Cancelled)
                            });
                            self.persist_queue();
                            self.say("دانلودهای تمام شده از لیست پاک شد.");
                        }
                        qx -= 166.0;
                    }
                    if paused_count > 0 {
                        let rect = Rect::from_min_size(pos2(qx - 104.0, y), vec2(104.0, 32.0));
                        if button(ui, &p, clip, rect, "ادامه همه", Some("play"), BtnStyle::Primary, &pal, &self.icons, "queue_resume_all") {
                            for entry in &entries {
                                let st = entry.status.lock().map(|g| g.state).unwrap_or(DlState::Cancelled);
                                if matches!(st, DlState::Paused | DlState::Failed) {
                                    entry.flags.paused.store(false, std::sync::atomic::Ordering::SeqCst);
                                    entry.flags.cancelled.store(false, std::sync::atomic::Ordering::SeqCst);
                                    if !entry.flags.active.load(std::sync::atomic::Ordering::SeqCst) {
                                        self.start_entry(entry);
                                    }
                                }
                            }
                            self.persist_queue();
                        }
                        qx -= 110.0;
                    }
                    if active_count > 0 {
                        let rect = Rect::from_min_size(pos2(qx - 104.0, y), vec2(104.0, 32.0));
                        if button(ui, &p, clip, rect, "توقف همه", Some("clock"), BtnStyle::Ghost, &pal, &self.icons, "queue_pause_all") {
                            for entry in &entries {
                                let st = entry.status.lock().map(|g| g.state).unwrap_or(DlState::Cancelled);
                                if matches!(st, DlState::Running | DlState::Queued) {
                                    entry.flags.paused.store(true, std::sync::atomic::Ordering::SeqCst);
                                    if let Ok(mut g) = entry.status.lock() {
                                        if g.state == DlState::Queued {
                                            g.state = DlState::Paused;
                                        }
                                    }
                                }
                            }
                            self.persist_queue();
                        }
                    }
                    ft(&p, pos2(left + 4.0, y + 8.0), Align2::LEFT_TOP, &format!("{} در حال دانلود · {} متوقف", active_count, paused_count), 12.0, pal.muted);
                    y += 42.0;
                }
                if entries.is_empty() {""",
        "library toolbar + queue controls",
    )

    text = rep(
        text,
        "                let items: Vec<store::InstalledItem> = self.installed.clone();",
        """                let filter_q = self.lib_query.trim().to_lowercase();
                let items: Vec<store::InstalledItem> = self
                    .installed
                    .iter()
                    .filter(|it| {
                        filter_q.is_empty()
                            || it.title.to_lowercase().contains(&filter_q)
                            || it.path.to_lowercase().contains(&filter_q)
                    })
                    .cloned()
                    .collect();""",
        "installed filter",
    )

    text = rep(
        text,
        "                let mut remove: Option<String> = None;\n                let mut open: Option<String> = None;\n                let mut restore: Option<String> = None;",
        """                let sort_mode = self.lib_sort;
                if sort_mode != 0 {
                    let play = &self.playtime;
                    groups.sort_by(|a, b| {
                        let a_path = a.2.first().map(|i| i.path.as_str()).unwrap_or("");
                        let b_path = b.2.first().map(|i| i.path.as_str()).unwrap_or("");
                        match sort_mode {
                            1 => library::last_played_for(play, a_path)
                                .cmp(&library::last_played_for(play, b_path))
                                .reverse(),
                            2 => a.1.to_lowercase().cmp(&b.1.to_lowercase()),
                            _ => library::seconds_for(play, a_path)
                                .cmp(&library::seconds_for(play, b_path))
                                .reverse(),
                        }
                    });
                }
                let mut remove: Option<String> = None;
                let mut open: Option<String> = None;
                let mut restore: Option<String> = None;""",
        "installed sort",
    )

    text = rep(
        text,
        """                            ellipsis_line(&p, Rect::from_min_size(pos2(left + 220.0, y + 8.0), vec2(width - 264.0, 22.0)), title, 13.5, pal.title, Align2::RIGHT_TOP);
                            ellipsis_line(&p, Rect::from_min_size(pos2(left + 220.0, y + 34.0), vec2(width - 264.0, 18.0)), &it.path, 11.0, pal.muted, Align2::RIGHT_TOP);
                            let has_bak = !it.backup.is_empty();
                            let open_x = left + if has_bak { 124.0 } else { 94.0 };
                            if button(ui, &p, clip, Rect::from_min_size(pos2(open_x, y + 16.0), vec2(104.0, 32.0)), "باز کردن پوشه", Some("folder"), BtnStyle::Ghost, &pal, &self.icons, ("inst_open", &it.path)) {
                                open = Some(it.path.clone());
                            }
                            if has_bak {
                                if button(ui, &p, clip, Rect::from_min_size(pos2(left + 12.0, y + 16.0), vec2(106.0, 32.0)), "بازگردانی پشتیبان", Some("clock"), BtnStyle::Ghost, &pal, &self.icons, ("inst_restore", &it.path)) {
                                    restore = Some(it.backup.clone());
                                }
                            } else if button(ui, &p, clip, Rect::from_min_size(pos2(left + 12.0, y + 16.0), vec2(76.0, 32.0)), "حذف", Some("trash"), BtnStyle::Ghost, &pal, &self.icons, ("inst_remove", &it.path)) {
                                remove = Some(it.path.clone());
                            }""",
        """                            ellipsis_line(&p, Rect::from_min_size(pos2(left + 320.0, y + 8.0), vec2(width - 364.0, 22.0)), title, 13.5, pal.title, Align2::RIGHT_TOP);
                            ellipsis_line(&p, Rect::from_min_size(pos2(left + 320.0, y + 34.0), vec2((width - 540.0).max(60.0), 18.0)), &it.path, 11.0, pal.muted, Align2::RIGHT_TOP);
                            {
                                let secs = library::seconds_for(&self.playtime, &it.path);
                                let running = self.running.iter().any(|r| r.path == it.path || r.title == it.title);
                                let badge = if running { "در حال اجرا".to_string() } else { library::format_playtime(secs) };
                                if !badge.is_empty() {
                                    ellipsis_line(&p, Rect::from_min_size(pos2(right - 208.0, y + 34.0), vec2(164.0, 18.0)), &badge, 11.0, if running { pal.accent } else { pal.muted }, Align2::RIGHT_TOP);
                                }
                            }
                            let has_bak = !it.backup.is_empty();
                            let mut do_launch = false;
                            if button(ui, &p, clip, Rect::from_min_size(pos2(left + 12.0, y + 16.0), vec2(76.0, 32.0)), "اجرا", Some("play"), BtnStyle::Primary, &pal, &self.icons, ("inst_run", &it.path)) {
                                do_launch = true;
                            }
                            if button(ui, &p, clip, Rect::from_min_size(pos2(left + 94.0, y + 16.0), vec2(104.0, 32.0)), "باز کردن پوشه", Some("folder"), BtnStyle::Ghost, &pal, &self.icons, ("inst_open", &it.path)) {
                                open = Some(it.path.clone());
                            }
                            if has_bak {
                                if button(ui, &p, clip, Rect::from_min_size(pos2(left + 204.0, y + 16.0), vec2(106.0, 32.0)), "بازگردانی پشتیبان", Some("clock"), BtnStyle::Ghost, &pal, &self.icons, ("inst_restore", &it.path)) {
                                    restore = Some(it.backup.clone());
                                }
                            } else if button(ui, &p, clip, Rect::from_min_size(pos2(left + 204.0, y + 16.0), vec2(76.0, 32.0)), "حذف", Some("trash"), BtnStyle::Ghost, &pal, &self.icons, ("inst_remove", &it.path)) {
                                remove = Some(it.path.clone());
                            }
                            if do_launch {
                                self.launch_installed(it);
                            }""",
        "single installed row",
    )

    text = rep(
        text,
        """                            ellipsis_line(&p, Rect::from_min_size(pos2(left + 220.0, y + 34.0), vec2(width - 264.0, 16.0)), &it.path, 10.5, pal.muted, Align2::RIGHT_TOP);
                            let has_bak = !it.backup.is_empty();
                            let open_x = left + if has_bak { 124.0 } else { 94.0 };
                            if button(ui, &p, clip, Rect::from_min_size(pos2(open_x, y + 12.0), vec2(104.0, 32.0)), "باز کردن پوشه", Some("folder"), BtnStyle::Ghost, &pal, &self.icons, ("inst_open", &it.path)) {
                                open = Some(it.path.clone());
                            }
                            if has_bak {
                                if button(ui, &p, clip, Rect::from_min_size(pos2(left + 12.0, y + 12.0), vec2(106.0, 32.0)), "بازگردانی پشتیبان", Some("clock"), BtnStyle::Ghost, &pal, &self.icons, ("inst_restore", &it.path)) {
                                    restore = Some(it.backup.clone());
                                }
                            } else if button(ui, &p, clip, Rect::from_min_size(pos2(left + 12.0, y + 12.0), vec2(76.0, 32.0)), "حذف", Some("trash"), BtnStyle::Ghost, &pal, &self.icons, ("inst_remove", &it.path)) {
                                remove = Some(it.path.clone());
                            }""",
        """                            ellipsis_line(&p, Rect::from_min_size(pos2(left + 320.0, y + 34.0), vec2((width - 540.0).max(60.0), 16.0)), &it.path, 10.5, pal.muted, Align2::RIGHT_TOP);
                            {
                                let secs = library::seconds_for(&self.playtime, &it.path);
                                let running = self.running.iter().any(|r| r.path == it.path || r.title == it.title);
                                let badge = if running { "در حال اجرا".to_string() } else { library::format_playtime(secs) };
                                if !badge.is_empty() {
                                    ellipsis_line(&p, Rect::from_min_size(pos2(right - 208.0, y + 34.0), vec2(164.0, 16.0)), &badge, 11.0, if running { pal.accent } else { pal.muted }, Align2::RIGHT_TOP);
                                }
                            }
                            let has_bak = !it.backup.is_empty();
                            let mut do_launch = false;
                            if button(ui, &p, clip, Rect::from_min_size(pos2(left + 12.0, y + 12.0), vec2(76.0, 32.0)), "اجرا", Some("play"), BtnStyle::Primary, &pal, &self.icons, ("inst_run", &it.path)) {
                                do_launch = true;
                            }
                            if button(ui, &p, clip, Rect::from_min_size(pos2(left + 94.0, y + 12.0), vec2(104.0, 32.0)), "باز کردن پوشه", Some("folder"), BtnStyle::Ghost, &pal, &self.icons, ("inst_open", &it.path)) {
                                open = Some(it.path.clone());
                            }
                            if has_bak {
                                if button(ui, &p, clip, Rect::from_min_size(pos2(left + 204.0, y + 12.0), vec2(106.0, 32.0)), "بازگردانی پشتیبان", Some("clock"), BtnStyle::Ghost, &pal, &self.icons, ("inst_restore", &it.path)) {
                                    restore = Some(it.backup.clone());
                                }
                            } else if button(ui, &p, clip, Rect::from_min_size(pos2(left + 204.0, y + 12.0), vec2(76.0, 32.0)), "حذف", Some("trash"), BtnStyle::Ghost, &pal, &self.icons, ("inst_remove", &it.path)) {
                                remove = Some(it.path.clone());
                            }
                            if do_launch {
                                self.launch_installed(it);
                            }""",
        "version row",
    )

    text = rep(
        text,
        "                let items: Vec<store::FavItem> = self.favs.clone();",
        """                let fav_q = self.lib_query.trim().to_lowercase();
                let mut items: Vec<store::FavItem> = self.favs.clone();
                if !fav_q.is_empty() {
                    items.retain(|f| {
                        f.title.to_lowercase().contains(&fav_q) || f.kind_label.to_lowercase().contains(&fav_q)
                    });
                }
                if self.lib_sort == 2 {
                    items.sort_by(|a, b| a.title.to_lowercase().cmp(&b.title.to_lowercase()));
                }""",
        "favourites filter",
    )

    text = rep(
        text,
        "                let items: Vec<store::WishItem> = self.wishlist.clone();",
        """                let wish_q = self.lib_query.trim().to_lowercase();
                let mut items: Vec<store::WishItem> = self.wishlist.clone();
                if !wish_q.is_empty() {
                    items.retain(|w| {
                        w.title.to_lowercase().contains(&wish_q) || w.kind_label.to_lowercase().contains(&wish_q)
                    });
                }
                if self.lib_sort == 2 {
                    items.sort_by(|a, b| a.title.to_lowercase().cmp(&b.title.to_lowercase()));
                }""",
        "wishlist filter",
    )

    text = rep(
        text,
        "    // --- account screen ----------------------------------------------------------------",
        """    fn launch_installed(&mut self, item: &store::InstalledItem) {
        match library::find_launch_exe(&item.path, &item.file, &item.title) {
            Some(exe) => match library::launch(&exe, &item.title) {
                Ok(run) => {
                    self.running.push(run);
                    self.say(&format!("{} اجرا شد.", item.title));
                }
                Err(e) => self.say(&e),
            },
            None => self.say("فایل اجرایی این بازی پیدا نشد؛ از باز کردن پوشه خودت اجرا کن."),
        }
    }

    // --- account screen ----------------------------------------------------------------""",
        "launch_installed method",
    )

    return text


def verify(text):
    markers = [
        ("mod library;", "mod library"),
        ("library::load_playtime()", "playtime load"),
        ("library::save_playtime(&self.playtime)", "playtime save"),
        ("lib_query", "library search field"),
        ("queue_pause_all", "pause all"),
        ("queue_resume_all", "resume all"),
        ("queue_clear_done", "clear finished"),
        ("inst_run", "run button"),
        ("fn launch_installed", "launch method"),
        ("library::find_launch_exe", "exe finder"),
    ]
    for needle, label in markers:
        if needle not in text:
            fail("verify missing: %s" % label)
    lib = os.path.join(LAUNCHER, "src", "library.rs")
    if not os.path.isfile(lib) or os.path.getsize(lib) == 0:
        fail("verify missing: src/library.rs")
    print("launcher r116 verify ok: %d markers" % len(markers))


def main():
    if not os.path.isfile(MAIN):
        fail("Launcher/src/main.rs missing")
    text = open(MAIN, encoding="utf-8").read()
    if "mod library;" in text and "inst_run" in text:
        print("launcher r116 already applied")
        verify(text)
        return
    text = patch(text)
    open(MAIN, "w", encoding="utf-8").write(text)
    verify(text)
    print("launcher r116 patches applied")


if __name__ == "__main__":
    main()
