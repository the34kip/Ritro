//! Minimal Telegram Bot API client (blocking reqwest), the same two-call shape as the
//! Python BotAPI: form-encoded POST, JSON answer, token never echoed in errors.

use serde_json::{json, Value};
use std::time::Duration;

pub const API_BASE: &str = "https://api.telegram.org/bot";
pub const CALL_TIMEOUT: u64 = 20;
pub const DOCUMENT_TIMEOUT: u64 = 60;
pub const MESSAGE_LIMIT: usize = 3900;

#[derive(Clone, Debug)]
pub struct ApiResult {
    pub ok: bool,
    pub result: Option<Value>,
    pub error: String,
    pub retry_after: i64,
}

#[derive(Clone, Debug)]
pub struct Api {
    pub token: String,
    pub proxy: String,
}

pub fn pct_encode(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 8);
    for b in s.as_bytes() {
        let c = *b;
        if c.is_ascii_alphanumeric() || matches!(c, b'-' | b'_' | b'.' | b'~') {
            out.push(c as char);
        } else if c == b' ' {
            out.push('+');
        } else {
            out.push_str(&format!("%{:02X}", c));
        }
    }
    out
}

pub fn clip_chars(text: &str, limit: usize) -> String {
    text.chars().take(limit).collect()
}

pub fn build_client(timeout_secs: u64, proxy: &str) -> Result<reqwest::blocking::Client, String> {
    let mut builder =
        reqwest::blocking::Client::builder().timeout(Duration::from_secs(timeout_secs.max(1)));
    let p = proxy.trim();
    if !p.is_empty() {
        if p.to_lowercase().starts_with("socks") {
            return Err("فقط پروکسی http یا https پشتیبانی می‌شود.".to_string());
        }
        let pr = reqwest::Proxy::all(p).map_err(|e| e.to_string())?;
        builder = builder.proxy(pr);
    }
    builder.build().map_err(|e| e.to_string())
}

fn fail(error: String, retry_after: i64) -> ApiResult {
    ApiResult {
        ok: false,
        result: None,
        error,
        retry_after,
    }
}

fn clip_text(text: &str, limit: usize) -> String {
    let trimmed = text.trim();
    let count = trimmed.chars().count();
    if count <= limit {
        trimmed.to_string()
    } else {
        let cut: String = trimmed.chars().take(limit.saturating_sub(1)).collect();
        format!("{}…", cut.trim_end())
    }
}

fn markdown_rejected(error: &str) -> bool {
    let text = error.to_lowercase();
    (text.contains("parse") && (text.contains("entit") || text.contains("markdown")))
        || text.contains("can't find end")
}

impl Api {
    pub fn new(token: &str, proxy: &str) -> Self {
        Api {
            token: token.trim().to_string(),
            proxy: proxy.trim().to_string(),
        }
    }

    pub fn safe(&self, text: &str) -> String {
        let mut out = text.to_string();
        if !self.token.is_empty() {
            out = out.replace(&self.token, "***");
            out = out.replace(&pct_encode(&self.token), "***");
        }
        clip_chars(&out, 400)
    }

    pub fn call(&self, method: &str, params: &[(String, String)], timeout_secs: u64) -> ApiResult {
        if self.token.is_empty() {
            return fail("توکن ربات تنظیم نشده.".to_string(), 0);
        }
        let url = format!("{}{}/{}", API_BASE, self.token, method);
        let client = match build_client(timeout_secs, &self.proxy) {
            Ok(c) => c,
            Err(e) => return fail(self.safe(&e), 0),
        };
        let body = params
            .iter()
            .map(|(k, v)| format!("{}={}", pct_encode(k), pct_encode(v)))
            .collect::<Vec<_>>()
            .join("&");
        let response = match client
            .post(&url)
            .header("Content-Type", "application/x-www-form-urlencoded")
            .body(body)
            .send()
        {
            Ok(r) => r,
            Err(e) => {
                return fail(
                    self.safe(&format!("اتصال به تلگرام برقرار نشد: {}", e)),
                    0,
                )
            }
        };
        let status = response.status();
        let raw = response.text().unwrap_or_default();
        match serde_json::from_str::<Value>(&raw) {
            Ok(payload) => {
                if payload.get("ok").and_then(|v| v.as_bool()).unwrap_or(false) {
                    ApiResult {
                        ok: true,
                        result: payload.get("result").cloned(),
                        error: String::new(),
                        retry_after: 0,
                    }
                } else {
                    let retry = payload
                        .pointer("/parameters/retry_after")
                        .and_then(|v| v.as_i64())
                        .unwrap_or(0);
                    let desc = payload
                        .get("description")
                        .and_then(|v| v.as_str())
                        .unwrap_or("");
                    let msg = if !desc.is_empty() {
                        desc.to_string()
                    } else if !status.is_success() {
                        format!("HTTP {}", status.as_u16())
                    } else {
                        "تلگرام درخواست را رد کرد.".to_string()
                    };
                    fail(self.safe(&msg), retry)
                }
            }
            Err(_) => {
                if !status.is_success() {
                    fail(self.safe(&format!("HTTP {}", status.as_u16())), 0)
                } else {
                    fail("پاسخ تلگرام خوانده نشد.".to_string(), 0)
                }
            }
        }
    }

