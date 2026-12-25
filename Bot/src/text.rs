//! Persian text work of the bot: normalization, alias rewriting, fuzzy/phonetic matching,
//! the game-name extractor and the question/trigger analysis. A one-to-one port of the
//! pure functions in `app/services/rit_bot.py` (release 103).

use regex::Regex;
use std::collections::{HashMap, HashSet};
use std::sync::{Mutex, OnceLock};
use unicode_normalization::UnicodeNormalization;

pub const MATCH_THRESHOLD: f64 = 0.62;

// --- punctuation / normalization ---------------------------------------------------------

pub fn is_punct(c: char) -> bool {
    matches!(
        c,
        '-'
            | '\u{2013}'
            | '\u{2014}'
            | '\u{2018}'
            | '\u{2019}'
            | '\u{201c}'
            | '\u{201d}'
            | '\u{00ab}'
            | '\u{00bb}'
            | '('
            | ')'
            | '['
            | ']'
            | '{'
            | '}'
            | '<'
            | '>'
            | '_'
            | '*'
            | '#'
            | '@'
            | '/'
            | '\\'
            | '|'
            | '~'
            | '+'
            | '='
            | '%'
            | '^'
            | '&'
            | '$'
            | '\u{060c}'
            | ','
            | ';'
            | ':'
            | '.'
            | '?'
            | '!'
            | '"'
            | '\''
            | '\u{061f}'
            | '\u{06d4}'
            | '\u{2026}'
    )
}

fn translate_char(c: char) -> char {
    match c {
        'ي' => 'ی',
        'ك' => 'ک',
        'ة' => 'ه',
        'ۀ' => 'ه',
        'إ' => 'ا',
        'أ' => 'ا',
        'ٱ' => 'ا',
        'ؤ' => 'و',
        '٠'..='٩' => {
            let cp = c as u32;
            char::from_u32('0' as u32 + (cp - 0x0660)).unwrap_or(c)
        }
        '۰'..='۹' => {
            let cp = c as u32;
            char::from_u32('0' as u32 + (cp - 0x06f0)).unwrap_or(c)
        }
        '٫' => '.',
        '٬' => ',',
        '،' => ',',
        '؛' => ';',
        _ => c,
    }
}

pub fn normalize(text: &str) -> String {
    let lowered: String = text.nfkc().collect::<String>().to_lowercase();
    let mut stage = String::with_capacity(lowered.len());
    for ch in lowered.chars() {
        let cp = ch as u32;
        if (0x064b..=0x0652).contains(&cp) || cp == 0x0670 || (0x06d6..=0x06ed).contains(&cp) {
            continue;
        }
        stage.push(translate_char(ch));
    }
    let mut z = String::with_capacity(stage.len());
    for ch in stage.chars() {
        if matches!(
            ch,
            '\u{200b}' | '\u{200c}' | '\u{200d}' | '\u{200e}' | '\u{200f}' | '\u{0640}' | '\u{00ad}'
        ) {
            z.push(' ');
        } else {
            z.push(ch);
        }
    }
    let chars: Vec<char> = z.chars().collect();
    let mut out = String::with_capacity(z.len());
    for (i, &ch) in chars.iter().enumerate() {
        if ch == '.' {
            let prev_digit = i > 0 && chars[i - 1].is_ascii_digit();
            let next_digit = i + 1 < chars.len() && chars[i + 1].is_ascii_digit();
            if prev_digit && next_digit {
                out.push('\u{0}');
            }
        } else if is_punct(ch) {
            out.push(' ');
        } else {
            out.push(ch);
        }
    }
    let restored: String = out
        .chars()
        .map(|c| if c == '\u{0}' { '.' } else { c })
        .collect();
    restored
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
}

pub fn compact(text: &str) -> String {
    normalize(text)
        .chars()
        .filter(|c| !c.is_whitespace() && !is_punct(*c))
        .collect()
}

pub fn fa_digits(value: &str) -> String {
    value
        .chars()
        .map(|c| match c {
            '0'..='9' => {
                let cp = c as u32 - '0' as u32;
                char::from_u32(0x06f0 + cp).unwrap_or(c)
            }
            _ => c,
        })
        .collect()
}

// --- aliases / canonical form -------------------------------------------------------------

// One shared table for library search and live channel search. Keys are matched on
// word boundaries against the normalized text, longest key first.
const ALIASES: &[(&str, &str)] = &[
    ("رپو", "repo"),
    ("ریپو", "repo"),
    ("ری پو", "repo"),
    // GTA: every spelling and abbreviation lands on one canonical name.
    ("جی تی ای وی", "grand theft auto 5"),
    ("جی تی آی وی", "grand theft auto 5"),
    ("جی تی ای 6", "grand theft auto 6"),
    ("جی تی ای 5", "grand theft auto 5"),
    ("جی تی وی", "grand theft auto 5"),
    ("جی تی آی", "grand theft auto"),
    ("جی تی ای", "grand theft auto"),
    ("جی تی", "grand theft auto"),
    ("گتا", "grand theft auto"),
    ("gtav", "grand theft auto 5"),
    ("gta", "grand theft auto"),
    ("گرند دفت اتو", "grand theft auto"),
    // Persian spellings of game names.
    ("هالو نایت سیلکسونگ", "hollow knight silksong"),
    ("هالونایت", "hollow knight"),
    ("هالو نایت", "hollow knight"),
    ("سیلکسونگ", "silksong"),
    ("کانتر استرایک", "counter strike"),
    ("کانتراسترایک", "counter strike"),
    ("کانتر", "counter strike"),
    ("سایبرپانک 2077", "cyberpunk 2077"),
    ("سایبرپانک", "cyberpunk"),
    ("سایبر پانک", "cyberpunk"),
    ("الدن رینگ", "elden ring"),
    ("الدرین رینگ", "elden ring"),
    ("الدن", "elden ring"),
    ("دارک سولز", "dark souls"),
    ("دارکسولز", "dark souls"),
    ("رد دد ریدمپشن 2", "red dead redemption 2"),
    ("رد دد ریدمپشن", "red dead redemption"),
    ("رد دد ریدمپش", "red dead redemption"),
    ("رددید", "red dead"),
    ("ردید", "red dead"),
    ("رد دد", "red dead"),
    ("ماینکرفت", "minecraft"),
    ("ماین کرافت", "minecraft"),
    ("فورتنایت", "fortnite"),
    ("ویچر 3", "witcher 3"),
    ("ویچر", "witcher"),
    ("اسکایریم", "skyrim"),
    ("فال اوت", "fallout"),
    ("گاد اف وار", "god of war"),
    ("گاد آو وار", "god of war"),
    ("لست اف اس", "last of us"),
    ("لست آو آس", "last of us"),
    ("سایلنت هیل", "silent hill"),
    ("رزیدنت اویل", "resident evil"),
    ("کال اف دیوتی", "call of duty"),
    ("کال آو دیوتی", "call of duty"),
    ("کالاف دیوتی", "call of duty"),
    ("کالاف", "call of duty"),
    ("والورانت", "valorant"),
    ("پابجی", "pubg"),
    ("اسپایدرمن", "spider man"),
    ("بتمن", "batman"),
    ("فارکرای", "far cry"),
    ("فار کرای", "far cry"),
    ("فورزا", "forza"),
    ("هیتمن", "hitman"),
    ("اساسین کرید", "assassin creed"),
    ("اساسینز کرید", "assassin creed"),
    ("تومب ریدر", "tomb raider"),
    ("پرینس آف پرشیا", "prince of persia"),
    ("مورتال کامبت", "mortal kombat"),
    ("ایپکس", "apex legends"),
    ("دویل می کرای", "devil may cry"),
    ("دوتا", "dota"),
    ("لیگ آو لجندز", "league of legends"),
];

