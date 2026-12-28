"""W3: a needs-versus-provisions cross-check of the idea's requirements, run before Confirm and shown whenever the Idea is read.

"USB-C only ... no battery" and "the RTC keeps the time while the board is unplugged" cannot both hold. Each rule here reads two requirement
texts for a PHYSICAL fact (a capability that is excluded and one that needs it, a size that does not fit, a rating that does not cover a range,
a load that is more than a supply gives) and names both items. It matches meaning forms (numbers with units, "no X" next to "X"), never a fixed
list of sentences; a rule returns nothing when a number it needs is not in the text, so an unreadable pair is "not checked", never a conflict.

It only informs: a conflict is a note on the Idea page and a line in the Confirm answer. Confirm is never blocked (nothing here asks for a reason).
Items are named by their topic and position ("item 2 'Power'").
"""
import re

_NEG = r"(?:no|without|zero|never any|not any|excluding|free of|nothing)"
_NUM = r"(\d+(?:[.,]\d+)?)"
_GAP = r"(?:[^.;]|(?<=\d)\.(?=\d))"


def _t(item):
    return " ".join(f"{item.get('topic') or ''}. {item.get('text') or ''}".replace("−", "-").replace("–", "-").split()).casefold()


def _tx(item):
    return " ".join(str(item.get("text") or "").replace("−", "-").replace("–", "-").split()).casefold()


def _f(s):
    return float(str(s).replace(",", "."))


# ---------------------------------------------------------------- concept detectors
_BATTERY = re.compile(r"\b(?:batter(?:y|ies)|cell holder|coin[- ]?cell|cr\d{3,4}\b|\d{5}\s*(?:cell|li)|18650|li-?ion|li-?po|lipo|lifepo4|aaa?\b cell|aa (?:cell|batter)|supercap|backup cell)")
_NO_BATTERY = re.compile(rf"\b{_NEG}\s+(?:\w+\s+){{0,2}}?(?:batter(?:y|ies)|cells?|coin[- ]?cells?)\b|\bbatter(?:y|ies)[- ]?(?:less|free)\b|\bcell[- ]?less\b"
                         r"|\b(?:usb|usb-c|cable|mains|wall|adapter|vbus)[- ]?(?:c )?(?:powered )?only\b|\bpowered (?:only|solely|exclusively) (?:from|by|via|through) (?:the )?(?:usb|cable|mains|adapter|vbus|wall|external)"
                         r"|\bonly (?:bus|usb|mains|cable|wall|adapter)[- ]powered\b|\b(?:usb|cable|mains|wall|bus|adapter)[- ]power(?:ed)?[- ]only\b"
                         r"|\bbatter(?:y|ies)\b[^.;]{0,25}\b(?:not (?:allowed|permitted|used|fitted|wanted)|forbidden|prohibited|banned|disallowed|out of the question)\b"
                         r"|\b(?:power|supply|supplied|fed|powered)\b[^.;]{0,25}\b(?:solely|exclusively|only)\b[^.;]{0,15}\b(?:from|by|via|through|over)\b[^.;]{0,12}\b(?:usb|cable|mains|adapter|vbus|wall|external)")
_RTC = re.compile(r"\b(?:rtc|real[- ]time clock|time[- ]?keeping|wall[- ]?clock|calendar|timestamps?|date and time)\b")
_PERSIST = re.compile(r"\b(?:unplugged|power[- ]?(?:off|down|loss|cycle|fail\w*)|powered off|without power|no power|disconnected|switched off|off-?line|"
                      r"while (?:it is |the board is )?off|across (?:a )?(?:reset|reboot|restart|outage)|keeps? (?:the )?(?:correct )?time|holds? (?:the )?time|"
                      r"retain\w*|stay(?:s)? correct|survives?|remember\w*)\b")
_HOSTSET = re.compile(r"\b(?:set|sent|sync\w*|updated|provided|supplied|received|pushed|loaded|fed)\b.{0,40}\b(?:from|by|over|via|through|with|to)\b.{0,30}\b(?:pc|host|computer|phone|app|usb|ntp|gps|network|server|laptop)\b"
                      r"|\b(?:pc|host|computer|phone|app|laptop)\b.{0,30}\b(?:sets?|sends?|supplies|provides|pushes)\b|\bat every (?:connection|plug|boot|start)|each time (?:the board is )?plugged|every time (?:it is )?(?:plugged|connected)")
