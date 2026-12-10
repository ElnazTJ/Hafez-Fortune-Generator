#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hafez Fortune Generator - fills the Yalda A5 template with a Hafez poem and its interpretation.

The poem (justified, hemistich by hemistich) and the interpretation are typeset in Persian
Nastaliq inside the empty frame of the template. The font size is chosen automatically for
every fortune so the text fits the frame exactly.

Install (once):
    pip install -r requirements.txt
    playwright install chromium   # optional: if the download is blocked, Chrome/Edge installed on
                                  # your system is used automatically

Usage:
    python make_fal.py                    # best 100 fortunes (long poems trimmed) -> out/fal_yalda.pdf
    python make_fal.py --font gulzar      # other fonts: mehr (default) | gulzar | noto
    python make_fal.py --max-beyts 0      # full poems, no trimming
    python make_fal.py --count 150        # a different number of fortunes
    python make_fal.py --all              # all 480 fortunes
    python make_fal.py --ids 1 7 25       # specific fortunes
    python make_fal.py --random 20        # 20 random fortunes
    python make_fal.py --split            # one PDF per fortune
    python make_fal.py --png              # also export PNG previews (combined PDF only)

Files required next to this script:
    fal_yalda_A5.pdf   (template)
    ghazal.json        (poems and interpretations)
    Mehr.ttf / Gulzar-Regular.ttf / NotoNastaliqUrdu.ttf   (Nastaliq fonts)
"""
import argparse
import html
import json
import random
import re
import sys
import tempfile
from pathlib import Path

import io

import pikepdf
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent

# ───────────────────────────── Settings (edit here) ─────────────────────────────
TEMPLATE = HERE / "fal_yalda_A5.pdf"
DATA = HERE / "ghazal.json"
# Available Nastaliq fonts (switch with --font). Each font has its own size caps and line heights.
FONT_PROFILES = {
    #            file                   poem: max  lh    interpretation: max  lh
    "gulzar": ("Gulzar-Regular.ttf",     10.5, 2.1,      10.5, 1.9),
    "mehr":   ("Mehr.ttf",               15.5, 1.72,     14.5, 1.68),
    "noto":   ("NotoNastaliqUrdu.ttf",   10.5, 2.3,      10.5, 1.9),
}
DEFAULT_FONT = "mehr"
FONT = HERE / FONT_PROFILES[DEFAULT_FONT][0]
OUT_DIR = HERE / "out"

PAGE_W, PAGE_H = 420.0, 594.96  # A5 size in points (same as the template)

# Text areas (points, measured from the top-left corner of the page).
# They are computed from the inner frame of the template plus the padding values below.
INNER_BOX = dict(x0=53.5, x1=366.2, y0=138.4, y1=417.4)  # inner frame of the template
DIVIDER_Y = 284.6                                         # center divider line (with the diamond)
PAD_X = 9.5       # فاصله افقی از لبه کادر (عرض متن را روی ~294pt تنظیم می‌کند)
PAD_TOP = 11.5    # فاصله از لبه بالای کادر
PAD_BOTTOM = 11.5 # فاصله از لبه پایین کادر
PAD_DIVIDER = 8.5 # فاصله از خط جداکننده لوزی‌دار وسط

POEM_BOX = dict(x=INNER_BOX["x0"] + PAD_X, y=INNER_BOX["y0"] + PAD_TOP,
                w=INNER_BOX["x1"] - INNER_BOX["x0"] - 2 * PAD_X,
                h=DIVIDER_Y - PAD_DIVIDER - (INNER_BOX["y0"] + PAD_TOP))
TAFSIR_BOX = dict(x=POEM_BOX["x"], y=DIVIDER_Y + PAD_DIVIDER, w=POEM_BOX["w"],
                  h=INNER_BOX["y1"] - PAD_BOTTOM - (DIVIDER_Y + PAD_DIVIDER))

# Max/min font size (pt) and line height
POEM_MAX, POEM_MIN, POEM_LH = 15.5, 8.5, 1.72
TAFSIR_MAX, TAFSIR_MIN, TAFSIR_LH = 14.5, 8.5, 1.68
INNER_PAD_EM = 0.2   # پدینگ عمودی متناسب با نسخه وب
HEMISTICH_GAP = 11   # فاصله بین دو مصراع (pt)
WARN_MIN_PT = 7.0   # fortunes whose poem font falls below this are listed in the report
MAX_BEYTS = 6       # max number of verses per fortune (None = no limit)
KEEP_MAQTA = True   # for longer poems: first (MAX_BEYTS-1) verses + the last verse (the Maqta, which contains "Hafez")
COUNT = 100         # how many fortunes to build (the best-fitting ones); use --all for everything
JUSTIFY_MIN = 0.0   # 0 = justify every hemistich (e.g. 0.72 = very short hemistichs stay centered)
TAFSIR_LAST_LINE = "center"  # last line of the interpretation: center | start (right-aligned) | justify

POEM_COLOR = "#000000"    # black
TAFSIR_COLOR = "#000000"  # black
FONT_WEIGHT = 400         # 400-700 (only affects variable-weight fonts)
# ───────────────────────────────────────────────────────────────────────────────

# Arabic -> Persian letter normalization
_CHAR_MAP = str.maketrans({
    "ي": "ی", "ى": "ی", "ك": "ک", "ە": "ه", "ہ": "ه",
})
# "می " / "نمی " followed by a verb -> use a zero-width non-joiner (half-space)
_MI_RE = re.compile(r"(?<![\u0600-\u06FF])(ن?می) (?=[\u0600-\u06FF])")


def normalize(text: str) -> str:
    """Unify Arabic/Persian letters and fix the half-space after \"mi\"."""
    text = text.translate(_CHAR_MAP)
    text = _MI_RE.sub("\\1\u200c", text)
    return re.sub(r"[ \u00a0]{2,}", " ", text).strip()


