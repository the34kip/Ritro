import sys
from pathlib import Path

R = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
FE = R / "Ritrohub/ritrohub/RitroHUB.ir/frontend/src"
BE = R / "Ritrohub/ritrohub/Ritro_backend/R.i.s.h"
H = Path(__file__).resolve().parent


def rep(p, a, b, n=1):
    t = p.read_text("utf-8")
    c = t.count(a)
    if c != n:
        raise SystemExit(f"{p.name}: expected {n} match, found {c}: {a[:60]!r}")
    p.write_text(t.replace(a, b), "utf-8")


(FE / "lib/components/CoverCollage.svelte").write_text((H / "CoverCollage.svelte").read_text("utf-8"), "utf-8")
(FE / "lib/components/StoreCategoryRow.svelte").write_text((H / "StoreCategoryRow.new.svelte").read_text("utf-8"), "utf-8")

P = FE / "routes/+page.svelte"
helper = """  const coverList = (cards: any[], extra: any = null): string[] => {
    const out: string[] = [];
    for (const value of [...asList(extra), ...asList(cards).map((card: any) => card?.cover)]) {
      const src = String(value ?? '').trim();
      if (src && !out.includes(src) && out.length < 12) out.push(src);
    }
    return out;
  };
"""
rep(P, "import StoreCategoryRow from '$lib/components/StoreCategoryRow.svelte';\n",
    "import StoreCategoryRow from '$lib/components/StoreCategoryRow.svelte';\n  import CoverCollage from '$lib/components/CoverCollage.svelte';\n")
rep(P, "  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');\n",
    "  const fa = (value: number) => Number(value || 0).toLocaleString(locale === 'en' ? 'en-US' : 'fa-IR');\n" + helper)
rep(P, "(entry.kind === 'game' && item?.kind === 'featured'));\n",
    "(entry.kind === 'game' && item?.kind === 'featured'));\n      const covers = coverList(matches, rows.flatMap((item: any) => asList(item?.covers)));\n")
rep(P, "image: art ? String(art.cover) : '',", "image: covers[0] ?? (art ? String(art.cover) : ''),\n        covers,")
rep(P, "const out: { label: string; count: number; image: string; href: string }[] = [];",
    "const out: { label: string; count: number; image: string; covers: string[]; href: string }[] = [];")
rep(P, "const cover = String(items.find((card: any) => card?.cover)?.cover ?? '');",
    "const covers = coverList(items, row?.covers);")
rep(P, "        image: cover,", "        image: covers[0] ?? '',\n        covers,")
rep(P, "const card = (heroPool as any[]).find((c: any) =>", "const matched = (heroPool as any[]).filter((c: any) =>")
rep(P, "        asList(c?.tags).some((t: any) => String(t).toLowerCase() === key)\n      );\n      out.push({",
    "        asList(c?.tags).some((t: any) => String(t).toLowerCase() === key)\n      );\n      const covers = coverList(matched);\n      out.push({")
rep(P, "image: String(card?.cover ?? ''),", "image: covers[0] ?? '',\n        covers,")
rep(P, "type KindCollection = { kind: string; label: string; count: number; href: string; image: string };",
    "type KindCollection = { kind: string; label: string; count: number; href: string; image: string; covers: string[] };")
rep(P, "const card = pool.find((item: any) => String(item?.kind ?? '') === kind);",
    "const kindCards = pool.filter((item: any) => String(item?.kind ?? '') === kind);\n      const card = kindCards[0] ?? null;")
rep(P, "const art = card ? cardArt(card, locale) : null;\n      out.push({",
    "const art = card ? cardArt(card, locale) : null;\n      const covers = coverList(kindCards, asList(row?.covers));\n      out.push({")
rep(P, "image: art?.image ?? ''", "image: covers[0] ?? art?.image ?? '',\n        covers")
rep(P, "{#if tile.image}<img src={tile.image} alt=\"\" loading=\"lazy\" decoding=\"async\" />{/if}",
    "<CoverCollage covers={tile.covers} seed={`kind:${tile.kind}`} cols={6} rows={3} />")
rep(P, "                {#if col.image}\n                  <img class:darkened={col.kind === 'mod'} src={col.image} alt=\"\" loading=\"lazy\" decoding=\"async\" />\n                {/if}\n",
    "                <CoverCollage covers={col.covers} seed={`collection:${col.kind}`} cols={6} rows={3} />\n")

F = BE / "app/services/feed.py"
rep(F, "        genre_rows_payload.append({\n            \"key\": f\"genre_{index + 1}\",\n",
    "        covers: list[str] = []\n"
    "        for g_row in rows_for_tag:\n"
    "            g_cover = (g_row.images or [\"\"])[0] if g_row.images else \"\"\n"
    "            if g_cover and g_cover not in covers:\n"
    "                covers.append(str(g_cover))\n"
    "            if len(covers) >= 12:\n"
    "                break\n"
    "        genre_rows_payload.append({\n            \"key\": f\"genre_{index + 1}\",\n")
rep(F, "            \"items\": items,\n        })\n",
    "            \"items\": items,\n            \"covers\": covers,\n        })\n")
rep(F, "    kind_counts = dict((db.query(DownloadListing.kind, func.count(DownloadListing.id))\n",
    "    kind_covers: dict[str, list[str]] = {}\n"
    "    for kind_key in (\"game\", \"featured\", \"mod\", \"localization\", \"tool\"):\n"
    "        bucket: list[str] = []\n"
    "        shown = (db.query(DownloadListing.images)\n"
    "                 .filter(DownloadListing.status == PUBLIC, DownloadListing.kind == kind_key)\n"
    "                 .order_by(*_steam_then_rating_order()).limit(60).all())\n"
    "        for (images,) in shown:\n"
    "            cover = (images or [\"\"])[0] if images else \"\"\n"
    "            if cover and cover not in bucket:\n"
    "                bucket.append(str(cover))\n"
    "            if len(bucket) >= 12:\n"
    "                break\n"
    "        kind_covers[kind_key] = bucket\n"
    "    kind_counts = dict((db.query(DownloadListing.kind, func.count(DownloadListing.id))\n")
rep(F, "        {\"kind\": key, \"label\": KIND_LABELS_FA.get(key, key), \"count\": int(kind_counts.get(key, 0))}\n",
    "        {\"kind\": key, \"label\": KIND_LABELS_FA.get(key, key), \"count\": int(kind_counts.get(key, 0)),\n"
    "         \"covers\": kind_covers.get(key, [])}\n")

C5 = FE / "glass-dusk-5.css"
rep(C5, ".site-shell .store-kind-art img {\n", ".site-shell .store-kind-art > img {\n")
rep(C5, ".site-shell .store-kind-tile:hover .store-kind-art img {\n",
    ".site-shell .store-kind-tile:hover .store-kind-art > img {\n")

C6 = FE / "glass-dusk-6.css"
t = C6.read_text("utf-8")
if "cover-collage backdrop on category tiles" not in t:
    t += ("\n/* ---- live cover-collage backdrop on category tiles (owner 22:17-22:19) ---- */\n"
          ".site-shell .scat-tile:hover .collage-plane,\n"
          ".site-shell .store-kind-tile:hover .collage-plane,\n"
          ".site-shell .collection-card:hover .collage-plane {\n"
          "  transform: translate(-50%, -50%) rotate(-24deg) scale(1.06);\n"
          "  filter: brightness(1.08);\n}\n")
    C6.write_text(t, "utf-8")
print("PATCH_OK")
