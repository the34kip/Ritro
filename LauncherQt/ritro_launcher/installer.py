"""One-click install helpers: edition choice, extraction, crack apply, mod backup."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .api import ApiError
from .downloader import extract_archive_pw
from .models import Detail, Part


def parse_size_label(label: str) -> Optional[int]:
    """'2.5 GB' / '450 MB' -> bytes."""
    text = (label or "").strip().replace(",", ".")
    if not text:
        return None
    low = text.lower()
    num, unit, seen = [], [], False
    for ch in low:
        if ch.isdigit() or ch == ".":
            if unit:
                break
            num.append(ch)
            seen = True
        elif seen and ch.isalpha():
            unit.append(ch)
            if len(unit) >= 2:
                break
    try:
        value = float("".join(num))
    except ValueError:
        return None
    u = "".join(unit)
    if u.startswith("t"):
        mult = 1024 ** 4
    elif u.startswith("g"):
        mult = 1024 ** 3
    elif u.startswith("m"):
        mult = 1024 ** 2
    elif u.startswith("k"):
        mult = 1024
    else:
        mult = 1
    return int(value * mult)


@dataclass
class Choice:
    edition_id: Optional[int] = None
    label: str = ""
    parts: list[tuple[int, Part]] = field(default_factory=list)
    size_bytes: Optional[int] = None


def _dedupe_parts(parts: list[Part]) -> list[tuple[int, Part]]:
    seen: set[str] = set()
    out: list[tuple[int, Part]] = []
    for i, p in enumerate(parts):
        url = (p.url or "").strip()
        if not p.hosted and not url:
            continue
        if url:
            key = f"{url}|{p.hosted}"
            if key in seen:
                continue
            seen.add(key)
        out.append((i + 1, p))
    return out


def choices(detail: Detail) -> list[Choice]:
    out: list[Choice] = []
    if detail.parts:
        parts = _dedupe_parts(detail.parts)
        if parts:
            out.append(Choice(None, "فایل های اصلی", parts, parse_size_label(detail.size_label)))
    for ed in detail.editions:
        if not ed.parts:
            continue
        parts = _dedupe_parts(ed.parts)
        if not parts:
            continue
        label = ed.title.strip() or ("DLC" if ed.kind == "dlc" else "نسخه")
        size = parse_size_label(ed.size_label) or parse_size_label(detail.size_label)
        out.append(Choice(ed.id, label, parts, size))
    return out


def least_size(detail: Detail) -> Optional[Choice]:
    items = [c for c in choices(detail) if c.parts]
    if not items:
        return None
    items.sort(key=lambda c: (c.size_bytes if c.size_bytes is not None else 1 << 62, len(c.parts), c.edition_id or 0))
    return items[0]


def source_name(url: str) -> str:
    low = (url or "").lower()
    if "nexusmods.com" in low:
        return "Nexus Mods"
    if "moddb.com" in low:
        return "ModDB"
    if "moddingway.com" in low:
        return "ModdingWay"
    if "gamebanana.com" in low:
        return "GameBanana"
    if "github.com" in low or "githubusercontent.com" in low:
        return "GitHub"
    if "google.com" in low or "drive.google.com" in low:
        return "Google Drive"
    if "mega.nz" in low:
        return "MEGA"
    if "mediafire.com" in low:
        return "MediaFire"
    if "telegram" in low or "t.me" in low:
        return "Telegram"
    if "steamcommunity.com" in low:
        return "Ritro"
    return "لینک خارجی"


def is_main_archive(name: str) -> bool:
    low = (name or "").lower()
    if low.endswith(".ritro-part"):
        return False
    ext = low.rsplit(".", 1)[-1] if "." in low else ""
    if ext not in ("zip", "rar", "7z", "001", "tar", "gz", "xz", "bz2"):
        return False
    if ".part" in low:
        rest = low.rsplit(".part", 1)[1]
        digits = ""
        for ch in rest:
            if ch.isdigit():
                digits += ch
            else:
                break
        if digits and int(digits) > 1:
            return False
    return True


def extract_staging(staging: Path, dest: Path, password: str = "") -> int:
    dest.mkdir(parents=True, exist_ok=True)
    names = sorted(
        p.name
        for p in staging.iterdir()
        if p.is_file() and not p.name.endswith(".ritro-part") and not p.name.startswith(".")
    )
    mains = [n for n in names if is_main_archive(n)]
    if not mains:
        copied = 0
        for n in names:
            src, out = staging / n, dest / n
            try:
                shutil.copy2(src, out)
                src.unlink()
                copied += 1
            except OSError:
                continue
        if copied == 0:
            raise ApiError("فایل قابل نصبی در پوشه دانلود پیدا نشد.")
        return copied
    ok = 0
    last_err = ""
    for n in mains:
        archive = staging / n
        try:
            extract_archive_pw(archive, dest, password)
            ok += 1
            archive.unlink(missing_ok=True)
        except ApiError as exc:
            last_err = exc.message
    if ok > 0:
        for n in names:
            if n in mains:
                continue
            low = n.lower()
            if low.endswith((".r00", ".r01", ".z01", ".002", ".003")) or ".part" in low:
                (staging / n).unlink(missing_ok=True)
        return ok
    raise ApiError(last_err or "استخراج فایل ها انجام نشد.")


CRACK_DIRS = (
    "crack", "crack only", "cracked", "nodvd", "codex", "rune", "goldberg",
    "onlinefix", "online-fix", "elamigos", "elmigos", "steam emu",
)


def find_crack_dir(directory: Path, depth: int = 0) -> Optional[Path]:
    if depth > 3 or not directory.is_dir():
        return None
    subdirs: list[Path] = []
    try:
        entries = list(directory.iterdir())
    except OSError:
        return None
    for ent in entries:
        if ent.is_dir():
            if ent.name.strip().lower() in CRACK_DIRS:
                return ent
            subdirs.append(ent)
    for sub in subdirs:
        found = find_crack_dir(sub, depth + 1)
        if found:
            return found
    return None


def _copy_tree(src: Path, dst: Path) -> int:
    count = 0
    dst.mkdir(parents=True, exist_ok=True)
    for ent in src.iterdir():
        out = dst / ent.name
        if ent.is_dir():
            count += _copy_tree(ent, out)
        elif ent.is_file():
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ent, out)
            count += 1
    return count


def apply_crack(root: Path) -> int:
    crack = find_crack_dir(root)
    if not crack:
        return 0
    try:
        return _copy_tree(crack, root)
    except OSError:
        return 0


def _rel_files(root: Path) -> list[Path]:
    out: list[Path] = []
    for p in root.rglob("*"):
        if p.is_file():
            out.append(p.relative_to(root))
    return out


def install_mod_with_backup(extracted: Path, target: Path, backup_dir: Path, slug: str = "") -> dict:
    """Copy extracted mod files into the game folder, backing up overwritten files."""
    if not extracted.is_dir():
        raise ApiError("پوشه استخراج شده پیدا نشد.")
    target.mkdir(parents=True, exist_ok=True)
    files = _rel_files(extracted)
    if not files:
        raise ApiError("فایلی برای نصب در آرشیو نبود.")
    root = extracted
    top = files[0].parts[0] if files[0].parts else ""
    if top and all(f.parts and f.parts[0] == top for f in files):
        cand = extracted / top
        if cand.is_dir() and (target / top).is_dir():
            root = cand
    rels = _rel_files(root)
    if backup_dir.exists():
        shutil.rmtree(backup_dir, ignore_errors=True)
    backup_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"target": str(target), "backup_dir": str(backup_dir), "overwritten": [], "added": [], "slug": slug}
    for rel in rels:
        src, dst = root / rel, target / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        rel_s = rel.as_posix()
        if dst.exists():
            bak = backup_dir / rel
            bak.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dst, bak)
            manifest["overwritten"].append(rel_s)
        else:
            manifest["added"].append(rel_s)
        shutil.copy2(src, dst)
    (backup_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def restore_backup(backup_dir: Path) -> str:
    manifest_path = backup_dir / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ApiError(f"فایل پشتیبان خوانده نشد: {exc}") from exc
    target = Path(manifest.get("target") or "")
    restored = 0
    for rel in manifest.get("overwritten") or []:
        bak, dst = backup_dir / rel, target / rel
        if bak.is_file():
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bak, dst)
            restored += 1
    removed = 0
    for rel in manifest.get("added") or []:
        dst = target / rel
        if dst.is_file():
            try:
                dst.unlink()
                removed += 1
            except OSError:
                pass
    return f"پشتیبان بازیابی شد: {restored} فایل برگشت، {removed} فایل حذف شد."


def is_steam_backup(title: str, notes: str = "", fmt: str = "") -> bool:
    hay = f"{title} {notes} {fmt}".lower()
    return any(k in hay for k in ("بکاپ", "بک آپ", "بک\u200cآپ", "steam backup", "steam-backup", "steam_backup", "backup"))


def backup_choices(detail: Detail) -> list[Choice]:
    listing_backup = is_steam_backup(detail.title, detail.summary, detail.format)
    out: list[Choice] = []
    for ch in choices(detail):
        if not ch.parts:
            continue
        if ch.edition_id is None:
            is_backup = listing_backup
        else:
            ed = next((e for e in detail.editions if e.id == ch.edition_id), None)
            is_backup = bool(ed and is_steam_backup(ed.title, ed.notes, ed.file_format))
        if is_backup:
            out.append(ch)
    out.sort(key=lambda c: (c.size_bytes if c.size_bytes is not None else 1 << 62, len(c.parts)))
    return out


def best_backup_choice(detail: Detail) -> Optional[Choice]:
    items = backup_choices(detail)
    return items[0] if items else None


def _download_part(spec, staging: Path, progress_cb=None) -> Path:
    """Download one part to staging using the same resolver as the download manager."""
    import requests

    from .downloader import sanitize
    from .downloader import _resolve as resolve_link

    if spec.hosted and not (spec.token or spec.cookie):
        raise ApiError("این فایل روی سرور ریترو است؛ اول وارد حساب شو.")
    url, filename = resolve_link(spec)
    name = sanitize(filename or spec.file_name or f"{(spec.title or 'part')}-{spec.part}.zip")
    out = staging / name
    headers = {"User-Agent": "RitroLauncherQt"}
    if spec.token:
        headers["Authorization"] = f"Bearer {spec.token}"
    elif spec.cookie:
        headers["Cookie"] = spec.cookie
    try:
        with requests.get(url, headers=headers, stream=True, timeout=(15, 300)) as r:
            if not r.ok:
                raise ApiError(f"دانلود پارت {spec.part} ناموفق بود ({r.status_code})")
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            with open(out, "wb") as fh:
                for chunk in r.iter_content(chunk_size=64 * 1024):
                    if chunk:
                        fh.write(chunk)
                        done += len(chunk)
                        if progress_cb:
                            progress_cb(done, total)
    except requests.RequestException as exc:
        raise ApiError(f"دانلود ناموفق بود: {exc}") from exc
    return out


def run_install(
    detail: Detail,
    choice: Choice,
    target: Optional[Path],
    mode: str,
    password: str = "",
    progress_cb=None,
    base_url: str = "",
    token: str = "",
    cookie: str = "",
    download_dir: str = "",
) -> dict:
    """Download all parts of a choice into staging then extract/install.

    mode: 'game' (extract + auto crack into target), 'mod' (backup + copy into target),
    'steam' (restore into the Steam library with appmanifest).
    """
    from .downloader import DownloadSpec

    staging = Path(download_dir or ".") / "_staging" / f"{detail.slug or detail.id}-{choice.edition_id or 'base'}"
    staging.mkdir(parents=True, exist_ok=True)
    total_parts = len(choice.parts)
    for idx, (part_no, part) in enumerate(choice.parts, start=1):
        direct = None
        if not part.hosted and part.url.strip():
            direct = part.url.strip() if part.url.startswith("http") else base_url.rstrip("/") + "/" + part.url.lstrip("/")
        spec = DownloadSpec(
            base=base_url,
            slug=detail.slug,
            part=part_no,
            edition_id=choice.edition_id,
            cookie=cookie,
            token=token,
            direct_url=direct,
            file_name="",
            dest_dir=str(staging),
            title=detail.title,
            kind_label=detail.kind_label,
            listing_id=detail.id,
            cover=detail.cover,
            extract=False,
        )
        if progress_cb:
            progress_cb(f"دانلود {idx}/{total_parts}…")
        _download_part(spec, staging, progress_cb)
    if mode == "steam":
        from . import steam_lib

        result = steam_lib.restore_backup_to_steam(staging, password, detail.steam_appid, detail.title, detail.slug)
        return {"message": f"در ریترو نصب شد: {result['game_dir']}", "result": result}
    if not target:
        raise ApiError("پوشه مقصد انتخاب نشد.")
    target = Path(target)
    if mode == "mod":
        extract_dir = staging / "_extracted"
        extract_staging(staging, extract_dir, password)
        backup = target.parent / f"{target.name}_backup_{detail.slug or detail.id}"
        manifest = install_mod_with_backup(extract_dir, target, backup, detail.slug)
        return {"message": f"ماد نصب شد ({len(manifest['overwritten'])} فایل جایگزین، {len(manifest['added'])} فایل جدید).", "backup": str(backup)}
    extract_staging(staging, target, password)
    crack_files = apply_crack(target)
    return {"message": f"بازی نصب شد{f' ({crack_files} فایل کرک اعمال شد)' if crack_files else ''}.", "crack_files": crack_files}


def _installer_kind(exe: Path) -> str:
    if exe.suffix.lower() == ".msi":
        return "msi"
    try:
        with open(exe, "rb") as fh:
            head = fh.read(2 * 1024 * 1024)
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - 2 * 1024 * 1024))
            tail = fh.read()
    except OSError:
        return "unknown"
    blob = head + tail
    if b"Inno Setup" in blob:
        return "inno"
    if b"Nullsoft" in blob or b"NSIS" in blob:
        return "nsis"
    if b"InstallShield" in blob:
        return "installshield"
    return "unknown"


def _find_single_installer(staging: Path) -> Optional[Path]:
    files = [p for p in staging.iterdir() if p.is_file() and not p.name.endswith(".ritro-part") and not p.name.startswith(".")]
    if any(is_main_archive(p.name) for p in files):
        return None
    exes = [p for p in files if p.suffix.lower() in (".exe", ".msi")]
    return exes[0] if len(exes) == 1 else None


def run_silent_installer(exe: Path, target: Path) -> None:
    """Run a downloaded setup silently into target (Inno, NSIS, MSI, InstallShield)."""
    if os.name != "nt":
        raise ApiError("اجرای بی‌صدا نصب‌کننده فقط روی ویندوز ممکن است.")
    target.mkdir(parents=True, exist_ok=True)
    kind = _installer_kind(exe)
    t = str(target)
    if kind == "msi":
        cmd = ["msiexec", "/i", str(exe), "/qn", f"TARGETDIR={t}"]
    elif kind == "inno":
        cmd = [str(exe), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", f"/DIR={t}"]
    elif kind == "nsis":
        cmd = [str(exe), "/S", f"/D={t}"]
    elif kind == "installshield":
        cmd = [str(exe), "/s", f'/v"/qn TARGETDIR={t}"']
    else:
        raise ApiError("نصب بی‌صدای این فایل پشتیبانی نمی‌شود؛ باید دستی اجرا شود.")
    kwargs: dict = {"timeout": 3600, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
    try:
        res = subprocess.run(cmd, **kwargs)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ApiError(f"اجرای نصب‌کننده ممکن نشد: {exc}") from exc
    if res.returncode != 0:
        raise ApiError(f"نصب‌کننده با خطای {res.returncode} تمام شد.")


def finish_install_job(job) -> dict:
    """Finish a completed download job: unpack/install silently into target."""
    staging = Path(str(getattr(job, "staging_dir", "") or ""))
    if not staging.is_dir():
        raise ApiError("پوشه دانلود موقت پیدا نشد.")
    mode = str(getattr(job, "mode", "game") or "game")
    title = str(getattr(job, "title", "") or "")
    slug = str(getattr(job, "slug", "") or "")
    password = str(getattr(job, "archive_password", "") or "")
    if mode == "steam":
        from . import steam_lib

        result = steam_lib.restore_backup_to_steam(
            staging, password, int(getattr(job, "steam_appid", 0) or 0), title, slug
        )
        gdir = str(result.get("game_dir") or "")
        return {"message": f"در ریترو نصب شد: {gdir}", "path": gdir, "result": result}
    target_raw = str(getattr(job, "target_dir", "") or "")
    if not target_raw:
        raise ApiError("پوشه مقصد انتخاب نشد.")
    target = Path(target_raw)
    target.mkdir(parents=True, exist_ok=True)
    if mode == "mod":
        extract_dir = staging / "_extracted"
        extract_staging(staging, extract_dir, password)
        backup = target.parent / f"{target.name}_backup_{slug or getattr(job, 'listing_id', 0)}"
        manifest = install_mod_with_backup(extract_dir, target, backup, slug)
        return {
            "message": f"ماد نصب شد ({len(manifest['overwritten'])} فایل جایگزین، {len(manifest['added'])} فایل جدید).",
            "path": str(target),
            "backup": str(backup),
        }
    single = _find_single_installer(staging)
    if single is not None:
        run_silent_installer(single, target)
        from . import library

        exe = library.find_launch_exe(str(target), "", title)
        return {"message": "بازی نصب شد.", "path": str(target), "exe": str(exe or "")}
    extract_staging(staging, target, password)
    crack_files = apply_crack(target)
    from . import library

    exe = library.find_launch_exe(str(target), "", title)
    msg = f"بازی نصب شد{f' ({crack_files} فایل کرک اعمال شد)' if crack_files else ''}."
    return {"message": msg, "path": str(target), "crack_files": crack_files, "exe": str(exe or "")}
