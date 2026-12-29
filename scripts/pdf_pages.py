"""Datasheet pages as text and pictures, in a process of its own.

A datasheet comes from the network and is opened by native code (pdfium) that is not thread safe: a broken file, or two threads at once,
can end the process. scripts/datasheet_reader.py runs this file for every job, so the server never opens the PDF itself.

stdin: {"pdf", "job", ...}   stdout: {"result": ...} or {"error": words}
  texts                      [text of each page]
  pages    out, numbers      [file]   a readable picture of each page
  overview out               [file]   small pictures of all pages, twelve on a sheet, with their numbers
  boxes    wants             [[[x0, y0, x1, y1], ..]]   each [page, quote]: every place where the quoted words stand
  crops    wants             [file]   each [page, [x0, y0, x1, y1], file]: that box (0..1000 of the page) cut out, marked in red
"""
import json
import pathlib
import sys
import unicodedata

PAGE_PX = 1500                 # the long side of a page picture
THUMB_PX = 420


def page_texts(doc):
    out = []
    for i in range(len(doc)):
        try:
            out.append(doc[i].get_textpage().get_text_range() or "")
        except Exception:           # noqa: BLE001 - one page without readable text is a page to look at, not a failure
            out.append("")
    return out


def draw_page(doc, number, path, px=PAGE_PX):
    page = doc[number - 1]
    w, h = page.get_size()
    page.render(scale=px / max(w, h)).to_pil().convert("RGB").save(path)
    return path


def draw_overview(doc, out_dir, per=12):
    """Small pictures of every page, twelve on a sheet with their numbers: what the engine picks pages from in a scan."""
    from PIL import Image, ImageDraw
    files, n = [], len(doc)
    for start in range(0, n, per):
        sheet = Image.new("RGB", (4 * (THUMB_PX + 10), 3 * (THUMB_PX + 34)), "white")
        for k, i in enumerate(range(start, min(n, start + per))):
            w, h = doc[i].get_size()
            im = doc[i].render(scale=THUMB_PX / max(w, h)).to_pil().convert("RGB")
            x, y = (k % 4) * (THUMB_PX + 10), (k // 4) * (THUMB_PX + 34)
            sheet.paste(im, (x, y + 24))
            ImageDraw.Draw(sheet).text((x + 4, y + 4), f"PAGE {i + 1}", fill="red", font_size=18)
        f = pathlib.Path(out_dir) / f"overview-{start // per + 1}.png"
        sheet.save(f)
        files.append(f)
    return files


def crop(doc, number, box, path, px=2200):
    """Cut the box (0..1000 of the page's width and height) out of the page, with some air around it. None when the box is no box."""
    from PIL import ImageDraw
    try:
        x0, y0, x1, y1 = (min(1000.0, max(0.0, float(v))) for v in box)
    except (TypeError, ValueError):
        return None
    if x1 - x0 < 4 or y1 - y0 < 3:
        return None
    page = doc[number - 1]
    w, h = page.get_size()
    im = page.render(scale=px / max(w, h)).to_pil().convert("RGB")
    ax, ay = max(30, (420 - (x1 - x0)) / 2), max(22, (120 - (y1 - y0)) / 2)          # a thin row is shown with its neighbours
    big = [max(0, x0 - ax), max(0, y0 - ay), min(1000, x1 + ax), min(1000, y1 + ay)]
    sx, sy = im.width / 1000, im.height / 1000
    ImageDraw.Draw(im).rectangle([x0 * sx - 5, y0 * sy - 4, x1 * sx + 5, y1 * sy + 4], outline=(214, 40, 40), width=4)
    im = im.crop((int(big[0] * sx), int(big[1] * sy), int(big[2] * sx), int(big[3] * sy)))
    if im.width > 1100:
        im = im.resize((1100, max(1, round(im.height * 1100 / im.width))))
    im.save(path)
    return path


def _plain(text):
    """Letters and digits in lower case; a raised 2 is a 2, as the text of a PDF has it."""
    return [c for c in unicodedata.normalize("NFKC", str(text)).lower() if c.isalnum()]


def _words(page):
    """(the page's letters and digits in lower case, the character index of each) for finding a quote whatever the spaces and line breaks."""
    tp = page.get_textpage()
    n = tp.count_chars()
    text = tp.get_text_range(0, n) if n else ""
    if len(text) != n:                # the text and the character list of pdfium differ: no place can be trusted
        return tp, "", []
    pairs = [(low, i) for i, c in enumerate(text) for low in _plain(c)]
    return tp, "".join(c for c, _ in pairs), [i for _, i in pairs]


def find_boxes(doc, wants):
    """The places each quote stands at (0..1000 of the page); none when it is not there, is too short to be sure of, or the page is turned."""
    pages, out = {}, []
    for number, quote in wants:
        page = doc[number - 1]
        if number not in pages:
            pages[number] = _words(page) if not page.get_rotation() else (None, "", [])
        tp, text, at = pages[number]
        want = "".join(_plain(quote))
        sure = len(want) >= 8 or (len(want) >= 6 and text.count(want) == 1)
        spots, start = [], text.find(want) if sure else -1
        left, bottom, right, top = page.get_cropbox()
        while start >= 0 and len(spots) < 60:
            rects = [tp.get_charbox(i) for i in at[start:start + len(want)]]
            x0, y0, x1, y1 = min(r[0] for r in rects), max(r[3] for r in rects), max(r[2] for r in rects), min(r[1] for r in rects)
            spots.append([round(v, 1) for v in ((x0 - left) / (right - left) * 1000, (top - y0) / (top - bottom) * 1000,
                                                (x1 - left) / (right - left) * 1000, (top - y1) / (top - bottom) * 1000)])
            start = text.find(want, start + 1)
        out.append(spots)
    return out


def main(ask):
    import pypdfium2
    try:
        doc = pypdfium2.PdfDocument(ask["pdf"])
    except Exception as exc:        # noqa: BLE001 - pypdfium2 raises its own type for a broken or locked file
        return {"error": f"{pathlib.Path(ask['pdf']).name} could not be opened: {exc}"}
    job = ask["job"]
    if job == "texts":
        return {"result": page_texts(doc)}
    if job == "pages":
        return {"result": [str(draw_page(doc, n, pathlib.Path(ask["out"]) / f"page-{n:03d}.png")) for n in ask["numbers"]]}
    if job == "overview":
        return {"result": [str(f) for f in draw_overview(doc, ask["out"])]}
    if job == "boxes":
        return {"result": find_boxes(doc, ask["wants"])}
    return {"result": [f for n, box, f in ask["wants"] if crop(doc, n, box, f)]}


if __name__ == "__main__":
    import oscompat
    oscompat.utf8_stdio()
    try:
        answer = main(json.loads(sys.stdin.buffer.read().decode("utf-8")))
    except ImportError:
        answer = {"error": "the page reader (pypdfium2) is not installed: run the installer again"}
    print(json.dumps(answer))
