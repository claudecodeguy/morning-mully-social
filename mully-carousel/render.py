"""Render the 6 Morning Mully carousel slides from a slides JSON file.

Usage:  python render.py slides.json out_dir
Needs:  pip install playwright && playwright install chromium
Exit code 0 = 6 PNGs written. Exit code 2 = text overflowed a slide (nothing should be posted).
"""
import json
import os
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent


def render(data_path: str, out_dir: str) -> list[str]:
    data = json.loads(pathlib.Path(data_path).read_text(encoding="utf-8"))
    out = pathlib.Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = []
    with sync_playwright() as p:
        exe = os.environ.get("CHROME_PATH")  # optional: use an installed Chrome instead of playwright's
        browser = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1500})
        page.goto((HERE / "template.html").as_uri())
        page.evaluate("d => { window.MM_DATA = d; renderSlides(); }", data)
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(300)
        bad = page.evaluate("overflowReport()")
        if bad:
            browser.close()
            print("OVERFLOW on " + ", ".join(bad), file=sys.stderr)
            sys.exit(2)
        for i in range(1, 7):
            f = out / f"slide{i}.png"
            page.locator(f"#s{i}").screenshot(path=str(f))
            files.append(str(f))
        browser.close()
    return files


if __name__ == "__main__":
    for f in render(sys.argv[1], sys.argv[2]):
        print(f)
