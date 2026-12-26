"""Internal download manager (IDM-style): parallel Range chunks, resume after
power cut / restart, pause/cancel, queue, persisted queue + install jobs.

Qt-free on purpose so all logic is unit-tested against a local HTTP server.
The UI polls task.status and calls manager methods from the main thread.
"""
from __future__ import annotations

import json
import math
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
MAX_CONNECTIONS = 8
DEFAULT_CONNECTIONS = 4

STATE_QUEUED = "queued"
STATE_RUNNING = "running"
STATE_PAUSED = "paused"
STATE_EXTRACTING = "extracting"
STATE_INSTALLING = "installing"
STATE_DONE = "done"
STATE_FAILED = "failed"
STATE_CANCELLED = "cancelled"


def sanitize(name: str) -> str:
    cleaned = "".join(" " if (ord(c) < 32 or c in '/\\:*?"<>|') else c for c in (name or ""))
    trimmed = " ".join(cleaned.split()).strip(".").strip()
    return (trimmed or "download")[:80]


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
    # install-pipeline fields (used when this part belongs to an InstallJob)
    job_id: str = ""
    part_index: int = 0
    part_total: int = 0
    install_mode: str = ""
    target_dir: str = ""
    archive_password: str = ""
    auto_launch: bool = False
    version: str = ""
    steam_appid: int = 0
    kind: str = ""
    connections: int = 0
    user_paused: bool = False
    dest_file: str = ""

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


@dataclass
class InstallJob:
    job_id: str = ""
    mode: str = "game"  # game | mod | steam
    title: str = ""
    slug: str = ""
    listing_id: int = 0
    kind: str = "game"
    kind_label: str = ""
    cover: str = ""
    version: str = ""
    steam_appid: int = 0
    target_dir: str = ""
    staging_dir: str = ""
    archive_password: str = ""
    auto_launch: bool = False
    state: str = STATE_QUEUED
    error: str = ""
    message: str = ""
    installed_path: str = ""
    task_keys: list[int] = field(default_factory=list)
    result: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "InstallJob":
        known = {f for f in cls.__dataclass_fields__ if f != "result"}
        job = cls(**{k: v for k, v in (d or {}).items() if k in known})
        job.result = {}
        if job.state == STATE_INSTALLING:
            job.state = STATE_QUEUED
        return job

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("result", None)
        return d


class DownloadTask:
    def __init__(self, key: int, spec: DownloadSpec):
        self.key = key
        self.spec = spec
        self.status = DownloadStatus(file_name=spec.file_name)
        self.paused = threading.Event()
        self.cancelled = threading.Event()
        self.active = False
        self.thread: Optional[threading.Thread] = None
        self.user_paused = bool(spec.user_paused)
        if spec.dest_file and Path(spec.dest_file).is_file() and not spec.extract:
            size = Path(spec.dest_file).stat().st_size
            self.status = DownloadStatus(STATE_DONE, size, size, 0.0, "", "", Path(spec.dest_file).name, spec.dest_file)
        elif spec.dest_dir and spec.file_name:
            part = part_path_for(Path(spec.dest_dir), spec.file_name)
            if part.is_file():
                self.status.done = part.stat().st_size
                self.status.state = STATE_PAUSED

    @property
    def title(self) -> str:
        base = self.spec.title or self.spec.slug or "download"
        if self.spec.part_total and self.spec.part_total > 1 and self.spec.part_index:
            return f"{base} ({self.spec.part_index}/{self.spec.part_total})"
        return base


def part_path_for(dest_dir: Path, file_name: str) -> Path:
    return dest_dir / f"{file_name}.ritro-part"


def _chunk_meta_path(part_path: Path) -> Path:
    return Path(str(part_path) + ".chunks.json")


def _auth_headers(spec: DownloadSpec) -> dict[str, str]:
    headers: dict[str, str] = {"User-Agent": "RitroLauncherQt"}
    if spec.token:
        headers["Authorization"] = f"Bearer {spec.token}"
    elif spec.cookie:
        headers["Cookie"] = spec.cookie
    return headers


