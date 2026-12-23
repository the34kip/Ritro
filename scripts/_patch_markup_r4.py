import io
import re

FILES = [
    ("Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/components/ListingPage.svelte", "ListingPage"),
    ("Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/components/DownloadForm.svelte", "DownloadForm"),
]

RM = "(typeof window !== 'undefined' && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches)"

for path, name in FILES:
    with io.open(path, encoding="utf-8") as f:
        s = f.read()
    orig = s
    style_count = s.count(' style="image-rendering:pixelated"')
    s = s.replace(' style="image-rendering:pixelated"', '')
    if name == "ListingPage":
        old = re.compile(r"\?\.scrollIntoView\(\{\s*behavior:\s*'smooth',\s*block:\s*'start'\s*\}\)")
        new = "?.scrollIntoView({ behavior: " + RM + " ? 'auto' : 'smooth', block: 'start' })"
    else:
        old = re.compile(r"el\.scrollIntoView\(\{\s*block:\s*'center',\s*behavior:\s*'smooth'\s*\}\)")
        new = "el.scrollIntoView({ block: 'center', behavior: " + RM + " ? 'auto' : 'smooth' })"
    s, nscroll = old.subn(new, s, count=1)
    if s == orig:
        print(name + ": ALREADY_UP_TO_DATE")
        continue
    if '<script' not in s or '</style>' not in s:
        print(name + ": SANITY_FAILED")
        raise SystemExit(1)
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(s)
    print(name + ": inline_styles_removed=" + str(style_count) + " scroll_patched=" + str(nscroll))
