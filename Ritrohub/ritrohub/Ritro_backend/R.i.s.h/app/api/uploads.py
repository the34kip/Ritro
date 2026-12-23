"""Uploaded submission files with the automatic security scan (release 108).

A signed-in visitor posts a file with the «ارسال مطلب» form. The body is streamed into the
quarantine folder (never under the public /data mount) with a hard size cap and hashed on
the way in. ``app.services.upload_scan`` then checks type/magic bytes, the archive
(entries, path traversal, executables, zip bomb, blocked and double extensions), optional
ClamAV and optional VirusTotal. The verdict and reasons are stored on ``submission_uploads``.

Only a clean file is handed back to the submitter as ``upload_id`` to attach to the
submission. A suspicious or infected file stays in quarantine and the answer carries one
plain Persian sentence saying why it was refused.
"""
from __future__ import annotations

import hashlib
import os
import re
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import field_error, require_scope, token_user
from app.core.rate_limit import limiter
from app.db.session import get_db
from app.models import SubmissionUpload, User
from app.services import upload_scan
from app.services.accounts import audit

router = APIRouter(prefix="/api", tags=["uploads"])
CHUNK = 1024 * 1024


@router.post("/uploads", status_code=201)
async def upload_submission_file(request: Request, file: UploadFile = File(...),
                                 user: User = Depends(token_user), db: Session = Depends(get_db)):
    """Stream one file into quarantine, scan it and return its id only when it is clean."""
    require_scope(request, "comment")
    limiter.check(request, bucket="submission-upload", limit=6, window_seconds=3600,
                  message="از این دستگاه زیاد فایل فرستاده شد؛ کمی بعد دوباره امتحان کن.")
    original = upload_scan.normalize_name(file.filename or "file")
    extension = upload_scan.extension_of(original)
    safe_ext = extension if re.fullmatch(r"\.[a-z0-9]{1,10}", extension) else ""
    if extension == ".exe":
        raise field_error("file", "فایل اجرایی exe قبول نمی‌شه؛ بسته‌بندی zip بدون exe بفرست.")
    stored_name = f"{uuid4().hex}{safe_ext}"
    qdir = upload_scan.quarantine_dir()
    try:
        qdir.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise HTTPException(status_code=500, detail="پوشهٔ قرنطینه آماده نشد؛ کمی بعد دوباره امتحان کن.") from None
    target = qdir / stored_name
    cap = upload_scan.max_upload_bytes()
    digest = hashlib.sha256()
    size = 0
    try:
        with open(target, "wb") as out:
            while True:
                chunk = await file.read(CHUNK)
                if not chunk:
                    break
                size += len(chunk)
                if size > cap:
                    raise HTTPException(
                        status_code=413,
                        detail=f"حجم فایل بیشتر از حد مجازه (حداکثر {cap // (1024 * 1024)} مگابایت).",
                    )
                digest.update(chunk)
                out.write(chunk)
    except HTTPException:
        try:
            target.unlink()
        except OSError:
            pass
        raise
    except Exception:
        try:
            target.unlink()
        except OSError:
            pass
        raise HTTPException(status_code=500, detail="ذخیرهٔ فایل انجام نشد؛ دوباره امتحان کن.") from None
    finally:
        await file.close()

    sha256 = digest.hexdigest()
    result = upload_scan.scan_file(target, original_name=original, max_bytes=cap)
    verdict = result["verdict"]
    # Fail closed: a structural-only "clean" verdict is not enough for a public release.
    # An antivirus answer (ClamAV on the host or the VirusTotal hash lookup) must exist.
    require_av = os.getenv("UPLOAD_REQUIRE_AV", "1").strip().lower() not in {"0", "false", "no", "off"}
    antivirus = result.get("antivirus") or {}
    av_answered = bool((antivirus.get("clamav") or {}).get("available")
                       or (antivirus.get("virustotal") or {}).get("available"))
    if verdict == upload_scan.VERDICT_CLEAN and require_av and not av_answered:
        verdict = upload_scan.VERDICT_SUSPICIOUS
        reasons = list(result.get("reasons") or [])
        reasons.append({"code": "antivirus_unavailable",
                        "message": "اسکن آنتی ویروس روی سرور فعال نیست؛ فایل تا فعال شدن اسکن قبول نمی‌شه.",
                        "count": 1, "details": []})
        result = {**result, "verdict": verdict, "reasons": reasons}
    row = SubmissionUpload(
        user_id=user.id,
        original_name=original[:255],
        stored_name=stored_name,
        sha256=sha256,
        size_bytes=size,
        extension=extension[:16],
        verdict=verdict,
        reasons=list(result.get("reasons") or []),
        report=result,
    )
    db.add(row)
    db.flush()
    audit(db, user.id, "upload.scanned", request,
          f"upload {row.id}; verdict {verdict}; size {size}")
    db.commit()
    db.refresh(row)
    if verdict != upload_scan.VERDICT_CLEAN:
        raise field_error("file", upload_scan.message_fa(result))
    return {
        "ok": True,
        "upload_id": row.id,
        "filename": row.original_name,
        "size_bytes": size,
        "sha256": sha256,
        "verdict": verdict,
        "message": "فایل بررسی شد و سالم بود؛ حالا مطلبت رو بفرست تا بره برای بررسی.",
    }
