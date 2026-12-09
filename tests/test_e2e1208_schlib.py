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
