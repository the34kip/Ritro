#!/usr/bin/env python3
"""Strengthen the bot search noise filter: drop edits, clips, performance videos, tutorials and news posts."""
import pathlib
import sys

ARCHIVE = pathlib.Path("Bot/src/archive.rs")
BOT = pathlib.Path("Bot/src/bot.rs")

NEW_NOISE = r'''fn re_news_hard() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)تفاوت|تأثیر|تاثیر|بررسی|دلیل|اخبار|خبرگزاری|تریلر|تیزر|مقایسه|بهترین|بدترین|بنچمارک|benchmark|dlss|fsr|ray[-\s]*trac\w*|raytraced|ری\s*تریسینگ|گیم\s*پلی|گیم‌پلی|تغییرات|دوبله|صداگذاری|ریویو|نقد").unwrap())
}
/// عنوان خبری (رایگان شد، کرک شد، بزودی، پیش‌فروش…) وقتی فایل همراهش نیست.
fn re_news_title() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)رایگان\s*شد|کرک\s*شد|کرک\s+شده|توسط\s+[A-Za-z0-9_]+\s+کرک|لو\s*رفت|لیک\s*شد|خبر\s*فوری|#خبر|تاریخ\s*انتشار|بزودی|به\s*زودی|پیش[\s\u{200c}]*فروش|تخفیف|حراج|فروشگاه\s*epic|epic\s*games|در\s*کانال\s*قرار\s*دارد").unwrap())
}
/// ادیت، کلیپ، میم و ویدیوی ساده؛ فارسی‌ساز قابل دانلود نیست.
fn re_edit_hard() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)ادیت|فان[\s\u{200c}]*ادیت|کلیپ|\bمیم\b|\bطنز\b|خنده[\s\u{200c}]*دار|(?:^|[^a-z])(?:edits?|clips?|montage|memes?|funny|reels?|tiktok|short\s+video)(?:[^a-z]|$)|ویدیو|ویدئو").unwrap())
}
/// ویدیوی محض عملکرد/فریم روی گوشی و کنسول، نه پست دانلود.
fn re_perf_hard() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)فریم|frame\s*rate|fps|بنچمارک|benchmark|نرخ\s*فریم|فریم[\s\u{200c}]*ریت|آیفون|iphone|روی\s*(?:موبایل|گوشی|لپ[\s\u{200c}]*تاپ|کنسول|ps[45]|xbox|اندروید)|با\s*\d+\s*فریم|اجرا\s*(?:شد|میشه|می‌شه|در\s*حال)|تست\s*(?:گرافیک|عملکرد|بازی)|گرافیک\s*روی|(?:ultra|low|high)\s*\d+\s*fps").unwrap())
}
/// آموزش و راهنمای نصب/استفاده؛ خود فایل فارسی‌ساز نیست.
fn re_tutorial_hard() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)آموزش|اموزش|tutorial|how\s*to|راهنمای\s*(?:نصب|دانلود|استفاده|کامل)|چطور|طریقه\s*(?:نصب|دانلود|استفاده)|نصب\s*و\s*راه[\s\u{200c}]*اندازی").unwrap())
}
fn re_news_soft() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)حجم|تبدیل|نظرسنجی|لو\s*رفت|\bلیک\b|leak|crack|تاریخ\s*انتشار|پیش[\s\u{200c}]*فروش|pre[\s-]*order|تخفیف|حراج|discount|بزودی|به\s*زودی|رایگان|epic\s*games|فروشگاه").unwrap())
}
fn re_download() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"(?i)دانلود|فایل|لینک|نسخه|\.(?:rar|zip|7z|part\d)|پیوست|دریافت").unwrap())
}

/// پست خبری، ادیت/کلیپ، ویدیوی فریم‌گیری، آموزشی یا میم، فارسی‌ساز قابل دانلود نیست.
pub fn is_noise_post(title: &str, full: &str, has_file: bool) -> bool {
    if re_news_hard().is_match(title)
        || re_edit_hard().is_match(title)
        || re_perf_hard().is_match(title)
        || re_tutorial_hard().is_match(title)
    {
        return true;
    }
    if re_news_title().is_match(title) && !has_file {
        return true;
    }
    if has_file || re_download().is_match(full) {
        return false;
    }
    // بدون هیچ نشانه دانلود در متن، متن خبری/ادیتی/آموزشی هم پذیرفته نیست.
    if re_news_hard().is_match(full)
        || re_edit_hard().is_match(full)
        || re_perf_hard().is_match(full)
        || re_tutorial_hard().is_match(full)
    {
        return true;
    }
    re_news_soft().is_match(full) || re_news_soft().is_match(title)
}

'''