# the time ITSELF is set from outside: "the PC sets the RTC time", "clock is synced over USB". "Timestamps are sent to the PC" is not this.
_TIME_OBJ = r"(?:time|clock|rtc|date)"
_SETS_TIME = re.compile(rf"\b(?:sets?|setting|sync\w*|updat\w*|program\w*|writes?|loads?|provid\w*|suppl\w*)\b[^.;]{{0,25}}\b{_TIME_OBJ}\b"
                        rf"|\b{_TIME_OBJ}\b[^.;]{{0,25}}\b(?:is|are|gets?|being)?\s*(?:set|synced|synchroni[sz]ed|updated|provided|loaded|received)\b"
                        rf"|\b(?:pc|host|computer|phone|app|laptop)\b[^.;]{{0,30}}\b(?:sets?|sends?|syncs?|supplies|provides|pushes)\b[^.;]{{0,25}}\b{_TIME_OBJ}\b")
_RADIO = re.compile(r"\b(?:bluetooth|ble\b|bt\b|wi-?fi|wlan|802\.11|lora(?:wan)?|zigbee|thread\b|nfc|rfid|sub-?ghz|2\.4\s?ghz|cellular|lte\b|nb-?iot|gsm|gprs|esp32|esp8266|nrf5\d|"
                    r"radio|wireless|rf (?:module|transceiver|link|front)|transmitter|transceiver|antenna)")
_NO_RADIO = re.compile(rf"\b{_NEG}\s+(?:\w+\s+){{0,3}}?(?:radio|wireless|rf\b|transmitter|transceiver|bluetooth|wi-?fi|ble\b|cellular|antenna)|\b(?:radio|wireless)[- ]?(?:less|free)\b")
_CRYSTAL = re.compile(r"\b(?:crystals?|xtal|resonators?|hse\b|lse\b)")
_NO_CRYSTAL = re.compile(rf"\b{_NEG}\s+(?:\w+\s+){{0,2}}?(?:crystals?|xtals?|resonators?|external (?:clock|oscillator))|\bcrystal[- ]?(?:less|free)|\binternal (?:rc )?(?:oscillator|clock)s? only|\bonly (?:the |its )?internal (?:rc )?(?:oscillator|clock)|\brc oscillator only\b")
_USB_DEV = re.compile(r"\busb\b.{0,60}\b(?:full[- ]?speed|\bfs\b|device|otg|dfu|cdc|hid|msc)\b|\b(?:full[- ]?speed|otg)\b.{0,30}\busb\b|\busb\b.{0,30}\b48\s?mhz")
_USB_OK = re.compile(r"\bhsi48\b|\bcrs\b|clock recovery|crystal[- ]?less|internal 48|trimmed|\bno external (?:crystal|clock)|without (?:a )?crystal|\bsof\b.{0,20}trim")
_SEALED = re.compile(r"\b(?:sealed|ip6[5-9]|ip6[5-9]k?|ip68|waterproof|water[- ]?tight|hermetic|potted|no openings|nothing passes|fully enclosed|dust[- ]?tight)\b")
_USER_OPEN = re.compile(r"\b(?:buttons?|switch(?:es)?|connectors?|usb (?:port|connector|socket)|ports?|slot|microsd|sd card slot|knob|dial|reset|boot0)\b")
_USER_DURING = re.compile(r"\b(?:pressed by the user|user presses|presses? (?:the )?(?:push )?buttons?|during normal use|through the (?:case|enclosure|housing|lid|wall)|from outside|accessible (?:from|to)|user[- ]accessible|externally|"
                          r"in normal operation|front panel|by hand|touched|operator)\b")
_SERVICE = re.compile(r"\b(?:service|maintenance|only when|lid (?:is )?(?:opened|off|removed)|opened for|inside the (?:case|enclosure)|internal(?:ly)? only|factory|programming only|during assembly|test only|no user access)\b")


# ---------------------------------------------------------------- numbers
_BOARD_SIZE = re.compile(rf"(?:board|pcb|outline|size|dimensions?)[^.;]{{0,40}}?{_NUM}\s*(?:mm|millimet\w+|cm)?\s*(?:x|×|by)\s*{_NUM}\s*(mm|millimet\w+|cm)|"
                         rf"{_NUM}\s*(?:mm|cm)?\s*(?:x|×|by)\s*{_NUM}\s*(mm|millimet\w+|cm)[^.;]{{0,20}}?(?:board|pcb|outline)")
