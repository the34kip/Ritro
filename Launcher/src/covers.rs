//! Cover image loader: a tiny worker pool fetches listing covers over HTTP, decodes them
//! with the `image` crate and hands the pixels to egui as textures. It keeps every decoded
//! image's natural size so callers can either crop it (cover-fit, like the site's
//! `object-fit: cover` / `object-position: center top`) or draw it at its own aspect ratio.

use std::collections::{HashMap, HashSet};
use std::path::PathBuf;
use std::sync::mpsc::{channel, Receiver, Sender};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

const MAX_ATTEMPTS: u8 = 3;
const RETRY_AFTER: Duration = Duration::from_secs(4);

pub enum CoverMsg {
    Done { url: String, w: usize, h: usize, rgba: Vec<u8> },
    Fail { url: String },
}

pub struct CoverLoader {
    tx_job: Sender<String>,
    rx_done: Receiver<CoverMsg>,
    pub textures: HashMap<String, egui::TextureHandle>,
    pub sizes: HashMap<String, (f32, f32)>,
    pending: HashSet<String>,
    failed: HashMap<String, (u8, Instant)>,
}

impl CoverLoader {
    pub fn new() -> Self {
        let (tx_job, rx_job) = channel::<String>();
        let (tx_done, rx_done) = channel::<CoverMsg>();
        let rx_job = Arc::new(Mutex::new(rx_job));
        for _ in 0..6 {
            let rx_job = rx_job.clone();
            let tx_done = tx_done.clone();
            std::thread::spawn(move || loop {
                let job = {
                    let guard = match rx_job.lock() {
                        Ok(g) => g,
                        Err(p) => p.into_inner(),
                    };
                    guard.recv()
                };
                match job {
                    Ok(url) => {
                        let msg = fetch(&url);
                        let _ = tx_done.send(msg);
                    }
                    Err(_) => break,
                }
            });
        }
        CoverLoader {
            tx_job,
            rx_done,
            textures: HashMap::new(),
            sizes: HashMap::new(),
            pending: HashSet::new(),
            failed: HashMap::new(),
        }
    }

    /// Queue a cover URL to be fetched if it is not loaded, not already pending, and has
    /// not failed three times. A transient failure is retried after a short pause.
    pub fn want(&mut self, url: &str) {
        if url.is_empty() || self.textures.contains_key(url) || self.pending.contains(url) {
            return;
        }
        if let Some((attempts, at)) = self.failed.get(url).copied() {
            if attempts >= MAX_ATTEMPTS || at.elapsed() < RETRY_AFTER {
                return;
            }
            self.failed.remove(url);
        }
        self.pending.insert(url.to_string());
        let _ = self.tx_job.send(url.to_string());
    }

    pub fn poll(&mut self, ctx: &egui::Context) {
        let mut got = false;
        while let Ok(msg) = self.rx_done.try_recv() {
            match msg {
                CoverMsg::Done { url, w, h, rgba } => {
                    self.pending.remove(&url);
                    self.failed.remove(&url);
                    let img = egui::ColorImage::from_rgba_unmultiplied([w, h], &rgba);
                    let tex = ctx.load_texture(format!("cover_{}", url), img, egui::TextureOptions::LINEAR);
                    self.sizes.insert(url.clone(), (w as f32, h as f32));
                    self.textures.insert(url, tex);
                    got = true;
                }
                CoverMsg::Fail { url } => {
                    self.pending.remove(&url);
                    let entry = self.failed.entry(url).or_insert((0, Instant::now()));
                    entry.0 += 1;
                    entry.1 = Instant::now();
                }
            }
        }
        if got {
            ctx.request_repaint();
        }
        if self.textures.len() > 320 {
            self.textures.clear();
            self.sizes.clear();
            self.failed.clear();
        }
    }

    /// Natural pixel size of a loaded cover, if it has been decoded.
    pub fn size(&self, url: &str) -> Option<(f32, f32)> {
        self.sizes.get(url).copied()
    }

    /// UV rectangle that fills a target box of aspect `out_aspect` by cropping the image,
    /// like CSS `object-fit: cover`. Vertical crops keep the top edge (center top), the
    /// same as the site's cards; horizontal crops stay centered.
    pub fn uv_for(&self, url: &str, out_aspect: f32) -> egui::Rect {
        let full = egui::Rect::from_min_max(egui::pos2(0.0, 0.0), egui::pos2(1.0, 1.0));
        let (iw, ih) = match self.sizes.get(url).copied() {
            Some((w, h)) if w > 0.0 && h > 0.0 => (w, h),
            _ => return full,
        };
        if out_aspect <= 0.0 || !out_aspect.is_finite() {
            return full;
        }
        let img_aspect = iw / ih;
        if img_aspect > out_aspect {
            // Image is wider than the box: trim the left and right edges equally.
            let visible = (out_aspect / img_aspect).clamp(0.0, 1.0);
            let cut = (1.0 - visible) / 2.0;
            egui::Rect::from_min_max(egui::pos2(cut, 0.0), egui::pos2(1.0 - cut, 1.0))
        } else if img_aspect < out_aspect {
            // Image is taller than the box: trim the bottom, keep the top.
            let visible = (img_aspect / out_aspect).clamp(0.0, 1.0);
            egui::Rect::from_min_max(egui::pos2(0.0, 0.0), egui::pos2(1.0, visible))
        } else {
            full
        }
    }

