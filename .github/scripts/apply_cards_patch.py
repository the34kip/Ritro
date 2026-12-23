#!/usr/bin/env python3
"""One-off patch: Telegram cards/photos for bot results + export cover url fix."""
from pathlib import Path
import re

# --- export script: safe host-only url handling ---
p = Path('Bot/scripts/export_site_library.py')
e = p.read_text(encoding='utf-8')
old = '    if url.startswith("https://ritrohub.ir/") or url.startswith("http://ritrohub.ir/"):\n        url = "/" + url.split("://", 1)[1].split("/", 1)[1]'
new = '    if url.startswith("https://ritrohub.ir/") or url.startswith("http://ritrohub.ir/"):\n        rest = url.split("://", 1)[1]\n        url = "/" + rest.split("/", 1)[1] if "/" in rest else "/"'
assert e.count(old) == 1
p.write_text(e.replace(old, new, 1), encoding='utf-8')

# --- telegram.rs: sendPhoto + sendMediaGroup ---
p = Path('Bot/src/telegram.rs')
t = p.read_text(encoding='utf-8')
end_anchor = '        self.call("sendDocument", &params, DOCUMENT_TIMEOUT)\n    }\n}'
assert t.count(end_anchor) == 1
new_methods = '''        self.call("sendDocument", &params, DOCUMENT_TIMEOUT)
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
}'''
p.write_text(t.replace(end_anchor, new_methods, 1), encoding='utf-8')

# --- bot.rs ---
p = Path('Bot/src/bot.rs')
s = p.read_text(encoding='utf-8')


def rep(old, new, count=1):
    global s
    c = s.count(old)
    assert c == count, (c, old[:80])
    s = s.replace(old, new, count)


rep('    pub source: String,\n    pub score: f64,\n    pub has_file: bool,\n}',
    '    pub source: String,\n    pub cover: String,\n    pub score: f64,\n    pub has_file: bool,\n}')

rep('''            let link = self.post_url(&v);
            let site_url = self.listing_url(&v);
            let source = js(v.get("source")).trim().to_string();
            let id = ji(v.get("id")).unwrap_or(0);
            let hit = Hit {
                id,
                title: title.clone(),
                game: game.clone(),
                link,
                site_url,
                source,
                score: final_score,
                has_file,
            };''', '''            let site_url = self.listing_url(&v);
            let link = { let l = self.post_url(&v); if l.trim().is_empty() { site_url.clone() } else { l } };
            let source = js(v.get("source")).trim().to_string();
            let id = ji(v.get("id")).unwrap_or(0);
            let cover = item_cover(&v);
            let hit = Hit {
                id,
                title: title.clone(),
                game: game.clone(),
                link,
                site_url,
                source,
                cover,
                score: final_score,
                has_file,
            };''')

rep('''    fn post_url(&self, v: &Value) -> String {
        let u = fix_channel_handle(js(v.get("post_url")).trim());
        if u.starts_with("https://") || u.starts_with("http://") { return u; }
        if u.starts_with("t.me/") || u.starts_with("telegram.me/") { return format!("https://{}", u); }
        self.listing_url(v)
    }''', '''    fn post_url(&self, v: &Value) -> String {
        for key in ["post_url", "link"] {
            let raw = fix_channel_handle(js(v.get(key)).trim());
            if raw.is_empty() { continue; }
            if raw.starts_with("https://") || raw.starts_with("http://") { return raw; }
            if raw.starts_with("t.me/") || raw.starts_with("telegram.me/") { return format!("https://{}", raw); }
        }
        self.listing_url(v)
    }''')

rep('''    fn listing_url(&self, v: &Value) -> String {
        let u = js(v.get("url"));
        if u.starts_with("http://") || u.starts_with("https://") { return u; }
        format!("{}/{}", self.cfg.site_base.trim_end_matches('/'), ji(v.get("id")).unwrap_or(0))
    }''', '''    fn listing_url(&self, v: &Value) -> String {
        let u = js(v.get("url")).trim().to_string();
        let base = self.cfg.site_base.trim_end_matches('/');
        if u.starts_with("http://") || u.starts_with("https://") {
            let rest = u.split("://", 1).nth(1).unwrap_or("");
            let has_path = rest.split('/').nth(1).map(|p| !p.is_empty()).unwrap_or(false);
            if has_path { return u; }
        }
        format!("{}/{}", base, ji(v.get("id")).unwrap_or(0))
    }''')