// The list above has one duplicate entry to keep the table simple; build the real sorted
// table once from the distinct keys (same order as the Python dict).
fn aliases_sorted() -> &'static Vec<(&'static str, &'static str)> {
    static LIST: OnceLock<Vec<(&'static str, &'static str)>> = OnceLock::new();
    LIST.get_or_init(|| {
        let mut seen: Vec<&'static str> = Vec::new();
        let mut list: Vec<(&'static str, &'static str)> = Vec::new();
        for &(k, v) in ALIASES.iter() {
            if seen.contains(&k) {
                continue;
            }
            seen.push(k);
            list.push((k, v));
        }
        list.sort_by(|a, b| b.0.chars().count().cmp(&a.0.chars().count()));
        list
    })
}

fn number_alias(token: &str) -> Option<&'static str> {
    match token {
        "شیش" => Some("6"),
        "شش" => Some("6"),
        "یک" => Some("1"),
        "دو" => Some("2"),
        "سه" => Some("3"),
        "چهار" => Some("4"),
        "پنج" => Some("5"),
        "هفت" => Some("7"),
        "هشت" => Some("8"),
        "نه" => Some("9"),
        _ => None,
    }
}

fn roman_number(token: &str) -> Option<&'static str> {
    match token {
        "i" => Some("1"),
        "ii" => Some("2"),
        "iii" => Some("3"),
        "iv" => Some("4"),
        "v" => Some("5"),
        "vi" => Some("6"),
        "vii" => Some("7"),
        "viii" => Some("8"),
        "ix" => Some("9"),
        _ => None,
    }
}

fn is_word_char(c: char) -> bool {
    c.is_alphanumeric() || c == '_'
}

pub fn alias_text(value: &str) -> String {
    if value.is_empty() {
        return String::new();
    }
    let list = aliases_sorted();
    let mut out = String::with_capacity(value.len());
    let mut pos = 0usize;
    while pos < value.len() {
        let rest = &value[pos..];
        let next_char = match rest.chars().next() {
            Some(c) => c,
            None => break,
        };
        let prev_is_word = value[..pos]
            .chars()
            .next_back()
            .map(is_word_char)
            .unwrap_or(false);
        let mut matched = false;
        if !prev_is_word {
            for (key, val) in list.iter() {
                if rest.starts_with(key) {
                    let after = pos + key.len();
                    let after_is_word = value[after..].chars().next().map(is_word_char).unwrap_or(false);
                    if !after_is_word {
                        out.push_str(val);
                        pos = after;
                        matched = true;
                        break;
                    }
                }
            }
        }
        if !matched {
            out.push(next_char);
            pos += next_char.len_utf8();
        }
    }
    out
}

pub fn canonical_text(value: &str) -> String {
    let normalized = normalize(value);
    let value: &str = normalized.as_str();
    let chars: Vec<char> = value.chars().collect();
    let mut spaced = String::with_capacity(value.len() + 8);
    for i in 0..chars.len() {
        let c = chars[i];
        if i > 0 {
            let p = chars[i - 1];
            if (p.is_ascii_lowercase() && c.is_ascii_digit())
                || (p.is_ascii_digit() && c.is_ascii_lowercase())
            {
                spaced.push(' ');
            }
        }
        spaced.push(c);
    }
    let aliased = alias_text(&spaced);
    let mut tokens: Vec<String> = Vec::new();
    for token in aliased.split_whitespace() {
        let t = match number_alias(token) {
            Some(v) => v.to_string(),
            None => token.to_string(),
        };
        let t2 = match roman_number(&t) {
            Some(v) => v.to_string(),
            None => t,
        };
        tokens.push(t2);
    }
    tokens.join(" ")
}

// --- edition noise / forms -----------------------------------------------------------------

const EDITION_NOISE: [&str; 55] = [
    "anniversary", "bundle", "codex", "collection", "complete", "coop", "crack", "cut",
    "definitive", "deluxe", "digital", "director", "directors", "dlc", "dodi", "edition",
    "editions", "elamigos", "enhanced", "fa", "farsi", "fitgirl", "game", "gold", "goty",
    "localisation", "localization", "multiplayer", "online", "ost", "patch", "pc",
    "persian", "persianization", "plaza", "reloaded", "remade", "remake", "remaster",
    "remastered", "repack", "soundtrack", "special", "standard", "steam", "subtitle",
    "subtitles", "trainer", "ultimate", "update", "ver", "version", "windows", "year",
    "آخرین",
];

// The Persian edition-noise words are checked with a plain match to keep the table readable.
pub fn is_edition_noise(token: &str) -> bool {
    if EDITION_NOISE.contains(&token) {
        return true;
    }
    matches!(
        token,
        "آلتیمیت"
            | "آپدیت"
            | "ادیشن"
            | "اورجینال"
            | "بازی"
            | "بسته"
            | "ترجمه"
            | "جدید"
            | "دانلود"
            | "دلوکس"
            | "دیلاکس"
            | "رمز"
            | "ریمستر"
            | "ریمیک"
            | "زیرنویس"
            | "ساز"
            | "سازنده"
            | "فارسی"
            | "فارسیساز"
            | "فارسیسازی"
            | "نسخه"
            | "ویژه"
            | "پچ"
            | "کامل"
            | "گلد"
    )
}