def trim_lines(lines):
    """Trim long ghazals to the important verses: the opening verses + the final verse (Maqta)."""
    if not MAX_BEYTS or len(lines) <= MAX_BEYTS:
        return lines
    last = lines[-1]
    if KEEP_MAQTA and "حافظ" in last:
        return lines[:MAX_BEYTS - 1] + [last]
    return lines[:MAX_BEYTS]


def poem_html(poem: str) -> str:
    rows = []
    lines = [l.strip() for l in normalize(poem).split("\n") if l.strip()]
    for line in trim_lines(lines):
        parts = [p.strip() for p in line.split("\t") if p.strip()]
        cells = "".join(f'<span class="m"><span class="t">{html.escape(p)}</span></span>' for p in parts[:2])
        rows.append(f'<div class="beyt{" single" if len(parts) < 2 else ""}">{cells}</div>')
    return "".join(rows)


def build_html(fals) -> str:
    pages = []
    for i, f in fals:
        pages.append(f"""
<section class="page" data-id="{i}">
  <div class="box poem" style="left:{POEM_BOX['x']}pt;top:{POEM_BOX['y']}pt;width:{POEM_BOX['w']}pt;height:{POEM_BOX['h']}pt">
    <div class="inner" data-max="{POEM_MAX}" data-min="{POEM_MIN}" data-lh="{POEM_LH}">{poem_html(f['poem'])}</div>
  </div>
  <div class="box tafsir" style="left:{TAFSIR_BOX['x']}pt;top:{TAFSIR_BOX['y']}pt;width:{TAFSIR_BOX['w']}pt;height:{TAFSIR_BOX['h']}pt">
    <div class="inner" data-max="{TAFSIR_MAX}" data-min="{TAFSIR_MIN}" data-lh="{TAFSIR_LH}">{html.escape(normalize(f['explanation']))}</div>
  </div>
</section>""")

    return f"""<!doctype html>
<html lang="fa" dir="rtl"><head><meta charset="utf-8">
<style>
@font-face {{
  font-family: "Nastaliq";
  src: url("{FONT.as_uri()}");
  font-weight: 400 700;
}}
@page {{ size: {PAGE_W}pt {PAGE_H}pt; margin: 0; }}
html, body {{ margin:0; padding:0; background: transparent; }}
.page {{ position:relative; width:{PAGE_W}pt; height:{PAGE_H - 1}pt; overflow:hidden;
         page-break-after: always; break-after: page; }}
.box {{ position:absolute; display:flex; align-items:center; justify-content:center; overflow:visible; }}
.inner {{ width:100%; padding:{INNER_PAD_EM}em 0; box-sizing:border-box; font-family:"Nastaliq"; font-weight:{FONT_WEIGHT};
          font-feature-settings: "kern","liga","calt","curs","mark","mkmk"; }}
.poem .inner {{ color:{POEM_COLOR}; }}
.tafsir .inner {{ color:{TAFSIR_COLOR}; text-align:justify; text-align-last:{TAFSIR_LAST_LINE}; }}
.beyt {{ display:grid; grid-template-columns: 1fr 1fr; column-gap:{HEMISTICH_GAP}pt; direction:rtl; }}
.beyt.single {{ grid-template-columns: 1fr; }}
.m {{ white-space:nowrap; text-align:center; }}
.m.j {{ text-align:justify; text-align-last:justify; }}
</style></head><body>
{''.join(pages)}
<script>
// Finds the largest font size that fits inside each box (binary search)
function fits(inner, box) {{
  if (inner.scrollHeight > box.clientHeight + 0.5) return false;
  for (const m of inner.querySelectorAll('.m'))
    if (m.scrollWidth > m.clientWidth + 0.5) return false;
  return inner.scrollWidth <= box.clientWidth + 0.5;
}}
window.fitAll = function() {{
  const report = [];
  for (const page of document.querySelectorAll('.page')) {{
    const sizes = [];
    for (const box of page.querySelectorAll('.box')) {{
      const inner = box.querySelector('.inner');
      const max = +inner.dataset.max, min = +inner.dataset.min, lh = +inner.dataset.lh;
      inner.style.lineHeight = lh;
      let lo = min, hi = max, best = min;
      for (let k = 0; k < 14; k++) {{
        const mid = (lo + hi) / 2;
        inner.style.fontSize = mid + 'pt';
        if (fits(inner, box)) {{ best = mid; lo = mid; }} else {{ hi = mid; }}
      }}
      inner.style.fontSize = best + 'pt';
      const ok = fits(inner, box);
      sizes.push([best, ok]);
    }}
    for (const m of page.querySelectorAll('.poem .m')) {{
      const t = m.querySelector('.t');
      const single = m.parentElement.classList.contains('single');
      if (!single && t.getBoundingClientRect().width / m.clientWidth >= {JUSTIFY_MIN}) m.classList.add('j');
    }}
    report.push({{id: page.dataset.id, poem: sizes[0], tafsir: sizes[1]}});
  }}
  return report;
}};
</script>
</body></html>"""


