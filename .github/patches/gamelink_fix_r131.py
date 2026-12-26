#!/usr/bin/env python3
"""R131 bootstrap: materialises the real patch file and its self_update script from the compressed parts committed with it, then runs the patch."""
import base64
import lzma
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
PARTS = os.path.join(HERE, "parts")


def load(prefix, count):
    data = "".join(
        open(os.path.join(PARTS, f"{prefix}_{i}.b64"), encoding="utf-8").read().strip()
        for i in range(count)
    )
    return lzma.decompress(base64.b64decode(data))


target = os.path.abspath(__file__)
src = load("r131_py", 4).decode("utf-8")
sh = load("r131_sh", 3)
with open(target, "w", encoding="utf-8", newline="\n") as f:
    f.write(src)
sh_path = os.path.join(HERE, "self_update_r131.sh")
with open(sh_path, "wb") as f:
    f.write(sh)
os.chmod(sh_path, 0o755)
shutil.rmtree(PARTS)
exec(compile(src, target, "exec"), {"__file__": target, "__name__": "__main__"})