fn useful_token(token: &str) -> bool {
    !token.is_empty()
        && token.chars().any(|c| {
            c.is_alphanumeric() || ('\u{0600}'..='\u{06ff}').contains(&c)
        })
}

pub fn core_text(text: &str) -> String {
    text.split_whitespace()
        .filter(|token| !is_edition_noise(token) && useful_token(token))
        .collect::<Vec<_>>()
        .join(" ")
}

pub fn match_forms(text: &str) -> Vec<String> {
    let base = normalize(text);
    if base.is_empty() {
        return Vec::new();
    }
    let mut forms: Vec<String> = Vec::new();
    let candidates = [base.clone(), canonical_text(&base)];
    for value in candidates.iter() {
        let core = core_text(value);
        if !core.is_empty() && !forms.contains(&core) {
            forms.push(core);
        }
    }
    forms
}

/// Installment digits that name the game (GTA 5 → "5"), ignoring numbers that are
/// file sizes, mod versions or part numbers in post titles (23 MB, 1.65, part 1).
pub fn version_digits(text: &str) -> String {
    let canon = canonical_text(&normalize(text));
    let tokens: Vec<&str> = canon.split_whitespace().collect();
    let mut digits: Vec<char> = Vec::new();
    for (index, token) in tokens.iter().enumerate() {
        if token.is_empty() || token.chars().count() > 2 {
            continue;
        }
        if !token.chars().all(|c| c.is_ascii_digit()) {
            continue;
        }
        let prev = if index > 0 { tokens[index - 1] } else { "" };
        if matches!(prev, "part" | "پارت" | "قسمت" | "ورژن") {
            continue;
        }
        let next = if index + 1 < tokens.len() { tokens[index + 1] } else { "" };
        if matches!(
            next,
            "mb" | "gb" | "kb" | "مگ" | "گیگ" | "مگابایت" | "گیگابایت" | "بایت"
        ) {
            continue;
        }
        digits.extend(token.chars());
    }
    digits.sort();
    digits.dedup();
    digits.into_iter().collect()
}

/// The other numeral spelling: "gta 5" → "gta v" and "gta v" → "gta 5".
pub fn numeral_variants(text: &str) -> Vec<String> {
    let tokens: Vec<&str> = text.split_whitespace().collect();
    let mut to_roman: Vec<String> = Vec::with_capacity(tokens.len());
    let mut to_digit: Vec<String> = Vec::with_capacity(tokens.len());
    let mut roman_changed = false;
    let mut digit_changed = false;
    for token in tokens.iter().copied() {
        match digit_as_roman(token) {
            Some(roman) => {
                to_roman.push(roman.to_string());
                to_digit.push(token.to_string());
                roman_changed = true;
            }
            None => match roman_number(token) {
                Some(digit) => {
                    to_digit.push(digit.to_string());
                    to_roman.push(token.to_string());
                    digit_changed = true;
                }
                None => {
                    to_roman.push(token.to_string());
                    to_digit.push(token.to_string());
                }
            },
        }
    }
    let mut out: Vec<String> = Vec::new();
    if roman_changed {
        out.push(to_roman.join(" "));
    }
    if digit_changed {
        out.push(to_digit.join(" "));
    }
    out
}

fn digit_as_roman(token: &str) -> Option<&'static str> {
    match token {
        "1" => Some("i"),
        "2" => Some("ii"),
        "3" => Some("iii"),
        "4" => Some("iv"),
        "5" => Some("v"),
        "6" => Some("vi"),
        "7" => Some("vii"),
        "8" => Some("viii"),
        "9" => Some("ix"),
        _ => None,
    }
}

const SHORT_CANONICAL: [(&str, &str); 1] = [("grand theft auto", "gta")];

/// The short way a canonical expansion is written on channels: «grand theft auto 5» → «gta 5».
pub fn short_form(text: &str) -> String {
    let mut out = text.to_string();
    for (long, short) in SHORT_CANONICAL.iter() {
        out = out.replace(long, short);
    }
    out
}

// --- transliteration / phonetic matching ---------------------------------------------------

pub fn has_persian_script(text: &str) -> bool {
    text.chars()
        .any(|c| ('\u{0600}'..='\u{06ff}').contains(&c))
}

fn fa_to_latin(c: char) -> Option<&'static str> {
    match c {
        'ا' | 'آ' | 'أ' | 'إ' | 'ٱ' | 'ى' => Some("a"),
        'ة' => Some("h"),
        'ب' => Some("b"),
        'پ' => Some("p"),
        'ت' | 'ط' => Some("t"),
        'ث' | 'س' | 'ص' => Some("s"),
        'ج' => Some("j"),
        'چ' => Some("ch"),
        'ح' | 'ه' => Some("h"),
        'خ' => Some("kh"),
        'د' => Some("d"),
        'ذ' | 'ز' | 'ض' | 'ظ' => Some("z"),
        'ر' => Some("r"),
        'ژ' => Some("zh"),
        'ش' => Some("sh"),
        'ع' => Some("a"),
        'غ' | 'ق' => Some("gh"),
        'ف' => Some("f"),
        'ک' | 'ك' => Some("k"),
        'گ' => Some("g"),
        'ل' => Some("l"),
        'م' => Some("m"),
        'ن' => Some("n"),
        'و' | 'ؤ' => Some("v"),
        'ی' | 'ي' | 'ئ' => Some("y"),
        _ => None,
    }
}