def launch_browser(p):
    """Try Playwright's own Chromium first; if it is not installed (e.g. the download is blocked),
    fall back to Google Chrome or Microsoft Edge installed on the system."""
    args = ["--allow-file-access-from-files"]
    errors = []
    for channel in (None, "chrome", "msedge"):
        try:
            if channel:
                return p.chromium.launch(channel=channel, args=args)
            return p.chromium.launch(args=args)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{channel or 'chromium'}: {str(e).splitlines()[0]}")
    sys.exit("No browser found. Install Google Chrome or Microsoft Edge, or run "
             "`playwright install chromium`.\n" + "\n".join(errors))


def render_overlay(fals):
    """Lay out the texts in Chromium and return a transparent PDF (text only) plus a fit report."""
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "fal.html"
        html_path.write_text(build_html(fals), encoding="utf-8")
        pdf_path = Path(tmp) / "overlay.pdf"
        with sync_playwright() as p:
            browser = launch_browser(p)
            page = browser.new_page()
            page.goto(html_path.as_uri())
            page.evaluate("document.fonts.ready")
            page.wait_for_timeout(300)
            report = page.evaluate("window.fitAll()")
            page.pdf(path=str(pdf_path), width=f"{PAGE_W/72}in", height=f"{PAGE_H/72}in",
                     print_background=False, prefer_css_page_size=True)
            browser.close()
        return pdf_path.read_bytes(), report