NEW_LIVE_FILTER = '''        let has_rel = has_localization_marker(&post.text);
        let download = post.has_file || re_download().is_match(&post.text);
        // فقط پست دانلود/معرفی فارسی‌ساز؛ ادیت، کلیپ و ویدیوی «اجرا روی گوشی» جواب نیست.
        if !has_rel && !download {
            continue;
        }'''

NEW_ARCHIVE_TESTS = r'''
    #[test]
    fn edits_performance_tutorials_and_news_are_noise() {
        assert!(is_noise_post("ادیت از Red Dead Redemption", "ادیت از Red Dead Redemption", false));
        assert!(is_noise_post("Red Dead Redemption 2 روی iphone 18 با 30 فریم اجرا", "Red Dead Redemption 2", false));
        assert!(is_noise_post("فارسی‌ساز GTA V روی iPhone 18 با 50 فریم", "دانلود", true));
        assert!(is_noise_post("آموزش نصب فارسی ساز Hollow Knight", "راهنمای نصب", false));
        assert!(is_noise_post("فارسی‌ساز Out of Sight در فروشگاه Epic Games رایگان شد!", "لینک دریافت بازی", false));
        assert!(is_noise_post("فارسی ساز FarCry 5 بزودی منتشر میشود", "خبر", false));
        assert!(!is_noise_post("فارسی ساز GTA V", "نسخه 1.2 فایل", false));
        assert!(!is_noise_post("فارسی ساز Hollow Knight", "برای PC", true));
        assert!(!is_noise_post("فارسی‌ساز فارسی‌ساز کامل Modern Warfare 4 منتشر شد!", "فارسی‌ساز کامل", true));
        assert!(!is_noise_post("فارسی‌ساز ULTRAKILL", "کانال فارسی ساز رایگان لینک دانلود", false));
    }

    #[test]
    fn live_search_skips_edits_and_keeps_download_post() {
        let page = r#"
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="NoiseChan/1">
<div class="tgme_widget_message_text js-message_text">ادیت از Red Dead Redemption 2</div>
</div></div>
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="NoiseChan/2">
<div class="tgme_widget_message_text js-message_text">Red Dead Redemption 2 روی iphone 18 با 30 فریم اجرا</div>
</div></div>
<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="NoiseChan/3">
<div class="tgme_widget_message_text js-message_text">فارسی ساز Red Dead Redemption 2<br>دانلود: https://t.me/NoiseChan/3</div>
</div></div>
"#;
        let posts = parse_posts(page, "NoiseChan");
        assert_eq!(posts.len(), 3);
        let hits = score_posts("Red Dead Redemption 2", "NoiseChan", &posts, 5);
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].url, "https://t.me/NoiseChan/3");
    }
'''

NEW_BOT_TEST = r'''
    #[test]
    fn search_filter_drops_edits_performance_and_news_posts() {
        let path = std::env::temp_dir().join(format!("ritro_bot_noise_{}.json", std::process::id()));
        let data = json!({"items": [
            {"id": 101, "title": "ادیت از Red Dead Redemption 2", "game": "Red Dead Redemption 2", "post_url": "https://t.me/x/1", "source": "x", "is_release": true},
            {"id": 102, "title": "Red Dead Redemption 2 روی iphone 18 با 30 فریم اجرا", "game": "Red Dead Redemption 2", "post_url": "https://t.me/x/2", "source": "x", "is_release": true},
            {"id": 103, "title": "فارسی‌ساز Red Dead Redemption 2 در فروشگاه Epic Games رایگان شد!", "game": "Red Dead Redemption 2", "post_url": "https://t.me/x/3", "source": "x", "is_release": true},
            {"id": 104, "title": "فارسی ساز Red Dead Redemption 2", "game": "Red Dead Redemption 2", "post_url": "https://t.me/x/4", "source": "x", "has_link": true, "has_file": true, "is_release": true},
            {"id": 201, "title": "ادیت از GTA 5", "game": "GTA 5", "post_url": "https://t.me/y/1", "source": "y", "is_release": true},
            {"id": 202, "title": "فارسی ساز GTA V", "game": "GTA V", "post_url": "https://t.me/y/2", "source": "y", "has_file": true, "is_release": true},
            {"id": 301, "title": "فارسی ساز Hollow Knight روی iphone با 60 فریم", "game": "Hollow Knight", "post_url": "https://t.me/z/1", "source": "z", "is_release": true},
            {"id": 302, "title": "آموزش نصب فارسی ساز Hollow Knight", "game": "Hollow Knight", "post_url": "https://t.me/z/2", "source": "z", "is_release": true},
            {"id": 303, "title": "فارسی ساز Hollow Knight", "game": "Hollow Knight", "post_url": "https://t.me/z/3", "source": "z", "has_file": true, "is_release": true}
        ]});
        std::fs::write(&path, data.to_string()).unwrap();
        let app = App::new(test_config(&path));
        let rdr = app.search_hits("Red Dead Redemption 2", 8);
        assert_eq!(rdr.len(), 1);
        assert_eq!(rdr[0].id, 104);
        let gta = app.search_hits("Gta 5", 8);
        assert_eq!(gta.len(), 1);
        assert_eq!(gta[0].id, 202);
        let hk = app.search_hits("Hollow Knight", 8);
        assert_eq!(hk.len(), 1);
        assert_eq!(hk[0].id, 303);
        let _ = std::fs::remove_file(&path);
    }

'''


