"""Virtual LAN over ZeroTier + Goldberg LAN settings + live LAN server discovery."""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import requests

from .api import ApiError
from . import paths

BAKED_NETWORK_ID = "8056c2e21c000001"
ZT_API = "http://127.0.0.1:9993"
ZT_MSI_URL = "https://download.zerotier.com/dist/ZeroTier%20One.msi"
ZT_DOWNLOAD_URL = "https://www.zerotier.com/download/"
GOLDBERG_PORT = 47584


@dataclass
class LanStatus:
    network_id: str = ""
    zt_online: bool = False
    zt_version: str = ""
    zt_address: str = ""
    net_status: str = ""
    ip: str = ""
    ip_cidr: str = ""
    broadcast: str = ""
    peers: int = 0
    message: str = ""

    def connected(self) -> bool:
        return self.net_status == "OK" and bool(self.ip)


def valid_network_id(nwid: str) -> bool:
    s = (nwid or "").strip()
    return len(s) == 16 and all(c in "0123456789abcdefABCDEF" for c in s)


def valid_ipv4(s: str) -> bool:
    try:
        ipaddress.IPv4Address((s or "").strip())
        return True
    except ValueError:
        return False


def configured_network(cfg_lan: str = "") -> str:
    env = os.environ.get("RITRO_LAN_NETWORK", "").strip()
    for cand in ((cfg_lan or "").strip(), env):
        if valid_network_id(cand):
            return cand.lower()
    return BAKED_NETWORK_ID


def subnet_broadcast(cidr: str) -> Optional[str]:
    try:
        iface = ipaddress.IPv4Interface((cidr or "").strip())
        return str(iface.network.broadcast_address)
    except ValueError:
        return None


def merge_broadcast_lines(existing: str, add: str) -> tuple[str, bool]:
    out, n = merge_broadcast_lines_many(existing, [add])
    return out, n > 0


def merge_broadcast_lines_many(existing: str, adds: list[str]) -> tuple[str, int]:
    lines = [l.strip() for l in (existing or "").splitlines() if l.strip()]
    added = 0
    for want in adds:
        w = (want or "").strip()
        if not w:
            continue
        if not any(l.lower() == w.lower() for l in lines):
            lines.append(w)
            added += 1
    text = ("\n".join(lines) + "\n") if lines else ""
    return text, added


def parse_status(svc: dict[str, Any], net: Optional[dict[str, Any]], peers: Any, nwid: str) -> LanStatus:
    st = LanStatus(
        network_id=(nwid or "").lower(),
        zt_online=bool((svc or {}).get("online")),
        zt_version=str((svc or {}).get("version") or ""),
        zt_address=str((svc or {}).get("address") or ""),
    )
    if isinstance(net, dict):
        st.net_status = str(net.get("status") or "")
        for addr in net.get("assignedAddresses") or []:
            if isinstance(addr, str) and ":" not in addr and "." in addr:
                st.ip_cidr = addr
                st.ip = addr.split("/", 1)[0]
                bc = subnet_broadcast(addr)
                if bc:
                    st.broadcast = bc
                break
    if isinstance(peers, list):
        count = 0
        for p in peers:
            if not isinstance(p, dict):
                continue
            if p.get("role") != "LEAF":
                continue
            try:
                latency = float(p.get("latency", -1))
            except (TypeError, ValueError):
                latency = -1.0
            if len(p.get("paths") or []) > 0 or latency >= 0.0:
                count += 1
        st.peers = count
    st.message = _status_message(st)
    return st


def _status_message(st: LanStatus) -> str:
    if st.connected():
        return f"متصل به شبکه مجازی (IP {st.ip})"
    mapping = {
        "OK": "شبکه مجازی متصل است؛ هنوز IP داده نشده.",
        "REQUESTING_CONFIGURATION": "در انتظار تأیید و گرفتن IP از شبکه ZeroTier...",
        "ACCESS_REQUESTED": "در انتظار تأیید و گرفتن IP از شبکه ZeroTier...",
        "ACCESS_DENIED": "این شبکه ZeroTier خصوصی است و این دستگاه هنوز تأیید نشده.",
        "NOT_FOUND": "شبکه ZeroTier پیدا نشد؛ شناسه شبکه را در تنظیمات بررسی کن.",
        "PORT_ERROR": "خطای پورت شبکه ZeroTier.",
    }
    return mapping.get(st.net_status, "به شبکه ZeroTier وصل نیستی." if not st.net_status else f"وضعیت شبکه ZeroTier: {st.net_status}")


def _token_paths() -> list[Path]:
    out: list[Path] = []
    for var, rel in (
        ("LOCALAPPDATA", ("ZeroTier", "authtoken.secret")),
        ("PROGRAMDATA", ("ZeroTier", "One", "authtoken.secret")),
    ):
        base = os.environ.get(var, "").strip()
        if base:
            out.append(Path(base).joinpath(*rel))
    out.append(paths.app_data_dir() / "zerotier" / "authtoken.secret")
    if sys.platform != "win32":
        out.append(Path("/var/lib/zerotier-one/authtoken.secret"))
        out.append(Path("/Library/Application Support/ZeroTier/One/authtoken.secret"))
        home = os.environ.get("HOME", "").strip()
        if home:
            out.append(Path(home) / "Library" / "Application Support" / "ZeroTier" / "authtoken.secret")
    return out


