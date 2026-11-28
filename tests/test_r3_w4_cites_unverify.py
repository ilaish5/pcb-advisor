"""R3 / W4: an agent item carries a re-checkable cite (file, page, quote); a part change unverifies the items its cite does not support, and only those."""
import json

import pytest

import idea_cites
import store


def _src(project, name, pages):
    d = store.pdir(project) / "sources"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.txt").write_text("\f".join(pages), encoding="utf-8")


def _idea(project, items):
    (store.pdir(project) / "idea.json").write_text(json.dumps({"goal": "x", "agreed": items, "blocks": [], "links": [], "confirmed": True}), encoding="utf-8")


def _item(topic, text, cites=None, by="agent", status="confirmed", **kw):
    it = {"topic": topic, "text": text, "by": by, "status": status, "assumed": False, "ts": 1, **kw}
    if cites:
        it["cites"] = cites
    return it


def _mcu_line(project, mpn, ref="U2"):
    store.propose_bom(project, ref, {"mpn": mpn, "value": mpn, "refs": [ref], "role": "MCU"}, new=True)
    store.decide(project, store.proposals(project)[-1]["id"], "approved")


def _swap(project, ref, new):
    rec = store.propose_bom(project, ref, {"mpn": new})
    store.decide(project, rec["id"], "approved")


@pytest.mark.parametrize("old,new,keyword", [("STM32L476RGT6", "STM32F411CEU6", "BOOT0"), ("ESP32-S3-WROOM-1", "ESP32-C3-MINI-1", "GPIO0"),
                                              ("RP2040", "RP2350A", "BOOTSEL"), ("ATSAMD21G18A", "ATSAMD51J19A", "bootloader"), ("nRF52840", "nRF5340", "SWD")])
def test_a_part_change_unverifies_the_items_its_cite_does_not_support_and_keeps_the_twin(empty, old, new, keyword):
    _src(empty, f"{old}-AN", ["cover", f"{old} system bootloader: use {keyword} high at reset to enter DFU", "end"])
    _src(empty, "W25Q128-DS", ["flash", "W25Q128 page program time 0.7 ms typical"])
    _src(empty, f"{new}-DS", ["front", f"{new} boot configuration: {keyword} selects the boot source"])
    _mcu_line(empty, old)
    _idea(empty, [
        _item("DFU", f"USB DFU via {keyword} on the {old}", [{"file": f"{old}-AN", "page": 2, "quote": f"use {keyword} high at reset"}]),
        _item("Flash", "SPI flash W25Q128 for logs", [{"file": "W25Q128-DS", "page": 2, "quote": "page program time 0.7 ms"}]),
        _item("Own", f"The {old} runs from 3.3 V", by="student"),
        _item("Boot ok", f"{keyword} boot source of the {old}", [{"file": f"{new}-DS", "page": 2, "quote": f"{keyword} selects the boot source"}])])
    _swap(empty, "U2", new)
    st = {i["topic"]: i for i in store.load_idea_working(empty)["agreed"]}
    assert st["DFU"]["status"] == "unverified" and old in st["DFU"]["unverified_reason"] and new in st["DFU"]["unverified_reason"]
    assert st["Flash"]["status"] == "confirmed"                       # the untouched twin
    assert st["Own"]["status"] == "confirmed"                         # the student's own words are not the agent's claim
    assert st["Boot ok"]["status"] == "confirmed"                     # its cite already names the new part


def test_an_item_with_no_cite_at_all_is_unverified_when_it_rests_on_the_part(empty):
    _src(empty, "AN2606", ["a", "b"])
    _mcu_line(empty, "STM32L476RGT6")
    _idea(empty, [_item("USB DFU", "USB DFU via BOOT0 of the STM32L476RGT6"), _item("LED", "One status LED")])
    _swap(empty, "U2", "STM32F411CEU6")
    st = {i["topic"]: i for i in store.load_idea_working(empty)["agreed"]}
    assert st["USB DFU"]["status"] == "unverified" and "no cite" in st["USB DFU"]["unverified_reason"] and st["LED"]["status"] == "confirmed"


def test_an_item_the_student_accepted_is_still_the_agents_claim(empty):
    _mcu_line(empty, "STM32L476RGT6")
    _idea(empty, [_item("DFU", "USB DFU via BOOT0 of the STM32L476RGT6", status="proposed")])
    store.confirm_idea_item(empty, index=0)
    it = store.load_idea_working(empty)["agreed"][0]
    assert it["by"] == "student" and it["agent_origin"] is True
    _swap(empty, "U2", "STM32F411CEU6")
    it = store.load_idea_working(empty)["agreed"][0]
    assert it["status"] == "unverified"
    store.confirm_idea_item(empty, index=0)                            # the one click: still true
    assert store.load_idea_working(empty)["agreed"][0]["status"] == "confirmed"


def test_a_cite_is_kept_only_when_the_quote_is_on_that_page(empty):
    _src(empty, "DS1", ["page one text", "page two has the pin table VBAT 1.65 V"])
    ok = [{"file": "DS1", "page": 2, "quote": "pin   table VBAT 1.65 V"}]
    kept, problems = idea_cites.validate(empty, ok)
    assert kept == [{"file": "DS1", "page": 2, "quote": "pin   table VBAT 1.65 V"}] and not problems
    for bad, why in [({"file": "DS1", "page": 1, "quote": "pin table VBAT"}, "not on that page"), ({"file": "DS1", "page": 3, "quote": "x"}, "not a page"),
                     ({"file": "NOPE", "page": 1, "quote": "x"}, "not in Sources"), ({"file": "DS1", "page": "2", "quote": "pin table"}, "not a page"),
                     ({"file": "DS1", "page": 2, "quote": ""}, "not on that page")]:
        kept, problems = idea_cites.validate(empty, [bad])
        assert kept == [] and why in problems[0]


def test_propose_idea_stores_valid_cites_and_says_why_it_dropped_a_bad_one(empty):
    _src(empty, "DS1", ["one", "two: VBAT 1.65 V"])
    idea = store.propose_idea(empty, "Battery", "VBAT from 1.65 V", cites=[{"file": "DS1", "page": 2, "quote": "VBAT 1.65 V"}, {"file": "DS1", "page": 1, "quote": "VBAT"}])
    it = next(i for i in idea["agreed"] if i["topic"] == "Battery")
    assert it["cites"] == [{"file": "DS1", "page": 2, "quote": "VBAT 1.65 V"}] and "not on that page" in it["cite_problems"][0]
    again = store.propose_idea(empty, "Battery", "VBAT from 1.65 V (min)", cites=[{"file": "DS1", "page": 2, "quote": "VBAT 1.65 V"}], replace=True)
    assert "cite_problems" not in next(i for i in again["agreed"] if i["topic"] == "Battery")


def test_the_same_mpn_or_a_new_line_unverifies_nothing(empty):
    _mcu_line(empty, "STM32L476RGT6")
    _idea(empty, [_item("DFU", "USB DFU via BOOT0 of the STM32L476RGT6")])
    assert idea_cites.part_changed(empty, "STM32L476RGT6", "stm32l476rgt6") == []
    assert store.load_idea_working(empty)["agreed"][0]["status"] == "confirmed"
    _mcu_line(empty, "STM32G431CBU6", ref="U9")                          # a new line is not a change of a part
    assert store.load_idea_working(empty)["agreed"][0]["status"] == "confirmed"