def patch_archive(s: str) -> str:
    if "fn re_edit_hard()" in s:
        print("archive already patched")
        return s
    start = s.index("fn re_news_hard()")
    end = s.index("/// عنوان پست باید خودِ بازی را صدا بزند")
    s = s[:start] + NEW_NOISE + s[end:]
    old = """        let has_rel = has_localization_marker(&post.text);
        let download = post.has_file || re_download().is_match(&post.text);
        if !has_rel && !download && score < 0.85 {
            continue;
        }"""
    assert old in s, "live filter block not found"
    s = s.replace(old, NEW_LIVE_FILTER)
    marker = "    #[test]\n    fn query_url_encodes_space_and_persian() {"
    i = s.index(marker)
    j = s.index("\n}", i)
    s = s[:j] + "\n" + NEW_ARCHIVE_TESTS + s[j:]
    return s


def patch_bot(s: str) -> str:
    if "search_filter_drops_edits_performance_and_news_posts" in s:
        print("bot already patched")
        return s
    old_imp = "use crate::archive::{preview_url_from_body, live_search, LiveHit};"
    assert old_imp in s, "import line not found"
    s = s.replace(old_imp, "use crate::archive::{is_noise_post, preview_url_from_body, live_search, LiveHit};")
    old_block = """        for v in self.synced(false).into_iter() {
            if v.get("is_release").is_some() && !jb(v.get("is_release")) { continue; }
            let title = js(v.get("title")).trim().to_string();
            if title.is_empty() || Self::is_promo_title(&title) { continue; }
            let mut game = js(v.get("game")).trim().to_string();"""
    new_block = """        for v in self.synced(false).into_iter() {
            if v.get("is_release").is_some() && !jb(v.get("is_release")) { continue; }
            let title = js(v.get("title")).trim().to_string();
            if title.is_empty() || Self::is_promo_title(&title) { continue; }
            let has_file = jb(v.get("has_file"));
            let has_link_flag = jb(v.get("has_link"));
            let post_url_raw = js(v.get("post_url")).trim().to_string();
            let has_post = has_file || has_link_flag || !post_url_raw.is_empty() || !js(v.get("url")).trim().is_empty();
            if !has_post { continue; }
            if is_noise_post(&title, &title, has_file) { continue; }
            let mut game = js(v.get("game")).trim().to_string();"""
    assert old_block in s, "search_hits start not found"
    s = s.replace(old_block, new_block)
    old2 = """            let has_file = jb(v.get("has_file"));
            let has_link = jb(v.get("has_link")) || !js(v.get("post_url")).trim().is_empty();
            let has_cracked = jb(v.get("has_cracked"));"""
    new2 = """            let has_link = has_link_flag || !post_url_raw.is_empty();
            let has_cracked = jb(v.get("has_cracked"));"""
    assert old2 in s, "has_file block not found"
    s = s.replace(old2, new2)
    old3 = """        const BAD: [&str; 13] = [
            "فهرست", "لیست", "ارشیو", "تریلر", "تیزر", "معرفی", "اطلاعیه", "اخبار",
            "تبلیغ", "اموزش", "قرعه", "نظرسنجی", "پیش نمایش",
        ];"""
    new3 = """        const BAD: [&str; 21] = [
            "فهرست", "لیست", "ارشیو", "تریلر", "تیزر", "معرفی", "اطلاعیه", "اخبار",
            "تبلیغ", "اموزش", "قرعه", "نظرسنجی", "پیش نمایش", "ادیت", "کلیپ", "فریم",
            "آیفون", "iphone", "میم", "ویدیو", "ویدئو",
        ];"""
    assert old3 in s, "promo list not found"
    s = s.replace(old3, new3)
    marker = "    #[test]\n    fn reply_is_plain_text_without_photo_or_markdown() {"
    assert marker in s, "test marker not found"
    s = s.replace(marker, NEW_BOT_TEST + marker)
    return s


def main() -> int:
    a = ARCHIVE.read_text(encoding="utf-8")
    b = BOT.read_text(encoding="utf-8")
    a2 = patch_archive(a)
    b2 = patch_bot(b)
    ARCHIVE.write_text(a2, encoding="utf-8")
    BOT.write_text(b2, encoding="utf-8")
    print("patched archive:", len(a), "->", len(a2))
    print("patched bot:", len(b), "->", len(b2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