def zt_token() -> Optional[str]:
    for p in _token_paths():
        try:
            t = p.read_text(encoding="utf-8").strip()
            if t:
                return t
        except OSError:
            continue
    return None


def api_reachable(timeout: float = 0.4) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 9993), timeout=timeout):
            return True
    except OSError:
        return False


def _zt_get(path: str) -> Any:
    token = zt_token()
    if not token:
        raise ApiError("توکن دسترسی ZeroTier پیدا نشد؛ ZeroTier را نصب یا اجرا کن.")
    r = requests.get(ZT_API + path, headers={"X-ZT1-Auth": token}, timeout=5)
    if not r.ok:
        raise ApiError(f"پاسخ ZeroTier خطا داد ({r.status_code})")
    return r.json()


def _zt_post(path: str, body: dict[str, Any]) -> Any:
    token = zt_token()
    if not token:
        raise ApiError("توکن دسترسی ZeroTier پیدا نشد؛ ZeroTier را نصب یا اجرا کن.")
    r = requests.post(ZT_API + path, json=body, headers={"X-ZT1-Auth": token}, timeout=5)
    if not r.ok:
        raise ApiError(f"ZeroTier درخواست را نپذیرفت ({r.status_code})")
    return r.json() if r.text else {}


def _zt_delete(path: str) -> None:
    token = zt_token()
    if not token:
        raise ApiError("توکن دسترسی ZeroTier پیدا نشد؛ ZeroTier را نصب یا اجرا کن.")
    r = requests.delete(ZT_API + path, headers={"X-ZT1-Auth": token}, timeout=5)
    if not r.ok:
        raise ApiError(f"خروج از شبکه ZeroTier پذیرفته نشد ({r.status_code})")


def join_network(nwid: str) -> None:
    nwid = (nwid or "").strip().lower()
    if not valid_network_id(nwid):
        raise ApiError("شناسه شبکه ZeroTier باید ۱۶ رقم هگز باشد.")
    _zt_post(
        f"/network/{nwid}",
        {"allowManaged": True, "allowGlobal": False, "allowDefault": False, "allowDNS": False},
    )


def leave_network(nwid: str) -> None:
    nwid = (nwid or "").strip().lower()
    if not valid_network_id(nwid):
        raise ApiError("شناسه شبکه ZeroTier معتبر نیست.")
    _zt_delete(f"/network/{nwid}")


def status(nwid: str) -> LanStatus:
    nwid = (nwid or "").strip().lower()
    if not api_reachable():
        return LanStatus(network_id=nwid, message="ZeroTier نصب یا در حال اجرا نیست")
    try:
        svc = _zt_get("/status")
    except ApiError:
        svc = {}
    try:
        net = _zt_get(f"/network/{nwid}")
    except ApiError:
        net = None
    try:
        peers = _zt_get("/peer")
    except ApiError:
        peers = None
    return parse_status(svc, net, peers, nwid)


def install_service() -> str:
    if sys.platform != "win32":
        raise ApiError("نصب خودکار ZeroTier فقط روی ویندوز انجام می شود؛ ZeroTier را نصب و اجرا کن.")
    target = paths.app_data_dir() / "zerotier" / "ZeroTierOne.msi"
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = requests.get(ZT_MSI_URL, timeout=(15, 300))
        if not r.ok or len(r.content) < 100_000:
            raise ApiError(f"فایل نصب ZeroTier دانلود نشد؛ از {ZT_DOWNLOAD_URL} نصبش کن.")
        target.write_bytes(r.content)
    except requests.RequestException as exc:
        raise ApiError(f"دانلود ZeroTier ممکن نشد: {exc}") from exc
    installed = False
    try:
        out = subprocess.run(["msiexec", "/i", str(target), "/qn", "/norestart"], timeout=300, capture_output=True)
        installed = out.returncode == 0
    except (OSError, subprocess.SubprocessError):
        installed = False
    if not installed:
        try:
            script = f"Start-Process msiexec -Verb RunAs -Wait -ArgumentList '/i \"{str(target)}\" /qn /norestart'"
            subprocess.run(["powershell", "-NoProfile", "-Command", script], timeout=300, capture_output=True)
        except (OSError, subprocess.SubprocessError):
            pass
    deadline = time.time() + 45
    while time.time() < deadline:
        if api_reachable() and zt_token():
            return "ZeroTier نصب و اجرا شد."
        time.sleep(1)
    raise ApiError(f"نصب خودکار ZeroTier کامل نشد؛ از {ZT_DOWNLOAD_URL} نصبش کن.")


