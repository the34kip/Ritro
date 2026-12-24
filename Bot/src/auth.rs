//! Bot-side calls for the sign-in features added 24 Dec (owner-approved):
//!
//! * QR sign-in: the QR opens `t.me/Ritro_peak_bot?start=qr_<token>`. The bot asks the
//!   backend who this chat is (`/api/auth/qr/bot/info`), collects the phone number with a
//!   contact-share button when the chat is not linked yet (`/api/auth/telegram/link`), and
//!   confirms the sign-in (`/api/auth/qr/bot/confirm`).
//! * Phone login: `t.me/Ritro_peak_bot?start=phone` links a number to the chat so the
//!   6-digit login code can arrive here.
//!
//! Every request carries the bot token in `X-Bot-Token`; the backend compares it with the
//! configured token (env or the owner panel). The token is never included in a reply or an
//! error text.

use crate::telegram::build_client;
use serde_json::Value;

#[derive(Clone, Debug)]
pub struct CallResult {
    pub ok: bool,
    pub status: u16,
    pub body: Value,
    pub error: String,
}

pub fn detail_text(body: &Value) -> String {
    match body.get("detail") {
        Some(Value::String(s)) => s.trim().to_string(),
        Some(Value::Object(map)) => map
            .get("message")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_string(),
        Some(Value::Array(items)) => items
            .first()
            .and_then(|it| it.get("msg").and_then(|v| v.as_str()))
            .unwrap_or("")
            .trim()
            .to_string(),
        _ => String::new(),
    }
}

pub fn detail_code(body: &Value) -> String {
    match body.get("detail") {
        Some(Value::Object(map)) => map
            .get("code")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .trim()
            .to_string(),
        _ => String::new(),
    }
}

pub fn body_str<'a>(body: &'a Value, key: &str) -> &'a str {
    body.get(key).and_then(|v| v.as_str()).unwrap_or("").trim()
}

pub fn body_bool(body: &Value, key: &str) -> bool {
    body.get(key).and_then(|v| v.as_bool()).unwrap_or(false)
}

/// Pull the token out of a `/start` argument (`qr_<token>`), or empty when absent/too short.
pub fn qr_token_from_arg(args: &str) -> String {
    let a = args.trim();
    match a.strip_prefix("qr_") {
        Some(rest) => {
            let tok = rest.trim();
            if tok.chars().count() >= 10 && !tok.contains(char::is_whitespace) {
                tok.to_string()
            } else {
                String::new()
            }
        }
        None => String::new(),
    }
}

pub struct BotAuth {
    pub base: String,
    pub token: String,
    pub proxy: String,
}

impl BotAuth {
    pub fn new(base: &str, token: &str, proxy: &str) -> Self {
        BotAuth {
            base: base.trim().trim_end_matches('/').to_string(),
            token: token.trim().to_string(),
            proxy: proxy.trim().to_string(),
        }
    }

    pub fn post(&self, path: &str, body: &Value) -> CallResult {
        if self.token.is_empty() {
            return CallResult {
                ok: false,
                status: 0,
                body: Value::Null,
                error: "توکن ربات تنظیم نشده.".to_string(),
            };
        }
        let url = format!("{}{}", self.base, path);
        let client = match build_client(15, &self.proxy) {
            Ok(c) => c,
            Err(e) => {
                return CallResult {
                    ok: false,
                    status: 0,
                    body: Value::Null,
                    error: e,
                }
            }
        };
        let response = match client
            .post(&url)
            .header("X-Bot-Token", &self.token)
            .header("Content-Type", "application/json")
            .body(body.to_string())
            .send()
        {
            Ok(r) => r,
            Err(e) => {
                return CallResult {
                    ok: false,
                    status: 0,
                    body: Value::Null,
                    error: format!("اتصال به سایت برقرار نشد: {}", e),
                }
            }
        };
        let status = response.status().as_u16();
        let raw = response.text().unwrap_or_default();
        let parsed: Value = serde_json::from_str(&raw).unwrap_or(Value::Null);
        let ok = (200..300).contains(&status);
        let error = if ok {
            String::new()
        } else {
            let d = detail_text(&parsed);
            if !d.is_empty() {
                d
            } else {
                format!("پاسخ سایت درست نبود (کد {}).", status)
            }
        };
        CallResult {
            ok,
            status,
            body: parsed,
            error,
        }
    }

    pub fn qr_info(&self, token: &str, chat_id: &str) -> CallResult {
        self.post(
            "/api/auth/qr/bot/info",
            &serde_json::json!({ "token": token, "chat_id": chat_id }),
        )
    }

    pub fn qr_confirm(&self, token: &str, chat_id: &str, phone: &str) -> CallResult {
        self.post(
            "/api/auth/qr/bot/confirm",
            &serde_json::json!({ "token": token, "chat_id": chat_id, "phone": phone }),
        )
    }

    pub fn telegram_link(
        &self,
        chat_id: &str,
        telegram_user_id: &str,
        username: &str,
        first_name: &str,
        phone: &str,
    ) -> CallResult {
        self.post(
            "/api/auth/telegram/link",
            &serde_json::json!({
                "chat_id": chat_id,
                "telegram_user_id": telegram_user_id,
                "username": username,
                "first_name": first_name,
                "phone": phone,
            }),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn qr_token_is_read_from_start_argument() {
        assert_eq!(qr_token_from_arg("qr_abcdefghij12"), "abcdefghij12");
        assert_eq!(qr_token_from_arg("  qr_1234567890  "), "1234567890");
        assert_eq!(qr_token_from_arg("qr_short"), "");
        assert_eq!(qr_token_from_arg("phone"), "");
        assert_eq!(qr_token_from_arg("qr_abc def ghijkl"), "");
        assert_eq!(qr_token_from_arg(""), "");
    }

    #[test]
    fn detail_message_and_code_are_extracted() {
        let plain = json!({"detail": "این QR منقضی شده"});
        assert_eq!(detail_text(&plain), "این QR منقضی شده");
        assert_eq!(detail_code(&plain), "");
        let coded = json!({"detail": {"code": "phone_required", "message": "اول شماره را بفرست"}});
        assert_eq!(detail_text(&coded), "اول شماره را بفرست");
        assert_eq!(detail_code(&coded), "phone_required");
        assert_eq!(detail_text(&json!({"detail": [{"msg": "bad"}]})), "bad");
        assert_eq!(detail_text(&json!({})), "");
    }
}
