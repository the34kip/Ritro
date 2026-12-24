"""Download manager: streaming, Range resume, pause/cancel, extraction, queue.

Qt-free on purpose so the logic can be unit-tested with a local HTTP server.
The UI polls task.status and calls manager methods from the main thread.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import requests

from .api import ApiError, _error_from
from .models import abs_url

CHUNK = 64 * 1024
MIN_FREE_MARGIN = 64 * 1024 * 1024
MAX_ATTEMPTS_AUTH = 1

STATE_QUEUED = "queued"
STATE_RUNNING = "running"
STATE_PAUSED = "paused"
STATE_EXTRACTING = "extracting"
STATE_DONE = "done"
STATE_FAILED = "failed"
STATE_CANCELLED = "cancelled"


def sanitize(name: str) -> str:
    cleaned = "".join(" " if (ord(c) < 32 or c in '/\\:*?"<>|') else c for c in (name or ""))
    trimmed = " ".join(cleaned.split()).strip(".").strip()
    if not trimmed:
        return "download"
    return trimmed[:80]


def human_size(num: float) -> str:
    n = float(num or 0)
    if n >= 1024 ** 3:
        return f"{n / 1024 ** 3:.2f} GB"
    if n >= 1024 ** 2:
        return f"{n / 1024 ** 2:.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{int(n)} B"


def is_archive(path: Path) -> bool:
    return path.suffix.lower().lstrip(".") in ("zip", "rar", "7z", "tar", "gz", "xz", "bz2")


@dataclass
class DownloadSpec:
    base: str = ""
    slug: str = ""
    part: int = 1
    edition_id: Optional[int] = None
    cookie: str = ""
    token: str = ""
    direct_url: Optional[str] = None
    file_name: str = ""
    dest_dir: str = ""
    title: str = ""
    kind_label: str = ""
    listing_id: int = 0
    cover: str = ""
    extract: bool = False

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "DownloadSpec":
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in (d or {}).items() if k in known})

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DownloadStatus:
    state: str = STATE_QUEUED
    done: int = 0
    total: int = 0
    speed: float = 0.0
    error: str = ""
    message: str = ""
    file_name: str = ""
    dest_file: str = ""


class DownloadTask:
    def __init__(self, key: int, spec: DownloadSpec):
        self.key = key
        self.spec = spec
        self.status = DownloadStatus(file_name=spec.file_name)
        self.paused = threading.Event()
        self.cancelled = threading.Event()
        self.active = False
        self.thread: Optional[threading.Thread] = None
        if spec.dest_dir and spec.file_name:
            part = part_path_for(Path(spec.dest_dir), spec.file_name)
            if part.is_file():
                self.status.done = part.stat().st_size
                self.status.state = STATE_PAUSED

    @property
    def title(self) -> str:
        return self.spec.title or self.spec.slug or "download"


def part_path_for(dest_dir: Path, file_name: str) -> Path:
    return dest_dir / f"{file_name}.ritro-part"


def _resolve(spec: DownloadSpec) -> tuple[str, str]:
    """Ask the site for a fresh link. Returns (url, filename)."""
    if spec.direct_url and spec.direct_url.strip():
        return spec.direct_url.strip(), spec.file_name
    if not spec.slug.strip():
        raise ApiError("لینک دانلود این بخش در دسترس نیست.")
    base = (spec.base or "").strip().rstrip("/")
    url = f"{base}/api/downloads/{spec.slug.strip('/')}/request"
    headers = {"User-Agent": "RitroLauncherQt"}
    if spec.token:
        headers["Authorization"] = f"Bearer {spec.token}"
    elif spec.cookie:
        headers["Cookie"] = spec.cookie
    body: dict[str, Any] = {"part": int(spec.part)}
    if spec.edition_id is not None:
        body["edition_id"] = int(spec.edition_id)
    try:
        resp = requests.post(url, json=body, headers=headers, timeout=(15, 30))
    except requests.RequestException as exc:
        raise ApiError(f"اتصال به سرور برقرار نشد: {exc}") from exc
    try:
        val = resp.json()
    except ValueError:
        val = {}
    if not resp.ok:
        raise ApiError(_error_from(resp.status_code, val, resp.text or ""), resp.status_code)
    if not val.get("ready"):
        raise ApiError(str(val.get("message") or "فایل هنوز روی سرور آماده نیست."))
    raw = str(val.get("url") or "").strip()
    if not raw:
        raise ApiError("لینک دانلود از سرور دریافت نشد.")
    return abs_url(spec.base, raw), str(val.get("filename") or "")


def free_space(path: Path) -> Optional[int]:
    try:
        return int(shutil.disk_usage(str(path)).free)
    except OSError:
        return None


def extract_archive_pw(archive: Path, dest: Path, password: str = "") -> str:
    """Extract an archive; zip via zipfile, others via installed tools."""
    dest.mkdir(parents=True, exist_ok=True)
    ext = archive.suffix.lower().lstrip(".")
    if ext == "zip":
        try:
            count = 0
            with zipfile.ZipFile(archive) as zf:
                for info in zf.infolist():
                    target = (dest / info.filename).resolve()
                    if not str(target).startswith(str(dest.resolve())):
                        continue
                    if info.is_dir():
                        target.mkdir(parents=True, exist_ok=True)
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info) as src, open(target, "wb") as out:
                        shutil.copyfileobj(src, out)
                    count += 1
            return f"{count} فایل استخراج شد"
        except (zipfile.BadZipFile, RuntimeError) as exc:
            if not password.strip():
                raise ApiError(f"فایل زیپ معتبر نیست: {exc}") from exc
    return _extract_with_tool(archive, dest, password)


def _extract_with_tool(archive: Path, dest: Path, password: str) -> str:
    tools: list[str] = []
    if os.name == "nt":
        candidates = [
            r"C:\Program Files\7-Zip\7z.exe",
            r"C:\Program Files (x86)\7-Zip\7z.exe",
            r"C:\Program Files\WinRAR\UnRAR.exe",
            r"C:\Program Files\WinRAR\WinRAR.exe",
            r"C:\Program Files (x86)\WinRAR\UnRAR.exe",
            "tar.exe",
        ]
        tools = [c for c in candidates if c == "tar.exe" or Path(c).exists()]
    else:
        tools = ["7z", "unzip", "tar"]
    pw = password.strip()
    for tool in tools:
        low = tool.lower()
        if "7z" in low:
            cmd = [tool, "x", "-y", f"-o{dest}", str(archive)]
            if pw:
                cmd.insert(3, f"-p{pw}")
        elif "rar" in low:
            cmd = [tool, "x", "-y", str(archive), str(dest) + os.sep]
            if pw:
                cmd.insert(3, f"-p{pw}")
        elif low.endswith("unzip"):
            cmd = [tool, "-o", str(archive), "-d", str(dest)]
            if pw:
                cmd.insert(2, f"-P{pw}")
        else:
            cmd = [tool, "-xf", str(archive), "-C", str(dest)]
        try:
            out = subprocess.run(cmd, capture_output=True, timeout=3600)
            if out.returncode == 0:
                return f"استخراج شد با {Path(tool).name}"
        except (OSError, subprocess.SubprocessError):
            continue
    raise ApiError("ابزار استخراج این فرمت پیدا نشد (7-Zip یا WinRAR نصب کن).")


class DownloadManager:
    """Owns all download tasks; thread-safe mutation through a small lock."""

    def __init__(self, on_change: Optional[Callable[[], None]] = None):
        self.tasks: list[DownloadTask] = []
        self._next_key = 1
        self._lock = threading.Lock()
        self._on_change = on_change

    def _notify(self) -> None:
        if self._on_change:
            try:
                self._on_change()
            except Exception:
                pass

    def new_task(self, spec: DownloadSpec) -> DownloadTask:
        with self._lock:
            key = self._next_key
            self._next_key += 1
            task = DownloadTask(key, spec)
            self.tasks.append(task)
        return task

    def restore_from_queue(self, specs: list[dict[str, Any]]) -> None:
        for raw in specs:
            spec = DownloadSpec.from_dict(raw)
            task = self.new_task(spec)
            task.paused.set()
            task.status.state = STATE_PAUSED
        self._notify()

    def active_count(self) -> int:
        return sum(1 for t in self.tasks if t.active)

    def start(self, task: DownloadTask, max_parallel: int = 3) -> None:
        if task.active or task.status.state in (STATE_DONE, STATE_RUNNING, STATE_EXTRACTING):
            return
        if self.active_count() >= max(1, max_parallel):
            task.status.state = STATE_QUEUED
            return
        task.cancelled.clear()
        task.paused.clear()
        task._restarted_416 = False
        task.active = True
        task.status.state = STATE_QUEUED
        task.status.error = ""
        task.status.message = ""
        task.thread = threading.Thread(target=self._run_wrapper, args=(task,), daemon=True)
        task.thread.start()
        self._notify()

    def _run_wrapper(self, task: DownloadTask) -> None:
        try:
            self._run(task)
        finally:
            task.active = False
            task.status.speed = 0.0
            self._notify()

    def pause(self, task: DownloadTask) -> None:
        task.paused.set()
        self._notify()

    def cancel(self, task: DownloadTask) -> None:
        task.cancelled.set()
        task.paused.clear()
        self._notify()

    def remove(self, task: DownloadTask) -> None:
        task.cancelled.set()
        with self._lock:
            if task in self.tasks:
                self.tasks.remove(task)
        self._notify()

    def _run(self, task: DownloadTask) -> None:
        spec = task.spec
        st = task.status
        st.state = STATE_RUNNING
        self._notify()
        try:
            url, filename = _resolve(spec)
        except ApiError as exc:
            st.state = STATE_FAILED
            st.error = exc.message
            self._notify()
            return
        file_name = sanitize(filename or spec.file_name or f"{(spec.title or 'download')}-{max(spec.part, 1)}.zip")
        dest_dir = Path(spec.dest_dir or ".")
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            st.state = STATE_FAILED
            st.error = f"ساخت پوشه دانلود ممکن نشد: {exc}"
            self._notify()
            return
        part_path = part_path_for(dest_dir, file_name)
        offset = part_path.stat().st_size if part_path.is_file() else 0
        st.file_name = file_name
        st.done = offset
        self._notify()

        retried_auth = False
        while True:
            if task.cancelled.is_set():
                self._cleanup_partial(part_path, st)
                return
            headers: dict[str, str] = {"User-Agent": "RitroLauncherQt"}
            if spec.token:
                headers["Authorization"] = f"Bearer {spec.token}"
            elif spec.cookie:
                headers["Cookie"] = spec.cookie
            if offset > 0:
                headers["Range"] = f"bytes={offset}-"
            try:
                resp = requests.get(url, headers=headers, stream=True, timeout=(15, 120))
            except requests.RequestException as exc:
                st.state = STATE_FAILED
                st.error = f"دانلود شروع نشد: {exc}"
                self._notify()
                return
            code = resp.status_code
            if code in (401, 403, 410) and not retried_auth and spec.slug:
                resp.close()
                retried_auth = True
                try:
                    url, _ = _resolve(spec)
                except ApiError as exc:
                    st.state = STATE_FAILED
                    st.error = exc.message
                    self._notify()
                    return
                continue
            break

        with resp:
            if code == 416:
                content_range = resp.headers.get("Content-Range", "")
                total_hint = content_range.rsplit("/", 1)[-1].strip()
                if offset > 0 and total_hint.isdigit() and int(total_hint) == offset:
                    self._finish(task, dest_dir, part_path, file_name, offset, offset)
                    return
                if getattr(task, "_restarted_416", False):
                    st.state = STATE_FAILED
                    st.error = "سرور درخواست ادامه دانلود را نپذیرفت."
                    self._notify()
                    return
                task._restarted_416 = True
                try:
                    part_path.unlink(missing_ok=True)
                except OSError:
                    pass
                offset = 0
                self._notify()
                self._run(task)
                return
            if code not in (200, 206):
                try:
                    val = resp.json()
                except ValueError:
                    val = {}
                st.state = STATE_FAILED
                st.error = _error_from(code, val, "")
                self._notify()
                return

            resuming = code == 206 and offset > 0
            clen = int(resp.headers.get("Content-Length") or 0)
            total = offset + clen if resuming else clen
            if total > 0:
                free = free_space(dest_dir)
                if free is not None and free < total + MIN_FREE_MARGIN:
                    st.state = STATE_FAILED
                    st.error = f"فضای دیسک کافی نیست: نیاز {human_size(total)} اما {human_size(free)} آزاد است."
                    self._notify()
                    return
            done = offset if resuming else 0
            mode = "ab" if resuming else "wb"
            st.state = STATE_RUNNING
            st.done = done
            st.total = total
            st.speed = 0.0
            self._notify()
            last_time = time.monotonic()
            last_bytes = done
            try:
                with open(part_path, mode) as fh:
                    for chunk in resp.iter_content(chunk_size=CHUNK):
                        if task.cancelled.is_set():
                            fh.close()
                            self._cleanup_partial(part_path, st)
                            return
                        if task.paused.is_set():
                            fh.flush()
                            st.state = STATE_PAUSED
                            st.done = done
                            st.speed = 0.0
                            self._notify()
                            return
                        if not chunk:
                            continue
                        fh.write(chunk)
                        done += len(chunk)
                        now = time.monotonic()
                        if now - last_time >= 0.35:
                            st.speed = (done - last_bytes) / max(now - last_time, 0.001)
                            st.done = done
                            if total <= 0:
                                st.total = 0
                            last_time = now
                            last_bytes = done
                            self._notify()
                    fh.flush()
            except (requests.RequestException, OSError) as exc:
                st.state = STATE_FAILED
                st.error = f"قطع شدن دانلود: {exc}"
                self._notify()
                return

        self._finish(task, dest_dir, part_path, file_name, done, total or done)

    def _cleanup_partial(self, part_path: Path, st: DownloadStatus) -> None:
        try:
            part_path.unlink(missing_ok=True)
        except OSError:
            pass
        st.state = STATE_CANCELLED
        st.speed = 0.0
        self._notify()

    def _finish(self, task: DownloadTask, dest_dir: Path, part_path: Path, file_name: str, done: int, total: int) -> None:
        st = task.status
        target = dest_dir / file_name
        if target.exists():
            stem, ext = Path(file_name).stem, Path(file_name).suffix
            for n in range(2, 999):
                cand = dest_dir / (f"{stem} ({n}){ext}" if ext else f"{stem} ({n})")
                if not cand.exists():
                    target = cand
                    break
        try:
            part_path.replace(target)
        except OSError as exc:
            st.state = STATE_FAILED
            st.error = f"فایل نهایی ساخته نشد: {exc}"
            self._notify()
            return
        st.state = STATE_DONE
        st.done = done
        st.total = total
        st.speed = 0.0
        st.dest_file = str(target)
        st.file_name = target.name
        self._notify()
        if task.spec.extract and is_archive(target):
            st.state = STATE_EXTRACTING
            self._notify()
            try:
                st.message = extract_archive_pw(target, dest_dir)
            except ApiError as exc:
                st.message = f"استخراج انجام نشد: {exc.message}"
            st.state = STATE_DONE
            self._notify()

    def queue_specs(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for t in self.tasks:
            if t.status.state in (STATE_DONE, STATE_CANCELLED):
                continue
            out.append(t.spec.to_dict())
        return out

    def persist(self, save_fn: Callable[[list[dict[str, Any]]], None]) -> None:
        try:
            save_fn(self.queue_specs())
        except Exception:
            pass