def _resolve(spec: DownloadSpec) -> tuple[str, str]:
    """Ask the site for a fresh link. Returns (url, filename)."""
    if spec.direct_url and spec.direct_url.strip():
        return spec.direct_url.strip(), spec.file_name
    if not spec.slug.strip():
        raise ApiError("لینک دانلود این بخش در دسترس نیست.")
    base = (spec.base or "").strip().rstrip("/")
    url = f"{base}/api/downloads/{spec.slug.strip('/')}/request"
    body: dict[str, Any] = {"part": int(spec.part)}
    if spec.edition_id is not None:
        body["edition_id"] = int(spec.edition_id)
    headers = _auth_headers(spec)
    headers["Connection"] = "close"
    resp = None
    last_exc: Optional[Exception] = None
    for attempt in range(3):
        try:
            resp = requests.post(url, json=body, headers=headers, timeout=(15, 30))
            break
        except requests.RequestException as exc:
            last_exc = exc
            time.sleep(0.2 * (attempt + 1))
    if resp is None:
        raise ApiError(f"اتصال به سرور برقرار نشد: {last_exc}") from last_exc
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


def make_part_specs(
    parts: list[tuple[int, Any]],
    *,
    base: str,
    slug: str,
    edition_id: Optional[int],
    token: str,
    cookie: str,
    staging_dir: str,
    title: str,
    kind_label: str,
    listing_id: int,
    cover: str,
    connections: int = 0,
    install_mode: str = "",
    target_dir: str = "",
    password: str = "",
    auto_launch: bool = False,
    version: str = "",
    steam_appid: int = 0,
    kind: str = "",
) -> list[DownloadSpec]:
    """Build one DownloadSpec per part for an install job or a part download."""
    total = len(parts)
    out: list[DownloadSpec] = []
    for idx, (part_no, part) in enumerate(parts, start=1):
        direct: Optional[str] = None
        if not part.hosted and (part.url or "").strip():
            u = part.url.strip()
            direct = u if u.startswith("http") else (base or "").rstrip("/") + "/" + u.lstrip("/")
        out.append(
            DownloadSpec(
                base=base,
                slug=slug,
                part=part_no,
                edition_id=edition_id,
                cookie=cookie,
                token=token,
                direct_url=direct,
                dest_dir=staging_dir,
                title=title,
                kind_label=kind_label,
                listing_id=listing_id,
                cover=cover,
                extract=False,
                part_index=idx,
                part_total=total,
                install_mode=install_mode,
                target_dir=target_dir,
                archive_password=password,
                auto_launch=auto_launch,
                version=version,
                steam_appid=steam_appid,
                kind=kind,
                connections=connections,
            )
        )
    return out


def default_finalize(job: InstallJob) -> dict[str, Any]:
    """Unpack a finished job into its library folder (Qt-free default)."""
    from . import installer

    return installer.finish_install_job(job)


