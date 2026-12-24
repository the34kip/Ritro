"""Release 108: import the hover-audit stylesheet after the R1 design system."""
import io
p = "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/+layout.svelte"
s = io.open(p, encoding="utf-8").read()
line = "  import '../site108-hover.css';"
if line not in s:
    old = "  import '../ritro-design-system-r1.css';"
    if old not in s:
        raise SystemExit("layout import anchor not found")
    s = s.replace(old, old + "\n" + line, 1)
    io.open(p, "w", encoding="utf-8").write(s)
    print("patched layout")
print("UI_OK")
