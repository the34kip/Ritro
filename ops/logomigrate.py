"""Move company/source logo files from server uploads to the public images repo.

Arg (OPS_ARG_B64): "scan" (report only) or "apply" (default).
- finds every local /data/uploads/... logo reference in the DB: companies.logo,
  source_sites.logo, download_listings.source_site_logo, download_listings.companies[].logo,
  and any key containing "logo" inside other tables' JSON (site content, group looks...)
- uploads the local files to the34kip/ritro-images under logos/<filename>
- rewrites the DB references to the jsDelivr URL (base_url()/logos/<filename>)
- verifies every new URL returns 200 image/*
- deletes the migrated local files once no DB value points at them any more
- reads the live public API to confirm logos load and no /data/uploads logo refs remain
"""
from __future__ import annotations

import base64
import copy
import gzip
import json
import os
import re
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, "/app")

LOCAL_PREFIX = "/data/uploads/"
LOCAL_RE = re.compile(r"^/data/uploads/[A-Za-z0-9._/\-]+$")


def _arg() -> str:
    raw = os.environ.get("OPS_ARG_B64", "")
    if raw:
        try:
            return base64.b64decode(raw).decode("utf-8", "replace").strip()
        except Exception:
            return raw.strip()
    return (sys.argv[1] if len(sys.argv) > 1 else "").strip()


def _probe(url: str):
    """[status, content-type] using HEAD then GET."""
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(
                url, method=method,
                headers={"User-Agent": "RitroHub/1.0 (logo migrate)"},
            )
            with urllib.request.urlopen(req, timeout=25) as r:
                st = int(getattr(r, "status", 200) or 200)
                ct = (r.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if method == "GET":
                    r.read(64)
            if method == "HEAD" and st in (403, 405, 501):
                continue
            return [st, ct]
        except Exception as exc:
            code = getattr(exc, "code", None)
            if method == "HEAD" and code in (403, 405, 501):
                continue
            return [int(code) if code else 0, "err:" + type(exc).__name__]
    return [0, "err"]


def _get_json(url: str):
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "RitroHub/1.0 (logo verify)"}
        )
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception as exc:
        return {"__err__": repr(exc)[:160]}


def _walk_logo(obj, prefix=""):
    """Yield (keypath, path) for local upload values stored under a *logo* key."""
    if isinstance(obj, str):
        if LOCAL_RE.match(obj) and "logo" in prefix.lower():
            yield prefix, obj
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _walk_logo(v, f"{prefix}.{k}" if prefix else str(k))
        return
    if isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _walk_logo(v, f"{prefix}[{i}]")
        return


def _replace_strings(obj, mapping):
    """Deep-replace any string value that is a key in mapping. Returns (new, count)."""
    if isinstance(obj, str):
        if obj in mapping:
            return mapping[obj], 1
        return obj, 0
    if isinstance(obj, list):
        total = 0
        out = []
        for item in obj:
            new, n = _replace_strings(item, mapping)
            total += n
            out.append(new)
        return out, total
    if isinstance(obj, dict):
        total = 0
        out = {}
        for k, v in obj.items():
            new, n = _replace_strings(v, mapping)
            total += n
            out[k] = new
        return out, total
    return obj, 0


def _loads_maybe(val):
    if isinstance(val, str) and val[:1] in "{[":
        try:
            return json.loads(val)
        except Exception:
            return None
    return None


def _scan(db, Base):
    """Every local logo reference across all mapped tables."""
    records = []
    for table in Base.metadata.sorted_tables:
        try:
            rows = db.execute(table.select()).mappings().all()
        except Exception as exc:
            records.append({"__scan_error__": f"{table.name}: {repr(exc)[:120]}"})
            continue
        pk_cols = [c.name for c in table.primary_key.columns]
        for row in rows:
            pk = {c: row[c] for c in pk_cols}
            for col in table.columns:
                name = col.name
                val = row[name]
                low = name.lower()
                if "logo" in low and isinstance(val, str) and LOCAL_RE.match(val):
                    records.append({
                        "table": table.name, "pk": pk, "col": name,
                        "keypath": "", "value": val, "raw_json": False,
                    })
                    continue
                if isinstance(val, (dict, list)):
                    for keypath, path in _walk_logo(val):
                        records.append({
                            "table": table.name, "pk": pk, "col": name,
                            "keypath": keypath, "value": path, "raw_json": False,
                        })
                    continue
                if isinstance(val, str) and val[:1] in "{[" and "logo" in val.lower() and LOCAL_PREFIX in val:
                    parsed = _loads_maybe(val)
                    if parsed is not None:
                        for keypath, path in _walk_logo(parsed):
                            records.append({
                                "table": table.name, "pk": pk, "col": name,
                                "keypath": keypath, "value": path, "raw_json": True,
                            })
    return [r for r in records if "table" in r]


