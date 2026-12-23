//! v1.0.24-25: private multiplayer over a virtual LAN (ZeroTier) + Goldberg LAN.
//!
//! The launcher joins a shared ZeroTier network (the built-in Ritro LAN network or
//! the network id saved in the settings / RITRO_LAN_NETWORK / sent by a friend's
//! invite) through the ZeroTier One local service API (http://127.0.0.1:9993,
//! X-ZT1-Auth header), so ordinary LAN games see each other as if they were on one
//! Ethernet switch.
//!
//! v1.0.25: the launcher reads its own ZeroTier IP from the local ZeroTier API
//! (`assignedAddresses`), reports it to the Ritro site (so friends and party
//! members see fresh IPs), and before a game starts "with friends" writes the
//! Goldberg Steam emulator's `steam_settings`: the game's steam_appid, the virtual
//! LAN broadcast address AND every party peer's ZeroTier IP in custom_broadcasts.txt.

use serde_json::{json, Value};
use std::fs;
use std::net::TcpStream;
use std::path::{Path, PathBuf};
use std::time::{Duration, Instant};

use crate::store;

/// ZeroTier's public "Earth" network (8056c2e21c000001): anyone can join
/// without an authorization step, so players have zero manual setup.
pub const BAKED_NETWORK_ID: &str = "8056c2e21c000001";

/// Local ZeroTier One service API.
pub const ZT_API: &str = "http://127.0.0.1:9993";
/// Official ZeroTier download page (manual fallback when automatic install fails).
pub const ZT_DOWNLOAD_URL: &str = "https://www.zerotier.com/download/";
/// Official ZeroTier One MSI for Windows, installed silently.
pub const ZT_MSI_URL: &str = "https://download.zerotier.com/dist/ZeroTier%20One.msi";
/// Goldberg's default LAN discovery port (UDP).
pub const GOLDBERG_PORT: u16 = 47584;

#[derive(Clone, Default)]
pub struct LanStatus {
    pub network_id: String,
    pub zt_online: bool,
    pub zt_version: String,
    pub zt_address: String,
    /// ZeroTier network status: OK, REQUESTING_CONFIGURATION, ACCESS_DENIED, NOT_FOUND...
    pub net_status: String,
    /// Assigned virtual LAN IPv4 without prefix, empty until the network is up.
    pub ip: String,
    pub ip_cidr: String,
    /// Subnet broadcast address of the virtual LAN (for Goldberg custom_broadcasts).
    pub broadcast: String,
    /// Connected leaf peers (other machines on the virtual network).
    pub peers: usize,
    pub message: String,
}

impl LanStatus {
    pub fn connected(&self) -> bool {
        self.net_status == "OK" && !self.ip.is_empty()
    }
}

pub enum LanEvent {
    Status(Result<LanStatus, String>),
    Connected(Result<LanStatus, String>),
    Left(Result<String, String>),
}

/// A ZeroTier network id is 16 hexadecimal characters.
pub fn valid_network_id(id: &str) -> bool {
    let s = id.trim();
    s.len() == 16 && s.chars().all(|c| c.is_ascii_hexdigit())
}

/// A plain dotted IPv4 address (a peer's ZeroTier IP).
pub fn valid_ipv4(s: &str) -> bool {
    s.trim().parse::<std::net::Ipv4Addr>().is_ok()
}

/// The network this launcher joins: saved setting, env override, or the baked
/// shared public network.
pub fn configured_network(cfg: &store::Config) -> String {
    let env_id = std::env::var("RITRO_LAN_NETWORK").unwrap_or_default();
    for cand in [cfg.lan_network.trim().to_string(), env_id.trim().to_string()] {
        if valid_network_id(&cand) {
            return cand.to_lowercase();
        }
    }
    BAKED_NETWORK_ID.to_string()
}

fn local_client() -> &'static reqwest::blocking::Client {
    static CLIENT: std::sync::OnceLock<reqwest::blocking::Client> = std::sync::OnceLock::new();
    CLIENT.get_or_init(|| {
        reqwest::blocking::Client::builder()
            .connect_timeout(Duration::from_millis(1500))
            .timeout(Duration::from_secs(5))
            .build()
            .unwrap_or_else(|_| reqwest::blocking::Client::new())
    })
}

