"""Storage gate served by the API too (release 78).

The gate page and the video are packaged inside the app (``app/gate_assets``), never in
the writable upload folder: they are read-only files owned by root in the deployment, so
an attacker who reaches the database or the uploads cannot delete or replace them. The
decoy link on this copy calls the ban logic in ``app.services.gate_block`` directly:
first hit from an IP is a 24-hour temporary block, a second hit is permanent.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request, Response
from fastapi.responses import FileResponse, HTMLResponse

from app.services import gate_block

router = APIRouter(tags=["gate"])
GATE_DIR = Path(__file__).resolve().parent.parent / "gate_assets"
PAGE_FILE = GATE_DIR / "gate.html"
VIDEO_FILE = GATE_DIR / "gate.mp4"
DECOY_FILE = GATE_DIR / "decoy.zip"
NO_CACHE = {"Cache-Control": "no-store"}


def _page_response() -> HTMLResponse:
    try:
        html = PAGE_FILE.read_text(encoding="utf-8")
    except OSError:
        html = "<!doctype html><html><body style='background:#000;color:#fff'>gate</body></html>"
    return HTMLResponse(html, headers=NO_CACHE)


@router.get("/gate", response_class=HTMLResponse)
@router.get("/api/gate", response_class=HTMLResponse)
@router.get("/gate.html", response_class=HTMLResponse)
def gate_page():
    return _page_response()


@router.api_route("/gate/assets/gate.mp4", methods=["GET", "HEAD"])
def gate_video():
    if not VIDEO_FILE.is_file():
        return Response("Not found", status_code=404)
    return FileResponse(VIDEO_FILE, media_type="video/mp4",
                        headers={"Cache-Control": "public, max-age=86400"})


def _decoy_hit(request: Request) -> Response:
    ip = gate_block.client_ip(request)
    if ip:
        try:
            gate_block.register_decoy_hit(ip, reload=True)
        except Exception:
            pass
    return Response("Forbidden", status_code=403, media_type="text/plain",
                    headers=NO_CACHE)


@router.api_route("/files.zip", methods=["GET", "HEAD"])
@router.api_route("/Download/backup.zip", methods=["GET", "HEAD"])
def gate_decoy(request: Request):
    """The decoy link: records the hit (24h block first, permanent on the second)."""
    return _decoy_hit(request)
