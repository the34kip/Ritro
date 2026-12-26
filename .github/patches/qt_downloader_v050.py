#!/usr/bin/env python3
"""Apply the Qt launcher 0.5.0 internal download manager + install pipeline patch."""
import base64
import hashlib
import lzma
import subprocess
import sys
from pathlib import Path

PARTS = [Path(f".github/patches/qt050.b64.{i}") for i in (1, 2, 3)]
EXPECT_SHA256 = "3962a05a9e2ee37dd95ec88602176f8bbda62823714ee56bf1a16a8ef5005efd"
EXPECT_LEN = 24552

b64 = "".join(p.read_text(encoding="utf-8").strip() for p in PARTS)
if len(b64) != EXPECT_LEN or hashlib.sha256(b64.encode()).hexdigest() != EXPECT_SHA256:
    sys.exit(f"payload mismatch: len={len(b64)} expected {EXPECT_LEN}")
diff = lzma.decompress(base64.b64decode(b64))
res = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], input=diff)
if res.returncode != 0:
    sys.exit(f"git apply failed with code {res.returncode}")
files = [line.split(" b/", 1)[1].strip() for line in diff.decode("utf-8").splitlines() if line.startswith("diff --git ")]
for rel in files:
    if rel.endswith(".py"):
        compile(Path(rel).read_text(encoding="utf-8"), rel, "exec")
for p in PARTS:
    try:
        p.unlink()
    except OSError:
        pass
print("applied", len(files), "files:", ", ".join(files))
