import base64
import gzip
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
NETPLAY_GZ = (
"__NETPLAY__"
)
OVERLAY_GZ = (
"__OVERLAY__"
)
PATCH_GZ = (
"__DIFF__"
)

for rel, blob in [("Launcher/src/netplay.rs", NETPLAY_GZ), ("Launcher/src/overlay.rs", OVERLAY_GZ)]:
    data = gzip.decompress(base64.b64decode(blob))
    (ROOT / rel).write_bytes(data)
    print("wrote", rel, len(data))

patch = gzip.decompress(base64.b64decode(PATCH_GZ))
r = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], input=patch, cwd=str(ROOT))
if r.returncode != 0:
    print("git apply failed", r.returncode)
    sys.exit(r.returncode)
print("patch applied")