_DIMS = re.compile(rf"{_NUM}\s*(?:mm|cm)?\s*(?:x|×|by)\s*{_NUM}\s*(mm|millimet\w+|cm)")
_ONE_DIM = re.compile(rf"{_NUM}\s*(mm|millimet\w+|cm)\b")
_KNOWN_PART_MM = (("18650", (77.0, 21.0)), ("21700", (77.0, 24.0)), ("26650", (72.0, 28.0)), ("9v battery", (50.0, 27.0)), ("aa battery", (57.0, 15.0)),
                  ("aa cell", (57.0, 15.0)), ("aaa cell", (47.0, 11.0)), ("aaa battery", (47.0, 11.0)), ("lipo pack", (50.0, 30.0)))
_HOLDER = re.compile(r"\b(?:holder|cell|battery|pack|module|display|screen|connector|enclosure|antenna|header|socket|speaker|solenoid|relay|motor|heatsink|lcd|tft|oled)\b")
_AT_MOST = re.compile(r"\b(?:at most|max(?:imum)?|up to|no more than|within|fits? (?:in|on|within)|limited to|not (?:larger|bigger|more) than)\b")


def _board_size(text):
    m = _BOARD_SIZE.search(text)
    if not m:
        return None
    g = [x for x in m.groups() if x]
    a, b, u = _f(g[0]), _f(g[1]), g[2]
    k = 10.0 if u.startswith("cm") else 1.0
    return sorted([a * k, b * k])


def _part_dims(text):
    """The largest and smaller side in mm a part text states (explicit "(77 x 21 mm)" or a known cell size), else None."""
    m = _DIMS.search(text)
    if m:
        k = 10.0 if m.group(3).startswith("cm") else 1.0
        return sorted([_f(m.group(1)) * k, _f(m.group(2)) * k], reverse=True)
    for key, d in _KNOWN_PART_MM:
        if key in text and re.search(r"holder|cell|pack|batter", text):
            return sorted(d, reverse=True)
    return None


def _volts(text):
    return [_f(x) for x in re.findall(rf"{_NUM}\s*v(?:olts?)?\b(?!\w)", text)]


def _bytes(text, keys):
    out = []
    for m in re.finditer(rf"{_NUM}\s*(gb|gigabytes?|gib|mb|megabytes?|mib|kb|kilobytes?|kib|tb|terabytes?)\b", text):
        mult = {"t": 1e12, "g": 1e9, "m": 1e6, "k": 1e3}[m.group(2)[0]]
        out.append(_f(m.group(1)) * mult)
    for m in re.finditer(r"\b(a|one) (gigabyte|megabyte|kilobyte|terabyte)\b", text):
        out.append({"t": 1e12, "g": 1e9, "m": 1e6, "k": 1e3}[m.group(2)[0]])
    return out


def _temp_range(text):
    m = re.search(rf"(-?\+?{_NUM})\s*(?:°\s*)?c?\s*(?:to|\.\.+|-|and|through|…)\s*(\+?-?{_NUM})\s*(?:°\s*)?c\b", text) \
        or re.search(rf"(-?\+?{_NUM})\s*(?:°\s*)?c?\s*(?:to|\.\.+|-|and|through)\s*(\+?-?{_NUM})\s*(?:°\s*)?(?:deg|degrees)?\s*c?\b", text)
    if not m:
        return None
    try:
        lo, hi = _f(m.group(1).replace("+", "")), _f(m.group(3).replace("+", ""))
    except ValueError:
        return None
    return (min(lo, hi), max(lo, hi))


# ---------------------------------------------------------------- the rules: (need/other, provision/other) -> reason or None
def _pos_battery(t):
    """True when the text puts a battery or cell on the board: a mention that is not itself "no battery"."""
    t = _NO_BATTERY.sub(" ", t)
    t = re.sub(rf"\b{_NEG}\s+(?:\w+\s+){{0,2}}?(?:batter(?:y|ies)|cells?|coin[- ]?cells?)\b", " ", t)
    return bool(_BATTERY.search(t))


def _r_battery_vs_none(a, b, ia, ib):
    if _NO_BATTERY.search(a) and _pos_battery(b):
        return "one item excludes a battery, the other puts a battery or cell on the board"
    return None


def _r_rtc_no_battery(a, b, ia, ib):
    if _NO_BATTERY.search(a) and _RTC.search(b) and not _HOSTSET.search(b) and not _pos_battery(b) and not _NO_BATTERY.search(b):
        return ("the board has no battery, so a clock loses the time at every power-off; the other item does not say how the time is set again "
                "(for example by the PC after each plug-in)")
    return None


