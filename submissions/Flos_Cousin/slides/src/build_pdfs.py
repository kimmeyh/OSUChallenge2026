"""Print the HTML decks in this folder to PDF with headless Microsoft Edge (or Chrome).

Usage: python build_pdfs.py [name ...]     (default: all *.html here)
PDFs are written to the parent folder (slides/).
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    shutil.which("msedge") or "", shutil.which("google-chrome") or "", shutil.which("chromium") or "",
]
browser = next((c for c in CANDIDATES if c and Path(c).exists()), None)
if browser is None:
    sys.exit("No Edge or Chrome found")

names = sys.argv[1:] or [p.stem for p in sorted(HERE.glob("*.html"))]
for name in names:
    src = HERE / f"{name}.html"
    out = HERE.parent / f"{name}.pdf"
    subprocess.run([browser, "--headless", "--disable-gpu", "--no-pdf-header-footer",
                    "--run-all-compositor-stages-before-draw", "--virtual-time-budget=5000",
                    f"--print-to-pdf={out}", src.as_uri()], check=True, capture_output=True, timeout=180)
    print("wrote", out.name, out.stat().st_size, "bytes")
