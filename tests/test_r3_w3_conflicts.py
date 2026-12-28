"""R3 / W3: requirements that cannot both hold are listed, naming both items, before and after Confirm; consistent twins are not."""
import pytest

import idea_conflicts as C
import model
import store

FILLERS = [{"topic": "Temperature", "text": "BME280 on I2C measures temperature"},
           {"topic": "Assembly", "text": "Assembled by JLC (PCBA)"},
           {"topic": "Connectors", "text": "2x5 1.27 mm SWD header"}]

# the 27/11 idea-versions n=3 items (Power and RTC clock exactly as the run wrote them)
V3 = [{"topic": "Power", "text": "USB-C only, 5 V VBUS, no battery"},
      {"topic": "Clock", "text": "25 MHz HSE crystal (PLL makes the 48 MHz USB clock)"},
      {"topic": "RTC clock", "text": "32.768 kHz LSE crystal for the RTC"},
      {"topic": "Storage", "text": "microSD push-push slot on SPI, FAT file system (assumed)"}]
FINAL_RTC = "32.768 kHz LSE crystal for the RTC; no coin cell, VBAT tied to 3V3, PC sets the time over USB after every plug"

# (need, provision, twin provision): none of these wordings is in the frozen corpus
FRESH = [
    ("Power", "Battery-free: powered from the USB port only", "Clock", "Keeps the clock running when unplugged using a CR1220", "Clock", "The host PC sets the clock after each connection"),
    ("Board", "Board must be 30 x 20 mm", "Display", "Fits a 2.8 inch TFT display module 65 x 50 mm", "Display", "Fits a 0.91 inch OLED module 19 x 19 mm"),
    ("Supply", "One 5 V supply only", "Relay", "Switches a 24 V relay coil from the board", "Relay", "Switches a 5 V reed relay coil from the board"),
    ("Wireless", "No wireless connectivity", "Upload", "Streams the data over Wi-Fi to the cloud", "Upload", "Streams the data over the USB cable to the PC"),
    ("Clocking", "No external crystal, internal RC only", "Host link", "USB device (CDC) on an STM32G0", "Host link", "USB device (CDC) on an STM32G0 using HSI48 with clock recovery"),
    ("Environment", "Works from -20 to 60 C outdoors", "Backup", "LiPo cell rated 0 to 45 C", "Backup", "LiPo cell rated -30 to 70 C"),
    ("Layers", "2-layer board only", "MCU", "Controller in a 0.4 mm pitch BGA", "MCU", "Controller in a 0.8 mm pitch LQFP"),
    ("Enclosure", "IP68 housing", "UI", "Two push buttons the user presses during normal use", "UI", "Two push buttons used only for service with the lid off"),
    ("Logs", "Keeps 4 GB of logs on the board", "Memory", "Logs are stored in on-chip flash only, 1 MB", "Memory", "Logs are stored on an eMMC chip"),
    ("Battery life", "Must run 6 months on one CR2450", "Link", "Wi-Fi stays connected continuously", "Link", "Wi-Fi is switched on once a day for the upload"),
]


def _topics(found):
    return [{c["a"], c["b"]} for c in found]


@pytest.mark.parametrize("nt,nx,pt,px,tt,tx", FRESH, ids=[r[0] for r in FRESH])
def test_fresh_pair_is_flagged_and_its_twin_is_not(nt, nx, pt, px, tt, tx):
    for order in (False, True):
        items = [{"topic": nt, "text": nx}, {"topic": pt, "text": px}] + FILLERS
        twin = [{"topic": nt, "text": nx}, {"topic": tt, "text": tx}] + FILLERS
        if order:
            items, twin = items[::-1], twin[::-1]
        assert {nt, pt} in _topics(C.find(items)), (nx, px)
        assert C.find(twin) == [], (nx, tx)


def test_the_27_11_failure_is_named_with_both_items_and_the_fix_clears_it():
    found = C.for_idea({"agreed": V3})
    assert len(found) == 1 and {found[0]["a"], found[0]["b"]} == {"Power", "RTC clock"}
    assert "Power" in found[0]["message"] and "RTC clock" in found[0]["message"] and "conflict" in found[0]["message"].lower()
    fixed = [dict(i, text=FINAL_RTC) if i["topic"] == "RTC clock" else i for i in V3]
    assert C.for_idea({"agreed": fixed}) == []


def test_unreadable_numbers_are_not_a_conflict():
    # no size, no voltage, no temperature: the rule has nothing to compare, so it says nothing
    items = [{"topic": "Board", "text": "A small board"}, {"topic": "Battery", "text": "A holder for a big cell"},
             {"topic": "Supply", "text": "Single rail"}, {"topic": "Load", "text": "Drives a motor"}]
    assert C.find(items) == []


def test_state_carries_the_conflicts_and_confirm_is_not_blocked(empty):
    for it in V3:
        store.propose_idea(empty, it["topic"], it["text"], by="student")
    st = model.build(empty)
    c = st["idea_conflicts"]["items"]
    assert len(c) == 1 and {c[0]["a"], c[0]["b"]} == {"Power", "RTC clock"}
    store.confirm_idea(empty)                                # informs only: Confirm still works
    assert store.load_idea(empty).get("confirmed") is True
    assert model.build(empty)["idea_conflicts"]["items"] == c
