#!/usr/bin/env python3
"""Follow-up to the noise filter: drop leaker/rumor/sales news titles (Nexus-style posts)."""
import pathlib
import sys

ARCHIVE = pathlib.Path("Bot/src/archive.rs")

OLD = r'(?i)رایگان\s*شد|کرک\s*شد|کرک\s+شده|توسط\s+[A-Za-z0-9_]+\s+کرک|لو\s*رفت|لیک\s*شد|خبر\s*فوری|#خبر|تاریخ\s*انتشار|بزودی|به\s*زودی|پیش[\s\u{200c}]*فروش|تخفیف|حراج|فروشگاه\s*epic|epic\s*games|در\s*کانال\s*قرار\s*دارد'
ADD = r'|لیکر|شایعه|شایعات|اینسایدر|insider|گفته\s*کاملاً|پورت\s*شده|فروش\s*داشته|میلیون\s*فروش|پرفروش|بیش\s*از\s*\d+\s*میلیون'

TESTS = '''        assert!(is_noise_post("فارسی‌ساز لیکر معروف راکستار natethehate گفته کاملاً از پورت شده", "خبر", false));
        assert!(is_noise_post("فارسی‌ساز gta v بیش از 215 میلیون فروش داشته", "خبر", false));
'''


def main() -> int:
    s = ARCHIVE.read_text(encoding="utf-8")
    if "لیکر" in s:
        print("already updated")
        return 0
    if OLD not in s:
        print("pattern not found")
        return 1
    s = s.replace(OLD, OLD + ADD, 1)
    marker = '        assert!(is_noise_post("فارسی ساز FarCry 5 بزودی منتشر میشود", "خبر", false));\n'
    if marker not in s:
        print("test marker not found")
        return 1
    s = s.replace(marker, marker + TESTS, 1)
    ARCHIVE.write_text(s, encoding="utf-8")
    print("updated archive.rs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