def _r_size(a, b, ia, ib):
    size = _board_size(a)
    if not size or not (re.search(r"\b(?:board|pcb|outline)\b", ia.get("topic", "").casefold()) or _AT_MOST.search(a) or _board_size(_tx(ia))):
        return None
    if _board_size(b) and not _HOLDER.search(b):
        return None
    part = _part_dims(b)
    if not part:
        mm = [_f(x) * (10.0 if u.startswith("cm") else 1.0) for x, u in _ONE_DIM.findall(b)]
        if mm and _HOLDER.search(b) and not re.search(r"\bpitch|thick|height|tall|diameter of the hole|drill|rated|\bmm (?:flash|spi)", b):
            part = [max(mm), max(mm)]
    if not part:
        return None
    if part[0] > size[1] + 1e-6 or part[1] > size[0] + 1e-6:        # part sides large-first, board sides small-first: it must fit one way round
        return f"the board is {size[0]:g} x {size[1]:g} mm, a part of {part[0]:g} x {part[1]:g} mm does not fit on it"
    return None


def _r_rail(a, b, ia, ib):
    m = re.search(rf"\b(?:single|only one|one|sole|just one)\b{_GAP}{{0,30}}\b(?:rail|supply|voltage)\b|\b(?:rail|supply|voltage)\b{_GAP}{{0,15}}\b(?:only|single)\b", a)
    if not m:
        return None
    vs = _volts(a)
    if not vs:
        return None
    v0 = vs[0]
    load = re.search(r"\b(?:solenoid|valve|motor|relay|fan|pump|heater|led strip|speaker|actuator|buzzer|servo|drives?|switches|powered by the board)\b", b)
    hv = [v for v in _volts(b) if v > v0 + 0.3]
    if load and hv and not re.search(r"\b(?:separate|external|its own|dedicated|second) (?:supply|rail|battery|power)\b", b):
        return f"the board has a single {v0:g} V rail, the other item needs {max(hv):g} V"
    if load and hv:
        return f"the board has a single {v0:g} V rail, the other item needs a {max(hv):g} V supply of its own"
    return None


def _r_radio(a, b, ia, ib):
    if _NO_RADIO.search(a) and _RADIO.search(b) and not _NO_RADIO.search(b):
        return "one item excludes any radio, the other sends data over a wireless link"
    return None


def _r_crystal_usb(a, b, ia, ib):
    if _NO_CRYSTAL.search(a) and _USB_DEV.search(b) and not _USB_OK.search(b) and not _NO_CRYSTAL.search(b):
        return "no crystal is allowed, but a USB device needs an accurate clock (a crystal, or an internal 48 MHz oscillator with clock recovery)"
    if _NO_CRYSTAL.search(a) and _CRYSTAL.search(b) and not _NO_CRYSTAL.search(b) and not re.search(r"\b(?:no|without|not)\b", b):
        return "one item excludes a crystal, the other puts a crystal on the board"
    return None


_COIN = re.compile(r"\b(?:cr\d{3,4}|coin[- ]?cell|button cell|lr44|single (?:aaa?|cell)|one (?:aaa?|cell)|a single cell)\b")
_NW = r"(?:\d+(?:[.,]\d+)?|a|one|two|three|six|twelve|several|many)"
_LIFE = re.compile(rf"\b(?:runs?|lasts?|life|battery life|operat\w+|autonomy)\b[^.;]{{0,40}}?\b{_NW}[- ]*(?:year|month|week|y\b|mo\b)|\b{_NW}[- ]*(?:years?|months?|weeks?)\b[^.;]{{0,30}}\b(?:battery|cell|cr\d|coin|life)")
_DRAIN = re.compile(r"\b(?:sd card|microsd|wi-?fi|gps|gnss|cellular|lte|nb-?iot|display|backlight|motor|always (?:on|powered|powered on|running)|continuous\w*|constantly|streaming|every second|every \d+ ?(?:ms|s)\b|radio (?:always|continuously))\b")
_DUTY = re.compile(r"\b(?:once an? (?:hour|day|minute)|every (?:hour|day|\d+ ?(?:minutes|hours))|powered off|power(?:s|ed)? down|switched off|off in between|only (?:for|when)|sleep\w*|duty[- ]cycl\w+|hourly|daily|rarely|occasionally|on demand)\b")


def _r_life(a, b, ia, ib):
    if _COIN.search(a) and _LIFE.search(a) and _DRAIN.search(b) and not _DUTY.search(b):
        return "a coin cell has to last for months, but the other item keeps a high-current load running all the time"
    return None