def ensure_connected(nwid: str, auto_install: bool = True, wait_seconds: float = 20.0) -> LanStatus:
    nwid = (nwid or "").strip().lower()
    if not valid_network_id(nwid):
        raise ApiError("شناسه شبکه ZeroTier باید ۱۶ رقم هگز باشد.")
    if not api_reachable():
        if not auto_install:
            raise ApiError("ZeroTier روی این سیستم نصب یا در حال اجرا نیست.")
        install_service()
    join_network(nwid)
    deadline = time.time() + wait_seconds
    last = LanStatus(network_id=nwid, message="در حال اتصال به شبکه مجازی...")
    while True:
        try:
            st = status(nwid)
            if st.connected():
                return st
            if st.net_status in ("ACCESS_DENIED", "NOT_FOUND"):
                raise ApiError(st.message)
            last = st
        except ApiError as exc:
            last.message = exc.message
        if time.time() >= deadline:
            raise ApiError(f"اتصال به شبکه مجازی کامل نشد ({last.message})")
        time.sleep(0.6)


def apply_game_lan(
    game_dir: Path,
    appid: int = 0,
    broadcast: str = "",
    peers: Optional[list[str]] = None,
    account: str = "",
) -> str:
    """Write Goldberg steam_settings for LAN/online play and lift offline blockers."""
    game_dir = Path(game_dir)
    if not game_dir.is_dir():
        raise ApiError("پوشه بازی پیدا نشد.")
    ss = game_dir / "steam_settings"
    ss.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []
    if appid > 0:
        (ss / "steam_appid.txt").write_text(str(appid), encoding="utf-8")
        (game_dir / "steam_appid.txt").write_text(str(appid), encoding="utf-8")
        notes.append(f"steam_appid {appid}")
    if (account or "").strip():
        (ss / "account_name.txt").write_text(account.strip(), encoding="utf-8")
    lp = ss / "listen_port.txt"
    if not lp.is_file():
        lp.write_text(str(GOLDBERG_PORT), encoding="utf-8")
    for name in ("disable_networking.txt", "offline.txt"):
        p = ss / name
        if p.is_file():
            try:
                p.replace(ss / f"{name}.lanbak")
                notes.append(f"{name} برداشته شد")
            except OSError:
                pass
    ini = ss / "configs.main.ini"
    if ini.is_file():
        try:
            changed = False
            out = []
            for line in ini.read_text(encoding="utf-8", errors="ignore").splitlines():
                low = line.strip().lower()
                on = ("= 1" in low) or ("=1" in low) or ("true" in low)
                if low.startswith("disable_networking") and on:
                    out.append("disable_networking = 0")
                    changed = True
                elif low.startswith("offline") and not low.startswith("offline_") and on:
                    out.append("offline = 0")
                    changed = True
                else:
                    out.append(line)
            if changed:
                ini.write_text("\n".join(out), encoding="utf-8")
                notes.append("configs.main.ini")
        except OSError:
            pass
    adds: list[str] = [("255.255.255.255" if not (broadcast or "").strip() else broadcast.strip())]
    for ip in peers or []:
        ip = (ip or "").strip()
        if valid_ipv4(ip) and ip not in adds:
            adds.append(ip)
    cb = ss / "custom_broadcasts.txt"
    try:
        existing = cb.read_text(encoding="utf-8", errors="ignore") if cb.is_file() else ""
    except OSError:
        existing = ""
    merged, added = merge_broadcast_lines_many(existing, adds)
    if added > 0 and merged:
        cb.write_text(merged, encoding="utf-8")
        peer_n = max(0, len(adds) - 1)
        notes.append(f"broadcast {adds[0]}" + (f" + {peer_n} آی پی همتاسه" if peer_n else ""))
    if not notes:
        return "تنظیمات LAN گلدبرگ از قبل آماده بود."
    return f"تنظیمات LAN گلدبرگ نوشته شد ({'، '.join(notes)})"


class LanDiscovery:
    """Listens on the Goldberg LAN discovery UDP port (47584) and collects servers.

    Best-effort: many LAN games only broadcast on their own ports, which this
    listener cannot know; the full peer-port scan is a later milestone.
    """

    def __init__(self, port: int = GOLDBERG_PORT):
        self.port = port
        self._servers: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._sock: Optional[socket.socket] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        try:
            if self._sock:
                self._sock.close()
        except OSError:
            pass

    def _run(self) -> None:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", self.port))
            sock.settimeout(1.0)
            self._sock = sock
        except OSError:
            return
        while not self._stop.is_set():
            try:
                data, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            text = data.decode("utf-8", errors="ignore").strip("\x00 ")
            info: dict[str, Any] = {"addr": addr[0], "port": addr[1], "name": "", "raw": text[:120], "last_seen": time.time()}
            if text.startswith("{"):
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        info["name"] = str(parsed.get("name") or parsed.get("game") or parsed.get("title") or "")
                        info["port"] = int(parsed.get("port") or parsed.get("game_port") or addr[1])
                        info["appid"] = int(parsed.get("appid") or 0)
                except ValueError:
                    pass
            key = f"{info['addr']}:{info['port']}"
            with self._lock:
                self._servers[key] = info
            with self._lock:
                now = time.time()
                self._servers = {k: v for k, v in self._servers.items() if now - float(v.get("last_seen") or 0) < 90}

    def servers(self) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._servers.values())
        items.sort(key=lambda x: -float(x.get("last_seen") or 0))
        return items
