"""Upload art to the Ritro media host (media.cypressgames.ir).

Uploader contract (rtx2222, docs/PALLY-COORDINATION.md 15:29):
  POST {MEDIA_BASE_URL}/upload.php
    header X-Upload-Token: <MEDIA_TOKEN>
    multipart: file=<bytes>, dir=<images|games>  (optional, default per server)
  -> JSON with {"url": "..."}
Health check: GET {MEDIA_BASE_URL}/upload.php?check=1 -> ok

The check parameter only answers the health check (plain "ok"); it is never sent with an
upload, because upload.php?check=1 does not take a file.

Usage:
  MEDIA_TOKEN=... python3 ops/media_upload.py --test
      GETs upload.php?check=1 (health), then POSTs a small generated PNG to upload.php
      (dir=games) and verifies the returned URL actually loads. Never prints the token.
Env:
  MEDIA_TOKEN       upload token (required; secret)
  MEDIA_TOKEN_FILE  file holding the token when MEDIA_TOKEN is unset
  MEDIA_BASE_URL    defaults to https://media.cypressgames.ir
"""
from __future__ import annotations

import json
import os
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

DEFAULT_BASE = "https://media.cypressgames.ir"
UA = "Mozilla/5.0 (compatible; RitroHub/1.0; +https://ritrohub.ir)"


def media_base() -> str:
    return (os.environ.get("MEDIA_BASE_URL") or DEFAULT_BASE).strip().rstrip("/")


def media_token() -> str:
    tok = (os.environ.get("MEDIA_TOKEN") or "").strip()
    if tok:
        return tok
    for path in (os.environ.get("MEDIA_TOKEN_FILE") or "", "/tmp/media_token"):
        if path and os.path.isfile(path):
            try:
                tok = open(path, "r", encoding="utf-8").read().strip()
            except OSError:
                tok = ""
            if tok:
                return tok
    return ""


def _multipart(fields: dict, files: dict, boundary: str) -> bytes:
    out = bytearray()
    for name, value in fields.items():
        out += f"--{boundary}\r\n".encode()
        out += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        out += str(value).encode("utf-8") + b"\r\n"
    for name, (filename, data, ctype) in files.items():
        out += f"--{boundary}\r\n".encode()
        out += (
            f'Content-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            f"Content-Type: {ctype}\r\n\r\n"
        ).encode()
        out += data + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out)


def _parse_json(raw: bytes):
    text = raw.decode("utf-8", "replace").strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    # Some PHP uploaders print warnings before the JSON; try the outer {...} object.
    start = text.find("{")
    end = text.rfind("}")
    if 0 <= start < end:
        try:
            return json.loads(text[start:end + 1])
        except Exception:
            pass
    return None


def verify_url(url: str, timeout: int = 20) -> dict:
    url = str(url or "").strip()
    if not url.startswith(("http://", "https://")):
        return {"ok": False, "status": 0, "reason": "not_http"}
    last = None
    for method in ("GET", "HEAD"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": UA, "Accept": "image/*,*/*"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                status = int(getattr(r, "status", 200) or 200)
                ctype = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                length = int(r.headers.get("Content-Length") or 0)
                if method == "GET":
                    body = r.read(4096)
                    length = length or len(body)
                if 200 <= status < 400:
                    return {"ok": True, "status": status, "content_type": ctype, "bytes": length}
        except Exception as exc:
            last = f"{type(exc).__name__}"
    return {"ok": False, "status": 0, "reason": last or "unreachable"}


def upload_bytes(data: bytes, filename: str, directory: str = "images",
                 content_type: str = "image/jpeg", query: str = "",
                 base: str | None = None, token: str | None = None, timeout: int = 45) -> dict:
    base = (base or media_base()).rstrip("/")
    token = token if token is not None else media_token()
    if not token:
        return {"ok": False, "error": "no_token"}
    if not data:
        return {"ok": False, "error": "empty_file"}
    boundary = "----ritro" + format(int(time.time() * 1000), "x")
    body = _multipart({"dir": directory}, {"file": (filename, data, content_type)}, boundary)
    url = f"{base}/upload.php" + (("?" + query.lstrip("?")) if query else "")
    req = urllib.request.Request(
        url, data=body, method="POST",
        headers={
            "User-Agent": UA,
            "Accept": "application/json",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "X-Upload-Token": token,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status = int(getattr(r, "status", 200) or 200)
            raw = r.read(200000)
            ctype = r.headers.get("Content-Type") or ""
    except urllib.error.HTTPError as exc:
        raw = exc.read(2000) if hasattr(exc, "read") else b""
        return {"ok": False, "error": "http_error", "status": exc.code,
                "body_preview": raw.decode("utf-8", "replace")[:200]}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__}
    js = _parse_json(raw)
    if not isinstance(js, dict):
        return {"ok": False, "error": "not_json", "status": status,
                "response_type": ctype, "body_preview": raw.decode("utf-8", "replace")[:200]}
    data_obj = js.get("data") if isinstance(js.get("data"), dict) else {}
    out_url = str(js.get("url") or data_obj.get("url") or "").strip()
    if out_url.startswith("/"):
        out_url = base + out_url
    if not out_url:
        return {"ok": False, "error": "no_url", "status": status, "json_keys": list(js.keys())[:12]}
    check = verify_url(out_url)
    return {"ok": bool(check.get("ok")), "status": status, "url": out_url, "verified": bool(check.get("ok")),
            "verify": check, "response": {k: js.get(k) for k in ("ok", "url", "name", "dir", "size", "bytes") if k in js}}


def _small_png(width: int = 64, height: int = 64) -> bytes:
    """Tiny valid PNG (solid light tile) built with stdlib only."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes((234, 234, 234)) * width for _ in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def self_test() -> int:
    base = media_base()
    tok = media_token()
    result = {"base": base, "token_present": bool(tok), "check_endpoint": ""}
    try:
        req = urllib.request.Request(f"{base}/upload.php?check=1", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            result["check_endpoint"] = r.read(80).decode("utf-8", "replace").strip()
    except Exception as exc:
        result["check_endpoint"] = f"error:{type(exc).__name__}"
    png = _small_png()
    up = upload_bytes(png, "ritro-media-upload-test.png", directory="games",
                      content_type="image/png")
    result.update({"upload": up, "ok": bool(up.get("ok") and up.get("verified"))})
    print("MEDIA_UPLOAD_TEST:" + json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    if "--test" in sys.argv:
        raise SystemExit(self_test())
    print("usage: python3 ops/media_upload.py --test", file=sys.stderr)
    raise SystemExit(2)
