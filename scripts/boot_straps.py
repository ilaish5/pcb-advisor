"""W6: every boot/strap pin an MCU's boot table lists must be assigned or tied at a level, in the pin plan and in the netlist.

27/11: the pin table left PB2 (BOOT1) neither assigned nor tied while the STM32F411 datasheet's boot table needs BOOT1 = 0 for the DFU boot.
A strap that nothing sets is read as whatever the pin floats to, so the board boots differently from run to run.

The table below is the boot/strap list of each family (the family name the part number starts with, the strap pins by name and by the name the
datasheet gives them, and the level the default boot needs). It is DATA, one row per family: a family that is not in it is covered by the
generic rule (any pin whose name has a BOOT token must be tied) and is otherwise "not read", never passed. A strap is TIED when its net is a
supply or ground, or has a resistor to one, or a switch/jumper-less driver (another IC or a transistor); a net that only reaches a header, a
test point or nothing is NOT tied.

Only informs: the finding names the part, the pin (both names) and the level, and the student marks it intended in one click (design findings).
"""
import re

# (family regex on the part number, family label, source, boot mode, [(pin names that mean it, level, label)])
FAMILIES = (
    (r"STM32F[1-4]\d\d", "STM32F1/F2/F3/F4", "ST datasheet boot-mode table (BOOT0 and BOOT1 = PB2)", "boot from main flash (BOOT0 = 0; the DFU boot also needs BOOT1 = 0)",
     [(("BOOT0",), "0", "BOOT0"), (("PB2", "BOOT1"), "0", "PB2 (BOOT1)")]),
    (r"STM32G0\d\d", "STM32G0", "ST datasheet boot-mode table (BOOT0 pin, nBOOT_SEL option bit)", "boot from main flash (BOOT0 = 0)",
     [(("BOOT0", "PA14", "PF3"), "0", "BOOT0")]),
    (r"STM32[LHUW]\d\w?\d", "STM32 L/H/U/W", "ST datasheet boot-mode table (BOOT0 pin)", "boot from main flash (BOOT0 = 0)",
     [(("BOOT0", "PH3", "NBOOT0"), "0", "BOOT0")]),
    (r"ESP32-?(?:D0|WROOM|WROVER|SOLO|PICO|MINI|WROOM-32)\w*|ESP32$", "ESP32", "ESP32 datasheet, strapping pins table",
     "SPI boot from 3.3 V flash",
     [(("IO0", "GPIO0"), "1", "IO0 (GPIO0)"), (("IO2", "GPIO2"), "0", "IO2 (GPIO2)"), (("IO12", "GPIO12", "MTDI"), "0", "IO12 (MTDI)"),
      (("IO15", "GPIO15", "MTDO"), "1", "IO15 (MTDO)")]),
    (r"ESP32-?S3\w*", "ESP32-S3", "ESP32-S3 datasheet, strapping pins table", "SPI boot",
     [(("IO0", "GPIO0"), "1", "IO0 (GPIO0)"), (("IO3", "GPIO3"), "0", "IO3 (GPIO3)"), (("IO45", "GPIO45"), "0", "IO45 (GPIO45)"),
      (("IO46", "GPIO46"), "0", "IO46 (GPIO46)")]),
    (r"ESP32-?C3\w*", "ESP32-C3", "ESP32-C3 datasheet, strapping pins table", "SPI boot",
     [(("IO2", "GPIO2"), "1", "IO2 (GPIO2)"), (("IO8", "GPIO8"), "1", "IO8 (GPIO8)"), (("IO9", "GPIO9"), "1", "IO9 (GPIO9)")]),
)
_FAMILIES = tuple((re.compile(rx, re.I), *rest) for rx, *rest in FAMILIES)
_GND = re.compile(r"^(?:[ADP]?GND\w*|VSS\w*|GROUND|0V)$", re.I)
_RAIL = re.compile(r"^\+|VCC|VDD|VIN|VBAT|VBUS|\d+V\d*|^V\+", re.I)
_NC = re.compile(r"^(?:NC|N/C|NO[_-]?CONNECT|\*|)$", re.I)
_PASSIVE_NO_LEVEL = ("J", "P", "TP", "H", "X", "JP", "CN", "MH", "FID", "K")     # a header, a test point, a hole: it sets no level on its own
_GENERIC_BOOT = re.compile(r"(?<![A-Z0-9])N?BOOT\d?(?![A-Z0-9])", re.I)


def _pref(ref):
    return re.match(r"[A-Za-z]*", str(ref)).group(0).upper()


def _tokens(name):
    return {t for t in re.split(r"[^A-Za-z0-9]+", str(name or "").upper()) if t}


def _is_gnd(net):
    return bool(_GND.match(str(net or "").strip()))


def _is_rail(net):
    n = str(net or "").strip()
    return bool(n) and not _is_gnd(n) and bool(_RAIL.search(n)) and not n.startswith(("-", "~"))


def family_of(mpn):
    """The table row for a part number (value or MPN), or None."""
    s = str(mpn or "").strip()
    for rx, label, source, mode, straps in _FAMILIES:
        if rx.match(s):
            return {"family": label, "source": source, "mode": mode, "straps": straps}
    return None


