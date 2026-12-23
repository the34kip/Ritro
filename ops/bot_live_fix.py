#!/usr/bin/env python3
from pathlib import Path


# --- Bot/src/bot.rs ---
p = Path('Bot/src/bot.rs')
s = p.read_text()
s = s.replace('use crate::archive::preview_url_from_body;', 'use crate::archive::{preview_url_from_body, live_search, LiveHit};', 1)
old_search = '''    pub fn search_site(&self, q: &str, limit: usize) -> Vec<Hit> {
        self.search_hits(q, limit)
    }
    pub fn search_report(&self, q: &str) -> (usize, String) {
        let hits = self.search_hits(q, 8);
        let mut lines = vec![format!("query: {}", q), format!("results: {}", hits.len())];
        for h in &hits {
            lines.push(format!("- {} | {} | source={} | score={:.3} | file={}", h.title, h.link, h.source, h.score, h.has_file));
        }
        lines.push("reply:".to_string());
        lines.push(format_reply(self, &hits));
        (hits.len(), lines.join("\\n"))
    }'''
new_search = '''    pub fn search_live(&self, q: &str, limit: usize) -> Vec<Hit> {
        live_search(&self.cfg, q, limit.max(1)).into_iter().map(hit_from_live).collect()
    }
    pub fn search_site(&self, q: &str, limit: usize) -> Vec<Hit> {
        let hits = self.search_hits(q, limit);
        if !hits.is_empty() {
            return hits;
        }
        self.search_live(q, limit)
    }
    pub fn search_report(&self, q: &str) -> (usize, String) {
        let local = self.search_hits(q, 8);
        let used_live = local.is_empty();
        let hits = if used_live { self.search_live(q, 8) } else { local };
        let mut lines = vec![format!("query: {}", q), format!("results: {}", hits.len()), format!("live_channel_search: {}", used_live)];
        for h in &hits {
            lines.push(format!("- {} | {} | source={} | score={:.3} | file={}", h.title, h.link, h.source, h.score, h.has_file));
        }
        lines.push("reply:".to_string());
        lines.push(format_reply(self, &hits));
        (hits.len(), lines.join("\\n"))
    }'''
assert old_search in s, 'search block not found'
s = s.replace(old_search, new_search, 1)
marker = 'fn hit_link(h: &Hit) -> String {'
addition = '''fn hit_from_live(h: LiveHit) -> Hit {
    let channel = h.channel.trim().trim_start_matches('@').to_string();
    let game = h.game.trim().to_string();
    let title = if game.is_empty() {
        format!("فارسی‌ساز {}", if channel.is_empty() { "کانال تلگرام" } else { &channel })
    } else {
        format!("فارسی‌ساز {}", game)
    };
    let source = if channel.is_empty() { "کانال تلگرام".to_string() } else { format!("@{}", channel) };
    let cover = if h.photo.trim().is_empty() { FALLBACK_COVER.to_string() } else { h.photo.clone() };
    Hit {
        id: h.id,
        title,
        game,
        link: h.url,
        site_url: String::new(),
        source,
        cover,
        score: 0.8,
        has_file: false,
    }
}

'''
if 'fn hit_from_live' not in s:
    assert marker in s
    s = s.replace(marker, addition + marker, 1)
s = s.replace('let cover = app.search_site(&game, 1).first().map(|h| h.cover.clone()).unwrap_or_else(|| FALLBACK_COVER.to_string());', 'let cover = app.search_hits(&game, 1).first().map(|h| h.cover.clone()).unwrap_or_else(|| FALLBACK_COVER.to_string());', 1)
old_group = '''        let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
        let hits = app.search_site(&game, 3);
        let results = hits.len();'''
new_group = '''        let (line_opt, retry_after) = deliver(app, api, &chat_id, &game, mid);
        let local_hits = app.search_hits(&game, 3);
        let hits = if local_hits.is_empty() && line_opt.is_none() { app.search_live(&game, 3) } else { local_hits };
        let results = hits.len();'''
if old_group in s:
    s = s.replace(old_group, new_group, 1)
test_marker = '''    #[test]
    fn every_hit_has_cover_and_link() {'''
