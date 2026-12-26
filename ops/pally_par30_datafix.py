"""One-off repair of Par30Games crawler listings (run inside ritro1-api-1).

Fixes the systemic data problems of the bulk-imported games:
- company link pointed at a wrong registry company (NANOO) instead of the first
  company of the listing (the Steam developer)
- version carried the source part title junk («v2 - P2P - 40 MB»)
- file_size_label used Arabic yeh/kaf and mixed spacing
- download part labels carried «Par30Games: دانلود » prefixes and a doubled index
  «(1) (1)»
- body/summary/description began with the source page's «دانلود بازی … برای کامپیوتر»
  boilerplate line
"""
import json
import re

from app.db.session import SessionLocal
from app.models import Company, DownloadListing
from app.services import companies as company_service

SIZE_TAIL = re.compile(r"\s*[-–—]?\s*\d+(?:[.,]\d+)?\s*(?:gb|mb|kb|گیگابایت|مگابایت|گیگ|مگ)\s*$", re.I)
BOILER = re.compile(r"^دانلود\s+بازی\s+.{0,140}?\s+برای\s+(?:کامپیوتر|ویندوز)\s*$")


def clean_version(value):
    if not value:
        return value
    s = " ".join(str(value).split())
    prev = None
    while prev != s:
        prev = s
        s = SIZE_TAIL.sub("", s).strip()
    s = re.sub(r"\s+[-–—]\s+", " · ", s)
    s = re.sub(r"\s{2,}", " ", s).strip(" ·-–—")
    return s[:40]


def clean_size(value):
    if not value:
        return value
    s = str(value).replace("ي", "ی").replace("ك", "ک").replace("\u00a0", " ")
    return re.sub(r"\s+", " ", s).strip()[:40]


def clean_label(value):
    s = " ".join(str(value or "").split())
    s = re.sub(r"^(?:Par30Games|par30games|پارسی\s*گیمز)\s*[:：]\s*", "", s)
    s = re.sub(r"^دانلود\s+", "", s)
    s = re.sub(r"\(\s*(\d+)\s*\)\s*\(\s*\1\s*\)", r"(\1)", s)
    return re.sub(r"\s{2,}", " ", s).strip()[:60]


def strip_boiler(text):
    lines = (text or "").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    changed = False
    while lines and BOILER.match(lines[0].strip()):
        lines.pop(0)
        changed = True
        while lines and not lines[0].strip():
            lines.pop(0)
    return "\n".join(lines), changed


def main():
    db = SessionLocal()
    rows = db.query(DownloadListing).filter(
        (DownloadListing.source_site_url.ilike("%par30games.net%"))
        | (DownloadListing.source_site_name.ilike("%par30%"))
    ).all()
    report = {
        "rows": len(rows), "company_fixed": 0, "version_fixed": 0,
        "size_fixed": 0, "label_fixed": 0, "body_fixed": 0,
        "samples": [], "errors": [],
    }
    for row in rows:
        try:
            first_name = ""
            for item in (row.companies or []):
                if isinstance(item, dict) and str(item.get("name") or "").strip():
                    first_name = str(item["name"]).strip()
                    break
            if first_name:
                current = db.get(Company, int(row.company_id)) if row.company_id else None
                if current is None or (current.name or "").strip().lower() != first_name.lower():
                    chosen = company_service.resolve_or_create(db, first_name)
                    if chosen is not None:
                        row.company_id = chosen.id
                        report["company_fixed"] += 1
            new_version = clean_version(row.version)
            if new_version and new_version != row.version:
                old_v = row.version
                row.version = new_version
                if getattr(row, "latest_version", None):
                    row.latest_version = new_version
                report["version_fixed"] += 1
                if len(report["samples"]) < 15:
                    report["samples"].append({"id": row.id, "version": f"{old_v} -> {new_version}"})
            new_size = clean_size(row.file_size_label)
            if new_size != row.file_size_label:
                row.file_size_label = new_size
                report["size_fixed"] += 1
            changed_labels = 0
            new_parts = []
            for part in (row.download_parts or []):
                if not isinstance(part, dict):
                    new_parts.append(part)
                    continue
                p = dict(part)
                old_label = p.get("label")
                cleaned = clean_label(old_label)
                if cleaned and cleaned != old_label:
                    p["label"] = cleaned
                    changed_labels += 1
                new_parts.append(p)
            if changed_labels:
                row.download_parts = new_parts
                report["label_fixed"] += changed_labels
            body = row.body or ""
            new_body, changed = strip_boiler(body)
            if changed and new_body.strip():
                row.body = new_body
                new_desc, _ = strip_boiler(row.description or "")
                row.description = new_desc
                first = (row.summary or "").split("\n", 1)[0].strip()
                if first and BOILER.match(first):
                    row.summary = new_body.split("\n", 1)[0].strip()[:300]
                report["body_fixed"] += 1
            db.commit()
        except Exception as exc:  # noqa: BLE001 - one bad row never stops the pass
            db.rollback()
            report["errors"].append(f"{getattr(row, 'id', None)}: {type(exc).__name__}: {exc}")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
