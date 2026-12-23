#!/usr/bin/env python3
"""One-off source patch for the Ritro bot (run by bot-patch workflow; removed after use)."""
from pathlib import Path
import re

p = Path('Bot/src/bot.rs')
s = p.read_text(encoding='utf-8')


def rep(old, new):
    global s
    assert s.count(old) == 1, (s.count(old), old[:80])
    s = s.replace(old, new, 1)


rep('''    let clean_msg = strip_bot_mention(&text);
    let addressed = reply_bot(msg) || text.to_lowercase().contains(&format!("@{}", BOT_USERNAME.to_lowercase()));
    if in_group {''', '''    let clean_msg = strip_bot_mention(&text);
    if in_group {''')

s, n = re.subn(
    r'if in_group \{\n\s*//[^\n]*\n(\s*)let requested = \{',
    'if in_group {\n        // Groups: only a clear finder request about فارسی‌ساز gets an answer; reply/@mention alone stays private-chat only.\n\\1let requested = {',
    s,
    count=1,
)
assert n == 1, n

rep('        if !addressed && !requested { return Record::ignored("not_addressed"); }',
    '        if !requested { return Record::ignored("not_addressed"); }')

rep(
    'pub fn handle_update(app: &Arc<App>, api: &Api, update: &Value) -> Record {',
    'pub fn is_group_finder_request(text: &str) -> bool {\n'
    '    let clean = strip_bot_mention(text);\n'
    '    let (req, g) = analyse_message(&clean);\n'
    '    req && !g.is_empty() && has_query_letters(&g)\n'
    '}\n\n'
    'pub fn handle_update(app: &Arc<App>, api: &Api, update: &Value) -> Record {',
)

rep('fn reply_bot(msg: &Value) -> bool {',
    '#[allow(dead_code)]\nfn reply_bot(msg: &Value) -> bool {')

rep('''    fn post_url(&self, v: &Value) -> String {
        let u = js(v.get("post_url"));
        if u.starts_with("https://t.me/") || u.starts_with("http://t.me/") { return u; }
        self.listing_url(v)
    }''', '''    fn post_url(&self, v: &Value) -> String {
        let u = fix_channel_handle(js(v.get("post_url")).trim());
        if u.starts_with("https://") || u.starts_with("http://") { return u; }
        if u.starts_with("t.me/") || u.starts_with("telegram.me/") { return format!("https://{}", u); }
        self.listing_url(v)
    }''')

rep('fn escape_md(text: &str) -> String {', '''/// Fixes old Archatech channel links (t.me/Archatechfarsisaz/... -> t.me/Archatech_farsisaz/...).
pub fn fix_channel_handle(url: &str) -> String {
    let mut out = url.to_string();
    loop {
        let lower = out.to_ascii_lowercase();
        let pos = match lower.find("archatehfarsisaz") {
            Some(p) => p,
            None => break,
        };
        let prefix_start = match lower[..pos].rfind("t.me/") {
            Some(p) => Some(p + 5),
            None => lower[..pos].rfind("telegram.me/").map(|p| p + 12),
        };
        let inside_link = match prefix_start {
            Some(start) => !lower[start..pos].contains('/'),
            None => false,
        };
        if !inside_link { break; }
        out.replace_range(pos..pos + "archatehfarsisaz".len(), "Archatech_farsisaz");
    }
    out
}

fn escape_md(text: &str) -> String {''')

rep('''        let _ = std::fs::remove_file(&path);
    }
}''', '''        let _ = std::fs::remove_file(&path);
    }

    #[test]
    fn archatech_channel_links_are_canonical() {
        assert_eq!(fix_channel_handle("https://t.me/Archatechfarsisaz/109"), "https://t.me/Archatech_farsisaz/109");
        assert_eq!(fix_channel_handle("https://t.me/Archatech_farsisaz/109"), "https://t.me/Archatech_farsisaz/109");
        assert_eq!(fix_channel_handle("t.me/archatehfarsisaz/56"), "t.me/Archatech_farsisaz/56");
    }

    #[test]
    fn group_only_answers_finder_requests() {
        assert!(is_group_finder_request("فارسی ساز GTA رو داری؟"));
        assert!(is_group_finder_request("@Ritro_peak_bot فارسی ساز Far Cry رو داری؟"));
        assert!(!is_group_finder_request("سلام"));
        assert!(!is_group_finder_request("باشه ممنون"));
        assert!(!is_group_finder_request("عجب بازی خوبی بود"));
    }

    #[test]
    fn query_game_drops_sale_word() {
        assert_eq!(query_game("فروش Far Cry"), "far cry");
        assert_eq!(query_game("فروش فارسی‌ساز Far Cry 5"), "far cry 5");
    }
}''')

p.write_text(s, encoding='utf-8')

# --- text.rs ---
p = Path('Bot/src/text.rs')
t = p.read_text(encoding='utf-8')


def trep(old, new):
    global t
    assert t.count(old) == 1, (t.count(old), old[:80])
    t = t.replace(old, new, 1)


trep('const HEAD_FILLERS: [&str; 41] = [', 'const HEAD_FILLERS: [&str; 42] = [')
idx = t.find('const HEAD_FILLERS')
end = t.find('\n];', idx)
assert idx > 0 and end > idx
t = t[:end] + '\n    "فروش",' + t[end:]

trep('const TAIL_FILLERS: [&str; 19] = [', 'const TAIL_FILLERS: [&str; 20] = [')
idx = t.find('const TAIL_FILLERS')
end = t.find('\n];', idx)
assert idx > 0 and end > idx
t = t[:end] + '\n    "فروش",' + t[end:]

trep('''    if query_token.chars().count() < 3 || candidate_token.chars().count() < 3 {
        return 0.0;
    }''', '''    if query_token.chars().count() < 3 || candidate_token.chars().count() < 3 {
        if query_token.chars().count() >= 2
            && candidate_token.chars().count() >= 2
            && (candidate_token.starts_with(query_token) || query_token.starts_with(candidate_token))
        {
            return 0.7;
        }
        return 0.0;
    }''')

p.write_text(t, encoding='utf-8')

# --- archive.rs ---
p = Path('Bot/src/archive.rs')
a = p.read_text(encoding='utf-8')
assert a.count('return m.as_str().to_string();') == 1
a = a.replace('return m.as_str().to_string();', 'return crate::bot::fix_channel_handle(m.as_str());', 1)
p.write_text(a, encoding='utf-8')
print('patch applied')
