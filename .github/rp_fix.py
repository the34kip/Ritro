from pathlib import Path
p = Path(__file__).resolve().parent / 'rp_patch.py'
s = p.read_text(encoding='utf-8')
old = '''    anchor = "  type BuiltRow = { key: string; title: string; eyebrow: string; more_href: string; items: any[] };"
    s = must_replace(s, anchor, hero_block + anchor, name="+page.svelte hero insert")
    start = s.index("  // The Steam-style featured block:")
    end = s.index("  $effect(() => {", start)
    s = s[:start] + s[end:]
'''
new = '''    start = s.index("  // The Steam-style featured block:")
    end = s.index("  $effect(() => {", start)
    s = s[:start] + s[end:]
    anchor = "  type BuiltRow = { key: string; title: string; eyebrow: string; more_href: string; items: any[] };"
    s = must_replace(s, anchor, hero_block + anchor, name="+page.svelte hero insert")
'''
if old in s:
    s = s.replace(old, new, 1)
    p.write_text(s, encoding='utf-8')
    print('rp_patch reordered')
else:
    print('already fixed or anchor missing')