helpers = '''const FALLBACK_COVER: &str = "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/fallback.webp";

fn item_cover(v: &Value) -> String {
    for key in ["cover", "image", "cover_url"] {
        let u = js(v.get(key)).trim().to_string();
        if u.starts_with("https://") || u.starts_with("http://") {
            return u;
        }
    }
    if let Some(images) = v.get("images").and_then(|x| x.as_array()) {
        for image in images {
            let u = image.as_str().unwrap_or("").trim();
            if u.starts_with("https://") || u.starts_with("http://") {
                return u.to_string();
            }
        }
    }
    if let Some(appid) = ji(v.get("steam_appid")) {
        if appid > 0 {
            return format!("https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/steam/{}.webp", appid);
        }
    }
    FALLBACK_COVER.to_string()
}

fn hit_link(h: &Hit) -> String {
    if !h.link.trim().is_empty() {
        h.link.trim().to_string()
    } else if !h.site_url.trim().is_empty() {
        h.site_url.trim().to_string()
    } else {
        String::new()
    }
}

fn hit_caption(h: &Hit) -> String {
    let title = clip_first(h.title.trim(), 90);
    let source = if h.source.trim().is_empty() { "کانال تلگرام".to_string() } else { h.source.trim().to_string() };
    let link = hit_link(h);
    let mut cap = title;
    if !source.is_empty() {
        cap.push_str(&format!("\\nاز {}", source));
    }
    if !link.is_empty() {
        cap.push_str(&format!("\\n{}", link));
    }
    cap
}

fn send_cards(api: &Api, chat: &str, hits: &[Hit], mid: Option<i64>) -> bool {
    if hits.is_empty() {
        return false;
    }
    let cards: Vec<(String, String)> = hits
        .iter()
        .map(|h| {
            let cover = if h.cover.trim().is_empty() { FALLBACK_COVER.to_string() } else { h.cover.clone() };
            (cover, hit_caption(h))
        })
        .collect();
    if cards.len() == 1 {
        let (photo, cap) = &cards[0];
        let o = api.send_photo(chat, photo, cap, mid);
        if o.ok {
            return true;
        }
        if photo != FALLBACK_COVER {
            let o2 = api.send_photo(chat, FALLBACK_COVER, cap, mid);
            if o2.ok {
                return true;
            }
        }
        return false;
    }
    let o = api.send_media_group(chat, &cards, mid);
    if o.ok {
        return true;
    }
    let mut any = false;
    for (photo, cap) in cards.iter() {
        let mut r = api.send_photo(chat, photo, cap, None);
        if !r.ok && photo != FALLBACK_COVER {
            r = api.send_photo(chat, FALLBACK_COVER, cap, None);
        }
        if r.ok {
            any = true;
        }
        if r.retry_after > 0 {
            std::thread::sleep(Duration::from_secs(r.retry_after as u64 + 1));
        }
    }
    any
}

fn query_game(text: &str) -> String {'''
rep('fn query_game(text: &str) -> String {', helpers)

rep('''        let q = args.trim();
        let mut results = 0usize;
        let mut retry_after = 0i64;
        let (body, preview, sent) = if !q.is_empty() {
            let hits = app.search_site(q, 5);
            results = hits.len();
            let mut body = format_reply(app, &hits);
            let urls: Vec<String> = hits.iter().map(|h| h.link.clone()).collect();
            let mut preview = preview_url_from_body(&body, &urls);
            let mut sent = false;
            let (line_opt, retry) = deliver(app, api, &chat_id, q, mid);
            retry_after = retry;
            if let Some(line) = line_opt { body = line; preview.clear(); sent = true; }
            (body, preview, sent)
        } else { (overview(app), String::new(), false) };''', '''        let q = args.trim();
        let mut results = 0usize;
        let mut retry_after = 0i64;
        let (body, preview, sent) = if !q.is_empty() {
            let hits = app.search_site(q, 5);
            results = hits.len();
            let mut body = format_reply(app, &hits);
            let mut preview = String::new();
            let mut sent = false;
            let (line_opt, retry) = deliver(app, api, &chat_id, q, mid);
            retry_after = retry;
            if let Some(line) = line_opt { body = line; sent = true; }
            if !hits.is_empty() {
                send_cards(api, &chat_id, &hits, mid);
            } else if sent {
                let _ = api.send_photo(&chat_id, FALLBACK_COVER, &body, mid);
            }
            (body, preview, sent)
        } else { (overview(app), String::new(), false) };''')

