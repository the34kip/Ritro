"""Backfill developer/publisher companies from Steam appdetails for approved games."""
import sys
sys.path.insert(0, "/app")
from app.db.session import SessionLocal
from app import models as M
from app.services import steam_import


def main():
    db = SessionLocal()
    try:
        rows = (db.query(M.DownloadListing)
                .filter(M.DownloadListing.kind.in_(["game", "featured"]))
                .filter(M.DownloadListing.status == "approved")
                .filter(M.DownloadListing.steam_appid.isnot(None))
                .all())
        done = 0
        skipped = 0
        names = []
        for row in rows:
            try:
                got = steam_import.apply_steam_companies(db, row)
                if got:
                    db.commit()
                    done += 1
                    names.append("%s:%s" % (row.id, ", ".join(got)))
                else:
                    db.rollback()
                    skipped += 1
            except Exception:
                db.rollback()
                skipped += 1
        print("BACKFILL_COMPANIES done=%d skipped=%d total=%d" % (done, skipped, len(rows)))
        print(" | ".join(names[:20]))
    finally:
        db.close()


if __name__ == "__main__":
    main()