    pub fn send_message(
        &self,
        chat_id: &str,
        text: &str,
        reply_to: Option<i64>,
        preview_url: &str,
    ) -> ApiResult {
        let mut params: Vec<(String, String)> = vec![
            ("chat_id".to_string(), chat_id.to_string()),
            ("text".to_string(), clip_text(text, MESSAGE_LIMIT)),
        ];
        if let Some(rid) = reply_to {
            params.push(("reply_to_message_id".to_string(), rid.to_string()));
        }
        let target = preview_url.trim();
        if !target.is_empty() {
            let options = json!({"url": target, "prefer_large_media": true}).to_string();
            params.push(("link_preview_options".to_string(), options));
        } else {
            params.push(("disable_web_page_preview".to_string(), "true".to_string()));
        }
        let with_markdown: Vec<(String, String)> = params
            .iter()
            .cloned()
            .chain(std::iter::once((
                "parse_mode".to_string(),
                "Markdown".to_string(),
            )))
            .collect();
        let outcome = self.call("sendMessage", &with_markdown, CALL_TIMEOUT);
        if outcome.ok {
            return outcome;
        }
        if markdown_rejected(&outcome.error) {
            return self.call("sendMessage", &params, CALL_TIMEOUT);
        }
        outcome
    }

    /// متن HTML با لینک‌های <a href> و بدون پیش‌نمایش لینک؛ اگر تلگرام HTML را نپذیرفت، متن ساده.
    pub fn send_message_html(
        &self,
        chat_id: &str,
        html: &str,
        reply_to: Option<i64>,
    ) -> ApiResult {
        let mut params: Vec<(String, String)> = vec![
            ("chat_id".to_string(), chat_id.to_string()),
            ("text".to_string(), clip_text(html, MESSAGE_LIMIT)),
            ("parse_mode".to_string(), "HTML".to_string()),
            ("disable_web_page_preview".to_string(), "true".to_string()),
        ];
        if let Some(rid) = reply_to {
            params.push(("reply_to_message_id".to_string(), rid.to_string()));
        }
        let outcome = self.call("sendMessage", &params, CALL_TIMEOUT);
        if outcome.ok {
            return outcome;
        }
        let lower = outcome.error.to_lowercase();
        if lower.contains("parse") || lower.contains("entit") || lower.contains("tag") {
            let plain = html
                .replace("<a href=\"", "")
                .replace("\">", " ")
                .replace("</a>", "")
                .replace("&amp;", "&")
                .replace("&lt;", "<")
                .replace("&gt;", ">")
                .replace("&quot;", "\"");
            let mut fallback: Vec<(String, String)> = vec![
                ("chat_id".to_string(), chat_id.to_string()),
                ("text".to_string(), clip_text(&plain, MESSAGE_LIMIT)),
                ("disable_web_page_preview".to_string(), "true".to_string()),
            ];
            if let Some(rid) = reply_to {
                fallback.push(("reply_to_message_id".to_string(), rid.to_string()));
            }
            return self.call("sendMessage", &fallback, CALL_TIMEOUT);
        }
        outcome
    }

    /// متن خالی از فرمت و بدون پیش‌نمایش لینک: هیچ عکس یا کارتی نمی‌رود.
    pub fn send_message_plain(
        &self,
        chat_id: &str,
        text: &str,
        reply_to: Option<i64>,
    ) -> ApiResult {
        let mut params: Vec<(String, String)> = vec![
            ("chat_id".to_string(), chat_id.to_string()),
            ("text".to_string(), clip_text(text, MESSAGE_LIMIT)),
            ("disable_web_page_preview".to_string(), "true".to_string()),
        ];
        if let Some(rid) = reply_to {
            params.push(("reply_to_message_id".to_string(), rid.to_string()));
        }
        self.call("sendMessage", &params, CALL_TIMEOUT)
    }