fn token_paths() -> Vec<PathBuf> {
    let mut out: Vec<PathBuf> = Vec::new();
    if let Ok(local) = std::env::var("LOCALAPPDATA") {
        if !local.trim().is_empty() {
            out.push(PathBuf::from(&local).join("ZeroTier").join("authtoken.secret"));
        }
    }
    if let Ok(pd) = std::env::var("PROGRAMDATA") {
        if !pd.trim().is_empty() {
            out.push(PathBuf::from(&pd).join("ZeroTier").join("One").join("authtoken.secret"));
        }
    }
    out.push(store::app_data_dir().join("zerotier").join("authtoken.secret"));
    #[cfg(not(windows))]
    {
        out.push(PathBuf::from("/var/lib/zerotier-one/authtoken.secret"));
        out.push(PathBuf::from("/Library/Application Support/ZeroTier/One/authtoken.secret"));
        if let Ok(home) = std::env::var("HOME") {
            out.push(PathBuf::from(home).join("Library/Application Support/ZeroTier/authtoken.secret"));
        }
    }
    out
}

pub fn zt_token() -> Option<String> {
    for p in token_paths() {
        if let Ok(text) = fs::read_to_string(&p) {
            let t = text.trim().to_string();
            if !t.is_empty() {
                return Some(t);
            }
        }
    }
    None
}

/// Is the ZeroTier One service listening on its local API port?
pub fn api_reachable() -> bool {
    let addr = std::net::SocketAddr::from(([127, 0, 0, 1], 9993));
    TcpStream::connect_timeout(&addr, Duration::from_millis(400)).is_ok()
}

fn zt_get(path: &str) -> Result<Value, String> {
    let token = zt_token().ok_or_else(|| "توکن دسترسی ZeroTier پیدا نشد؛ ZeroTier را نصب یا اجرا کن.".to_string())?;
    let url = format!("{}{}", ZT_API, path);
    let resp = local_client()
        .get(&url)
        .header("X-ZT1-Auth", token)
        .send()
        .map_err(|_| "سرویس ZeroTier در دسترس نیست.".to_string())?;
    let status = resp.status();
    let text = resp.text().unwrap_or_default();
    if !status.is_success() {
        return Err(format!("پاسخ ZeroTier خطا داد ({})", status.as_u16()));
    }
    serde_json::from_str(&text).map_err(|_| "پاسخ ZeroTier خوانده نشد.".to_string())
}

fn zt_post(path: &str, body: &Value) -> Result<Value, String> {
    let token = zt_token().ok_or_else(|| "توکن دسترسی ZeroTier پیدا نشد؛ ZeroTier را نصب یا اجرا کن.".to_string())?;
    let url = format!("{}{}", ZT_API, path);
    let resp = local_client()
        .post(&url)
        .header("X-ZT1-Auth", token)
        .json(body)
        .send()
        .map_err(|_| "سرویس ZeroTier در دسترس نیست.".to_string())?;
    let status = resp.status();
    let text = resp.text().unwrap_or_default();
    if !status.is_success() {
        return Err(format!("ZeroTier درخواست را نپذیرفت ({})", status.as_u16()));
    }
    Ok(serde_json::from_str(&text).unwrap_or(Value::Null))
}

fn zt_delete(path: &str) -> Result<(), String> {
    let token = zt_token().ok_or_else(|| "توکن دسترسی ZeroTier پیدا نشد.".to_string())?;
    let url = format!("{}{}", ZT_API, path);
    let resp = local_client()
        .delete(&url)
        .header("X-ZT1-Auth", token)
        .send()
        .map_err(|_| "سرویس ZeroTier در دسترس نیست.".to_string())?;
    if !resp.status().is_success() {
        return Err(format!("خروج از شبکه ZeroTier پذیرفته نشد ({})", resp.status().as_u16()));
    }
    Ok(())
}

/// Join (or update) a ZeroTier network. POST /network/<id> joins it.
pub fn join_network(nwid: &str) -> Result<(), String> {
    let nwid = nwid.trim().to_lowercase();
    if !valid_network_id(&nwid) {
        return Err("شناسه شبکه ZeroTier باید ۱۶ رقم هگز باشد.".to_string());
    }
    let body = json!({
        "allowManaged": true,
        "allowGlobal": false,
        "allowDefault": false,
        "allowDNS": false
    });
    zt_post(&format!("/network/{}", nwid), &body)?;
    Ok(())
}

