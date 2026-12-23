import base64
import gzip
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
D = pathlib.Path(__file__).resolve().parent / "data"

for rel, name in [
    ("Launcher/src/netplay.rs", "launcher_v125_netplay.b64"),
    ("Launcher/src/overlay.rs", "launcher_v125_overlay.b64"),
]:
    blob = (D / name).read_text().strip()
    data = gzip.decompress(base64.b64decode(blob))
    (ROOT / rel).write_bytes(data)
    print("wrote", rel, len(data))

patch = gzip.decompress(base64.b64decode((D / "launcher_v125_patch.b64").read_text().strip()))
r = subprocess.run(["git", "apply", "--whitespace=nowarn", "-"], input=patch, cwd=str(ROOT))
if r.returncode != 0:
    print("git apply failed", r.returncode)
    sys.exit(r.returncode)
print("patch applied")
