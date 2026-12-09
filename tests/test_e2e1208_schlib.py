import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
from checks import coverage


def test_t08_strap_tied_on_other_sheet():
    s1 = {"id": "a", "parts": [{"ref": "U1", "mpn": "STM32F411CEU6", "pins": [{"num": "44", "name": "BOOT0", "net": "BOOT0"}]}]}
    s2 = {"id": "b", "parts": [{"ref": "R5", "pins": [{"num": "1", "name": "1", "net": "BOOT0"}, {"num": "2", "name": "2", "net": "GND"}]}]}
    assert not [f for f in coverage.strap_findings([s1, s2]) if "BOOT0" in f["message"]]
    alone = coverage.strap_findings([s1])
    assert alone and alone[0]["sheet"] == "a"


def test_t09_limits_reflect_capability():
    import limits
    l11 = limits.BY_ID["L11"]["says"]
    assert "no compile or erc step" not in l11.lower() and "ERC" in l11
    assert "paste" in limits.BY_ID["L06"]["says"] and "65" in limits.BY_ID["L06"]["says"]
    assert "split" in limits.BY_ID["L10"]["says"]


def test_t10_new_datasheet_clears_unreadable(empty):
    import store
    cur = {"key": "J2", "mpn": "A", "datasheet": "old.pdf"}
    ch, lib = store._rebind_datasheet(empty, cur, {"datasheet": "new.pdf"})
    assert lib == {"datasheet_unreadable": False}
    ch, lib = store._rebind_datasheet(empty, cur, {"datasheet": "old.pdf"})
    assert lib is None


def test_t10_unreadable_never_beside_text_extracted(empty):
    import store
    d = store.pdir(empty) / "sources"
    d.mkdir(parents=True, exist_ok=True)
    (d / "ok.md").write_text("pin 1 VCC", encoding="utf-8")
    assert store._ds_unreadable(empty, {"datasheet": "ok.md"}, {"datasheet_unreadable": True}) is False
    assert store._ds_unreadable(empty, {"datasheet": "gone.pdf"}, {"datasheet_unreadable": True}) is True
    assert store._ds_unreadable(empty, {"datasheet": "ok.md"}, {}) is False


def _pad(pl, x, y):
    return f"PAD|1|{x * pl.MM}|{y * pl.MM}|0|Top Layer|1|0|0|0|0|{0.5 * pl.MM}|{0.5 * pl.MM}|0|"


def _fab(pl, y0, y1):
    return [f"TRACK|{a * pl.MM}|{b * pl.MM}|{c * pl.MM}|{d * pl.MM}|10|{pl.FAB}"
            for a, b, c, d in ((-4, y0, 4, y0), (4, y0, 4, y1), (4, y1, -4, y1), (-4, y1, -4, y0))]


def test_l01_body_turned_180_is_a_finding():
    import partlib_land as pl
    lines = [_pad(pl, -1, 2.4), _pad(pl, 1, 2.4)] + _fab(pl, -5.0, 2.2)      # outline lies behind the pads' y
    turned = pl.orientation_findings("FP", lines, (-4, -2.2, 4, 5.0))          # body centre (+1.4) = outline centre (-1.4) mirrored through the origin
    assert turned and turned[0]["code"] == "body_rotated_180" and "180" in turned[0]["text"]
    ok = pl.orientation_findings("FP", lines, (-4, -5.0, 4, 2.2))             # same as the outline: no finding
    assert ok == []
    assert pl.orientation_findings("FP", lines, None) == []


def test_l02_nameless_symbol_types_not_all_input():
    import partlib
    pins = [{"num": str(i), "name": str(i), "type": "Input"} for i in range(1, 7)]
    nets = [{"num": "2", "net": "GND"}, {"num": "5", "net": "VBUS"}, {"num": "1", "net": "USB_DP"}]
    issues = partlib._fix_pins(pins, "U", nets)
    types = {p["num"]: p["type"] for p in pins}
    assert types["2"] == "Power" and types["5"] == "Power" and types["1"] == "Passive" and types["3"] == "Passive"
    assert issues and "pin types not verified" in issues[0]
    named = [{"num": "1", "name": "IN", "type": "Input"}, {"num": "2", "name": "GND", "type": "Input"}]
    assert partlib._fix_pins(named, "U", []) == [] and [p["type"] for p in named] == ["Input", "Power"]