pub fn leave_network(nwid: &str) -> Result<(), String> {
    let nwid = nwid.trim().to_lowercase();
    if !valid_network_id(&nwid) {
        return Err("شناسه شبکه ZeroTier معتبر نیست.".to_string());
    }
    zt_delete(&format!("/network/{}", nwid))
}

/// Broadcast address of an IPv4 CIDR (e.g. 10.147.20.5/24 -> 10.147.20.255).
pub fn subnet_broadcast(cidr: &str) -> Option<String> {
    let s = cidr.trim();
    let (addr_s, prefix_s) = s.split_once('/')?;
    let addr: u32 = addr_s.trim().parse::<std::net::Ipv4Addr>().ok()?.into();
    let prefix: u32 = prefix_s.trim().parse().ok()?;
    if prefix > 32 {
        return None;
    }
    let mask: u32 = if prefix == 0 { 0 } else { u32::MAX << (32 - prefix) };
    let bc = addr | !mask;
    Some(std::net::Ipv4Addr::from(bc).to_string())
}

/// Merge one broadcast line into custom_broadcasts.txt content without duplicates.
/// Returns (new content, whether the line was added).
pub fn merge_broadcast_lines(existing: &str, add: &str) -> (String, bool) {
    let (out, n) = merge_broadcast_lines_many(existing, std::slice::from_ref(&add.to_string()));
    (out, n > 0)
}

/// Merge several broadcast lines (the subnet broadcast + each party peer's
/// ZeroTier IP) into custom_broadcasts.txt without duplicates.
/// Returns (new content, how many lines were added).
pub fn merge_broadcast_lines_many(existing: &str, adds: &[String]) -> (String, usize) {
    let mut lines: Vec<String> = existing
        .lines()
        .map(|l| l.trim().to_string())
        .filter(|l| !l.is_empty())
        .collect();
    let mut added = 0usize;
    for add in adds {
        let want = add.trim();
        if want.is_empty() {
            continue;
        }
        if !lines.iter().any(|l| l.eq_ignore_ascii_case(want)) {
            lines.push(want.to_string());
            added += 1;
        }
    }
    let text = if lines.is_empty() { String::new() } else { format!("{}\n", lines.join("\n")) };
    (text, added)
}

/// Build a LanStatus from ZeroTier API JSON. Pure, so it is unit tested.
pub fn parse_status(status: &Value, net: Option<&Value>, peers: Option<&Value>, nwid: &str) -> LanStatus {
    let mut st = LanStatus {
        network_id: nwid.to_string(),
        zt_online: status.get("online").and_then(|x| x.as_bool()).unwrap_or(false),
        zt_version: status.get("version").and_then(|x| x.as_str()).unwrap_or("").to_string(),
        zt_address: status.get("address").and_then(|x| x.as_str()).unwrap_or("").to_string(),
        ..Default::default()
    };
    if let Some(n) = net {
        if n.is_object() {
            st.net_status = n.get("status").and_then(|x| x.as_str()).unwrap_or("").to_string();
            if let Some(arr) = n.get("assignedAddresses").and_then(|x| x.as_array()) {
                for a in arr {
                    if let Some(s) = a.as_str() {
                        if !s.contains(':') && s.contains('.') {
                            st.ip_cidr = s.to_string();
                            st.ip = s.split('/').next().unwrap_or("").to_string();
                            if let Some(bc) = subnet_broadcast(s) {
                                st.broadcast = bc;
                            }
                            break;
                        }
                    }
                }
            }
        }
    }
    if let Some(p) = peers {
        if let Some(arr) = p.as_array() {
            // Leaf peers with a live path are other members we can actually reach.
            st.peers = arr
                .iter()
                .filter(|v| {
                    let role = v.get("role").and_then(|x| x.as_str()).unwrap_or("");
                    if role != "LEAF" {
                        return false;
                    }
                    let paths = v.get("paths").and_then(|x| x.as_array()).map(|a| a.len()).unwrap_or(0);
                    let latency = v.get("latency").and_then(|x| x.as_f64()).unwrap_or(-1.0);
                    paths > 0 || latency >= 0.0
                })
                .count();
        }
    }
    st.message = status_message(&st);
    st
}

