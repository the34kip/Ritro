"""Small SVG QR renderer built on the vendored pure-python QR matrix (app.qrlib).

``qr_svg(text)`` returns a self-contained <svg> string with a quiet zone, black modules
on a light background (so the phone camera reads it on the dark site). The frontend and
launcher just embed the string; no external QR service is called.
"""
from __future__ import annotations

import html

from app.qrlib.constants import ERROR_CORRECT_M
from app.qrlib.main import QRCode


def qr_matrix(text: str, *, border: int = 2, error_correction: int = ERROR_CORRECT_M) -> list[list[bool]]:
    qr = QRCode(version=None, error_correction=error_correction, box_size=1, border=max(0, int(border)))
    qr.add_data(str(text or ""))
    qr.make(fit=True)
    return [[bool(cell) for cell in row] for row in qr.get_matrix()]


def qr_svg(text: str, *, border: int = 2, dark: str = "#000000", light: str = "#f5f5f5",
           label: str = "QR", pixel: int = 220) -> str:
    matrix = qr_matrix(text, border=border)
    n = len(matrix)
    runs: list[str] = []
    for r, row in enumerate(matrix):
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                runs.append(f"M{start} {r}h{c - start}v1h-{c - start}z")
            else:
                c += 1
    title = html.escape(label or "QR")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{pixel}" height="{pixel}" '
        f'shape-rendering="crispEdges" role="img" aria-label="{title}">'
        f'<title>{title}</title>'
        f'<rect width="{n}" height="{n}" fill="{light}"/>'
        f'<path d="{"".join(runs)}" fill="{dark}"/></svg>'
    )
