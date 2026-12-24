mod archive;
mod auth;
mod bot;
mod config;
mod insights;
mod telegram;
mod text;

use crate::bot::App;
use crate::config::Config;
use crate::telegram::Api;
use serde_json::json;
use std::path::PathBuf;

fn print_help() {
    println!("ربات ریت (Ritro_peak_bot) - نسخه فارسی ساز یاب");
    println!("  cargo run --release                 اجرای کامل با long polling");
    println!("  cargo run --release -- --check      getMe و ثبت دستورات");
    println!("  cargo run --release -- --once       یک دور getUpdates و خروج");
    println!("  cargo run --release -- --sync       یک دور همگام سازی با سایت");
    println!("  cargo run --release -- --search Q   جستجوی آزمایشی روی فهرست‌ها");
    println!("  cargo run --release -- --insights   گزارش استفاده ربات از فایل insights");
}

fn token_source() -> &'static str {
    let has = |name: &str| {
        std::env::var(name)
            .map(|v| !v.trim().is_empty())
            .unwrap_or(false)
    };
    if has("RIT_BOT_TOKEN") {
        "env:RIT_BOT_TOKEN"
    } else if has("RIT_TELEGRAM_TOKEN") {
        "env:RIT_TELEGRAM_TOKEN"
    } else {
        ""
    }
}

fn run_check(cfg: &Config) -> i32 {
    if cfg.token.trim().is_empty() {
        println!("توکن نیست: RIT_BOT_TOKEN یا RIT_TELEGRAM_TOKEN را روی سرور تنظیم کن.");
        return 2;
    }
    let api = Api::new(&cfg.token, &cfg.proxy);
    let me = api.call("getMe", &[], 15);
    if !me.ok {
        println!("getMe ناموفق: {}", me.error);
        return 1;
    }
    let account = me.result.as_ref();
    let username = account
        .and_then(|r| r.get("username"))
        .and_then(|v| v.as_str())
        .unwrap_or("");
    let first_name = account
        .and_then(|r| r.get("first_name"))
        .and_then(|v| v.as_str())
        .unwrap_or("");
    println!("bot: @{} ({})", username, first_name);
    let ok = bot::register_commands(&api);
    println!(
        "enabled: {} (token: {})",
        if cfg.enabled { "yes" } else { "no" },
        token_source()
    );
    let webhook = bot::delete_webhook(&api);
    println!("deleteWebhook: {}", if webhook { "ok" } else { "failed" });
    if ok {
        0
    } else {
        1
    }
}

fn run_once(app: &std::sync::Arc<App>) -> i32 {
    if app.cfg.token.trim().is_empty() {
        println!("توکن نیست: RIT_BOT_TOKEN یا RIT_TELEGRAM_TOKEN را روی سرور تنظیم کن.");
        return 2;
    }
    let api = Api::new(&app.cfg.token, &app.cfg.proxy);
    let outcome = api.call(
        "getUpdates",
        &[
            ("timeout".to_string(), "0".to_string()),
            ("allowed_updates".to_string(), "[\"message\"]".to_string()),
        ],
        20,
    );
    if !outcome.ok {
        println!("getUpdates ناموفق: {}", outcome.error);
        return 1;
    }
    let updates = outcome
        .result
        .as_ref()
        .and_then(|r| r.as_array())
        .cloned()
        .unwrap_or_default();
    println!("updates: {}", updates.len());
    app.load_library(false);
    for update in updates.iter() {
        let record = bot::handle_update(app, &api, update);
        println!(
            "action={} ok={} game={:?}",
            record.action, record.ok, record.game
        );
    }
    0
}

fn main() {
    let cfg = Config::from_env();
    let args: Vec<String> = std::env::args().collect();
    let mut check = false;
    let mut once = false;
    let mut sync = false;
    let mut search: Option<String> = None;
    let mut insights_mode = false;
    let mut index = 1usize;
    while index < args.len() {
        match args[index].as_str() {
            "--check" => check = true,
            "--once" => once = true,
            "--sync" => sync = true,
            "--insights" => insights_mode = true,
            "--search" => {
                if index + 1 < args.len() {
                    search = Some(args[index + 1].clone());
                    index += 1;
                }
            }
            "--help" | "-h" => {
                print_help();
                return;
            }
            _ => {}
        }
        index += 1;
    }
    if insights_mode {
        let path = if cfg.insights_file.trim().is_empty() {
            cfg.data_dir().join("insights.jsonl")
        } else {
            PathBuf::from(cfg.insights_file.trim())
        };
        println!("{}", insights::report(&path));
        std::process::exit(0);
    }
    if check {
        std::process::exit(run_check(&cfg));
    }
    let app = App::new(cfg);
    if let Some(query) = search {
        let (count, report) = app.search_report(&query);
        println!("{}", report);
        std::process::exit(if count > 0 { 0 } else { 1 });
    }
    if once {
        std::process::exit(run_once(&app));
    }
    if sync {
        let report = app.sync_with_site();
        println!(
            "{}",
            json!({
                "ok": report.ok,
                "error": report.error,
                "archive": report.archive,
                "library": report.library,
                "listings": report.listings,
                "server_time": report.server_time,
            })
        );
        std::process::exit(if report.ok { 0 } else { 1 });
    }
    if app.cfg.token.trim().is_empty() {
        println!("توکن نیست: RIT_BOT_TOKEN یا RIT_TELEGRAM_TOKEN را روی سرور تنظیم کن.");
        std::process::exit(2);
    }
    bot::run_poll_loop(app);
}