fn status_message(st: &LanStatus) -> String {
    if st.connected() {
        return format!("متصل به شبکه مجازی (IP {})", st.ip);
    }
    match st.net_status.as_str() {
        "OK" => "شبکه مجازی متصل است؛ هنوز IP داده نشده.".to_string(),
        "REQUESTING_CONFIGURATION" | "ACCESS_REQUESTED" => "در انتظار تأیید و گرفتن IP از شبکه ZeroTier...".to_string(),
        "ACCESS_DENIED" => "این شبکه ZeroTier خصوصی است و این دستگاه هنوز تأیید نشده.".to_string(),
        "NOT_FOUND" => "شبکه ZeroTier پیدا نشد؛ شناسه شبکه را در تنظیمات بررسی کن.".to_string(),
        "PORT_ERROR" => "خطای پورت شبکه ZeroTier.".to_string(),
        "" => "به شبکه ZeroTier وصل نیستی.".to_string(),
        other => format!("وضعیت شبکه ZeroTier: {}", other),
    }
}

/// Current ZeroTier / virtual LAN status. A missing service is not an error: it
/// returns a status with zt_online=false and a plain message.
pub fn status(nwid: &str) -> Result<LanStatus, String> {
    let nwid = nwid.trim().to_lowercase();
    if !api_reachable() {
        return Ok(LanStatus {
            network_id: nwid,
            message: "ZeroTier نصب یا در حال اجرا نیست".to_string(),
            ..Default::default()
        });
    }
    let svc = zt_get("/status")?;
    let net = zt_get(&format!("/network/{}", nwid)).ok();
    let peers = zt_get("/peer").ok();
    Ok(parse_status(&svc, net.as_ref(), peers.as_ref(), &nwid))
}

/// Install ZeroTier automatically on Windows (downloads the official MSI and
/// runs it silently; asks for elevation when needed). Other systems get a clear
/// message instead.
pub fn install_service() -> Result<String, String> {
    #[cfg(windows)]
    {
        let dir = store::app_data_dir().join("zerotier");
        let _ = fs::create_dir_all(&dir);
        let msi = dir.join("ZeroTierOne.msi");
        let bytes = crate::api::download_http()
            .get(ZT_MSI_URL)
            .send()
            .map_err(|e| format!("دانلود ZeroTier ممکن نشد: {}", e))?
            .bytes()
            .map_err(|e| format!("دانلود ZeroTier ممکن نشد: {}", e))?;
        if bytes.len() < 100_000 {
            return Err(format!("فایل نصب ZeroTier دانلود نشد؛ از {} نصبش کن.", ZT_DOWNLOAD_URL));
        }
        fs::write(&msi, &bytes).map_err(|e| format!("ذخیره فایل نصب ZeroTier ممکن نشد: {}", e))?;
        let msi_s = msi.to_string_lossy().to_string();
        let mut installed = false;
        if let Ok(out) = std::process::Command::new("msiexec")
            .args(["/i", &msi_s, "/qn", "/norestart"])
            .output()
        {
            installed = out.status.success();
        }
        if !installed {
            // Not elevated: ask Windows for elevation once (UAC prompt).
            let safe = msi_s.replace('\'', "''");
            let ps = format!(
                "Start-Process msiexec -Verb RunAs -Wait -ArgumentList '/i \"{}\" /qn /norestart'",
                safe
            );
            let _ = std::process::Command::new("powershell")
                .args(["-NoProfile", "-Command", &ps])
                .status();
        }
        let deadline = Instant::now() + Duration::from_secs(45);
        while Instant::now() < deadline {
            if api_reachable() && zt_token().is_some() {
                return Ok("ZeroTier نصب و اجرا شد.".to_string());
            }
            std::thread::sleep(Duration::from_secs(1));
        }
        Err(format!("نصب خودکار ZeroTier کامل نشد؛ از {} نصبش کن.", ZT_DOWNLOAD_URL))
    }
    #[cfg(not(windows))]
    {
        Err("نصب خودکار ZeroTier فقط روی ویندوز انجام می‌شود؛ ZeroTier را نصب و اجرا کن.".to_string())
    }
}

