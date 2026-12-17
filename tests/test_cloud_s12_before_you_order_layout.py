"""K2: in "Before you order" the two controls of the DRC line are apart and inside the section, at 1366x768 and 1024x700, also with a long count."""
import pytest
from test_cloud_s10_three_numbers import frozen, _open_chip  # noqa: F401

JS = """() => { const sec = [...document.querySelectorAll('section.out-ready')].find(e => e.offsetParent), s = sec.getBoundingClientRect();
  return [...sec.querySelectorAll('li')].map(li => { const bs = [...li.querySelectorAll('button')].map(b => b.getBoundingClientRect());
    const over = bs.some((a, i) => bs.some((c, j) => j > i && a.left < c.right && c.left < a.right && a.top < c.bottom && c.top < a.bottom));
    const gap = bs.length > 1 ? (Math.abs(bs[0].top - bs[1].top) < 4 ? bs[1].left - bs[0].right : 99) : 99;
    return {n: bs.length, over, gap, inset: bs.length ? s.right - Math.max(...bs.map(b => b.right)) : 99, left: bs.length ? Math.min(...bs.map(b => b.left)) - s.left : 99}; }); }"""


@pytest.mark.parametrize("size", [(1366, 768), (1024, 700)])
@pytest.mark.parametrize("long", [False, True])
def test_controls_are_apart_and_inside_the_section(frozen, size, long):
    base, b, pdir = frozen
    pg = b.new_page(viewport={"width": size[0], "height": size[1]})
    pg.goto(f"{base}/?project=Final-E2E-4L")
    pg.click('[data-nav="outputs"]')
    pg.wait_for_selector("section.out-ready", state="attached")
    pg.wait_for_timeout(1500)
    sec = _open_chip(pg, "out:ready").locator("section.out-ready")       # the card is the panel of the "Before you order" chip (f8027498)
    assert sec.locator("[data-act=out-make-anyway]").count() == 1          # the frozen state has the reject count
    if long:
        sec.locator("[data-act=out-make-anyway]").evaluate("e => { e.textContent = 'Make anyway (123456 JLC-reject)'; }")
    rows = pg.evaluate(JS)
    assert any(r["n"] == 2 for r in rows)
    for r in rows:
        assert not r["over"] and r["gap"] >= 8, r                  # apart (side by side with a gap, or on two lines)
        assert r["inset"] >= 8 and r["left"] >= 0, r               # not at the edge, not outside it
    pg.close()
