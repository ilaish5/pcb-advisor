"""E2E 2026-12-08, lane I: R06 plane nets chosen from the Layout page (4 layer boards only). Offline."""
import pathlib
import re
import sys

from ui_source import UI

sys.path.insert(0, str(UI.parent / "scripts"))

from altium import bridge  # noqa: E402

PREV = (UI / "js" / "views" / "previews.js").read_text(encoding="utf-8")


def _setup(monkeypatch, log, assigned, layers=4):
    sheets = [("s", "s", {"parts": [{"pins": [{"net": n} for n in ("SIG1", "GND", "+3V3", "VBUS", "ADC_IN", "")]}]})]
    monkeypatch.setattr(bridge, "_sheets", lambda project: sheets)
    monkeypatch.setattr(bridge.project_mod, "plane_nets", lambda project: assigned)
    monkeypatch.setattr(bridge.project_mod, "layers", lambda project: layers)
    monkeypatch.setattr(bridge.store, "read_jsonl", lambda p: log)
    monkeypatch.setattr(bridge.store, "pdir", lambda project: pathlib.Path("x"))


def test_r06_choices_list_supply_and_ground_first(monkeypatch):
    _setup(monkeypatch, [], {})
    r = bridge.plane_choices("p")
    assert r["layers"] == 4 and r["assigned"] == {} and r["warnings"] == []
    assert set(r["nets"][:3]) == {"GND", "+3V3", "VBUS"} and r["nets"][3:] == ["ADC_IN", "SIG1"]


def test_r06_router_warning_shows_only_for_the_assignment_it_ran_with(monkeypatch):
    warn = ["plane choice mid1=NOPE: that net is not on the board not used"]
    log = [{"op": "route-pcb", "plane_assign": {"mid1": "NOPE"}, "plane_warnings": warn}]
    _setup(monkeypatch, log, {"mid1": "NOPE"})
    assert bridge.plane_choices("p")["warnings"] == warn
    _setup(monkeypatch, log, {"mid1": "GND"})                  # changed since: the old reason would be false
    assert bridge.plane_choices("p")["warnings"] == []


def test_r06_ui_control_only_for_4_layers_one_click_no_typing():
    m = re.search(r"function planesHTML\(\) \{(.*?)\n\}\n", PREV, re.S).group(1)
    assert "!== 4) return ''" in m and "<select" in m and "Automatic" in m
    assert "Mid-Layer 1" in m and "Mid-Layer 2" in m and "<input" not in m
    assert "/api/board/planes" in PREV and "plane-select" in PREV
    assert "planesHTML()" in re.search(r"function pcbHTML\(container\) \{.*?\n\}\n", PREV, re.S).group(0)
    assert "planesLoad();" in re.search(r"function afterPcb\(\) \{(.*?)\n  const wrap", PREV, re.S).group(1)


def test_r06_selects_never_guess_automatic_when_the_setting_is_unknown():
    html = re.search(r"function planesHTML\(\) \{(.*?)\n\}\n", PREV, re.S).group(1)
    assert "if (!p)" in html and "not loaded" in html and html.index("if (!p)") < html.index("<select")
    load = re.search(r"async function planesLoad\(\) \{(.*?)\n\}\n", PREV, re.S).group(1)
    assert "!r.error ? r : null" in load and "PROJECT" in load      # an error answer or another project's data is not kept


def test_r06_failed_save_puts_the_saved_choice_back():
    h = re.search(r"plane-select'\), async e => \{(.*?)\n\}\);", PREV, re.S).group(1)
    assert h.index("sel.value = ") < h.index("return;") and "pvPlanes.assigned" in h[:h.index("return;")]


def test_r06_endpoint_wired_get_and_post():
    s = (UI.parent / "scripts" / "serve.py").read_text(encoding="utf-8")
    assert "bridge.plane_choices(" in s and s.count('path == "/api/board/planes"') == 2