    pub fn copy_message(
        &self,
        chat_id: &str,
        from_chat_id: &str,
        message_id: &str,
        caption: &str,
        reply_to: Option<i64>,
    ) -> ApiResult {
        let mut params: Vec<(String, String)> = vec![
            ("chat_id".to_string(), chat_id.to_string()),
            ("from_chat_id".to_string(), from_chat_id.to_string()),
            ("message_id".to_string(), message_id.to_string()),
        ];
        if !caption.is_empty() {
            params.push((
                "caption".to_string(),
                clip_text(caption, 1000),
            ));
        }
        if let Some(rid) = reply_to {
            params.push(("reply_to_message_id".to_string(), rid.to_string()));
        }
        self.call("copyMessage", &params, DOCUMENT_TIMEOUT)
    }

    pub fn send_document(
        &self,
        chat_id: &str,
        document: &str,
        caption: &str,
        reply_to: Option<i64>,
    ) -> ApiResult {
        let mut params: Vec<(String, String)> = vec![
            ("chat_id".to_string(), chat_id.to_string()),
            ("document".to_string(), document.trim().to_string()),
        ];
        if !caption.is_empty() {
            params.push(("caption".to_string(), clip_text(caption, 1000)));
        }
        if let Some(rid) = reply_to {
            params.push(("reply_to_message_id".to_string(), rid.to_string()));
        }
        self.call("sendDocument", &params, DOCUMENT_TIMEOUT)
    }

    pub fn send_photo(
        &self,
        chat_id: &str,
        photo: &str,
        caption: &str,
        reply_to: Option<i64>,
    ) -> ApiResult {
        let mut params: Vec<(String, String)> = vec![
            ("chat_id".to_string(), chat_id.to_string()),
            ("photo".to_string(), photo.trim().to_string()),
            ("caption".to_string(), clip_text(caption, 1024)),
        ];
        if let Some(rid) = reply_to {
            params.push(("reply_to_message_id".to_string(), rid.to_string()));
        }
        let with_markdown: Vec<(String, String)> = params
            .iter()
            .cloned()
            .chain(std::iter::once((
                "parse_mode".to_string(),
                "Markdown".to_string(),
            )))
            .collect();
        let outcome = self.call("sendPhoto", &with_markdown, CALL_TIMEOUT);
        if outcome.ok {
            return outcome;
        }
        if markdown_rejected(&outcome.error) {
            return self.call("sendPhoto", &params, CALL_TIMEOUT);
        }
        outcome
    }

    pub fn send_media_group(
        &self,
        chat_id: &str,
        photos: &[(String, String)],
        reply_to: Option<i64>,
    ) -> ApiResult {
        if photos.len() < 2 {
            if let Some((photo, caption)) = photos.first() {
                return self.send_photo(chat_id, photo, caption, reply_to);
            }
            return fail("no photos".to_string(), 0);
        }
        let build = |markdown: bool| -> String {
            let media: Vec<Value> = photos
                .iter()
                .take(10)
                .map(|(photo, caption)| {
                    let mut item = json!({
                        "type": "photo",
                        "media": photo,
                        "caption": clip_text(caption, 1024),
                    });
                    if markdown {
                        item["parse_mode"] = json!("Markdown");
                    }
                    item
                })
                .collect();
            Value::Array(media).to_string()
        };
        let mut params: Vec<(String, String)> = vec![
            ("chat_id".to_string(), chat_id.to_string()),
            ("media".to_string(), build(true)),
        ];
        if let Some(rid) = reply_to {
            params.push(("reply_to_message_id".to_string(), rid.to_string()));
        }
        let outcome = self.call("sendMediaGroup", &params, DOCUMENT_TIMEOUT);
        if outcome.ok {
            return outcome;
        }
        if markdown_rejected(&outcome.error) {
            let mut plain: Vec<(String, String)> = vec![
                ("chat_id".to_string(), chat_id.to_string()),
                ("media".to_string(), build(false)),
            ];
            if let Some(rid) = reply_to {
                plain.push(("reply_to_message_id".to_string(), rid.to_string()));
            }
            return self.call("sendMediaGroup", &plain, DOCUMENT_TIMEOUT);
        }
        outcome
    }
}
