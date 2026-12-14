"""Poster: poster/poster.html (laid out at A4) -> vector PDF via headless Edge -> scaled to A1 (594 x 841 mm).
   python scripts/build_poster.py"""
import subprocess
import sys
from pathlib import Path

import pymupdf

root = Path(__file__).resolve().parents[1]
html = root / "poster" / "poster.html"
a4 = root / "poster" / "poster_A4.pdf"
a1 = root / "Poster_RootGuard_A1.pdf"
edge = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

a4.unlink(missing_ok=True)
subprocess.run([edge, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--allow-file-access-from-files",
                f"--print-to-pdf={a4}", html.as_uri()], check=True, timeout=120,
               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
src = pymupdf.open(a4)
print("A4 pages:", len(src), src[0].rect)
if len(src) != 1:
    sys.exit("layout overflows one page - tighten poster.html")
out = pymupdf.open()
page = out.new_page(width=594 / 25.4 * 72, height=841 / 25.4 * 72)  # A1
page.show_pdf_page(page.rect, src, 0)                                # vector copy, scaled x2.83
out.save(a1, garbage=4, deflate=True)
print("wrote", a1, page.rect, "mm:", round(page.rect.width / 72 * 25.4), "x", round(page.rect.height / 72 * 25.4))