def main() -> None:
    mode = (_arg() or "apply").strip() or "apply"
    from app.db.session import SessionLocal
    from app.db.base import Base
    import app.models  # noqa: F401  (register every table on Base.metadata)
    from app.services import github_images as gi

    out = {"mode": mode}
    db = SessionLocal()
    try:
        front = Path(os.getenv("FRONTEND_DIR") or "/app/site")
        out["repo"] = gi.repo()
        out["base"] = gi.base_url()
        out["token_available"] = bool(gi.token())

        records = _scan(db, Base)
        scan_errors = [r for r in records if "__scan_error__" in r]
        records = [r for r in records if "table" in r]
        paths = sorted({r["value"] for r in records})
        out["pre"] = {
            "refs": len(records),
            "unique_paths": len(paths),
            "by_location": {},
            "paths_sample": paths[:30],
            "scan_errors": scan_errors[:5],
        }
        for r in records:
            key = f"{r['table']}.{r['col']}" + (f"({r['keypath']})" if r["keypath"] else "")
            out["pre"]["by_location"][key] = out["pre"]["by_location"].get(key, 0) + 1
        out["pre"]["files_present"] = sum(1 for p in paths if (front / p.lstrip("/")).is_file())
        out["pre"]["bytes"] = sum(
            (front / p.lstrip("/")).stat().st_size
            for p in paths if (front / p.lstrip("/")).is_file()
        )

        if mode == "scan" or not records:
            raw = json.dumps(out, ensure_ascii=False, default=str).encode()
            print("RESULT " + json.dumps(out, ensure_ascii=False, default=str)[:4000])
            print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())
            return

        # ---- upload unique local logo files to the public images repo ----
        mapping = {}
        uploaded = 0
        already = 0
        failed = []
        missing = []
        bytes_uploaded = 0
        for path in paths:
            name = Path(path).name
            dest = f"logos/{name}"
            url = f"{gi.base_url()}/{quote(dest, safe='/')}"
            if gi.exists(dest):
                mapping[path] = url
                already += 1
                continue
            local_file = front / path.lstrip("/")
            if not local_file.is_file():
                missing.append(path)
                continue
            try:
                data = local_file.read_bytes()
            except Exception as exc:
                failed.append([path, "read:" + type(exc).__name__])
                continue
            if not gi.upload_bytes(dest, data, message=f"logos: add {name}"):
                failed.append([path, "upload_failed"])
                continue
            bytes_uploaded += len(data)
            uploaded += 1
            ok = False
            for attempt in range(10):
                st, ct = _probe(url)
                if st == 200 and ct.startswith("image/"):
                    ok = True
                    break
                time.sleep(2)
            if ok:
                mapping[path] = url
            else:
                failed.append([path, "probe_failed_after_upload"])
        out["upload"] = {
            "uploaded": uploaded,
            "already_in_repo": already,
            "bytes_uploaded": bytes_uploaded,
            "mapped": len(mapping),
            "failed": failed[:20],
            "missing_local_file": missing[:20],
            "sample_urls": [mapping[p] for p in sorted(mapping)][:5],
        }

        # ---- rewrite the DB ----
        changed_rows = 0
        changed_refs = 0
        per_table = {}
        touched_listing_ids = set()
        grouped = {}
        for r in records:
            pk_key = json.dumps(r["pk"], sort_keys=True, default=str)
            grouped.setdefault((r["table"], pk_key), []).append(r)
        for (tname, _pk_key), recs in grouped.items():
            table = Base.metadata.tables[tname]
            rec0 = recs[0]
            conds = [table.c[k] == v for k, v in rec0["pk"].items()]
            row = db.execute(table.select().where(*conds)).mappings().first()
            if row is None:
                continue
            updates = {}
            row_refs = 0
            by_col = {}
            for r in recs:
                if r["value"] in mapping:
                    by_col.setdefault(r["col"], []).append(r)
            for colname, crecs in by_col.items():
                col = table.c[colname]
                val = row[colname]
                raw_json = crecs[0]["raw_json"]
                if isinstance(val, str) and not raw_json:
                    old = crecs[0]["value"]
                    if val in mapping:
                        updates[colname] = mapping[val]
                        row_refs += 1
                elif raw_json and isinstance(val, str):
                    parsed = _loads_maybe(val)
                    if parsed is not None:
                        new_obj, n = _replace_strings(parsed, mapping)
                        if n:
                            updates[colname] = json.dumps(new_obj, ensure_ascii=False)
                            row_refs += n
                else:
                    new_obj, n = _replace_strings(copy.deepcopy(val), mapping)
                    if n:
                        updates[colname] = new_obj
                        row_refs += n
            if updates and row_refs:
                db.execute(table.update().where(*conds).values(**updates))
                changed_rows += 1
                changed_refs += row_refs
                per_table[tname] = per_table.get(tname, 0) + row_refs
                if tname == "download_listings":
                    try:
                        touched_listing_ids.add(int(rec0["pk"].get("id")))
                    except Exception:
                        pass
        db.commit()
        out["rewrite"] = {
            "changed_rows": changed_rows,
            "changed_refs": changed_refs,
            "by_table": per_table,
            "touched_listing_ids": sorted(touched_listing_ids)[:30],
        }

        # ---- delete the migrated local files once unreferenced ----
        from app.services.image_mirror import referenced_mirror_paths
        still_referenced = referenced_mirror_paths(db)
        deleted = 0
        deleted_bytes = 0
        kept = []
        for path in sorted(mapping):
            if path in still_referenced:
                kept.append(path)
                continue
            local_file = front / path.lstrip("/")
            if local_file.is_file():
                try:
                    deleted_bytes += local_file.stat().st_size
                    local_file.unlink()
                    deleted += 1
                except Exception:
                    kept.append(path)
        out["cleanup"] = {
            "deleted_local_files": deleted,
            "deleted_bytes": deleted_bytes,
            "kept_still_referenced": kept[:20],
        }

        # ---- post-scan + probe every new URL ----
        db.expire_all()
        post = _scan(db, Base)
        remaining = sorted({r["value"] for r in post})
        out["post"] = {
            "remaining_logo_refs": len(post),
            "remaining_unique_paths": remaining[:30],
        }
        probes = {}
        probe_bad = {}
        for path, url in sorted(mapping.items()):
            st, ct = _probe(url)
            ok = st == 200 and ct.startswith("image/")
            probes[url] = ok
            if not ok:
                probe_bad[url] = [st, ct]
        out["verify"] = {
            "new_urls": len(mapping),
            "ok_200_image": sum(1 for v in probes.values() if v),
            "bad": probe_bad,
        }

        # ---- live public API checks ----
        def _count_logos(payload):
            items = payload.get("items", []) if isinstance(payload, dict) else []
            if not isinstance(items, list):
                items = []
            return {
                "ok": isinstance(payload, dict) and "__err__" not in payload,
                "total": len(items),
                "jsdelivr_logos": sum(1 for it in items if isinstance(it, dict) and str(it.get("logo", "")).startswith("https://cdn.jsdelivr.net/gh/")),
                "local_logos": sum(1 for it in items if isinstance(it, dict) and "/data/uploads/" in str(it.get("logo", ""))),
            }

        live = {}
        live["companies"] = _count_logos(_get_json("https://ritrohub.ir/api/companies?limit=2000"))
        live["sources"] = _count_logos(_get_json("https://ritrohub.ir/api/sources"))
        content = _get_json("https://ritrohub.ir/api/site-content")
        content_blob = json.dumps(content, ensure_ascii=False)
        live["site_content"] = {
            "ok": isinstance(content, dict) and "__err__" not in content,
            "local_upload_refs": content_blob.count("/data/uploads/"),
            "jsdelivr_refs": content_blob.count("cdn.jsdelivr.net/gh/the34kip/ritro-images"),
        }
        listing_checks = []
        for lid in sorted(touched_listing_ids)[:10]:
            data = _get_json(f"https://ritrohub.ir/api/listings/{lid}")
            blob = json.dumps(data, ensure_ascii=False)
            listing_checks.append({
                "id": lid,
                "ok": isinstance(data, dict) and "__err__" not in data,
                "local_refs": blob.count("/data/uploads/"),
                "jsdelivr_refs": blob.count("cdn.jsdelivr.net/gh/the34kip/ritro-images"),
            })
        live["listings_checked"] = listing_checks
        out["live"] = live
        out["sample_mapping"] = {k: mapping[k] for k in sorted(mapping)[:10]}
    finally:
        db.close()

    raw = json.dumps(out, ensure_ascii=False, default=str).encode()
    print("RESULT " + json.dumps(out, ensure_ascii=False, default=str)[:6000])
    print("B64Z:" + base64.b64encode(gzip.compress(raw, 9)).decode())


if __name__ == "__main__":
    main()