def test_l03_unreadable_datasheet_has_a_choose_file_button():
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[1] / "ui/js/views/inspector.js").read_text(encoding="utf-8")
    ds = src[src.index("function inspDatasheetHTML"):src.index("function inspPartHTML")]
    assert "act: 'datasheet-file'" in ds
    rules = (pathlib.Path(__file__).resolve().parents[1] / "runtime/AGENTS.md").read_text(encoding="utf-8")
    assert "never tell the student to put a file in a folder" in rules


def test_l04_preview_shows_paste_reduction():
    import pathlib
    import model_preview as mp
    import partlib_land as pl
    root = pathlib.Path(__file__).resolve().parents[1]
    pad = lambda n, x, y, w, h: f"PAD|{n}|{x * pl.MM}|{y * pl.MM}|0|Top Layer|1|0|0|0|0|{w * pl.MM}|{h * pl.MM}|0|"
    lines = [pad("1", 0, 0, 3, 3), f"PASTE|{pl.paste_expansion(3 * pl.MM, 3 * pl.MM)}"]
    d = mp.footprint_from_lines("FP", lines, "build spec")
    assert abs(d["pads"][0]["paste_pct"] - 65) <= 2
    got = mp.paste_pads(d)
    assert len(got) == 1 and got[0]["num"] == "1" and abs(got[0]["pct"] - 65) <= 2
    js = (root / "ui/js/views/modelpreview.js").read_text(encoding="utf-8")
    assert "paste_pads" in js
    assert "fp-paste-red" in js
    assert "p.pct" in js


def test_u14_named_parts_missing_from_a_card_are_a_shortfall():
    import role_refs
    assert role_refs.shortfall("RESET (SW1) and BOOT0 (SW2)", "", ["SW1"], []) == (2, 1)
    assert role_refs.shortfall("VDD x4 (C7-C10) and VDDA (C17)", "", ["C7"], []) == (5, 1)
    assert role_refs.shortfall("RESET (SW1)", "", ["SW1"], []) is None
    assert role_refs.shortfall("RESET (SW1) and BOOT0 (SW2)", "", ["SW1"], [("boot", ["SW2"])]) is None


def test_u14_flagged_cards_are_not_preticked():
    import pathlib
    js = (pathlib.Path(__file__).resolve().parents[1] / "ui/js/chat.js").read_text(encoding="utf-8")
    body = js[js.index("function propTicked"):js.index("function propTicked") + 600]
    assert "return false" in body and "propIsUnverified" not in body and "Approve all" in js


def test_l02_sheet_pin_names_are_used():
    import partlib
    pins = [{"num": "1", "name": "1", "type": "Input"}, {"num": "2", "name": "2", "type": "Input"}]
    sheet = [{"num": "1", "name": "I/O1", "net": "USB_DP"}, {"num": "2", "name": "GND", "net": "N$5"}]
    partlib._fix_pins(pins, "U", sheet)
    assert [p["name"] for p in pins] == ["I/O1", "GND"] and [p["type"] for p in pins] == ["Passive", "Power"]


def test_t09_l10_text_uses_the_real_sheet_limit():
    import limits
    from altium import bridge
    assert bridge.MAX_AUTO_SHEETS == limits.MAX_AUTO_SHEETS
    assert f"up to {limits.MAX_AUTO_SHEETS} sheets" in limits.BY_ID["L10"]["says"]


def test_l03_choose_file_always_on_the_datasheet_row():
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[1] / "ui/js/views/inspector.js").read_text(encoding="utf-8")
    ds = src[src.index("function inspDatasheetHTML"):src.index("function inspPartHTML")]
    assert "ds_unreadable" not in ds and ds.count("datasheet-file") >= 2


def test_l02_names_from_sheet_stay_visible():
    import partlib
    pins = [{"num": "1", "name": "1", "type": "Input"}, {"num": "2", "name": "2", "type": "Input"}, {"num": "3", "name": "3", "type": "Input"}]
    assert partlib._names_from_sheet(pins, "U") is True
    assert partlib._names_from_sheet([{"num": "1", "name": "IN"}], "U") is False
    import pathlib
    src = (pathlib.Path(__file__).resolve().parents[1] / "scripts/partlib.py").read_text(encoding="utf-8")
    assert "not sheet_named and e.get(\"symbol_from\")" in src