def build_pdfs(overlay_bytes, items, pick, out_dir, split):
    """Place the selected text pages on top of the template (the template is stored only once)."""
    tpl = pikepdf.open(str(TEMPLATE))
    tpl_page = pikepdf.Page(tpl.pages[0])
    overlay = pikepdf.open(io.BytesIO(overlay_bytes))

    def add(pdf, n):
        pdf.pages.append(overlay.pages[n])
        pikepdf.Page(pdf.pages[-1]).add_underlay(tpl_page)  # template goes under the text

    save_opts = dict(compress_streams=True,
                     object_stream_mode=pikepdf.ObjectStreamMode.generate)
    out_dir.mkdir(parents=True, exist_ok=True)
    if split:
        for n in pick:
            pdf = pikepdf.Pdf.new()
            add(pdf, n)
            pdf.save(str(out_dir / f"fal_{items[n][0]:03d}.pdf"), **save_opts)
        print(f"Saved {len(pick)} files in {out_dir}/")
        return None
    pdf = pikepdf.Pdf.new()
    for n in pick:
        add(pdf, n)
    out = out_dir / "fal_yalda.pdf"
    pdf.save(str(out), **save_opts)
    print(f"Saved: {out}")
    return out

def build_4up_pdf(single_pdf_path: Path, out_dir: Path) -> Path:
    """Combine every 4 A5 pages into a 2x2 grid on an A3 sheet (2*PAGE_W x 2*PAGE_H)."""
    src = pikepdf.open(str(single_pdf_path))
    out_pdf = pikepdf.Pdf.new()
    W2, H2 = PAGE_W * 2, PAGE_H * 2
    # مختصات ۴ خانه (بالا-راست، بالا-چپ، پایین-راست، پایین-چپ)
    slots = [
        (PAGE_W, PAGE_H, W2, H2),
        (0,      PAGE_H, PAGE_W, H2),
        (PAGE_W, 0,      W2, PAGE_H),
        (0,      0,      PAGE_W, PAGE_H),
    ]
    for i in range(0, len(src.pages), 4):
        sheet = out_pdf.add_blank_page(page_size=(W2, H2))
        for idx, page in enumerate(src.pages[i:i + 4]):
            form_xobj = out_pdf.copy_foreign(page.as_form_xobject())
            sheet.add_overlay(form_xobj, pikepdf.Rectangle(*slots[idx]))

    out_4up = out_dir / "fal_yalda_4up.pdf"
    out_pdf.save(
        str(out_4up),
        compress_streams=True,
        object_stream_mode=pikepdf.ObjectStreamMode.generate,
    )
    print(f"Saved 4-up grid: {out_4up}")
    return out_4up