_GPIO_PIN = re.compile(r"^(?:GPIO\d+|IO\d+|P[A-K]\d+|P\d+\.\d+|PIO\d+|GP\d+)", re.I)
_MCU_MPN = re.compile(r"^(?:RP2|ESP|STM|SAM|AT(?:MEGA|TINY|XMEGA)|PIC\d|NRF|MSP|CH32|GD32|LPC|MK\d|EFM|XMC|PY32|W7|TMS|ADUC)", re.I)


def unchecked(parts):
    """[(ref, name)] of the microcontrollers (an IC with GPIO-style pins, or an MCU part number) whose family is NOT in the boot table: their boot and
    strap pins were not looked at, and the review says so (never "checked")."""
    out = []
    for p in parts or []:
        if not isinstance(p, dict) or not p.get("ref") or _pref(p["ref"]) not in ("U", "IC", "M", "MCU", "MOD"):
            continue
        name = str(p.get("mpn") or p.get("value") or "")
        if family_of(p.get("mpn")) or family_of(p.get("value")):
            continue
        gpio = sum(1 for q in p.get("pins") or [] if _GPIO_PIN.match(str(q.get("name") or "").strip()))
        if gpio >= 2 or _MCU_MPN.match(name.strip()):
            out.append((p["ref"], name or "unnamed part"))
    return out


def _tied(net, ref, pnum, nets, by_ref):
    """True when something sets the level of this net: it is a rail or ground, has a resistor or a switch to one, or another IC / transistor drives it."""
    if _is_gnd(net) or _is_rail(net):
        return True
    for r, n, _nm in nets.get(net, []):
        if r == ref and n == pnum:
            continue
        pref = _pref(r)
        if pref in _PASSIVE_NO_LEVEL:
            continue
        p = by_ref.get(r) or {}
        if pref in ("R", "FB", "L", "RN", "SW", "S", "SK", "D") and len(p.get("pins") or []) <= 4:
            others = [str(q.get("net") or "").strip() for q in p.get("pins") or [] if str(q.get("net") or "").strip() != net]
            if any(_is_gnd(o) or _is_rail(o) for o in others):
                return True
            continue
        if pref in ("C",):
            continue
        if pref in ("U", "Q", "IC", "M") or p.get("kind") in ("ic", "transistor", "mosfet", "bjt"):
            return True                                # driven by another device
    return False


def findings(parts):
    """[{ref, pin, name, level, family, mode, source, text, key}]: a strap pin of an MCU in the table that nothing ties, and (generic rule) any other
    pin of an IC whose name carries a BOOT token that nothing ties. `parts`: [{ref, kind?, value?, mpn?, pins: [{num|number, name, net}]}]."""
    nets, by_ref = {}, {}
    for p in parts or []:
        if not isinstance(p, dict) or not p.get("ref"):
            continue
        by_ref[p["ref"]] = p
        for q in p.get("pins") or []:
            net = str(q.get("net") or "").strip()
            if net and not _NC.match(net):
                nets.setdefault(net, []).append((p["ref"], str(q.get("num", q.get("number", ""))), str(q.get("name") or "")))
    out = []
    for ref, p in sorted(by_ref.items()):
        if _pref(ref) in ("R", "C", "L", "D", "J", "P", "TP", "Y", "X", "FB", "SW", "Q") or p.get("dnp") or p.get("nobuy"):
            continue
        fam = family_of(p.get("mpn")) or family_of(p.get("value"))
        seen = set()
        for q in p.get("pins") or []:
            name, num, net = str(q.get("name") or ""), str(q.get("num", q.get("number", ""))), str(q.get("net") or "").strip()
            toks = _tokens(name)
            hit = None
            if fam:
                hit = next(((names, level, label) for names, level, label in fam["straps"] if toks & set(names)), None)
            generic = None if hit else (_GENERIC_BOOT.search(name) and not re.search(r"\bBOOTSEL\b", name, re.I))
            if not hit and not generic:
                continue
            if _tied(net, ref, num, nets, by_ref):
                continue
            label = hit[2] if hit else name
            if label in seen:
                continue
            seen.add(label)
            level = hit[1] if hit else None
            if fam and hit:
                text = (f"boot/strap pin {label} (pin {num}) is not tied at a level: the {fam['family']} boot table lists it for {fam['mode']}, "
                        f"and it needs {level}. Tie it with a resistor to {'ground' if level == '0' else 'the supply'}, or to the part that drives it "
                        f"(source: {fam['source']})")
            else:
                text = (f"boot/strap pin {label} (pin {num}) is not tied at a level: nothing sets it, so it floats to whatever it reads at reset. "
                        "Tie it with a resistor to ground or the supply, or to the part that drives it")
            out.append({"ref": ref, "pin": num, "name": label, "level": level, "family": (fam or {}).get("family"), "mode": (fam or {}).get("mode"),
                        "source": (fam or {}).get("source"), "text": text, "key": f"strap_untied:{ref}:{label}"})
    return out
