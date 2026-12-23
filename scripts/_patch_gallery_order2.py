import io, os, sys
ROOT = os.getcwd()
PAGE = os.path.join(ROOT, "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/lib/components/ListingPage.svelte")
OLD = "  let gallery = $derived.by<string[]>(() => {"
NEW = "  let gallery: string[] = $derived.by(() => {"
with io.open(PAGE, encoding="utf-8") as f:
    s = f.read()
if OLD not in s:
    print("ALREADY_OR_MISSING")
    sys.exit(1)
s = s.replace(OLD, NEW, 1)
with io.open(PAGE, "w", encoding="utf-8") as f:
    f.write(s)
print("PATCH_OK type move")