class DownloadManager:
    """Owns download tasks + install jobs; thread-safe mutation through a lock."""

    def __init__(
        self,
        on_change: Optional[Callable[[], None]] = None,
        default_connections: int = DEFAULT_CONNECTIONS,
        finalizer: Optional[Callable[[InstallJob, list["DownloadTask"]], dict[str, Any]]] = None,
    ):
        self.tasks: list[DownloadTask] = []
        self.jobs: dict[str, InstallJob] = {}
        self.job_events: list[dict[str, Any]] = []
        self._next_key = 1
        self._lock = threading.RLock()
        self._persist_lock = threading.Lock()
        self._on_change = on_change
        self._save_queue: Optional[Callable[[list[dict[str, Any]]], None]] = None
        self._save_jobs: Optional[Callable[[list[dict[str, Any]]], None]] = None
        self.default_connections = max(1, min(int(default_connections or DEFAULT_CONNECTIONS), MAX_CONNECTIONS))
        self.max_parallel = 3
        self.finalizer = finalizer

    # ------------------------------------------------------------ persistence

    def configure_persistence(
        self,
        save_queue: Callable[[list[dict[str, Any]]], None],
        save_jobs: Optional[Callable[[list[dict[str, Any]]], None]] = None,
    ) -> None:
        self._save_queue = save_queue
        self._save_jobs = save_jobs

    def queue_specs(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for t in list(self.tasks):
            job = self.jobs.get(t.spec.job_id) if t.spec.job_id else None
            if job is not None:
                if job.state in (STATE_DONE, STATE_CANCELLED):
                    continue
            elif t.status.state in (STATE_DONE, STATE_CANCELLED):
                continue
            t.spec.user_paused = t.user_paused
            out.append(t.spec.to_dict())
        return out

    def job_dicts(self) -> list[dict[str, Any]]:
        return [j.to_dict() for j in list(self.jobs.values()) if j.state not in (STATE_DONE, STATE_CANCELLED)]

    def _persist(self) -> None:
        if not self._save_queue and not self._save_jobs:
            return
        with self._persist_lock:
            try:
                if self._save_queue:
                    self._save_queue(self.queue_specs())
                if self._save_jobs:
                    self._save_jobs(self.job_dicts())
            except Exception:
                pass

    def persist(self, save_fn: Callable[[list[dict[str, Any]]], None]) -> None:
        """Backwards-compatible single-callback persist."""
        try:
            save_fn(self.queue_specs())
        except Exception:
            pass

    def persist_now(self) -> None:
        self._persist()

    # ------------------------------------------------------------ events / notify

    def _notify(self) -> None:
        if self._on_change:
            try:
                self._on_change()
            except Exception:
                pass

    def pop_events(self) -> list[dict[str, Any]]:
        with self._lock:
            events = list(self.job_events)
            self.job_events.clear()
        return events

    # ------------------------------------------------------------ task lifecycle

    def new_task(self, spec: DownloadSpec) -> DownloadTask:
        with self._lock:
            key = self._next_key
            self._next_key += 1
            task = DownloadTask(key, spec)
            self.tasks.append(task)
        return task

    def task_by_key(self, key: int) -> Optional[DownloadTask]:
        for t in self.tasks:
            if t.key == key:
                return t
        return None

    def tasks_for_job(self, job_id: str) -> list[DownloadTask]:
        return [t for t in list(self.tasks) if t.spec.job_id == job_id]

    def add_install_job(self, job: InstallJob, specs: list[DownloadSpec]) -> list[DownloadTask]:
        """Register a multi-part install job; tasks are queued, not started."""
        tasks: list[DownloadTask] = []
        with self._lock:
            job.task_keys = []
            self.jobs[job.job_id] = job
            for sp in specs:
                sp.job_id = job.job_id
                if not sp.part_total:
                    sp.part_total = len(specs)
                t = self.new_task(sp)
                job.task_keys.append(t.key)
                tasks.append(t)
        self._notify()
        self._persist()
        return tasks

    def restore_from_queue(self, specs: list[dict[str, Any]], jobs: Optional[list[dict[str, Any]]] = None) -> None:
        with self._lock:
            for raw in jobs or []:
                try:
                    job = InstallJob.from_dict(raw)
                except Exception:
                    continue
                if job.job_id:
                    job.task_keys = []
                    self.jobs[job.job_id] = job
            for raw in specs or []:
                spec = DownloadSpec.from_dict(raw)
                task = self.new_task(spec)
                task.user_paused = bool(spec.user_paused)
                job = self.jobs.get(spec.job_id) if spec.job_id else None
                if job is not None and task.key not in job.task_keys:
                    job.task_keys.append(task.key)
                if task.status.state != STATE_DONE:
                    task.paused.set()
                    if task.status.state not in (STATE_PAUSED,):
                        task.status.state = STATE_PAUSED
                if job is not None and job.state == STATE_INSTALLING:
                    job.state = STATE_QUEUED
            # jobs restored without any specs but with task_keys -> rebuild keys from restored tasks
        self._notify()

    def active_count(self) -> int:
        return sum(1 for t in list(self.tasks) if t.active)

    def _slot_free(self) -> bool:
        return self.active_count() < max(1, int(self.max_parallel or 3))

    def start(self, task: DownloadTask, max_parallel: Optional[int] = None) -> None:
        if max_parallel is not None:
            try:
                self.max_parallel = max(1, int(max_parallel))
            except (TypeError, ValueError):
                pass
        if task.active or task.status.state in (STATE_DONE, STATE_RUNNING, STATE_EXTRACTING, STATE_INSTALLING):
            return
        job = self.jobs.get(task.spec.job_id) if task.spec.job_id else None
        if job is not None and job.state in (STATE_DONE, STATE_CANCELLED):
            return
        task.user_paused = False
        task.spec.user_paused = False
        if not self._slot_free():
            task.status.state = STATE_QUEUED
            self._notify()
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
        if job is not None and job.state in (STATE_QUEUED, STATE_PAUSED, STATE_FAILED):
            job.state = STATE_RUNNING
            job.error = ""
        self._notify()
        self._persist()

    def _pump_queue(self) -> None:
        if not self._slot_free():
            return
        for t in list(self.tasks):
            if self._slot_free() is False:
                break
            if t.active or t.cancelled.is_set() or t.user_paused:
                continue
            if t.status.state != STATE_QUEUED:
                continue
            job = self.jobs.get(t.spec.job_id) if t.spec.job_id else None
            if job is not None and job.state in (STATE_DONE, STATE_CANCELLED, STATE_FAILED, STATE_PAUSED, STATE_INSTALLING):
                continue
            self.start(t)

    def _run_wrapper(self, task: DownloadTask) -> None:
        try:
            self._run(task)
        finally:
            task.active = False
            task.status.speed = 0.0
            job_id = task.spec.job_id
            self._notify()
            if job_id:
                self._check_job(job_id)
            self._pump_queue()
            self._persist()

    def pause(self, task: DownloadTask) -> None:
        if task.spec.job_id:
            self.pause_job(task.spec.job_id)
            return
        task.user_paused = True
        task.spec.user_paused = True
        task.paused.set()
        self._notify()
        self._persist()

    def pause_job(self, job_id: str) -> None:
        job = self.jobs.get(job_id)
        if job is not None and job.state not in (STATE_DONE, STATE_CANCELLED):
            job.state = STATE_PAUSED
        for t in self.tasks_for_job(job_id):
            if t.status.state == STATE_DONE:
                continue
            t.user_paused = True
            t.spec.user_paused = True
            t.paused.set()
        self._notify()
        self._persist()

    def resume(self, task: DownloadTask, max_parallel: Optional[int] = None) -> None:
        if task.spec.job_id:
            self.start_job(task.spec.job_id, max_parallel)
        else:
            self.start(task, max_parallel if max_parallel is not None else self.max_parallel)

    def start_job(self, job_id: str, max_parallel: Optional[int] = None) -> None:
        if max_parallel is not None:
            try:
                self.max_parallel = max(1, int(max_parallel))
            except (TypeError, ValueError):
                pass
        job = self.jobs.get(job_id)
        if job is None or job.state in (STATE_DONE, STATE_CANCELLED):
            return
        job.error = ""
        job.state = STATE_QUEUED
        pending = [t for t in self.tasks_for_job(job_id) if t.status.state != STATE_DONE]
        if not pending:
            self._check_job(job_id)
            return
        for t in pending:
            t.cancelled.clear()
            t.paused.clear()
            t.user_paused = False
            t.spec.user_paused = False
            if t.status.state in (STATE_FAILED, STATE_PAUSED, STATE_QUEUED):
                t.status.state = STATE_QUEUED
            self.start(t)
        self._notify()
        self._persist()

    def cancel(self, task: DownloadTask) -> None:
        if task.spec.job_id:
            self.cancel_job(task.spec.job_id)
            return
        task.cancelled.set()
        task.paused.clear()
        task.status.error = ""
        if not task.active:
            part = task.status.file_name and task.spec.dest_dir and part_path_for(Path(task.spec.dest_dir), task.status.file_name)
            if part:
                for p in (part, _chunk_meta_path(part)):
                    try:
                        p.unlink(missing_ok=True)
                    except OSError:
                        pass
            task.status.state = STATE_CANCELLED
            task.status.speed = 0.0
        self._notify()
        self._persist()

    def cancel_job(self, job_id: str) -> None:
        job = self.jobs.get(job_id)
        if job is not None:
            job.state = STATE_CANCELLED
        for t in self.tasks_for_job(job_id):
            if t.status.state == STATE_DONE:
                continue
            t.cancelled.set()
            t.paused.clear()
            if not t.active:
                part = t.status.file_name and t.spec.dest_dir and part_path_for(Path(t.spec.dest_dir), t.status.file_name)
                if part:
                    for p in (part, _chunk_meta_path(part)):
                        try:
                            p.unlink(missing_ok=True)
                        except OSError:
                            pass
                t.status.state = STATE_CANCELLED
                t.status.speed = 0.0
        self._notify()
        self._persist()

    def remove(self, task: DownloadTask) -> None:
        if task.spec.job_id and task.spec.job_id in self.jobs:
            job_id = task.spec.job_id
            self.cancel_job(job_id)
            with self._lock:
                keep = [t for t in self.tasks if t.spec.job_id != job_id]
                self.tasks = keep
                self.jobs.pop(job_id, None)
            self._notify()
            self._persist()
            return
        task.cancelled.set()
        with self._lock:
            if task in self.tasks:
                self.tasks.remove(task)
        self._notify()
        self._persist()

    def resume_interrupted(self, max_parallel: Optional[int] = None) -> bool:
        """Auto-resume downloads interrupted by app close/power cut (not user-paused)."""
        if max_parallel is not None:
            try:
                self.max_parallel = max(1, int(max_parallel))
            except (TypeError, ValueError):
                pass
        started = False
        for job in list(self.jobs.values()):
            if job.state in (STATE_DONE, STATE_CANCELLED):
                continue
            pending = [t for t in self.tasks_for_job(job.job_id) if t.status.state != STATE_DONE]
            if not pending:
                self._check_job(job.job_id)
                continue
            if any(t.user_paused for t in pending):
                continue
            self.start_job(job.job_id, self.max_parallel)
            started = True
        for t in list(self.tasks):
            if t.spec.job_id:
                continue
            if t.user_paused or t.active:
                continue
            if t.status.state in (STATE_PAUSED, STATE_QUEUED):
                self.start(t, self.max_parallel)
                started = True
        return started

    # ------------------------------------------------------------ job finalize

    def _check_job(self, job_id: str) -> None:
        job = self.jobs.get(job_id)
        if job is None or job.state in (STATE_DONE, STATE_CANCELLED, STATE_INSTALLING):
            return
        tasks = self.tasks_for_job(job_id)
        if not tasks:
            return
        if any(t.status.state == STATE_CANCELLED for t in tasks):
            job.state = STATE_CANCELLED
            self._notify()
            self._persist()
            return
        if any(t.status.state == STATE_FAILED for t in tasks):
            job.state = STATE_FAILED
            job.error = next((t.status.error for t in tasks if t.status.state == STATE_FAILED and t.status.error), job.error)
            self._notify()
            self._persist()
            return
        if all(t.status.state == STATE_DONE for t in tasks):
            self._start_finalize(job, tasks)
        else:
            active = any(t.active for t in tasks)
            paused = any(t.user_paused for t in tasks)
            job.state = STATE_PAUSED if paused and not active else (STATE_RUNNING if active else STATE_QUEUED)
            self._notify()

    def _start_finalize(self, job: InstallJob, tasks: list[DownloadTask]) -> None:
        with self._lock:
            if job.state == STATE_INSTALLING:
                return
            job.state = STATE_INSTALLING
            job.error = ""
            job.message = ""
        self._notify()
        self._persist()
        threading.Thread(target=self._finalize_worker, args=(job, tasks), daemon=True).start()

    def _finalize_worker(self, job: InstallJob, tasks: list[DownloadTask]) -> None:
        try:
            if self.finalizer is not None:
                result = self.finalizer(job, tasks) or {}
            else:
                result = default_finalize(job)
        except Exception as exc:
            job.state = STATE_FAILED
            job.error = str(exc) or "نصب بازی انجام نشد."
            self.job_events.append({"kind": "failed", "job_id": job.job_id, "error": job.error, "title": job.title})
            self._notify()
            self._persist()
            return
        job.result = result if isinstance(result, dict) else {}
        job.message = str(job.result.get("message") or "")
        job.installed_path = str(job.result.get("path") or "")
        job.state = STATE_DONE
        if job.staging_dir:
            try:
                shutil.rmtree(job.staging_dir, ignore_errors=True)
            except Exception:
                pass
        self.job_events.append({"kind": "done", "job_id": job.job_id, "title": job.title, "result": job.result})
        self._notify()
        self._persist()

    # ------------------------------------------------------------ download core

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

        connections = int(spec.connections or self.default_connections or 1)
        connections = max(1, min(connections, MAX_CONNECTIONS))
        meta_path = _chunk_meta_path(part_path)
        if connections > 1 and (offset == 0 or meta_path.is_file()) and (
            not part_path.is_file() or part_path.stat().st_size == 0 or meta_path.is_file()
        ):
            outcome = self._run_chunked(task, url, _auth_headers(spec), dest_dir, part_path, file_name, connections)
            if outcome is not None and outcome != "unsupported":
                return
            if outcome == "unsupported":
                # reset and fall back to single stream
                for p in (part_path, meta_path):
                    try:
                        p.unlink(missing_ok=True)
                    except OSError:
                        pass
                offset = 0
        self._run_single(task, url, _auth_headers(spec), dest_dir, part_path, file_name, offset)

    def _run_single(
        self,
        task: DownloadTask,
        url: str,
        headers: dict[str, str],
        dest_dir: Path,
        part_path: Path,
        file_name: str,
        offset: int,
    ) -> None:
        spec = task.spec
        st = task.status
        retried_auth = False
        while True:
            if task.cancelled.is_set():
                self._cleanup_partial(part_path, st)
                return
            if task.paused.is_set():
                st.state = STATE_PAUSED
                st.speed = 0.0
                self._notify()
                return
            h = dict(headers)
            if offset > 0:
                h["Range"] = f"bytes={offset}-"
            try:
                resp = requests.get(url, headers=h, stream=True, timeout=(15, 120))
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
                self._run_single(task, url, headers, dest_dir, part_path, file_name, 0)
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

    def _run_chunked(
        self,
        task: DownloadTask,
        url: str,
        headers: dict[str, str],
        dest_dir: Path,
        part_path: Path,
        file_name: str,
        connections: int,
    ) -> Optional[str]:
        """Parallel Range download. Returns done|paused|cancelled|failed|unsupported."""
        st = task.status
        meta_path = _chunk_meta_path(part_path)
        probe = dict(headers)
        probe["Range"] = "bytes=0-0"
        probe["Connection"] = "close"
        try:
            resp = requests.get(url, headers=probe, stream=True, timeout=(15, 60))
        except requests.RequestException as exc:
            st.state = STATE_FAILED
            st.error = f"دانلود شروع نشد: {exc}"
            self._notify()
            return "failed"
        with resp:
            if resp.status_code in (401, 403, 410):
                st.state = STATE_FAILED
                st.error = "لینک دانلود منقضی شد؛ دوباره تلاش کن."
                self._notify()
                return "failed"
            if resp.status_code != 206:
                return "unsupported"
            cr = resp.headers.get("Content-Range", "")
            total_s = cr.rsplit("/", 1)[-1].strip() if "/" in cr else ""
            if not total_s.isdigit():
                return "unsupported"
            total = int(total_s)
        if total <= 0:
            return "unsupported"

        chunks: Optional[list[dict[str, int]]] = None
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                if int(meta.get("total") or 0) == total and isinstance(meta.get("chunks"), list):
                    chunks = meta["chunks"]
            except (OSError, ValueError):
                chunks = None
        if chunks is None:
            n = max(1, min(connections, MAX_CONNECTIONS, total))
            size = max(1, math.ceil(total / n))
            chunks = []
            i = 0
            while i < total:
                end = min(total - 1, i + size - 1)
                chunks.append({"start": i, "end": end, "done": 0})
                i = end + 1
            try:
                part_path.parent.mkdir(parents=True, exist_ok=True)
                with open(part_path, "wb") as fh:
                    fh.truncate(total)
            except OSError as exc:
                st.state = STATE_FAILED
                st.error = f"ساخت فایل دانلود ممکن نشد: {exc}"
                self._notify()
                return "failed"
            self._write_chunk_meta(meta_path, total, chunks)
        else:
            try:
                if not part_path.is_file() or part_path.stat().st_size != total:
                    with open(part_path, "wb") as fh:
                        fh.truncate(total)
            except OSError as exc:
                st.state = STATE_FAILED
                st.error = f"فایل ناقص باز نشد: {exc}"
                self._notify()
                return "failed"

        free = free_space(dest_dir)
        if free is not None:
            already = sum(int(c.get("done") or 0) for c in chunks)
            need = max(0, total - already)
            if free < need + MIN_FREE_MARGIN:
                st.state = STATE_FAILED
                st.error = f"فضای دیسک کافی نیست: نیاز {human_size(need)} اما {human_size(free)} آزاد است."
                self._notify()
                return "failed"

        lock = threading.Lock()
        stop = threading.Event()
        errors: list[str] = []
        range_unsupported = [False]
        counter = {"bytes": sum(int(c.get("done") or 0) for c in chunks)}
        st.state = STATE_RUNNING
        st.total = total
        st.done = counter["bytes"]
        st.speed = 0.0
        self._notify()

        def worker(chunk: dict[str, int]) -> None:
            base = int(chunk["start"])
            end = int(chunk["end"])
            pos = base + int(chunk.get("done") or 0)
            if pos > end:
                return
            h = dict(headers)
            h["Connection"] = "close"
            h["Range"] = f"bytes={pos}-{end}"
            try:
                with requests.get(url, headers=h, stream=True, timeout=(15, 120)) as r:
                    if r.status_code == 200:
                        range_unsupported[0] = True
                        stop.set()
                        return
                    if r.status_code != 206:
                        try:
                            val = r.json()
                        except ValueError:
                            val = {}
                        errors.append(_error_from(r.status_code, val, ""))
                        stop.set()
                        return
                    with open(part_path, "r+b") as fh:
                        fh.seek(pos)
                        for data in r.iter_content(chunk_size=CHUNK):
                            if stop.is_set() or task.cancelled.is_set() or task.paused.is_set():
                                break
                            if not data:
                                continue
                            remain = end + 1 - pos
                            if len(data) > remain:
                                data = data[:remain]
                            fh.write(data)
                            pos += len(data)
                            with lock:
                                chunk["done"] = pos - base
                                counter["bytes"] += len(data)
                            if pos > end:
                                break
                        fh.flush()
            except (requests.RequestException, OSError) as exc:
                if not stop.is_set():
                    errors.append(str(exc))
                stop.set()

        workers = [threading.Thread(target=worker, args=(c,), daemon=True) for c in chunks]
        for w in workers:
            w.start()
        last_t = time.monotonic()
        last_b = counter["bytes"]
        while any(w.is_alive() for w in workers):
            if task.cancelled.is_set() or task.paused.is_set():
                stop.set()
            time.sleep(0.05)
            now = time.monotonic()
            if now - last_t >= 0.35:
                with lock:
                    cur = counter["bytes"]
                    snapshot = [dict(c) for c in chunks]
                st.done = cur
                st.total = total
                st.speed = (cur - last_b) / max(now - last_t, 0.001)
                last_t, last_b = now, cur
                self._write_chunk_meta(meta_path, total, snapshot)
                self._notify()
        for w in workers:
            w.join(timeout=5)

        with lock:
            snapshot = [dict(c) for c in chunks]
            gone = [c for c in snapshot if int(c.get("done") or 0) >= int(c["end"]) - int(c["start"]) + 1]
        if task.cancelled.is_set():
            for p in (part_path, meta_path):
                try:
                    p.unlink(missing_ok=True)
                except OSError:
                    pass
            st.state = STATE_CANCELLED
            st.speed = 0.0
            self._notify()
            return "cancelled"
        if task.paused.is_set():
            self._write_chunk_meta(meta_path, total, snapshot)
            st.done = sum(int(c.get("done") or 0) for c in snapshot)
            st.state = STATE_PAUSED
            st.speed = 0.0
            self._notify()
            return "paused"
        if range_unsupported[0]:
            try:
                meta_path.unlink(missing_ok=True)
            except OSError:
                pass
            return "unsupported"
        if errors:
            self._write_chunk_meta(meta_path, total, snapshot)
            st.state = STATE_FAILED
            st.error = f"قطع شدن دانلود: {errors[0]}"
            st.done = sum(int(c.get("done") or 0) for c in snapshot)
            self._notify()
            return "failed"
        if len(gone) == len(snapshot):
            try:
                meta_path.unlink(missing_ok=True)
            except OSError:
                pass
            self._finish(task, dest_dir, part_path, file_name, total, total)
            return "done"
        self._write_chunk_meta(meta_path, total, snapshot)
        st.state = STATE_FAILED
        st.error = "دانلود کامل نشد؛ ادامه را بزن."
        self._notify()
        return "failed"

    @staticmethod
    def _write_chunk_meta(meta_path: Path, total: int, chunks: list[dict[str, int]]) -> None:
        try:
            meta_path.write_text(json.dumps({"total": total, "chunks": chunks}), encoding="utf-8")
        except OSError:
            pass

    def _cleanup_partial(self, part_path: Path, st: DownloadStatus) -> None:
        for p in (part_path, _chunk_meta_path(part_path)):
            try:
                p.unlink(missing_ok=True)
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
        task.spec.dest_file = str(target)
        task.spec.file_name = target.name
        self._notify()
        self._persist()
        if task.spec.extract and is_archive(target):
            st.state = STATE_EXTRACTING
            self._notify()
            try:
                st.message = extract_archive_pw(target, dest_dir)
            except ApiError as exc:
                st.message = f"استخراج انجام نشد: {exc.message}"
            st.state = STATE_DONE
            self._notify()
