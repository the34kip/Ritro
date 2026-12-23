#!/usr/bin/env python3
"""Ritro launcher/backend v1.0.26 apply script (run by .github/workflows/launcher-v125.yml).

Applies the v1.0.26 patch to Launcher/src/main.rs (installed-game account library sync,
Steam-backed online games install/launch through Steam never with a crack) and mounts the
v1.0.26 launcher library / RP shop / mobile routers into launcher_social.py (which the
existing workflow commits; main.py already includes launcher_social.router).
"""
import base64
import gzip
import os
import subprocess
import tempfile

PATCH_B64 = """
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
"""

MOUNT_BLOCK = """

# --- v1.0.26 launcher library / shop / mobile routers (ritro_v126_mount) --------------
# main.py includes this module's router inside its try block; mounting the new routers
# here exposes them without touching main.py. The account library route is inserted at
# the front of account.router BEFORE main.py includes account.router, so GET
# /api/account/library returns favourites + launcher-installed games.
try:
    from app.api import launcher_library as _ritro_launcher_library
    router.include_router(_ritro_launcher_library.router)
    from app.api import account as _ritro_account
    _ritro_existing = {getattr(r, "path", "") for r in _ritro_account.router.routes}
    for _ritro_route in reversed(_ritro_launcher_library.account_router.routes):
        if getattr(_ritro_route, "path", "") not in _ritro_existing:
            _ritro_account.router.routes.insert(0, _ritro_route)
except Exception:
    pass
try:
    from app.api import rp_shop as _ritro_rp_shop
    router.include_router(_ritro_rp_shop.router)
    router.include_router(_ritro_rp_shop.admin_router)
except Exception:
    pass
try:
    from app.api import mobile_app as _ritro_mobile_app
    router.include_router(_ritro_mobile_app.router)
except Exception:
    pass
"""


def main():
    raw = gzip.decompress(base64.b64decode("".join(PATCH_B64.split())))
    fd, path = tempfile.mkstemp(suffix=".patch")
    try:
        os.write(fd, raw)
        os.close(fd)
        subprocess.run(["git", "apply", "--whitespace=nowarn", path], check=True)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    social = "Ritrohub/ritrohub/Ritro_backend/R.i.s.h/app/api/launcher_social.py"
    text = open(social, encoding="utf-8").read()
    if "ritro_v126_mount" not in text:
        open(social, "w", encoding="utf-8").write(text.rstrip("\n") + "\n" + MOUNT_BLOCK)
        print("launcher_social.py: v1.0.26 routers mounted")
    else:
        print("launcher_social.py: v1.0.26 routers already mounted")
    print("launcher v1.0.26 patch applied")


if __name__ == "__main__":
    main()
