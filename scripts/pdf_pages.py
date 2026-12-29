"""Datasheet pages as text and pictures, in a process of its own.

A datasheet comes from the network and is opened by native code (pdfium) that is not thread safe: a broken file, or two threads at once,
can end the process. scripts/datasheet_reader.py runs this file for every job, so the server never opens the PDF itself.

stdin: {"pdf", "job", ...}   stdout: {"result": ...} or {"error": words}
  texts                      [text of each page]
  pages    out, numbers      [file]   a readable picture of each page
  overview out               [file]   small pictures of all pages, twelve on a sheet, with their numbers
  crops    wants             [file]   each [page, [x0, y0, x1, y1], file]: that box (0..1000 of the page) cut out, marked in red
"""
import json
import pathlib
import sys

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
    return {"result": [f for n, box, f in ask["wants"] if crop(doc, n, box, f)]}


if __name__ == "__main__":
    import oscompat
    oscompat.utf8_stdio()
    try:
        answer = main(json.loads(sys.stdin.buffer.read().decode("utf-8")))
    except ImportError:
        answer = {"error": "the page reader (pypdfium2) is not installed: run the installer again"}
    print(json.dumps(answer))