pub fn transliterate_fa(text: &str) -> String {
    let mut out = String::new();
    for ch in text.to_lowercase().chars() {
        if let Some(mapped) = fa_to_latin(ch) {
            out.push_str(mapped);
        } else if ch.is_ascii_lowercase() || ch.is_ascii_digit() {
            out.push(ch);
        } else if ch.is_whitespace() {
            out.push(' ');
        }
    }
    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

fn collapse_repeats(s: &str) -> String {
    let mut out = String::new();
    let mut prev: Option<char> = None;
    for c in s.chars() {
        if Some(c) != prev {
            out.push(c);
            prev = Some(c);
        }
    }
    out
}

fn remove_gh_nonvowel(s: &str) -> String {
    let chars: Vec<char> = s.chars().collect();
    let mut out = String::new();
    let mut i = 0usize;
    while i < chars.len() {
        if chars[i] == 'g' && i + 1 < chars.len() && chars[i + 1] == 'h' {
            let after = if i + 2 < chars.len() { Some(chars[i + 2]) } else { None };
            let vowel_after = after.map(|c| "aeiou".contains(c)).unwrap_or(false);
            if !vowel_after {
                i += 2;
                continue;
            }
        }
        out.push(chars[i]);
        i += 1;
    }
    out
}

fn c_before_eiy_to_s(s: &str) -> String {
    let chars: Vec<char> = s.chars().collect();
    let mut out = String::new();
    for i in 0..chars.len() {
        let c = chars[i];
        if c == 'c' {
            let next = if i + 1 < chars.len() { Some(chars[i + 1]) } else { None };
            if next.map(|n| "eiy".contains(n)).unwrap_or(false) {
                out.push('s');
                continue;
            }
        }
        out.push(c);
    }
    out
}

fn strip_latin_vowels_digits(s: &str) -> String {
    s.chars()
        .filter(|c| !matches!(c, 'a' | 'e' | 'i' | 'o' | 'u' | 'y' | '0'..='9'))
        .collect()
}

fn collapse_special(s: &str) -> String {
    let mut out = String::new();
    let mut prev: Option<char> = None;
    for c in s.chars() {
        if Some(c) == prev && matches!(c, '\u{1}' | '\u{2}' | '\u{3}') {
            continue;
        }
        out.push(c);
        prev = Some(c);
    }
    out
}

pub fn latin_word_phonetic(word: &str) -> String {
    let filtered: String = word
        .to_lowercase()
        .chars()
        .filter(|c| c.is_ascii_lowercase() || c.is_ascii_digit())
        .collect();
    if filtered.is_empty() {
        return String::new();
    }
    let mut s = collapse_repeats(&filtered);
    if s.starts_with("kn") {
        s = format!("n{}", &s[2..]);
    }
    if s.starts_with("gn") {
        s = format!("n{}", &s[2..]);
    }
    if s.starts_with("wr") {
        s = format!("r{}", &s[2..]);
    }
    if s.starts_with("ps") {
        s = format!("s{}", &s[2..]);
    }
    s = remove_gh_nonvowel(&s);
    s = s.replace("gh", "g");
    s = s.replace("tch", "\u{1}");
    s = s.replace("ch", "\u{1}");
    s = s.replace("sh", "\u{2}");
    s = s.replace("zh", "\u{3}");
    s = s.replace("th", "t");
    s = s.replace("ph", "f");
    s = s.replace("ck", "k");
    s = s.replace("qu", "kv");
    s = s.replace("wh", "v");
    s = s.replace("kh", "k");
    s = s.replace("x", "ks");
    s = c_before_eiy_to_s(&s);
    s = s.replace('c', "k");
    s = s.replace('q', "k");
    s = s.replace('w', "v");
    s = s.replace('j', "g");
    s = s.replace('z', "s");
    s = strip_latin_vowels_digits(&s);
    collapse_special(&s)
}

fn fa_consonant(c: char) -> Option<&'static str> {
    match c {
        'ب' => Some("b"),
        'پ' => Some("p"),
        'ت' | 'ط' => Some("t"),
        'ث' | 'س' | 'ص' | 'ذ' | 'ز' | 'ض' | 'ظ' => Some("s"),
        'ج' => Some("g"),
        'چ' => Some("\u{1}"),
        'ح' => Some("h"),
        'خ' => Some("k"),
        'د' => Some("d"),
        'ر' => Some("r"),
        'ژ' => Some("\u{3}"),
        'ش' => Some("\u{2}"),
        'غ' | 'ق' => Some("g"),
        'ف' => Some("f"),
        'ک' | 'ك' => Some("k"),
        'گ' => Some("g"),
        'ل' => Some("l"),
        'م' => Some("m"),
        'ن' => Some("n"),
        _ => None,
    }
}

fn is_fa_vowel(c: char) -> bool {
    matches!(c, 'ا' | 'آ' | 'أ' | 'إ' | 'ٱ' | 'ى' | 'ع')
}

pub fn persian_word_phonetic(word: &str, vav: bool) -> String {
    let mut s = String::new();
    for ch in word.to_lowercase().chars() {
        if let Some(mapped) = fa_consonant(ch) {
            s.push_str(mapped);
        } else if ch == 'و' {
            if vav {
                s.push('v');
            }
        } else if matches!(ch, 'ی' | 'ي' | 'ئ') {
            // vowel/glide: dropped
        } else if ch == 'ه' {
            s.push('h');
        } else if is_fa_vowel(ch) {
            // long vowels / glottal stop: dropped
        } else if ch.is_ascii_lowercase() {
            s.push(ch);
        }
    }
    s = c_before_eiy_to_s(&s);
    s = s.replace('c', "k");
    s = s.replace('q', "k");
    s = s.replace('w', "v");
    s = s.replace('j', "g");
    strip_latin_vowels_digits(&s)
}

fn is_token_char(c: char) -> bool {
    c.is_ascii_alphanumeric() || ('\u{0600}'..='\u{06ff}').contains(&c)
}

pub fn phonetic_tokens(text: &str) -> Vec<String> {
    let norm = normalize(text);
    let mut out: Vec<String> = Vec::new();
    let mut current = String::new();
    for c in norm.chars() {
        if is_token_char(c) {
            current.push(c);
        } else if !current.is_empty() {
            out.push(std::mem::take(&mut current));
        }
    }
    if !current.is_empty() {
        out.push(current);
    }
    out
}

fn token_skeleton(token: &str, vav: bool) -> String {
    if token.is_empty() {
        return String::new();
    }
    if has_persian_script(token) {
        persian_word_phonetic(token, vav)
    } else {
        latin_word_phonetic(token)
    }
}

pub fn phonetic_skeletons(text: &str) -> Vec<String> {
    let tokens = phonetic_tokens(text);
    let mut out: Vec<String> = Vec::new();
    for vav in [true, false] {
        let mut skeleton = String::new();
        for token in &tokens {
            skeleton.push_str(&token_skeleton(token, vav));
        }
        if !skeleton.is_empty() && !out.contains(&skeleton) {
            out.push(skeleton);
        }
    }
    out
}

