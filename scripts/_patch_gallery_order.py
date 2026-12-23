import io, os, sys

ROOT = os.getcwd()
PAGE = os.path.join(ROOT, "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/components/ListingPage.svelte")

OLD = """  // The cover is its own slot; the gallery shows the rest (no duplicate first image).
  let gallery = $derived<string[]>(
    listing.cover ? allImages.filter((src) => src !== listing.cover) : allImages.slice(1)
  );"""

NEW = """  // The cover is its own slot; the gallery shows the rest (no duplicate first image).
  // Gallery order: Steam screenshots (gallery/steam/<appid>-N.webp) first, sorted -1..-N so
  // the full-quality 1920x1080 first shot leads; artwork (hero, logo, cover crops) never
  // shows up as a gallery shot; other uploads follow in their stored order.
  let gallery = $derived.by<string[]>(() => {
    const rest = listing.cover
      ? allImages.filter((src) => src !== listing.cover)
      : allImages.slice(1);
    const shots: { src: string; n: number }[] = [];
    const others: string[] = [];
    for (const raw of rest) {
      const src = String(raw || '');
      if (!src) continue;
      const m = src.match(/\\/gallery\\/steam\\/(\\d+)-(\\d+)\\.webp(?:\\?|$)/i);
      if (m) { shots.push({ src, n: Number(m[2]) }); continue; }
      if (/\\/(?:heroes|logos|covers)\\/steam\\//i.test(src) || /library[_-]?hero/i.test(src) || /(^|\\/)logo\\.(png|webp)(\\?|$)/i.test(src)) continue;
      others.push(src);
    }
    shots.sort((a, b) => a.n - b.n);
    const out: string[] = [];
    for (const s of shots) if (!out.includes(s.src)) out.push(s.src);
    for (const o of others) if (!out.includes(o)) out.push(o);
    return out;
  });"""

with io.open(PAGE, encoding="utf-8") as f:
    s = f.read()
if NEW in s:
    print("ALREADY_PATCHED")
    sys.exit(0)
if OLD not in s:
    print("ANCHOR_MISSING")
    sys.exit(1)
s = s.replace(OLD, NEW, 1)
with io.open(PAGE, "w", encoding="utf-8") as f:
    f.write(s)
print("PATCH_OK gallery order")