new_test = '''    #[test]
    fn live_hit_has_direct_link_and_cover() {
        let hit = hit_from_live(LiveHit {
            id: 56,
            url: "https://t.me/Archatech_farsisaz/56".into(),
            game: "Hollow Knight".into(),
            channel: "Archatech_farsisaz".into(),
            photo: "https://cdn4.telegram-cdn.org/file/a.jpg".into(),
        });
        assert_eq!(hit.link, "https://t.me/Archatech_farsisaz/56");
        assert_eq!(hit.source, "@Archatech_farsisaz");
        assert_eq!(hit.cover, "https://cdn4.telegram-cdn.org/file/a.jpg");
        let cap = hit_caption(&hit);
        assert!(cap.contains("https://t.me/Archatech_farsisaz/56"));
        assert!(cap.contains("از @Archatech_farsisaz"));
        let no_photo = hit_from_live(LiveHit {
            id: 7,
            url: "https://t.me/NexusGamesIR/7".into(),
            game: "".into(),
            channel: "".into(),
            photo: "".into(),
        });
        assert_eq!(no_photo.cover, FALLBACK_COVER);
        assert!(hit_caption(&no_photo).contains("https://t.me/NexusGamesIR/7"));
    }

    #[test]
    fn every_hit_has_cover_and_link() {'''
if 'fn live_hit_has_direct_link_and_cover' not in s:
    assert test_marker in s
    s = s.replace(test_marker, new_test, 1)
p.write_text(s)

# --- Bot/scripts/export_site_library.py ---
p = Path('Bot/scripts/export_site_library.py')
s = p.read_text()
s = s.replace('MAX_ITEMS = 1000', 'MAX_ITEMS = 2000', 1)
if 'BOT_ONLY_PREFIX' not in s:
    s = s.replace('STEAM_COVER_URL = CDN_BASE + "covers/steam/%d.webp"', 'STEAM_COVER_URL = CDN_BASE + "covers/steam/%d.webp"\nBOT_ONLY_PREFIX = "bot_only_tg_post"', 1)
old_rows = '''    rows = [
        r
        for r in all_rows
        if r.status == "approved" and r.kind in kinds
    ]'''
if old_rows in s:
    s = s.replace(old_rows, '    rows = [r for r in all_rows if bot_visible(r, kinds)]', 1)
if 'def bot_visible' not in s:
    func = '''def bot_visible(row, kinds) -> bool:
    """Approved localizations plus bot-only hidden Telegram-post ones."""
    if str(getattr(row, "kind", "") or "") not in kinds:
        return False
    status = str(getattr(row, "status", "") or "")
    note = str(getattr(row, "moderation_note", "") or "")
    return status == "approved" or (status == "unpublished" and note.startswith(BOT_ONLY_PREFIX))


'''
    s = s.replace('def build_payload(db, kinds: list[str]) -> dict:', func + 'def build_payload(db, kinds: list[str]) -> dict:', 1)
p.write_text(s)

# --- .github/workflows/bot.yml ---
p = Path('.github/workflows/bot.yml')
s = p.read_text()
start_marker = '      - name: Keep freshly synced listings from the repo'
end_marker = '      - name: Fetch source channel previews'
if start_marker in s:
    start = s.index(start_marker)
    end = s.index(end_marker)
    new_step = '''      - name: Keep freshest listings between cache and repo
        run: |
          python3 - <<'PYY'
          import json, os, subprocess
          cur = 'data/rit_bot_site_library.json'
          cur_count = 0
          if os.path.exists(cur):
              try:
                  cur_count = len(json.load(open(cur, encoding='utf-8')).get('items') or [])
              except Exception:
                  cur_count = 0
          raw = subprocess.run(['git', 'show', 'HEAD:Bot/data/rit_bot_site_library.json'], capture_output=True, text=True)
          repo_count = 0
          if raw.returncode == 0:
              try:
                  repo_count = len(json.loads(raw.stdout).get('items') or [])
              except Exception:
                  repo_count = 0
          if raw.returncode == 0 and repo_count >= cur_count:
              open(cur, 'w', encoding='utf-8').write(raw.stdout)
              print(f"listings from repo: {repo_count}")
          else:
              print(f"keeping cached listings: {cur_count}")
          PYY

'''
    s = s[:start] + new_step + s[end:]
    p.write_text(s)

# --- python test ---
Path('Bot/scripts/test_export_visibility.py').write_text('''from types import SimpleNamespace

import export_site_library as ex


def row(status, kind="localization", note=""):
    return SimpleNamespace(status=status, kind=kind, moderation_note=note)


def test_bot_visible_includes_approved_and_hidden_tg_posts():
    assert ex.bot_visible(row("approved"), ["localization"])
    assert ex.bot_visible(row("unpublished", note="bot_only_tg_post | hidden from site"), ["localization"])
    assert not ex.bot_visible(row("pending"), ["localization"])
    assert not ex.bot_visible(row("unpublished", note="other reason"), ["localization"])
    assert not ex.bot_visible(row("approved", kind="game"), ["localization"])
''', encoding='utf-8')
print('patched')