fn lcs_len(left: &[char], right: &[char]) -> usize {
    if left.is_empty() || right.is_empty() {
        return 0;
    }
    let mut previous = vec![0usize; right.len() + 1];
    for &a in left {
        let mut current = vec![0usize; right.len() + 1];
        for (index, &b) in right.iter().enumerate() {
            current[index + 1] = if a == b {
                previous[index] + 1
            } else {
                previous[index + 1].max(current[index])
            };
        }
        previous = current;
    }
    *previous.last().unwrap_or(&0)
}

fn skeleton_score(left: &str, right: &str) -> f64 {
    if left.is_empty() || right.is_empty() {
        return 0.0;
    }
    if left == right {
        return 1.0;
    }
    let left_chars: Vec<char> = left.chars().collect();
    let right_chars: Vec<char> = right.chars().collect();
    if left_chars.len() < 2 || right_chars.len() < 2 {
        return 0.0;
    }
    let (shorter, longer) = if left_chars.len() <= right_chars.len() {
        (&left_chars, &right_chars)
    } else {
        (&right_chars, &left_chars)
    };
    let ratio = shorter.len() as f64 / longer.len() as f64;
    if ratio < 0.5 {
        return 0.0;
    }
    let shorter_str: String = shorter.iter().collect();
    let longer_str: String = longer.iter().collect();
    if shorter.len() <= 3 {
        if longer_str.starts_with(&shorter_str) || shorter_str.starts_with(&longer_str) {
            return 0.86 + 0.10 * ratio;
        }
        return 0.0;
    }
    let lcs = lcs_len(shorter, longer) as f64;
    let short_cover = lcs / shorter.len() as f64;
    let long_cover = lcs / longer.len() as f64;
    if short_cover >= 0.999 && long_cover >= 0.5 {
        return 0.90 + 0.09 * long_cover;
    }
    if short_cover >= 0.75 && long_cover >= 0.6 {
        return 0.64 + 0.24 * short_cover * (0.5 + 0.5 * long_cover);
    }
    0.0
}

// --- difflib SequenceMatcher ratio ---------------------------------------------------------

fn find_longest_match(a: &[char], a_lo: usize, a_hi: usize, b: &[char], b_lo: usize, b_hi: usize) -> (usize, usize, usize) {
    let mut best_i = a_lo;
    let mut best_j = b_lo;
    let mut best_size = 0usize;
    let mut j2len: HashMap<usize, usize> = HashMap::new();
    for i in a_lo..a_hi {
        let mut new_j2len: HashMap<usize, usize> = HashMap::new();
        for j in b_lo..b_hi {
            if a[i] == b[j] {
                let prev = if j > b_lo {
                    *j2len.get(&(j - 1)).unwrap_or(&0)
                } else {
                    0
                };
                let k = prev + 1;
                new_j2len.insert(j, k);
                if k > best_size {
                    best_i = i + 1 - k;
                    best_j = j + 1 - k;
                    best_size = k;
                }
            }
        }
        j2len = new_j2len;
    }
    (best_i, best_j, best_size)
}

fn matching_chars(a: &str, b: &str) -> usize {
    let ac: Vec<char> = a.chars().collect();
    let bc: Vec<char> = b.chars().collect();
    if ac.is_empty() || bc.is_empty() {
        return 0;
    }
    let mut queue: Vec<(usize, usize, usize, usize)> = vec![(0, ac.len(), 0, bc.len())];
    let mut blocks: Vec<(usize, usize, usize)> = Vec::new();
    while let Some((a_lo, a_hi, b_lo, b_hi)) = queue.pop() {
        let (i, j, k) = find_longest_match(&ac, a_lo, a_hi, &bc, b_lo, b_hi);
        if k > 0 {
            blocks.push((i, j, k));
            if a_lo < i && b_lo < j {
                queue.push((a_lo, i, b_lo, j));
            }
            if i + k < a_hi && j + k < b_hi {
                queue.push((i + k, a_hi, j + k, b_hi));
            }
        }
    }
    blocks.iter().map(|(_, _, k)| *k).sum()
}

fn seq_ratio(a: &str, b: &str) -> f64 {
    let la = a.chars().count();
    let lb = b.chars().count();
    if la + lb == 0 {
        return 0.0;
    }
    let matches = matching_chars(a, b) as f64;
    2.0 * matches / (la + lb) as f64
}

fn phonetic_similarity(query: &str, candidate: &str) -> f64 {
    if !(has_persian_script(query) || has_persian_script(candidate)) {
        return 0.0;
    }
    let mut best = 0.0f64;
    for left in phonetic_skeletons(query) {
        for right in phonetic_skeletons(candidate) {
            best = best.max(skeleton_score(&left, &right));
        }
    }
    let q_tokens: Vec<Vec<String>> = phonetic_tokens(query)
        .iter()
        .map(|t| phonetic_skeletons(t))
        .filter(|s| !s.is_empty())
        .collect();
    let c_tokens: Vec<Vec<String>> = phonetic_tokens(candidate)
        .iter()
        .map(|t| phonetic_skeletons(t))
        .filter(|s| !s.is_empty())
        .collect();
    if !q_tokens.is_empty() && !c_tokens.is_empty() {
        let token_match = |left: &Vec<String>, right: &Vec<String>| -> f64 {
            let mut m = 0.0f64;
            for x in left {
                for y in right {
                    m = m.max(skeleton_score(x, y));
                }
            }
            m
        };
        let mut q_sum = 0.0f64;
        for q in &q_tokens {
            let mut qb = 0.0f64;
            for c in &c_tokens {
                qb = qb.max(token_match(q, c));
            }
            q_sum += qb;
        }
        let q_cover = q_sum / q_tokens.len() as f64;
        let mut c_sum = 0.0f64;
        for c in &c_tokens {
            let mut cb = 0.0f64;
            for q in &q_tokens {
                cb = cb.max(token_match(c, q));
            }
            c_sum += cb;
        }
        let c_cover = c_sum / c_tokens.len() as f64;
        if q_cover >= 0.6 {
            best = best.max((q_cover * (0.72 + 0.25 * c_cover)).min(0.95));
        }
    }
    let left_latin = transliterate_fa(query).replace(' ', "");
    let right_latin = transliterate_fa(candidate).replace(' ', "");
    if !left_latin.is_empty() && !right_latin.is_empty() {
        let ratio = seq_ratio(&left_latin, &right_latin);
        if ratio >= 0.62 {
            best = best.max((0.35 + 0.62 * ratio).min(0.97));
        }
    }
    best
}

