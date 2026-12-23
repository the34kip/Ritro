//! Launcher social layer: friends, requests by friend code, chat, presence
//! ("playing <game>"), game invites and play parties. Plain REST against the
//! Ritro backend under /api/launcher (see app/api/launcher_social.py).

use crate::api;
use serde_json::{json, Value};
use std::collections::HashMap;

#[derive(Clone, Default, PartialEq)]
pub struct SocialUser {
    pub user_id: i64,
    pub public_id: String,
    pub username: String,
    pub display_name: String,
    pub avatar: String,
    pub level: i64,
    pub is_pro: bool,
    pub status: String,
    pub game_title: String,
    pub appid: i64,
    pub slug: String,
    /// v1.0.25: the ZeroTier IP the friend last reported to the Ritro site.
    pub zt_ip: String,
    pub lan_network: String,
    pub broadcast: String,
}

impl SocialUser {
    pub fn from_value(v: &Value) -> SocialUser {
        SocialUser {
            user_id: api::vi(v, "user_id"),
            public_id: api::vs(v, "public_id"),
            username: api::vs(v, "username"),
            display_name: api::vs(v, "display_name"),
            avatar: api::vs(v, "avatar"),
            level: api::vi(v, "level").max(1),
            is_pro: api::vb(v, "is_pro"),
            status: api::vs(v, "status"),
            game_title: api::vs(v, "game_title"),
            appid: api::vi(v, "appid"),
            slug: api::vs(v, "slug"),
            zt_ip: api::vs(v, "zt_ip"),
            lan_network: api::vs(v, "lan_network"),
            broadcast: api::vs(v, "broadcast"),
        }
    }

    pub fn name(&self) -> String {
        if !self.display_name.trim().is_empty() {
            self.display_name.clone()
        } else if !self.username.trim().is_empty() {
            self.username.clone()
        } else if !self.public_id.trim().is_empty() {
            self.public_id.clone()
        } else {
            format!("کاربر {}", self.user_id)
        }
    }

    pub fn playing(&self) -> bool {
        self.status == "playing" && !self.game_title.trim().is_empty()
    }

    pub fn status_label(&self) -> String {
        match self.status.as_str() {
            "playing" if !self.game_title.trim().is_empty() => format!("در حال بازی: {}", self.game_title),
            "online" => "آنلاین".to_string(),
            "away" => "غایب".to_string(),
            _ => "آفلاین".to_string(),
        }
    }
}

#[derive(Clone, Default)]
pub struct InviteItem {
    pub id: i64,
    pub from: SocialUser,
    pub title: String,
    pub appid: i64,
    pub listing_id: i64,
    pub room_code: String,
    /// v1.0.25: the ZeroTier network the host is on, so accepting the invite
    /// joins it automatically (no manual network id or IP entry).
    pub network_id: String,
    pub host_zt_ip: String,
    pub broadcast: String,
}

impl InviteItem {
    pub fn from_value(v: &Value) -> InviteItem {
        let from = v.get("from").map(SocialUser::from_value).unwrap_or_default();
        InviteItem {
            id: api::vi(v, "id"),
            from,
            title: api::vs(v, "title"),
            appid: api::vi(v, "appid"),
            listing_id: api::vi(v, "listing_id"),
            room_code: api::vs(v, "room_code"),
            network_id: api::vs(v, "network_id"),
            host_zt_ip: api::vs(v, "host_zt_ip"),
            broadcast: api::vs(v, "broadcast"),
        }
    }
}

#[derive(Clone, Default)]
pub struct SocialState {
    pub me: SocialUser,
    pub friend_code: String,
    pub friends: Vec<SocialUser>,
    pub incoming: Vec<SocialUser>,
    pub outgoing: Vec<SocialUser>,
    pub invites: Vec<InviteItem>,
    pub unread: HashMap<i64, i64>,
    pub playing: Vec<SocialUser>,
}

impl SocialState {
    pub fn from_value(v: &Value) -> SocialState {
        let list = |k: &str| -> Vec<SocialUser> {
            v.get(k)
                .and_then(|x| x.as_array())
                .map(|a| a.iter().map(SocialUser::from_value).collect())
                .unwrap_or_default()
        };
        let me = v.get("me").map(SocialUser::from_value).unwrap_or_default();
        let friend_code = {
            let c = api::vs(v, "friend_code");
            if c.is_empty() { me.public_id.clone() } else { c }
        };
        let invites = v
            .get("invites")
            .and_then(|x| x.as_array())
            .map(|a| a.iter().map(InviteItem::from_value).collect())
            .unwrap_or_default();
        let mut unread: HashMap<i64, i64> = HashMap::new();
        if let Some(obj) = v.get("unread").and_then(|x| x.as_object()) {
            for (k, val) in obj.iter() {
                if let Ok(uid) = k.parse::<i64>() {
                    unread.insert(uid, val.as_i64().unwrap_or(0));
                }
            }
        }
        SocialState {
            me,
            friend_code,
            friends: list("friends"),
            incoming: list("incoming"),
            outgoing: list("outgoing"),
            invites,
            unread,
            playing: list("playing"),
        }
    }