    /// Draw a loaded cover stretched into `rect` at its own aspect. Use when `rect` already
    /// matches the image's natural aspect (the detail page).
    pub fn paint(&self, painter: &egui::Painter, url: &str, rect: egui::Rect) {
        if url.is_empty() {
            return;
        }
        if let Some(tex) = self.textures.get(url) {
            let uv = egui::Rect::from_min_max(egui::pos2(0.0, 0.0), egui::pos2(1.0, 1.0));
            painter.image(tex.id(), rect, uv, egui::Color32::WHITE);
        }
    }

    /// Draw a loaded cover filling `rect` without stretching (cover-fit crop).
    pub fn paint_cover(&self, painter: &egui::Painter, url: &str, rect: egui::Rect) {
        if url.is_empty() || rect.width() <= 0.0 || rect.height() <= 0.0 {
            return;
        }
        if let Some(tex) = self.textures.get(url) {
            let uv = self.uv_for(url, rect.width() / rect.height());
            painter.image(tex.id(), rect, uv, egui::Color32::WHITE);
        }
    }
}

/// v1.0.24: local image store — covers, heroes, logos and screenshots are kept
/// on disk (with metadata in images/index.json) so the library shows its art
/// offline and on the national internet.
pub fn url_hash(url: &str) -> String {
    let mut h: u64 = 0xcbf29ce484222325;
    for b in url.as_bytes() {
        h ^= *b as u64;
        h = h.wrapping_mul(0x100000001b3);
    }
    format!("{:016x}", h)
}

pub fn image_cache_dir() -> PathBuf {
    crate::store::app_data_dir().join("images")
}

fn cached_file(url: &str) -> PathBuf {
    image_cache_dir().join(format!("{}.img", url_hash(url)))
}

fn note_cached(url: &str, w: u32, h: u32) {
    static LOCK: std::sync::OnceLock<Mutex<()>> = std::sync::OnceLock::new();
    let lock = LOCK.get_or_init(|| Mutex::new(()));
    let _g = match lock.lock() { Ok(g) => g, Err(p) => p.into_inner() };
    let dir = image_cache_dir();
    let _ = std::fs::create_dir_all(&dir);
    let idx = dir.join("index.json");
    let mut v: serde_json::Value = std::fs::read_to_string(&idx)
        .ok()
        .and_then(|t| serde_json::from_str(&t).ok())
        .unwrap_or_else(|| serde_json::json!({}));
    if let Some(obj) = v.as_object_mut() {
        let now = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or(0);
        obj.insert(
            url.to_string(),
            serde_json::json!({
                "file": format!("{}.img", url_hash(url)),
                "w": w,
                "h": h,
                "cached_at": now
            }),
        );
    }
    if let Ok(text) = serde_json::to_string(&v) {
        let _ = std::fs::write(&idx, text);
    }
}

pub fn cached_image_count() -> usize {
    std::fs::read_dir(image_cache_dir())
        .map(|rd| {
            rd.flatten()
                .filter(|e| e.path().extension().map(|x| x == "img").unwrap_or(false))
                .count()
        })
        .unwrap_or(0)
}

fn fetch(url: &str) -> CoverMsg {
    let fail = || CoverMsg::Fail { url: url.to_string() };
    let path = cached_file(url);
    // Local disk cache first — works with no internet at all.
    let bytes = match std::fs::read(&path) {
        Ok(b) if !b.is_empty() => b,
        _ => {
            let resp = match crate::api::http().get(url).timeout(Duration::from_secs(20)).send() {
                Ok(r) => r,
                Err(_) => return fail(),
            };
            if !resp.status().is_success() {
                return fail();
            }
            let b = match resp.bytes() {
                Ok(b) => b,
                Err(_) => return fail(),
            };
            if b.len() > 12 * 1024 * 1024 {
                return fail();
            }
            if let Some(parent) = path.parent() {
                let _ = std::fs::create_dir_all(parent);
            }
            let _ = std::fs::write(&path, &b);
            b.to_vec()
        }
    };
    match image::load_from_memory(&bytes) {
        Ok(img) => {
            let rgba = img.to_rgba8();
            let (w, h) = rgba.dimensions();
            note_cached(url, w, h);
            CoverMsg::Done {
                url: url.to_string(),
                w: w as usize,
                h: h as usize,
                rgba: rgba.into_raw(),
            }
        }
        Err(_) => {
            if path.is_file() {
                let _ = std::fs::remove_file(&path);
            }
            fail()
        }
    }
}