fn token_match(query_token: &str, candidate_token: &str) -> f64 {
    if query_token == candidate_token {
        return 1.0;
    }
    let q_len = query_token.chars().count();
    let c_len = candidate_token.chars().count();
    let shorter = q_len.min(c_len);
    if q_len < 3 || c_len < 3 {
        if q_len >= 2
            && c_len >= 2
            && (candidate_token.starts_with(query_token) || query_token.starts_with(candidate_token))
        {
            return 0.7;
        }
        return 0.0;
    }
    // A token matches another only when it is a real prefix of a clearly longer word;
    // short tokens like "ori" stay whole-word only ("ori" must not land on victoria/origins/factorio).
    if shorter >= 4
        && (candidate_token.starts_with(query_token) || query_token.starts_with(candidate_token))
    {
        return 0.82;
    }
    if shorter >= 5
        && (candidate_token.contains(query_token) || query_token.contains(candidate_token))
    {
        return 0.75;
    }
    let ratio = seq_ratio(query_token, candidate_token);
    if ratio >= 0.8 {
        0.75 * ratio
    } else {
        0.0
    }
}

fn similarity_pair(a: &str, b: &str) -> f64 {
    if a.is_empty() || b.is_empty() {
        return 0.0;
    }
    if a == b {
        return 1.0;
    }
    let flat_a = compact(a);
    let flat_b = compact(b);
    if !flat_a.is_empty() && flat_a == flat_b {
        return 1.0;
    }
    let digits_a = version_digits(a);
    let digits_b = version_digits(b);
    if !digits_a.is_empty() && digits_a != digits_b {
        return 0.0;
    }
    // No raw substring shortcut here: a fragment inside the query ("Forest" inside
    // "Ori and the Blind Forest") is not a match. Tokens and coverage decide below.
    let tokens_a: Vec<&str> = a.split_whitespace().collect();
    let tokens_b: Vec<&str> = b.split_whitespace().collect();
    if tokens_a.is_empty() || tokens_b.is_empty() {
        return 0.0;
    }
    let set_a: HashSet<&str> = tokens_a.iter().copied().collect();
    let set_b: HashSet<&str> = tokens_b.iter().copied().collect();
    if set_a.is_subset(&set_b) {
        return 0.92;
    }
    let mut coverage_sum = 0.0f64;
    for q in &tokens_a {
        let mut best = 0.0f64;
        for c in &tokens_b {
            best = best.max(token_match(q, c));
        }
        coverage_sum += best;
    }
    let coverage = coverage_sum / tokens_a.len() as f64;
    let mut precision_sum = 0.0f64;
    for c in &tokens_b {
        let mut best = 0.0f64;
        for q in &tokens_a {
            best = best.max(token_match(c, q));
        }
        precision_sum += best;
    }
    let precision = precision_sum / tokens_b.len() as f64;
    let ratio = seq_ratio(&flat_a, &flat_b);
    let blended = 0.5 * coverage + 0.25 * precision + 0.25 * ratio;
    blended.max(ratio * 0.85)
}

fn forms_best(left_forms: &[String], right_forms: &[String]) -> f64 {
    let mut best = 0.0f64;
    for left in left_forms {
        for right in right_forms {
            best = best.max(similarity_pair(left, right));
        }
    }
    if best < 1.0 {
        for left in left_forms {
            for right in right_forms {
                best = best.max(phonetic_similarity(left, right));
            }
        }
    }
    best
}

fn window_best(forms_a: &[String], forms_b: &[String]) -> f64 {
    let mut best = 0.0f64;
    for form in forms_a {
        let tokens: Vec<&str> = form.split_whitespace().collect();
        let count = tokens.len();
        if count < 2 {
            continue;
        }
        if count < 3 {
            continue;
        }
        for size in (2..count).rev() {
            let extra = count - size;
            if extra > 2 {
                continue;
            }
            for start in 0..=(count - size) {
                let window = tokens[start..start + size].join(" ");
                let score = forms_best(&[window], forms_b);
                if score >= 0.8 {
                    best = best.max(score - 0.08 * extra as f64);
                }
            }
        }
    }
    best
}

fn similarity_uncached(query: &str, candidate: &str) -> f64 {
    let base_query = normalize(query);
    let base_candidate = normalize(candidate);
    if base_query.is_empty() || base_candidate.is_empty() {
        return 0.0;
    }
    let canonical_query = canonical_text(&base_query);
    let canonical_candidate = canonical_text(&base_candidate);
    let query_digits = version_digits(&canonical_query);
    let candidate_digits = version_digits(&canonical_candidate);
    if !query_digits.is_empty() && query_digits != candidate_digits {
        return 0.0;
    }
    let forms_a = match_forms(query);
    let forms_b = match_forms(candidate);
    let mut best = forms_best(&forms_a, &forms_b);
    if best < 0.95 {
        best = best.max(window_best(&forms_a, &forms_b));
    }
    best.min(1.0)
}

fn similarity_cache() -> &'static Mutex<HashMap<(String, String), f64>> {
    static CACHE: OnceLock<Mutex<HashMap<(String, String), f64>>> = OnceLock::new();
    CACHE.get_or_init(|| Mutex::new(HashMap::new()))
}

pub fn similarity(query: &str, candidate: &str) -> f64 {
    let key = (query.to_string(), candidate.to_string());
    {
        let cache = similarity_cache().lock().unwrap();
        if let Some(value) = cache.get(&key) {
            return *value;
        }
    }
    let value = similarity_uncached(query, candidate);
    {
        let mut cache = similarity_cache().lock().unwrap();
        if cache.len() > 65536 {
            cache.clear();
        }
        cache.insert(key, value);
    }
    value
}

pub fn best_score(query: &str, candidates: &[String]) -> f64 {
    let mut best = 0.0f64;
    let mut found = false;
    for item in candidates {
        if item.trim().is_empty() {
            continue;
        }
        found = true;
        best = best.max(similarity(query, item));
    }
    if found {
        best
    } else {
        0.0
    }
}


pub fn clip_first(text: &str, n: usize) -> String {
    text.chars().take(n).collect()
}

pub fn all_aliases() -> &'static Vec<(&'static str, &'static str)> {
    aliases_sorted()
}