    pub fn pending_count(&self) -> i64 {
        self.incoming.len() as i64 + self.invites.len() as i64
    }

    pub fn unread_total(&self) -> i64 {
        self.unread.values().sum()
    }
}

#[derive(Clone, Default)]
pub struct ChatMsg {
    pub id: i64,
    pub from_me: bool,
    pub body: String,
    pub created_at: i64,
}

impl ChatMsg {
    pub fn from_value(v: &Value) -> ChatMsg {
        ChatMsg {
            id: api::vi(v, "id"),
            from_me: api::vb(v, "from_me"),
            body: api::vs(v, "body"),
            created_at: api::vi(v, "created_at"),
        }
    }
}

fn auth_headers(api_client: &api::ApiClient, rb: reqwest::blocking::RequestBuilder) -> reqwest::blocking::RequestBuilder {
    if !api_client.token.is_empty() {
        rb.header(reqwest::header::AUTHORIZATION, format!("Bearer {}", api_client.token))
    } else if !api_client.cookie.is_empty() {
        rb.header(reqwest::header::COOKIE, &api_client.cookie)
    } else {
        rb
    }
}

fn parse_response(status: reqwest::StatusCode, text: &str) -> Result<Value, String> {
    let val: Value = serde_json::from_str(text).unwrap_or(Value::Null);
    if !status.is_success() {
        let detail = val.get("detail").and_then(|d| d.as_str()).unwrap_or("").to_string();
        if !detail.is_empty() {
            return Err(detail);
        }
        return Err(format!("سرور پاسخ داد ({})", status.as_u16()));
    }
    Ok(val)
}

pub fn has_auth(api_client: &api::ApiClient) -> bool {
    !api_client.token.is_empty() || !api_client.cookie.is_empty()
}

fn get(api_client: &api::ApiClient, path: &str) -> Result<Value, String> {
    let url = format!("{}{}", api_client.base(), path);
    let rb = auth_headers(api_client, api::http().get(&url));
    let resp = rb.send().map_err(|e| format!("اتصال به سرور برقرار نشد: {}", e))?;
    let status = resp.status();
    let text = resp.text().unwrap_or_default();
    parse_response(status, &text)
}

fn post(api_client: &api::ApiClient, path: &str, body: &Value) -> Result<Value, String> {
    let url = format!("{}{}", api_client.base(), path);
    let rb = auth_headers(api_client, api::http().post(&url)).json(body);
    let resp = rb.send().map_err(|e| format!("اتصال به سرور برقرار نشد: {}", e))?;
    let status = resp.status();
    let text = resp.text().unwrap_or_default();
    parse_response(status, &text)
}

pub fn fetch_state(api_client: &api::ApiClient) -> Result<SocialState, String> {
    let v = get(api_client, "/api/launcher/social/state")?;
    Ok(SocialState::from_value(&v))
}

pub fn add_friend(api_client: &api::ApiClient, code: &str) -> Result<(String, SocialUser), String> {
    let v = post(api_client, "/api/launcher/friends/add", &json!({ "code": code }))?;
    let status = api::vs(&v, "status");
    let user = v.get("user").map(SocialUser::from_value).unwrap_or_default();
    Ok((status, user))
}

pub fn respond_friend(api_client: &api::ApiClient, user_id: i64, accept: bool) -> Result<(), String> {
    post(api_client, "/api/launcher/friends/respond", &json!({ "user_id": user_id, "accept": accept }))?;
    Ok(())
}

pub fn remove_friend(api_client: &api::ApiClient, user_id: i64) -> Result<(), String> {
    post(api_client, "/api/launcher/friends/remove", &json!({ "user_id": user_id }))?;
    Ok(())
}

pub fn set_presence(
    api_client: &api::ApiClient,
    status: &str,
    game_title: &str,
    appid: i64,
    slug: &str,
) -> Result<(), String> {
    post(
        api_client,
        "/api/launcher/presence",
        &json!({
            "status": status,
            "game_title": game_title,
            "appid": appid,
            "slug": slug,
        }),
    )?;
    Ok(())
}

