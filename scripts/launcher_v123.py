#!/usr/bin/env python3
"""Ritro Launcher v1.0.23 patch loader (idempotent). Run from the repo root.

The v1.0.23 source patch and the new 512px cat tile travel together, lzma-compressed
and base64-split over scripts/launcher_v123.c01..c40.b64 (text only in the repo).
This loader checks every chunk and the bundle hash, writes the tile to the launcher
and the site brand folders, then runs the patch.
"""
import base64
import hashlib
import lzma
import subprocess
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

ROOT = Path(__file__).resolve().parent.parent
PARTS = [
    ("launcher_v123.c01.b64", "fa58f00843532ce0f165f68930ba6f229c9194d7e39d7d27e34e8ef940c8d8f2"),
    ("launcher_v123.c02.b64", "fc9ec67de32b52214478508b1bf94e3aca11af2d6c90a1c390d36d62f4147885"),
    ("launcher_v123.c03.b64", "d46b8cb4c80b650e4d7426d72eaeaf6f447d18047625656ca4408dfe30b309c0"),
    ("launcher_v123.c04.b64", "3e76439ef0c515c302ab43dd4ea2c0956a5d1fefb917260ee915646c26084bde"),
    ("launcher_v123.c05.b64", "fb4b6b98e21c3ed6bb11da7dc7a622327472cb7c130d4c78a6ef79b1d0053976"),
    ("launcher_v123.c06.b64", "1cdaa819a03bfc22a4ff2ce9f8dfab86de27b7e80925b1e6579baa77cd07d664"),
    ("launcher_v123.c07.b64", "c486194881931b9d24eeca620d121f157d575c8b6d15d9c7e765d97aa57370c8"),
    ("launcher_v123.c08.b64", "bdac800fb7bacd5b85fc7d477d7ecfc13a3912d2c02c4286d73692c7f5133aa8"),
    ("launcher_v123.c09.b64", "8e22a59da5009da69f02632d325051047f285bf0072a4c5eea47e7e36a3fc8bf"),
    ("launcher_v123.c10.b64", "4721fd707f242ef0598e5ecffbe7ac5e1ba644c1aad1a0f9631b8e2c9adcdfad"),
    ("launcher_v123.c11.b64", "1169be4ff9c031f6509bee5e4baa1a48016245ea5a4223031b1ad42e5f1e0237"),
    ("launcher_v123.c12.b64", "7efe71968a11d04e37bd3404291df2191e53763947753e69fd70f2f645eff11b"),
    ("launcher_v123.c13.b64", "bf29d74821359aa342772520bf32377e6ff3152be13f67184e9ac8726963861a"),
    ("launcher_v123.c14.b64", "fa7ec17855f37c3659e0134ad292eff751dbac8bc36225e5f44dd62e7ca9aab7"),
    ("launcher_v123.c15.b64", "7e98e93fc26c4fa6ce4b2527c26603f35cfa68f1992492a9b3a908069630c7a6"),
    ("launcher_v123.c16.b64", "a936c51a9b0f84874ebc8ae1b3ca26ca26341105b8e7138fd5986f4c3763c5cc"),
    ("launcher_v123.c17.b64", "0dd4d92de5e0de5c51deb18ffc62627eaeba770a6c9dc55e38e53acaaa7c405f"),
    ("launcher_v123.c18.b64", "9176a8b9cce4b5eaed0ee8fc16ad89ed80ed384bd98a4b11902ded6224a29fcb"),
    ("launcher_v123.c19.b64", "94cfc695f01c281d1a380e56971f2e4bf98e924f5c35e5ebf3a12b14b58c3a03"),
    ("launcher_v123.c20.b64", "64df79471f37f5cbd9caa9fcedb20c244666cbcf8614c4effb2a276839aae688"),
    ("launcher_v123.c21.b64", "5c754d38d05df3cf0b83814cb80d5be74d3e0d36f6776af3edc76b7ee3256021"),
    ("launcher_v123.c22.b64", "443fbd38a7ba2b3cf1bbfc0dbe73542eb7558cacc0be78ccd755ae6648bfccc7"),
    ("launcher_v123.c23.b64", "61af81884b430fcf8e7318b81b1930de62060583e04ebfea7b670645e6294f78"),
    ("launcher_v123.c24.b64", "25a8eb1b22cbed8dce7a53d209aa662638bec189417f7f82631421edf88edc3c"),
    ("launcher_v123.c25.b64", "75bc6ec73d84ccf734b1b19be4179e9389b98c654fc4513885c009bc849dae6d"),
    ("launcher_v123.c26.b64", "71738c04e555deb517da4177f64af27561ed20777b6a3522e942aa946ccf9151"),
    ("launcher_v123.c27.b64", "95d7329a708beb4fc066c58abbf27fb6941c9c66dc9a492e94308cee8c01bd41"),
    ("launcher_v123.c28.b64", "1a5414daa04810bd4947b8d4bf2479be19793cf7cc40f3db8b569eabf5ad46d4"),
    ("launcher_v123.c29.b64", "01f22ab71bc664b33b5a5987f8781e7e12c4da9811d9f4454366448982748c43"),
    ("launcher_v123.c30.b64", "7d90235e27c109940205d97e1a0ceb09b5aeab8446a2d296dd6d6fc15656bd36"),
    ("launcher_v123.c31.b64", "838a8ae56f2433b9b6a169895c958137fcb7d87615cd5a2bdde177b093128a7f"),
    ("launcher_v123.c32.b64", "49c0101ba7a005ac68200bd68bdd58837f1b6d262f64b7cd5196b1cd27ff5ca2"),
    ("launcher_v123.c33.b64", "87ed1bb5a1c214f254401fc81f429af0ec9b711dcafe4a173c7b84355dcc357f"),
    ("launcher_v123.c34.b64", "797f190e832395a992794d9da5ee5a47a0ea640d7366d038e6e54d563bea754f"),
    ("launcher_v123.c35.b64", "40aeb5a8ca6b9581e403e47f159e465214664ee9d3fe2df2ab3fad031e54813e"),
    ("launcher_v123.c36.b64", "ba6c7cb7089e12a00dac110fff6f264a91df481c74b8e83618a1adca0953e973"),
    ("launcher_v123.c37.b64", "962eae5330b8ff07bceb046867b47d9b6b8ec6e2f139a1fce77b57828aa86000"),
    ("launcher_v123.c38.b64", "d75e5180460555896ae52c02abb2beb5a0274d1a3b2449955f81ee26845b1f2e"),
    ("launcher_v123.c39.b64", "4cac91e1093a97c64809705c06c0b0c55e8ba610ffc918695b705b33cbb0b59f"),
    ("launcher_v123.c40.b64", "ae2c8070cf0c94a54df9eca1f07c2475e788df3856219c3e4c8c0192c2b6f4fc"),
]
chunks = []
for name, want in PARTS:
    raw = (ROOT / "scripts" / name).read_text(encoding="ascii")
    clean = "".join(raw.split())
    got = hashlib.sha256(clean.encode("ascii")).hexdigest()
    if got != want:
        print("L123_PART_BAD: %s len=%d sha256=%s" % (name, len(clean), got), file=sys.stderr)
        sys.exit(1)
    chunks.append(clean)
bundle = lzma.decompress(base64.b64decode("".join(chunks)))
if hashlib.sha256(bundle).hexdigest() != "c0374d470b04ec5c4aa9b1db7be126c34216a9a7890c2693f8479c2fe8fe9b28":
    print("L123_BUNDLE_BAD", file=sys.stderr)
    sys.exit(1)
code, tile = bundle.split(b"\x00RITRO_TILE\x00", 1)
for rel in (
    "Launcher/assets/brand/bg-tile.jpg",
    "Ritrohub/ritrohub/RitroHUB.ir/frontend/static/assets/brand/bg-tile.jpg",
):
    p = ROOT / rel
    if not p.is_file() or p.read_bytes() != tile:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(tile)
        print("tile written: " + rel)
    else:
        print("ok (already): tile " + rel)
try:
    subprocess.run(
        ["git", "add", "Ritrohub/ritrohub/RitroHUB.ir/frontend/static/assets/brand/bg-tile.jpg"],
        cwd=str(ROOT),
        check=False,
    )
except Exception:
    pass
here = str(ROOT / "scripts" / "launcher_v123.py")
exec(compile(code.decode("utf-8"), here, "exec"), {"__file__": here, "__name__": "__main__"})