/// Make sure this machine is on the virtual LAN: start/install ZeroTier when
/// missing, join the network and wait for an assigned address.
pub fn ensure_connected(nwid: &str, auto_install: bool, wait: Duration) -> Result<LanStatus, String> {
    let nwid = nwid.trim().to_lowercase();
    if !valid_network_id(&nwid) {
        return Err("شناسه شبکه ZeroTier باید ۱۶ رقم هگز باشد.".to_string());
    }
    if !api_reachable() {
        if !auto_install {
            return Err("ZeroTier روی این سیستم نصب یا در حال اجرا نیست.".to_string());
        }
        install_service()?;
    }
    join_network(&nwid)?;
    let deadline = Instant::now() + wait;
    let mut last = LanStatus {
        network_id: nwid.clone(),
        message: "در حال اتصال به شبکه مجازی...".to_string(),
        ..Default::default()
    };
    loop {
        match status(&nwid) {
            Ok(st) => {
                if st.connected() {
                    return Ok(st);
                }
                if st.net_status == "ACCESS_DENIED" || st.net_status == "NOT_FOUND" {
                    return Err(st.message);
                }
                last = st;
            }
            Err(e) => last.message = e,
        }
        if Instant::now() >= deadline {
            return Err(format!("اتصال به شبکه مجازی کامل نشد ({})", last.message));
        }
        std::thread::sleep(Duration::from_millis(600));
    }
}