rep('''        let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
        let mut results = 0usize;
        let (body, preview, sent) = if let Some(line) = line_opt { (line, String::new(), true) } else {
            let hits = app.search_site(&game, 3);
            results = hits.len();
            let body = format_reply(app, &hits);
            let urls: Vec<String> = hits.iter().map(|h| h.link.clone()).collect();
            let prev = preview_url_from_body(&body, &urls);
            (body, prev, false)
        };''', '''        let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
        let hits = app.search_site(&game, 3);
        let results = hits.len();
        if !hits.is_empty() {
            send_cards(api, &chat_id, &hits, mid);
        } else if let Some(ref line) = line_opt {
            let _ = api.send_photo(&chat_id, FALLBACK_COVER, line, mid);
        }
        let (body, preview, sent) = if let Some(line) = line_opt { (line, String::new(), true) } else {
            let body = format_reply(app, &hits);
            (body, String::new(), false)
        };''')

rep('''    let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
    if let Some(line) = line_opt {
        let mut rec = send(app, api, &chat_id, &line, mid, "", "private_query", Some(game.clone()));''', '''    let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
    if let Some(line) = line_opt {
        let cover = app.search_site(&game, 1).first().map(|h| h.cover.clone()).unwrap_or_else(|| FALLBACK_COVER.to_string());
        if !api.send_photo(&chat_id, &cover, &line, mid).ok && cover != FALLBACK_COVER {
            let _ = api.send_photo(&chat_id, FALLBACK_COVER, &line, mid);
        }
        let mut rec = send(app, api, &chat_id, &line, mid, "", "private_query", Some(game.clone()));''')

rep('''    let hits = app.search_site(&game, 5);
    let results = hits.len();
    let body = format_reply(app, &hits);
    let urls: Vec<String> = hits.iter().map(|h| h.link.clone()).collect();
    let preview = preview_url_from_body(&body, &urls);
    let rec = send(app, api, &chat_id, &body, mid, &preview, "private_query", Some(game.clone()));''', '''    let hits = app.search_site(&game, 5);
    let results = hits.len();
    let body = format_reply(app, &hits);
    if !hits.is_empty() {
        send_cards(api, &chat_id, &hits, mid);
    }
    let rec = send(app, api, &chat_id, &body, mid, "", "private_query", Some(game.clone()));''')

# test literals: add cover field to Hit { ... } lines
lines = s.split('\n')
for i, line in enumerate(lines):
    if 'Hit { id:' in line and 'score:' in line and 'cover:' not in line:
        lines[i] = line.replace('score:', 'cover: FALLBACK_COVER.into(), score:', 1)
s = '\n'.join(lines)

new_test = '''        let _ = std::fs::remove_file(&path);
    }

    #[test]
    fn every_hit_has_cover_and_link() {
        let path = std::env::temp_dir().join(format!("ritro_bot_covers_{}.json", std::process::id()));
        let data = json!({"items": [
            {"id": 1, "title": "فارسی ساز Far Cry 5", "game": "Far Cry 5", "url": "https://ritrohub.ir/far-cry-5/Localization/1", "cover": "https://cdn.jsdelivr.net/gh/the34kip/ritro-images@main/covers/steam/552520.webp", "source": "بازی پارس", "is_release": true},
            {"id": 2, "title": "فارسی ساز Far Cry 4", "game": "Far Cry 4", "url": "https://ritrohub.ir/far-cry-4/Localization/2", "source": "ارچاتک", "is_release": true}
        ]});
        std::fs::write(&path, data.to_string()).unwrap();
        let app = App::new(test_config(&path));
        let hits = app.search_hits("Far Cry", 5);
        assert_eq!(hits.len(), 2);
        for h in &hits {
            assert!(hit_link(h).starts_with("https://"));
            assert!(h.cover.starts_with("https://cdn.jsdelivr.net/"));
            assert!(hit_caption(h).contains(&hit_link(h)));
        }
        let _ = std::fs::remove_file(&path);
    }
}'''
rep('        let _ = std::fs::remove_file(&path);\n    }\n}', new_test)

p.write_text(s, encoding='utf-8')
print('cards patch applied')