// --- Persian question analysis -------------------------------------------------------------

fn re_farsisaz() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"فارس\s*ی?\s*ساز[یي]?|فارسساز[یي]?").unwrap())
}

fn re_translate() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| Regex::new(r"ترجمه(?:\s*فارسی)?|فارسی\s*ترجمه").unwrap())
}

const QUESTION_PHRASES: [&str; 10] = [
    "کسی داره",
    "کسی نداره",
    "کسی هست",
    "کسی نیست",
    "وجود داره",
    "وجود دارد",
    "داشته باشه",
    "پیدا میشه",
    "پیدا نمیشه",
    "سراغ داره",
];

const HEAD_FILLERS: [&str; 42] = [
    "سلام", "درود", "بچه ها", "بچهها", "دوستان", "رفقا", "کسی", "یکی", "از دوستان",
    "از بچه ها", "کسی از بچه ها", "از رفقا", "لطفا", "ممنون", "ببخشید", "یه سوال",
    "اسم بازی", "بازی", "این بازی", "این", "اون", "نسخه", "و", "از", "برای", "برای من",
    "برا", "واسه", "توی", "تو", "با", "در", "درباره", "درباره ی", "مورد", "رو", "را",
    "که", "ها", "های", "ـ",
    "فروش",
];

const TAIL_FILLERS: [&str; 20] = [
    "رو", "را", "از", "برای", "برای من", "برا", "واسه", "توی", "تو", "با", "در", "و",
    "بازی", "این بازی", "که", "ها", "های", "ـ", "کسی",
    "فروش",
];

fn sorted_fillers(list: &[&'static str]) -> Vec<&'static str> {
    let mut out: Vec<&'static str> = list.to_vec();
    out.sort_by(|a, b| b.chars().count().cmp(&a.chars().count()));
    out
}

fn head_fillers_sorted() -> &'static Vec<&'static str> {
    static V: OnceLock<Vec<&'static str>> = OnceLock::new();
    V.get_or_init(|| sorted_fillers(&HEAD_FILLERS))
}

fn tail_fillers_sorted() -> &'static Vec<&'static str> {
    static V: OnceLock<Vec<&'static str>> = OnceLock::new();
    V.get_or_init(|| sorted_fillers(&TAIL_FILLERS))
}

fn only_fillers() -> &'static HashSet<&'static str> {
    static V: OnceLock<HashSet<&'static str>> = OnceLock::new();
    V.get_or_init(|| {
        let mut set: HashSet<&'static str> = HEAD_FILLERS.iter().copied().collect();
        for extra in ["این", "اون", "چی", "کدوم", "چیه"] {
            set.insert(extra);
        }
        set
    })
}

pub const REJECT_HEADS: [&str; 15] = [
    "کی", "چی", "چرا", "چطور", "چگونه", "کجا", "چند", "آیا", "کدوم", "چه", "چیه", "کیه",
    "کیف", "چجوری", "چه جوری",
];

pub const REJECT_TAILS: [&str; 23] = [
    "شد", "شده", "کرد", "کرده", "کن", "کنم", "کنی", "کنید", "بود", "بوده", "میشه",
    "میشم", "نیست", "ندارم", "داریم", "دارین", "بدم", "بدین", "خوبه", "خوب", "عالیه",
    "بده", "افتضاح",
];

fn re_cut() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| {
        Regex::new(
            r"(?:^|\s)(?:رو کسی داره|را کسی داره|رو کسی|را کسی|رو داره|را داره|کسی داره|نداره|داره|دارد|داری|دارید|دارین|دارن|دارند|داشته باشه|وجود داره|وجود دارد|هست|نیست|پیدا میشه|پیدا نمیشه|سراغ داره|رو می خوام|را می خوام|رو میخوام|را میخوام|رو داری|را داری|می خوام|میخوام|می خوای|میخوای|کجان|کجاست|کجا|کیه|چیه|چی|کی|لطفا|ممنون|بفرست|بده|بدید|بدم)\b",
        )
        .unwrap()
    })
}

fn re_command() -> &'static Regex {
    static R: OnceLock<Regex> = OnceLock::new();
    R.get_or_init(|| {
        Regex::new(r"(?s)^\s*/([A-Za-z_][A-Za-z0-9_]{0,31})(?:@[A-Za-z0-9_]{3,32})?(?:[ \t]+(.*))?$")
            .unwrap()
    })
}

pub fn parse_command(text: &str) -> (String, String) {
    let m = match re_command().captures(text) {
        Some(m) => m,
        None => return (String::new(), String::new()),
    };
    let cmd = m.get(1).map(|x| x.as_str().to_lowercase()).unwrap_or_default();
    let args = m
        .get(2)
        .map(|x| x.as_str().trim().to_string())
        .unwrap_or_default();
    (cmd, args)
}

pub fn has_farsisaz_mention(text: &str) -> bool {
    re_farsisaz().is_match(&normalize(text))
}

pub fn has_translation_mention(text: &str) -> bool {
    re_translate().is_match(&normalize(text))
}

pub fn has_topic_mention(text: &str) -> bool {
    has_farsisaz_mention(text) || has_translation_mention(text)
}

pub fn has_question_phrase(text: &str) -> bool {
    let flat = normalize(text);
    // normalize already replaced punctuation with spaces and collapsed whitespace.
    if flat.is_empty() {
        return false;
    }
    let words: HashSet<&str> = flat.split_whitespace().collect();
    for phrase in QUESTION_PHRASES.iter() {
        if flat.contains(*phrase) {
            return true;
        }
    }
    if words.contains("کسی")
        && ["داره", "دارد", "دارید", "دارن", "دارند", "هست", "نداره"]
            .iter()
            .any(|w| words.contains(w))
    {
        return true;
    }
    false
}

fn strip_affixes(text: &str) -> String {
    let mut current = text.to_string();
    let mut changed = true;
    while changed && !current.is_empty() {
        changed = false;
        for filler in head_fillers_sorted().iter() {
            if current.as_str() == *filler {
                current = String::new();
                changed = true;
                break;
            }
            if current.starts_with(*filler) {
                let rest = &current[filler.len()..];
                if rest.starts_with(' ') {
                    current = rest[1..].trim().to_string();
                    changed = true;
                }
            }
        }
        for filler in tail_fillers_sorted().iter() {
            if current.as_str() == *filler {
                current = String::new();
                changed = true;
                break;
            }
            let suffix = format!(" {}", filler);
            if current.ends_with(&suffix) {
                let new_len = current.len() - suffix.len();
                current = current[..new_len].trim().to_string();
                changed = true;
            }
        }
    }
    current
}

