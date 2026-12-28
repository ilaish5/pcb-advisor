"""R3 / W4 round 2: the dependency of an agent item on a part is wider than its MPN (series stem, short name, ref, role word, the source-less claim about what
only the part decides), whole tokens only, and "unverified" is in the SAVED idea, so Revert draft cannot bring "confirmed" back."""
import json

import pytest

import idea_cites
import store


def _idea(p, items):
    (store.pdir(p) / "idea.json").write_text(json.dumps({"goal": "x", "agreed": items, "blocks": [], "links": [], "confirmed": True}), encoding="utf-8")


def _it(topic, text, cites=None, by="agent"):
    d = {"topic": topic, "text": text, "by": by, "status": "confirmed", "assumed": False, "ts": 1}
    if cites:
        d["cites"] = cites
    return d


def _src(p, name, pages):
    d = store.pdir(p) / "sources"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.txt").write_text("\f".join(pages), encoding="utf-8")


CASES = [
    ("27/11 item, no MPN", "STM32L476RGT6", "STM32F411CEU6", "MCU", _it("Flashing and debug", "2x5 SWD header for the ST-Link (main); USB DFU via BOOT0 as backup")),
    ("series short name", "STM32L476RGT6", "STM32F411CEU6", "MCU", _it("DFU", "STM32L4 system bootloader: USB DFU via BOOT0")),
    ("abbrev L476", "STM32L476RGT6", "STM32F411CEU6", "MCU", _it("USB clock", "The L476 HSI48 with CRS clocks USB, no crystal")),
    ("ref named U1", "STM32L476RGT6", "STM32F411CEU6", "MCU", _it("DFU", "U1 enters DFU via BOOT0")),
    ("cite names the series x", "STM32L476RGT6", "STM32F411CEU6", "MCU",
     _it("DFU", "USB DFU via BOOT0", [{"file": "AN2606", "page": 1, "quote": "STM32L47xxx/L48xxx devices bootloader"}])),
    ("328P then 328PB is another part", "ATMEGA328P", "ATMEGA328PB", "MCU",
     _it("UART", "Bootloader on USART0 of the ATMEGA328P", [{"file": "AN2606", "page": 1, "quote": "ATmega328P USART0"}])),
    ("328PB then 328P is another part", "ATMEGA328PB", "ATMEGA328P", "MCU",
     _it("UART", "Bootloader on USART0 of the ATMEGA328PB", [{"file": "AN2606", "page": 1, "quote": "ATmega328PB USART0"}])),
    ("LDO swap", "AMS1117-3.3", "LDL1117S33R", "3.3 V LDO", _it("Regulator", "AMS1117-3.3 dropout 1.1 V at 800 mA, fine from 5 V")),
    ("role word only", "RP2040", "RP2350A", "MCU", _it("Brain", "The MCU runs the sampling loop at 1 kHz")),
]


@pytest.mark.parametrize("label,old,new,role,item", CASES, ids=[c[0] for c in CASES])
def test_the_item_that_rests_on_the_old_part_is_unverified_in_the_saved_idea(empty, label, old, new, role, item):
    _src(empty, "AN2606", ["STM32L47xxx/L48xxx devices bootloader ATmega328P USART0 ATmega328PB USART0"])
    store.propose_bom(empty, "U1", {"mpn": old, "value": old, "refs": ["U1"], "role": role}, new=True)
    store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    _idea(empty, [item, _it("LED", "One green status LED")])
    rec = store.propose_bom(empty, "U1", {"mpn": new})
    store.decide(empty, rec["id"], "approved")
    saved = {i["topic"]: i for i in store.load_idea(empty)["agreed"]}                  # what the later stages read
    assert saved["LED"]["status"] == "confirmed"
    assert saved[item["topic"]]["status"] == "unverified", (label, saved[item["topic"]])
    assert old in saved[item["topic"]]["unverified_reason"]


def test_revert_draft_cannot_bring_confirmed_back(empty):
    store.propose_bom(empty, "U1", {"mpn": "STM32L476RGT6", "value": "x", "refs": ["U1"], "role": "MCU"}, new=True)
    store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    _idea(empty, [_it("DFU", "U1 enters DFU via BOOT0")])
    store.save_idea_draft(empty, dict(store.load_idea(empty), goal="a draft edit"))          # a draft exists when the part is swapped
    rec = store.propose_bom(empty, "U1", {"mpn": "STM32F411CEU6"})
    store.decide(empty, rec["id"], "approved")
    assert store.load_idea(empty)["agreed"][0]["status"] == "unverified"
    assert store.load_idea_working(empty)["agreed"][0]["status"] == "unverified"
    store.revert_idea_draft(empty)
    assert store.load_idea_working(empty)["agreed"][0]["status"] == "unverified"
    assert store.idea_versions(empty)[-1]["by"] == "system"                                 # the history says who


@pytest.mark.parametrize("text,mpn,expect", [("ATmega328PB board", "ATMEGA328P", False), ("ATmega328P board", "ATMEGA328PB", False),
                                              ("ATmega328P board", "ATMEGA328P", True), ("part STM32F411CEU6.pdf", "STM32F411CEU6", True),
                                              ("ESP32-S3-WROOM-1 module", "ESP32-S3-WROOM-1", True), ("AMS1117-3.3 regulator", "AMS1117-3.3", True)])
def test_a_part_is_named_by_whole_token_only(text, mpn, expect):
    assert idea_cites.mentions(text, mpn) is expect


@pytest.mark.parametrize("text,old,expect", [("The L476 HSI48 clocks USB", "STM32L476RGT6", True), ("STM32L4 bootloader", "STM32L476RGT6", True),
                                              ("STM32L47xxx bootloader", "STM32L476RGT6", True), ("ESP32-S3 GPIO0 strap", "ESP32-S3-WROOM-1", True),
                                              ("One green status LED", "STM32L476RGT6", False), ("an F411 clock", "STM32L476RGT6", False)])
def test_a_series_stem_names_the_part(text, old, expect):
    assert idea_cites.names_series(text, old) is expect


def test_a_source_less_claim_is_marked_no_source_and_still_true_is_one_click(empty):
    store.propose_bom(empty, "U1", {"mpn": "STM32L476RGT6", "value": "x", "refs": ["U1"], "role": "MCU"}, new=True)
    store.decide(empty, store.proposals(empty)[-1]["id"], "approved")
    _idea(empty, [_it("Flashing and debug", "SWD header; USB DFU via BOOT0 as backup")])
    rec = store.propose_bom(empty, "U1", {"mpn": "STM32F411CEU6"})
    store.decide(empty, rec["id"], "approved")
    it = store.load_idea(empty)["agreed"][0]
    assert it["status"] == "unverified" and "no source" in it["unverified_reason"]
    store.confirm_idea_item(empty, index=0)                                                 # Still true: one click
    assert store.load_idea_working(empty)["agreed"][0]["status"] == "confirmed"
