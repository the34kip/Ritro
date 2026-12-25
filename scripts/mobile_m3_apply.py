"""Apply the /m mobile rebuild payload (scripts/m3p1..4.b64 are raw tar.gz bytes) and verify it."""
import io
import pathlib
import re
import sys
import tarfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
PARTS = [ROOT / "scripts" / f"m3p{i}.b64" for i in (1, 2, 3, 4)]

EXPECT = {
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/mobile.css",
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/m/+layout.svelte",
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/m/+page.svelte",
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/m/search/+page.svelte",
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/m/games/+page.svelte",
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/m/game/[id]/+page.svelte",
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/m/shop/+page.svelte",
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/m/friends/+page.svelte",
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/routes/m/me/+page.svelte",
    "scripts/ritro-mobile-shots.py",
    "Ritrohub/CHANGES-R122-MOBILE-FA.md",
}


def main() -> int:
    raw = b"".join(p.read_bytes() for p in PARTS)
    print(f"payload bytes: {len(raw)}")
    try:
        tf = tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz")
    except Exception as exc:
        print(f"PAYLOAD_ERROR: {exc!r}")
        return 1
    written = set()
    with tf:
        for m in tf.getmembers():
            if not m.isfile():
                continue
            name = m.name.lstrip("/")
            if ".." in name.split("/"):
                print(f"BAD_PATH: {name}")
                return 1
            dest = ROOT / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            body = tf.extractfile(m).read()
            dest.write_bytes(body)
            written.add(name)
            print(f"wrote {name} ({len(body)} bytes)")
    if written != EXPECT:
        print(f"FILES_MISMATCH missing={sorted(EXPECT - written)} extra={sorted(written - EXPECT)}")
        return 1

    css = (ROOT / "Ritrohub/ritrohub/RitroHUB.ir/frontend/src/mobile.css").read_text(encoding="utf-8")
    for marker in (
        ".m-tile { flex: 0 0 168px; width: 168px;",
        ".m-btn {\n  min-height: 52px;",
        ".m-tab {\n  min-height: 68px;",
        "font-size: 16px;",
        ".m-item-price {",
    ):
        if marker not in css:
            print(f"CSS_CHECK_FAIL: {marker!r}")
            return 1
    if css.count("{") != css.count("}"):
        print("CSS_CHECK_FAIL: brace imbalance")
        return 1

    for rel in sorted(EXPECT):
        if not rel.endswith(".svelte"):
            continue
        text = (ROOT / rel).read_text(encoding="utf-8")
        m = re.search(r"<script[^>]*>(.*?)</script>", text, re.S)
        sc = m.group(1) if m else ""
        for o, c in (("{", "}"), ("(", ")"), ("[", "]")):
            if sc.count(o) != sc.count(c):
                print(f"SVELTE_CHECK_FAIL: {rel} script {o}{c} imbalance")
                return 1
        for tag in ("if", "each", "await", "key", "snippet"):
            a = len(re.findall(r"\{#" + tag + r"\b", text))
            b = len(re.findall(r"\{/" + tag + r"\}", text))
            if a != b:
                print(f"SVELTE_CHECK_FAIL: {rel} block {tag} {a}!={b}")
                return 1
    py = (ROOT / "scripts/ritro-mobile-shots.py").read_text(encoding="utf-8")
    compile(py, "ritro-mobile-shots.py", "exec")
    print("MOBILE_M3_APPLY_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