fn clean_game(fragment: &str) -> String {
    let mut text = normalize(fragment);
    if text.is_empty() {
        return String::new();
    }
    text = re_farsisaz().replace_all(&text, " ").into_owned();
    text = re_translate().replace_all(&text, " ").into_owned();
    text = text.split_whitespace().collect::<Vec<_>>().join(" ");
    if text.is_empty() {
        return String::new();
    }
    text = strip_affixes(&text);
    if let Some(m) = re_cut().find(&text) {
        text = text[..m.start()].trim().to_string();
    }
    text = strip_affixes(&text);
    text = text.trim_matches(|c| " -,.:;".contains(c)).to_string();
    if text.chars().count() < 2 || only_fillers().contains(text.as_str()) {
        return String::new();
    }
    if matches!(
        text.as_str(),
        "داره" | "هست" | "بازی" | "فارسی ساز" | "فارسیساز" | "چی" | "ترجمه"
    ) {
        return String::new();
    }
    let words: Vec<&str> = text.split_whitespace().collect();
    if words.is_empty() {
        return String::new();
    }
    if REJECT_HEADS.contains(&words[0]) || REJECT_TAILS.contains(&words[words.len() - 1]) {
        return String::new();
    }
    if !text
        .chars()
        .any(|c| c.is_alphanumeric() || ('\u{0600}'..='\u{06ff}').contains(&c))
    {
        return String::new();
    }
    take_chars(&text, 60).trim().to_string()
}

fn take_chars(text: &str, limit: usize) -> &str {
    match text.char_indices().nth(limit) {
        Some((idx, _)) => &text[..idx],
        None => text,
    }
}

pub fn extract_game(text: &str) -> String {
    let raw = text.trim();
    if raw.is_empty() {
        return String::new();
    }
    let (command, args) = parse_command(raw);
    if command == "rit" {
        return if args.is_empty() {
            String::new()
        } else {
            clean_game(&args)
        };
    }
    let source = normalize(raw);
    if source.is_empty() {
        return String::new();
    }
    let found = re_farsisaz()
        .find(&source)
        .map(|m| (m.start(), m.end()))
        .or_else(|| re_translate().find(&source).map(|m| (m.start(), m.end())));
    if let Some((start, end)) = found {
        let after = clean_game(&source[end..]);
        if !after.is_empty() {
            return after;
        }
        let tail = source[end..].split_whitespace().collect::<Vec<_>>().join(" ");
        if tail.is_empty() {
            return clean_game(&source[..start]);
        }
        return String::new();
    }
    clean_game(&source)
}

pub fn has_query_letters(text: &str) -> bool {
    let core = core_text(&normalize(text));
    core.chars()
        .any(|c| c.is_alphabetic() || ('\u{0600}'..='\u{06ff}').contains(&c))
}

pub fn has_request_intent(text: &str) -> bool {
    if text.contains('?') || text.contains('؟') {
        return true;
    }
    let flat = normalize(text);
    if flat.is_empty() || has_question_phrase(&flat) {
        return true;
    }
    let words: HashSet<&str> = flat.split_whitespace().collect();
    let strong = [
        "کسی", "میخوام", "میخوای", "لطفا", "پیدا", "سراغ", "کجا", "کجاست", "کجان",
        "بفرست", "بده", "بدید", "بدم", "لینک", "دانلود", "هست", "نیست", "وجود", "داشته",
        "باشه", "نداره", "داره", "دارد", "داری", "دارید", "دارن", "دارند", "میخواستم",
    ];
    for phrase in [
        "می خوام",
        "می خوای",
        "پیدا میشه",
        "پیدا نمیشه",
        "وجود داره",
        "وجود دارد",
        "داشته باشه",
    ] {
        if flat.contains(phrase) {
            return true;
        }
    }
    strong.iter().any(|w| words.contains(w))
}

fn has_kasi_pattern(text: &str) -> bool {
    let flat = normalize(text);
    let words: HashSet<&str> = flat.split_whitespace().collect();
    if !words.contains("کسی") {
        return false;
    }
    [
        "داره", "دارد", "دارید", "دارن", "دارند", "هست", "نداره", "پیدا", "میشه",
    ]
    .iter()
    .any(|w| words.contains(w))
}

pub fn analyse_message(text: &str) -> (bool, String) {
    let raw = text.trim();
    if raw.is_empty() {
        return (false, String::new());
    }
    let (command, args) = parse_command(raw);
    if command == "rit" {
        let game = if args.is_empty() {
            String::new()
        } else {
            clean_game(&args)
        };
        return (!game.is_empty(), game);
    }
    let game = extract_game(raw);
    if game.is_empty() {
        return (false, String::new());
    }
    if has_topic_mention(raw) {
        if has_request_intent(raw) {
            return (true, game);
        }
        let mut stripped = normalize(raw);
        stripped = re_farsisaz().replace_all(&stripped, " ").into_owned();
        stripped = re_translate().replace_all(&stripped, " ").into_owned();
        stripped = stripped
            .split_whitespace()
            .collect::<Vec<_>>()
            .join(" ");
        if stripped == game {
            return (true, game);
        }
        return (false, String::new());
    }
    if has_kasi_pattern(raw) && has_question_phrase(raw) {
        return (true, game);
    }
    (false, String::new())
}

// --- small talk (disabled in release 92) ---------------------------------------------------

pub fn strip_bot_mention(text: &str) -> String {
    static RE1: OnceLock<Regex> = OnceLock::new();
    static RE2: OnceLock<Regex> = OnceLock::new();
    let r1 = RE1.get_or_init(|| Regex::new(r"@?\s*ritro_peak_bot").unwrap());
    let r2 = RE2.get_or_init(|| Regex::new(r"@?\s*ritro\s*peak\s*bot").unwrap());
    let value = normalize(text);
    let value = r1.replace_all(&value, " ").into_owned();
    let value = r2.replace_all(&value, " ").into_owned();
    value
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .trim_matches(|c| " ?!.,،؟".contains(c))
        .to_string()
}

pub fn small_talk_answer(_text: &str) -> &'static str {
    ""
}