/// Write the Goldberg LAN settings for one game folder: steam_appid (steam_settings
/// first, then the game root), listening port, the virtual LAN broadcast address and
/// every party peer's ZeroTier IP in custom_broadcasts.txt (so no manual IP entry is
/// needed), and move blocking offline/disable_networking files aside.
pub fn apply_game_lan(
    game_dir: &Path,
    appid: i64,
    broadcast: &str,
    peers: &[String],
    account: &str,
) -> Result<String, String> {
    if !game_dir.is_dir() {
        return Err("پوشه بازی پیدا نشد.".to_string());
    }
    let ss = game_dir.join("steam_settings");
    fs::create_dir_all(&ss).map_err(|e| format!("ساخت steam_settings ممکن نشد: {}", e))?;
    let mut notes: Vec<String> = Vec::new();
    if appid > 0 {
        let a = format!("{}", appid);
        let _ = fs::write(ss.join("steam_appid.txt"), a.as_bytes());
        let _ = fs::write(game_dir.join("steam_appid.txt"), a.as_bytes());
        notes.push(format!("steam_appid {}", appid));
    }
    if !account.trim().is_empty() {
        let _ = fs::write(ss.join("account_name.txt"), account.trim().as_bytes());
    }
    let lp = ss.join("listen_port.txt");
    if !lp.is_file() {
        let _ = fs::write(&lp, format!("{}", GOLDBERG_PORT).as_bytes());
    }
    // Networking blockers: keep a backup beside them so the user can revert.
    for name in ["disable_networking.txt", "offline.txt"] {
        let p = ss.join(name);
        if p.is_file() {
            let bak = ss.join(format!("{}.lanbak", name));
            let _ = fs::rename(&p, &bak);
            notes.push(format!("{} برداشته شد", name));
        }
    }
    let ini = ss.join("configs.main.ini");
    if ini.is_file() {
        if let Ok(text) = fs::read_to_string(&ini) {
            let mut out: Vec<String> = Vec::new();
            let mut changed = false;
            for line in text.lines() {
                let low = line.trim().to_lowercase();
                let on = low.contains("= 1") || low.contains("=1") || low.contains("true");
                if low.starts_with("disable_networking") && on {
                    out.push("disable_networking = 0".to_string());
                    changed = true;
                } else if low.starts_with("offline") && !low.starts_with("offline_") && on {
                    out.push("offline = 0".to_string());
                    changed = true;
                } else {
                    out.push(line.to_string());
                }
            }
            if changed {
                let _ = fs::write(&ini, out.join("\n"));
                notes.push("configs.main.ini".to_string());
            }
        }
    }
    // custom_broadcasts: the subnet broadcast plus every peer's ZeroTier IP.
    let mut adds: Vec<String> = Vec::new();
    let want_bc = if broadcast.trim().is_empty() { "255.255.255.255" } else { broadcast.trim() };
    adds.push(want_bc.to_string());
    for ip in peers {
        let ip = ip.trim();
        if valid_ipv4(ip) && !adds.iter().any(|a| a == ip) {
            adds.push(ip.to_string());
        }
    }
    let cb = ss.join("custom_broadcasts.txt");
    let existing = fs::read_to_string(&cb).unwrap_or_default();
    let (merged, added_lines) = merge_broadcast_lines_many(&existing, &adds);
    if added_lines > 0 && !merged.is_empty() {
        let _ = fs::write(&cb, merged.as_bytes());
        let peer_n = adds.len().saturating_sub(1);
        if peer_n > 0 {
            notes.push(format!("broadcast {} + {} آی‌پی همتاسه", want_bc, peer_n));
        } else {
            notes.push(format!("broadcast {}", want_bc));
        }
    }
    if notes.is_empty() {
        Ok("تنظیمات LAN گلدبرگ از قبل آماده بود.".to_string())
    } else {
        Ok(format!("تنظیمات LAN گلدبرگ نوشته شد ({})", notes.join("، ")))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn network_id_validation() {
        assert!(valid_network_id("8056c2e21c000001"));
        assert!(valid_network_id("ABCDEF0123456789"));
        assert!(!valid_network_id("8056c2e21c00000"));
        assert!(!valid_network_id("8056c2e21c00000z"));
        assert!(!valid_network_id(""));
    }

    #[test]
    fn ipv4_validation() {
        assert!(valid_ipv4("10.147.20.7"));
        assert!(!valid_ipv4("10.147.20"));
        assert!(!valid_ipv4(""));
    }

    #[test]
    fn broadcast_from_cidr() {
        assert_eq!(subnet_broadcast("10.147.20.5/24").as_deref(), Some("10.147.20.255"));
        assert_eq!(subnet_broadcast("192.168.1.10/16").as_deref(), Some("192.168.255.255"));
        assert_eq!(subnet_broadcast("10.0.0.1/32").as_deref(), Some("10.0.0.1"));
        assert_eq!(subnet_broadcast("not-an-ip"), None);
    }

    #[test]
    fn merge_broadcast_no_duplicates() {
        let (a, added) = merge_broadcast_lines("", "10.147.20.255");
        assert!(added);
        assert_eq!(a, "10.147.20.255\n");
        let (b, added2) = merge_broadcast_lines(&a, "10.147.20.255");
        assert!(!added2);
        assert_eq!(b, "10.147.20.255\n");
        let (c, added3) = merge_broadcast_lines("255.255.255.255", "10.147.20.255");
        assert!(added3);
        assert_eq!(c, "255.255.255.255\n10.147.20.255\n");
    }

    #[test]
    fn merge_peers() {
        let peers = vec!["10.147.20.7".to_string(), "10.147.20.9".to_string(), "10.147.20.7".to_string()];
        let (out, n) = merge_broadcast_lines_many("", &peers);
        assert_eq!(n, 2);
        assert_eq!(out, "10.147.20.7\n10.147.20.9\n");
    }

    #[test]
    fn parse_status_json() {
        let svc: Value = serde_json::json!({"online": true, "version": "1.14.0", "address": "abcd1234ef"});
        let net: Value = serde_json::json!({
            "status": "OK",
            "type": "PUBLIC",
            "assignedAddresses": ["fd00::1/88", "10.147.20.5/24"]
        });
        let peers: Value = serde_json::json!([
            {"role": "PLANET", "latency": 40.0, "paths": [{}]},
            {"role": "LEAF", "latency": 12.0, "paths": [{}]},
            {"role": "LEAF", "latency": -1.0, "paths": []}
        ]);
        let st = parse_status(&svc, Some(&net), Some(&peers), "8056c2e21c000001");
        assert!(st.connected());
        assert_eq!(st.ip, "10.147.20.5");
        assert_eq!(st.broadcast, "10.147.20.255");
        assert_eq!(st.peers, 1);
        assert!(st.zt_online);
        assert_eq!(st.zt_version, "1.14.0");

        let st2 = parse_status(&svc, Some(&serde_json::json!({"status": "ACCESS_DENIED"})), None, "8056c2e21c000001");
        assert!(!st2.connected());
        assert!(st2.message.contains("خصوصی"));
    }
}