def main():
    global MAX_BEYTS, COUNT, FONT, POEM_MAX, POEM_LH, TAFSIR_MAX, TAFSIR_LH
    ap = argparse.ArgumentParser(description="Hafez Fortune Generator for the Yalda template")
    ap.add_argument("--ids", type=int, nargs="+", help="specific fortune numbers (1-based)")
    ap.add_argument("--random", type=int, metavar="N", help="pick N random fortunes")
    ap.add_argument("--count", type=int, metavar="N", help=f"number of fortunes (default {COUNT}; the best-fitting ones are chosen)")
    ap.add_argument("--all", action="store_true", help="all fortunes")
    ap.add_argument("--max-beyts", type=int, metavar="N", help=f"max verses per fortune (default {MAX_BEYTS}; 0 = full poem)")
    ap.add_argument("--font", choices=FONT_PROFILES, default=DEFAULT_FONT, help="Nastaliq font: mehr | gulzar | noto")
    ap.add_argument("--split", action="store_true", help="save each fortune as a separate PDF")
    ap.add_argument("--png", action="store_true", help="also export PNG previews (combined PDF only)")
    ap.add_argument("--4up", dest="four_up", action="store_true", help="also export a 2x2 grid PDF (4 fortunes per page)")
    ap.add_argument("--out", type=Path, default=OUT_DIR, help="output directory")
    args = ap.parse_args()
    fname, POEM_MAX, POEM_LH, TAFSIR_MAX, TAFSIR_LH = FONT_PROFILES[args.font]
    FONT = HERE / fname
    if args.max_beyts is not None:
        MAX_BEYTS = args.max_beyts or None
    if args.count:
        COUNT = args.count

    for f in (TEMPLATE, DATA, FONT):
        if not f.exists():
            sys.exit(f"File not found: {f}")

    data = json.loads(DATA.read_text(encoding="utf-8"))
    all_items = list(enumerate(data, start=1))
    if args.ids:
        items = [all_items[i - 1] for i in args.ids]
    elif args.random:
        items = random.sample(all_items, min(args.random, len(all_items)))
    else:
        items = all_items

    print(f"Laying out {len(items)} fortunes ...")
    overlay, report = render_overlay(items)

    pick = list(range(len(items)))
    if not (args.ids or args.random or args.all) and COUNT and COUNT < len(items):
        # best fortunes = those whose poem fits with the largest font; original numbering order is kept
        ok = [n for n in pick if report[n]["poem"][1] and report[n]["tafsir"][1]]
        ok.sort(key=lambda n: (-round(report[n]["poem"][0], 1), n))
        pick = sorted(ok[:COUNT])
        print(f"Selected the best {len(pick)} of {len(items)} fortunes.")

    out = build_pdfs(overlay, items, pick, args.out, args.split)
    if args.four_up and out:
        build_4up_pdf(out, args.out)
    ids = [items[n][0] for n in pick]
    (args.out / "selected_ids.txt").write_text(" ".join(map(str, ids)), encoding="utf-8")

    if args.png and out:
        import pypdfium2 as pdfium  # pip install pypdfium2
        pdf = pdfium.PdfDocument(str(out))
        for k, i in enumerate(ids):
            pdf[k].render(scale=3).to_pil().save(args.out / f"fal_{i:03d}.png")

    # Report (selected fortunes only)
    rep = [report[n] for n in pick]
    not_fit = [r for r in rep if not (r["poem"][1] and r["tafsir"][1])]
    small = [r for r in rep if r not in not_fit and r["poem"][0] < WARN_MIN_PT]
    sp = [r["poem"][0] for r in rep]
    st = [r["tafsir"][0] for r in rep]
    print(f"Poem font size:           min={min(sp):.1f}  max={max(sp):.1f} pt")
    print(f"Interpretation font size: min={min(st):.1f}  max={max(st):.1f} pt")
    if not_fit:
        print(f"\nERROR: {len(not_fit)} fortunes do not fit (text gets clipped): " + " ".join(r["id"] for r in not_fit))
        print("   Fix: use a smaller --max-beyts, or lower POEM_MIN")
    if small:
        print(f"\nWARNING: {len(small)} fortunes have a poem font below {WARN_MIN_PT:g}pt: " + " ".join(r["id"] for r in small))
    if not not_fit and not small:
        print("\nOK: all fortunes fit with a good font size.")
    print(f"Selected fortune numbers saved to {args.out / 'selected_ids.txt'}")


if __name__ == "__main__":
    main()