def _r_layers(a, b, ia, ib):
    one = re.search(r"\b(?:single[- ]?sided|one copper layer|only one (?:copper )?layer|1[- ]layer|single[- ]layer|one[- ]layer)\b", a)
    two = re.search(r"\b(?:2[- ]layer|two[- ]layer|double[- ]sided|two copper layers|2 copper layers)\b", a)
    if not (one or two):
        return None
    if re.search(r"\b(?:bga|wlcsp|lga|csp)\b", b) and (one or re.search(rf"\b0?\.[2-5]\d?\s*mm\b|fine[- ]pitch|\b0?\.[2-5]\b", b)):
        n = 1 if one else 2
        return f"the board is limited to {n} copper layer{'s' if n > 1 else ''}, the other item uses a BGA-style package that needs a fanout on more layers"
    return None


def _r_sealed(a, b, ia, ib):
    if _SEALED.search(a) and _USER_OPEN.search(b) and _USER_DURING.search(b) and not _SERVICE.search(b) and not _SEALED.search(b):
        return "one item seals the enclosure, the other has the user operate a control or connector from outside it"
    return None


def _r_storage(a, b, ia, ib):
    if not re.search(r"\b(?:stores?|holds?|logs?|records?|keeps?|retains?|capacity|saves?)\b", a):
        return None
    need = [x for x in _bytes(a, ()) if x >= 1e6]
    if not need or not re.search(r"\binternal\b|\bon[- ]?chip\b|\bmcu'?s?\b", b) or not re.search(r"\b(?:only|no external|nothing else|sole)\b", b):
        return None
    have = _bytes(b, ())
    if have and max(need) > max(have) * 1.0001:
        return f"the data needs {max(need) / 1e6:g} MB, the only storage named holds {max(have) / 1e6:g} MB"
    if not have and max(need) > 16e6 and not re.search(r"\b(?:sd|microsd|emmc|nand|nor|spi flash|usb stick|flash chip|qspi|psram)\b", b):
        return f"the data needs {max(need) / 1e6:g} MB, but only the MCU's own flash (a few MB at most) is named"
    return None


def _r_temp(a, b, ia, ib):
    need, rated = _temp_range(a), _temp_range(b)
    if not need or not rated or not re.search(r"\b(?:rated|rating|specified|spec\b|guaranteed|limited|only)\b", b):
        return None
    if re.search(r"\b(?:rated|rating|specified|guaranteed)\b", a) and not re.search(r"\b(?:operat\w+|work\w*|environment|outdoors?|ambient)\b", a):
        return None
    if rated[0] > need[0] or rated[1] < need[1]:
        return f"the board has to work from {need[0]:g} to {need[1]:g} C, a part is rated only {rated[0]:g} to {rated[1]:g} C"
    return None


RULES = (_r_battery_vs_none, _r_rtc_no_battery, _r_size, _r_rail, _r_radio, _r_crystal_usb, _r_life, _r_layers, _r_sealed, _r_storage, _r_temp)


def find(items):
    """[{a, b, a_index, b_index, why, rule}] over the requirement items ({topic, text}). Each pair is read in both orders; one rule's first hit
    per pair is reported. An item that is not text, or an empty one, is skipped."""
    rows = [(i, it) for i, it in enumerate(items or []) if isinstance(it, dict) and str(it.get("text") or "").strip()]
    out = []
    # U09: "how the time is set again" may be said by ANY item that talks about the clock (the row the student edits is not always the one the
    # conflict names): once one does, the clock/no-battery conflict is resolved for the whole idea.
    clock_set = any(_HOSTSET.search(_t(it)) and _SETS_TIME.search(_t(it)) for _, it in rows)
    for x in range(len(rows)):
        for y in range(x + 1, len(rows)):
            (i, ia), (j, ib) = rows[x], rows[y]
            ta, tb = _t(ia), _t(ib)
            for rule in RULES:
                if clock_set and rule is _r_rtc_no_battery:
                    continue
                why = None
                for first, second, fa, fb in ((ta, tb, ia, ib), (tb, ta, ib, ia)):
                    try:
                        why = rule(first, second, fa, fb)
                    except (ValueError, IndexError, TypeError):
                        why = None
                    if why:
                        break
                if why:
                    out.append({"a": ia.get("topic"), "b": ib.get("topic"), "a_index": i, "b_index": j, "why": why, "rule": rule.__name__[3:]})
                    break
    return out


def message(c):
    """One readable line: it names both items and says what cannot both hold."""
    return (f"Possible conflict between item {c['a_index'] + 1} \"{c['a']}\" and item {c['b_index'] + 1} \"{c['b']}\": {c['why']}. "
            "Change one of them, or keep both if you know how they fit together.")


def for_idea(idea):
    """The conflicts of the idea's agreed items (status confirmed or proposed alike: a proposal is read before it is accepted)."""
    out = []
    for c in find((idea or {}).get("agreed") or []):
        out.append({**c, "message": message(c)})
    return out