/// v1.0.25: report this machine's virtual LAN (ZeroTier network + assigned IP)
/// to the Ritro site, so friends and party members see the current ZeroTier IP
/// and peers can be written into Goldberg's config automatically.
pub fn lan_report(api_client: &api::ApiClient, network_id: &str, cidr: &str, broadcast: &str) -> Result<(), String> {
    let ip = cidr.split('/').next().unwrap_or("").trim().to_string();
    post(
        api_client,
        "/api/launcher/lan",
        &json!({
            "network_id": network_id.trim().to_lowercase(),
            "ip": ip,
            "cidr": cidr.trim(),
            "broadcast": broadcast.trim(),
        }),
    )?;
    Ok(())
}

pub fn chat_history(api_client: &api::ApiClient, user_id: i64, after_id: i64) -> Result<Vec<ChatMsg>, String> {
    let v = get(api_client, &format!("/api/launcher/chat/{}?after_id={}", user_id, after_id))?;
    let rows = v
        .get("messages")
        .and_then(|x| x.as_array())
        .map(|a| a.iter().map(ChatMsg::from_value).collect())
        .unwrap_or_default();
    Ok(rows)
}

pub fn chat_send(api_client: &api::ApiClient, user_id: i64, body: &str) -> Result<(), String> {
    post(api_client, &format!("/api/launcher/chat/{}", user_id), &json!({ "body": body }))?;
    Ok(())
}

pub fn send_invite(
    api_client: &api::ApiClient,
    to_user_id: i64,
    title: &str,
    appid: i64,
    listing_id: i64,
) -> Result<(i64, String), String> {
    let v = post(
        api_client,
        "/api/launcher/invites",
        &json!({
            "to_user_id": to_user_id,
            "title": title,
            "appid": appid,
            "listing_id": listing_id,
        }),
    )?;
    Ok((api::vi(&v, "invite_id"), api::vs(&v, "room_code")))
}

pub fn respond_invite(api_client: &api::ApiClient, invite_id: i64, accept: bool) -> Result<Value, String> {
    post(api_client, &format!("/api/launcher/invites/{}/respond", invite_id), &json!({ "accept": accept }))
}

pub fn party_state(api_client: &api::ApiClient, code: &str) -> Result<Value, String> {
    get(api_client, &format!("/api/launcher/party/{}", code))
}

pub fn party_join(api_client: &api::ApiClient, code: &str) -> Result<Value, String> {
    post(api_client, "/api/launcher/party/join", &json!({ "code": code }))
}

pub fn party_leave(api_client: &api::ApiClient, code: &str) -> Result<(), String> {
    post(api_client, "/api/launcher/party/leave", &json!({ "code": code }))?;
    Ok(())
}

fn url_encode(s: &str) -> String {
    let mut out = String::new();
    for b in s.bytes() {
        match b {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => out.push(b as char),
            _ => out.push_str(&format!("%{:02X}", b)),
        }
    }
    out
}

/// WebSocket address of the voice relay for a room (ws:// or wss://).
pub fn voice_ws_url(api_client: &api::ApiClient, room: &str) -> String {
    let base = api_client.base().trim().trim_end_matches('/').to_string();
    let ws_base = if let Some(rest) = base.strip_prefix("https://") {
        format!("wss://{}", rest)
    } else if let Some(rest) = base.strip_prefix("http://") {
        format!("ws://{}", rest)
    } else {
        format!("wss://{}", base)
    };
    let mut q: Vec<String> = Vec::new();
    if !api_client.token.is_empty() {
        q.push(format!("token={}", url_encode(&api_client.token)));
    } else if !api_client.cookie.is_empty() {
        q.push(format!("cookie={}", url_encode(&api_client.cookie)));
    }
    format!(
        "{}/api/launcher/voice/{}?{}",
        ws_base,
        url_encode(room.trim().to_uppercase().as_str()),
        q.join("&")
    )
}

pub fn party_members(v: &Value) -> Vec<SocialUser> {
    v.get("members")
        .and_then(|x| x.as_array())
        .map(|a| a.iter().map(SocialUser::from_value).collect())
        .unwrap_or_default()
}

pub fn party_title(v: &Value) -> String {
    api::vs(v, "title")
}

/// v1.0.25: the ZeroTier network the party host is on.
pub fn party_network(v: &Value) -> String {
    api::vs(v, "network_id")
}

pub fn party_broadcast(v: &Value) -> String {
    api::vs(v, "broadcast")
}
