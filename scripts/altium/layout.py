"""PCB placement for the agent's `altium.place_pcb` action (pure Python: no Altium here, so it can be tested).

Same pattern as draw.py: plan here, keep the Pascal side to dumb object creation, verify from the saved file.
Units are mm, rotation is degrees counter-clockwise like Altium, y grows upwards.

  board_size(idea)                  (width, height) mm from idea["board"] or from the requirements text, else None
  footprint_box(fp)                 courtyard box of a PcbLib footprint (pads + margin), relative to its origin
  plan_outline(size)                the outline to create when the PcbDoc has none
  plan_placement(...)               {"places": [{ref, footprint, x, y, rot}], "warnings", "errors"}
  plan_commands(...)                the script lines for the bridge (PCBBEGIN, OUTLINE, PLACEFP, PADNET, PCBSAVE)
  unrouted(doc)                     nets whose pads are not all joined by tracks, vias and pads in a read_pcbdoc dict
  verify_layout(...)                saved PcbDoc against the netlist: parts, footprints, pad nets, overlaps, edges
"""
import contextvars
import math
import re

from names_text import names_list

EDGE_MM = 1.0           # parts keep this far from the board edge (connectors may touch it: see CONNECTOR_OVERHANG)
GAP_MM = 0.6            # clearance between two courtyards (never below the JLC clearance rule passed in)
IC_GAP_MM = 0.0         # ... but between an IC and the crystal and decoupling caps placed beside its pins, when with GAP_MM a crystal found no place within
                        # XTAL_NEAR_MM: both courtyards already carry COURT_MM beyond their part (0.5 mm between the parts) and the fan-out band keeps the
                        # pin row clear. With GAP_MM the courtyard of a 0.5 mm pitch MCU (silk and mechanical layer included) left no room for two crystals
COURT_MM = 0.25         # courtyard margin around pads
STEP_MM = 0.5           # search grid
FINE_STEP_MM = 0.25     # the search grid beside a supply pin: two caps side by side only fit (0.6 mm between courtyards) on a quarter-mm grid
CAP_SHARE_MM = 10.0     # a decoupling cap's score grows by this for every cap its IC already has (one cap per IC first)
HALO_MM = 2.5          # the room kept round an IC with supply pins for its decoupling caps while the other ICs are placed
FANOUT_PITCH_MM = 0.8    # an IC whose pads are this close (centre to centre) or closer is fine pitch: its pins need a fan-out band
FANOUT_PITCHES = 2.0     # the fan-out band of a fine-pitch IC, for its decoupling caps and crystal: this many pitches beyond its pads (courtyards included),
                        # room for a via and a track at 0.127 mm rules; their own tracks cross it
FANOUT_FREE_PITCHES = 6.0   # the same band for every other part: wide enough for the tracks of a pin row to run along it to the gaps between parts
CSP_TRIES = 5000        # choices the search for the places beside an IC makes before it gives up
CSP_DOMAIN = 400        # candidate places kept for one part
IC_TRIES = 10           # places (turns, designator sides) tried for an IC whose crystal or caps did not all find a place beside it
IC_SLIDES = (0.0, -0.5, 0.5, -1.0, 1.0)   # room_ok: how far along the pad row (mm) a part may stand from its pad and still count as beside it
IC_TRY_APART_MM = 0.75   # a place tried again with the same turn and designator side is this far from every place tried before
DECAP_NEAR_MM = 3.0      # this tool's threshold (datasheets only say "as close as possible"): pad to pad, a decoupling cap's rail pad to its supply pin pad
DECAP_TOL_MM = 0.05      # a cap this much over DECAP_NEAR_MM still passes (so '3.0 mm, limit 3 mm' is never reported)
DECAP_WINDOW_MM = 3.0   # the search for a place around a supply pin reaches this much beyond DECAP_NEAR_MM
PIN_SHARE_MM = 100.0     # score added for every cap a supply pin already has: each pin gets its own cap while caps are left
BULK_F = 10e-6           # a cap above this is bulk, not decoupling: placed near a pin but not held to DECAP_NEAR_MM
XTAL_RELAX_MM = 3.0      # a crystal that finds no place within XTAL_NEAR_MM beside the others is also offered the places up to this much beyond it
XTAL_RELAX_PLACES = 60   # ... but only the nearest this many of them (by the farthest pad)
XTAL_NEAR_MM = 5.0       # a crystal farther than this from the MCU oscillator pins gets a finding (placement guideline, ST AN2867)
MIDDLE_PULL = 0.4       # how far (share of the way) an IC's target is drawn towards the middle of the board: half way left a ground pad of the
                        # 60-part STM32 board no room for its drop via to the pour (tests/test_stm32_board_offline.py); 0.4 keeps it
SPREAD_FILL = 1.0       # the ICs (with their caps and room to route) are spread over this share of the board; a smaller share packs the ICs and leaves a tight board without room for the last
SPREAD_MAX_MM = 12.0     # the largest extra margin round an IC for that
MAX_FILL = 0.55         # courtyard area / board area above which we refuse: nothing is left for routing
MIL = 0.0254
HOLE_RULE_MAX_MM = 6.3    # JLC drills up to this (jlc_preset Hole Size maximum): the board's rule is never set lower
_CELL = 2.0             # mm: the cell of the obstacle index of the placement search
LABEL_H = 1.0          # designator text height, mm
# The kinds of a placement warning, defined ONCE here (the page mirrors the list in ui/js/views/previews.js, PV_WARN_KINDS): a warning gets its
# kind where it is made, so nothing downstream sorts by its words. requirement = a placement error / a requirement the board does not meet;
# decap_distance = a decoupling cap or supply pin farther than the limit; regression = worse than the previous placement; holes = mounting
# holes / keep-outs that are not in the schematic; unchecked = a requirement that could not be checked; chance = a requirement met by chance
# (informs only); other = everything else.
WARNING_KINDS = ("requirement", "needs_parts", "decap_distance", "regression", "holes", "unchecked", "chance", "other")


class Warn(str):
    """A placement warning: the same text as before (a str, so every old caller and JSON see a plain string) that also carries its `kind`."""
    kind = "other"
    ask = ""         # a warning that asks for something the BOM lacks carries the request the page sends to the agent (one click)
    size = None      # a board-size warning carries the recommended (w, h): the page offers it on the existing resize button

    def __new__(cls, kind, text, ask="", size=None):
        if kind not in WARNING_KINDS:
            raise ValueError(f"unknown warning kind {kind!r}")
        self = super().__new__(cls, text)
        self.kind = kind
        self.ask = ask
        self.size = tuple(size) if size else None
        return self

    def __getnewargs__(self):
        return (self.kind, str(self), self.ask, self.size)


def tag_warnings(kind, texts):
    return [Warn(kind, t) for t in texts]


def warning_items(warnings):
    """[{kind, text}] parallel to a warnings list: the kind a warning was made with, "other" for a plain string."""
    return [{"kind": w.kind if isinstance(w, Warn) else "other", "text": str(w), **({"ask": w.ask} if isinstance(w, Warn) and w.ask else {}),
             **({"size": list(w.size)} if isinstance(w, Warn) and w.size else {})}
            for w in warnings or []]


LABEL_LINE = 0.16       # stroke, mm: JLC's minimum is 0.15, but JLCDFM warns below 6 mil (0.1524), so 0.15 gave 45 warnings (16/11)
LABEL_W = 0.65         # width of one designator character at LABEL_H
LABEL_GAP = 0.25       # between a part and its designator
EDGE_COPPER_MM = 0.3   # copper (pads) stays this far from the board edge (JLC)
SILK_EDGE_MM = 0.2     # a connector's silkscreen outline stays EDGE_COPPER_MM + this from the board edge: the outline clearance rule (12 mil) is
                       # measured to the edge of the silkscreen line (0.25 mm wide), and Altium's DRC reports a connector flush with the edge
OPEN_MIN_MM = 0.8
CONNECTOR_OVERHANG_MM = 1.0   # a connector's body may stick out of the outline this far, on its mating side only
_GND = re.compile(r"^(?:[ADPSEC]?GND\w*|VSS\w*|GROUND)$", re.I)
_RAIL = re.compile(r"^[+-]\d|^\d+V\d*$|^(?:VCC|VDD|VBUS|VBAT|VIN|VSYS|VDDA|VCCA|AVDD|DVDD)\w*$", re.I)
_Q = "[\"״”“'׳]{1,2}"
_UNIT = rf"(?:mm|cm|ממ|מ{_Q}מ|ס{_Q}מ|סמ|מילימטר(?:ים)?|סנטימטר(?:ים)?)"      # mm cm מ"מ ממ ס"מ סמ מילימטר סנטימטר
_NUM = r"(\d+(?:[.,]\d+)?)"
# "30x25", "30 X 25 mm", "30mm × 25mm", "30 על 25 מ\"מ", "3,5 by 2 cm": two numbers with a separator between them
_SIZE = re.compile(rf"(?<![\w.,]){_NUM}\s*({_UNIT})?\s*(?:[xX×*]|\bby\b|על)\s*{_NUM}\s*({_UNIT})?(?![\w])", re.I)
_HE = "א-ת"
# English words; Hebrew words whole (one prefix letter allowed: הכרטיס, בלוח), "לוח זמנים" (a schedule) is not a board
_BOARD_WORD = re.compile(r"\b(?:board|pcb|outline|dimensions?)\b|(?<![" + _HE + r"])[והבלמשכ]?"
                         r"(?:גודל|מידות|כרטיס|לוח(?!\s+זמנים))"
                         r"(?![" + _HE + "])", re.I)       # board pcb outline dimensions | גודל מידות כרטיס לוח


def is_gnd(net):
    return bool(_GND.match(str(net or "").strip()))


# supply nets found from the parts' pins (supply_nets), set at the entry points of the placement and its checks. Per thread (the server
# is threaded): a placement of another project never sees or wipes them.
_EXTRA_RAILS = contextvars.ContextVar("extra_rails", default=frozenset())


def is_rail(net):
    net = str(net or "").strip()
    return (bool(_RAIL.match(net)) or net in _EXTRA_RAILS.get()) and not is_gnd(net)


def supply_nets(parts):
    """The supply nets of a board, by what is connected and not by a name pattern: a net on an IC pin of electrical type Power, on a pin
    named like a supply pin (VDD*, VCC*, VBAT*, VCAP*, VDDA, AVDD...), or on a regulator's output pin. Ground nets are
    never supply."""
    found = set()
    for part in parts:
        ic = bool(re.match(r"^(?:U|IC|M|MOD)\d", str(part.get("ref") or ""), re.I))
        reg = ic and is_regulator(part)
        for q in part.get("pins", []):
            net = str(q.get("net") or "").strip()
            if not net or is_gnd(net) or net.upper() in ("NC", "N/C"):
                continue
            name = str(q.get("name") or "").strip()
            kind = str(q.get("electrical") or q.get("type") or "").strip().lower()
            if ic and (kind == "power" or is_supply_pin_name(name) or (reg and _OUT_PIN.match(name))):
                found.add(net)
    return found


def register_rails(parts):
    """Make the supply nets of `parts` known to is_rail (called at each entry point of the placement and its checks)."""
    _EXTRA_RAILS.set(frozenset(supply_nets(parts)))


def is_connector(ref):
    return bool(re.match(r"^(?:J|P|CON|TERM|USB)\d", ref, re.I))



_UNIT_F = {"": 1.0, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6, "m": 1e-3}


def cap_farads(value):
    """Capacitance in farads from a BOM value like '100nF', '0.1uF', '4.7 uF 16V', '10u', or None when it cannot be read."""
    m = re.match(r"^\s*(\d+(?:[.,]\d+)?)\s*(?:([pnuµμm])\s*F?|F)(?![A-Za-z])", str(value or ""), re.I)
    return float(m.group(1).replace(",", ".")) * _UNIT_F[(m.group(2) or "").lower()] if m else None


# Oscillator pin names of an MCU: OSC_IN/OSC_OUT, OSC1/OSC2, OSC32_IN/OUT, XTAL1/2, XTAL_IN/OUT, XIN/XOUT, XI/XO, CLKIN, PH0-OSC_IN, PC14-OSC32_IN
_OSC_PIN = re.compile(r"(?<![A-Z0-9])(?:OSC\d*_?(?:IN|OUT|I|O)?|XTAL\d?(?:_?(?:IN|OUT))?|X(?:IN|OUT|I|O)\d*|CLK_?IN)(?![A-Z0-9]|_?(?:IN|OUT))", re.I)
_XTAL_TEXT = re.compile(r"crystal|xtal|resonator|\d\s*[kM]Hz", re.I)
# Supply pins by NAME (a RESET/EN/CE pin tied to the rail is not one): VDD VDDA AVDD DVDD VDDIO VCC VCCA VBAT VCAP V+ (also VDD_1, VDD/VDDA...)
_SUPPLY_PIN = re.compile(r"^(?:[AD]?VDD\w*|[AD]?VCC\w*|VBAT\w*|VCAP\w*|V\+)(?:[/\-][\w+\-]+)*$", re.I)
_REG_PIN = re.compile(r"^(?:V?OUT\d*|V?IN\d*|VO|VI|VOUT\w*|VIN\w*|OUTPUT|INPUT|TAB)$", re.I)       # a regulator's input/output pins
_REG_TEXT = re.compile(r"regulator|\bldo\b|dc-?dc|\bbuck\b|\bboost\b|converter|switcher", re.I)
_REG_FP = re.compile(r"SOT-?223|SOT-?23-?5|SOT-?89|TO-?252|DPAK|TO-?220|TO-?263", re.I)


def is_osc_pin(name):
    return bool(_OSC_PIN.search(str(name or "")))


def is_supply_pin_name(name):
    return bool(_SUPPLY_PIN.match(str(name or "").strip()))


def part_value(part):
    """The BOM value of a netlist part (bridge passes it as bom_value so that PLACEFP's own value argument stays as it was)."""
    return part.get("bom_value") or part.get("value") or ""


def part_text(part):
    return " ".join(str(part.get(k) or "") for k in ("bom_value", "value", "bom_description", "description", "bom_role", "role",
                                                      "lib_ref", "symbol", "comment"))


def is_regulator(part, footprint=""):
    """A voltage regulator: its role or BOM text says so, or its footprint is a regulator package (SOT-223, SOT-23-5, ...)."""
    return bool(_REG_TEXT.search(part_text(part)) or _REG_FP.search(str(footprint or part.get("footprint") or "")))


_SWITCH_TEXT = re.compile(r"dc-?dc|\bbuck\b|\bboost\b|converter|switcher", re.I)


def is_switcher(part):
    """A switching regulator by its text (dc-dc, buck, boost, converter, switcher): its input cap closes the switching loop."""
    return bool(_SWITCH_TEXT.search(part_text(part)))


def is_linear_in_out(part, name, footprint=""):
    """Is `name` the input/output pin of a linear regulator / LDO (a regulator that is not a switcher)? Only that pin is judged by the
    regulator's datasheet (value, ESR, a short wide trace) and has no mm limit; a switcher's pins and any VDD/VCC/BIAS pin keep the
    DECAP_NEAR_MM rule. One rule for the plan, the read-back and the board check."""
    return bool(_REG_PIN.match(str(name or "").strip())) and is_regulator(part, footprint) and not is_switcher(part)


def is_ic_ref(ref):
    return bool(re.match(r"^(?:U|IC)\d", str(ref), re.I))


def is_crystal(part, npads):
    """A crystal or resonator: a Y or X reference with 2 to 4 pads (a resonator has 3), or crystal/xtal/resonator/MHz in the BOM text
    with 2 or 4 pads. (The caller still requires a link to an MCU oscillator pin.)"""
    ref = str(part.get("ref") or "")
    if re.match(r"^[YX]\d", ref, re.I):
        return 2 <= npads <= 4
    if re.match(r"^[CRLDQUJP]\d", ref, re.I) or npads not in (2, 4):
        return False
    return bool(_XTAL_TEXT.search(part_text(part)))


_TOKEN = re.compile(r"[^\W\d_]+|\d+(?:[.,]\d+)?|[,;:()\[\]|]")
_ARTICLE = re.compile(r"(?:a|an|the)$", re.I)
# the words that may stand right before a board size: size words, "about", "of", "be" ("the PCB must be 50x40"), Hebrew alike
_PRE_OK = re.compile(r"(?:size[sd]?|dimensions?|outline|approx|approximately|about|around|roughly|max|maximum|of|is|be|at|most|"
                     r"to|under|within|גודל|בגודל|מידות|במידות|מוערך|מוערכות|בערך|כ|של|עד|הוא|מקסימום|כמעט)$", re.I)
# the words that may follow it: "30x25 mm board", "100 x 80 mm with 4 M3 holes"
_POST_OK = re.compile(r"(?:with|and|or|max|maximum|approx|approximately|total|overall|outline|עם|או|מקסימום|בערך|בלבד|לכל|סה)$", re.I)


def _tied_to_board(before, after):
    """True when a W x H found in a sentence is a board size by the words beside it: the word before it (articles skipped) is a board
    or size word or a list break (",", start), and the word after it (its unit already read) is none, a board word or a joining word.
    "board shows a 128x64 OLED", "OLED 128x64", "LCD 16x2", "8x8 matrix" are not."""
    nxt = _TOKEN.findall(after)[:1]
    if nxt and _BOARD_WORD.fullmatch(nxt[0]):
        return True                                    # "a 40x30 board", "on a 40 x 30 mm PCB"
    toks = _TOKEN.findall(before)
    while toks and _ARTICLE.match(toks[-1]):
        toks.pop()
    if toks and not re.match(r"[,;:()\[\]|]$", toks[-1]):
        w = toks[-1]
        if w[0].isdigit() or not (_BOARD_WORD.fullmatch(w) or _PRE_OK.match(w)):
            return False
    if nxt and not re.match(r"[,;:()\[\]|]$", nxt[0]):
        w = nxt[0]
        if w[0].isdigit() or not _POST_OK.match(w):
            return False
    return True


def _sizes_in(text, topic=""):
    """(w, h) mm candidates in one piece of text. The sentence (or the topic) must talk about the board, the unit (mm, cm, מ"מ, ס"מ; none = mm)
    is converted, and both sides must be 10..500 mm."""
    out = []
    for sentence in re.split(r"[;\n]|\.\s|׃", str(text or "")):
        talks = bool(_BOARD_WORD.search(f"{topic} {sentence}"))
        for m in _SIZE.finditer(sentence):
            if not _tied_to_board(sentence[:m.start()], sentence[m.end():]):
                continue                               # "a board with a 128x64 OLED": the size of another thing
            w, h = float(m.group(1).replace(",", ".")), float(m.group(3).replace(",", "."))
            u1, u2 = (m.group(2) or "").lower(), (m.group(4) or "").lower()
            u1, u2 = u1 or u2, u2 or u1                # a unit written once covers both sides, two units may differ
            w, h = w * (10 if u1 == "cm" or u1.startswith("ס") else 1), h * (10 if u2 == "cm" or u2.startswith("ס") else 1)
            if talks and 10 <= w <= 500 and 10 <= h <= 500:
                out.append((w, h))
    return out


def board_size(idea):
    """(width_mm, height_mm) from idea["board"] = {"width_mm", "height_mm"}, else the first 'W x H' in the agreed list, the
    requirements or the goal/description (English or Hebrew, mm or cm), else None. Never a guess."""
    idea = idea or {}
    b = idea.get("board")
    if isinstance(b, dict) and b.get("width_mm") and b.get("height_mm"):
        return float(b["width_mm"]), float(b["height_mm"])
    for key in ("requirements", "agreed"):
        for r in idea.get(key, []) or []:
            if isinstance(r, dict):
                found = _sizes_in(r.get("text"), r.get("topic", ""))
            else:
                found = _sizes_in(r)
            if found:
                return found[0]
    for key in ("goal", "describe", "description", "brief"):
        found = _sizes_in(idea.get(key))
        if found:
            return found[0]
    return None


def plan_outline(size, origin=(0.0, 0.0)):
    """Rectangle outline [x0, y0, x1, y1] mm for a (w, h) board. A board must be at least 10 x 10 and at most 500 x 500 mm."""
    if not size:
        return None
    w, h = size
    if not (10 <= w <= 500 and 10 <= h <= 500):
        return None
    return [origin[0], origin[1], origin[0] + w, origin[1] + h]


# ---- board size against the parts (an early estimate: the student is told before Place, the size is never changed here) ----
TIGHT_FILL = 0.5          # part area / board area (one side) above which the board is called clearly too tight (Place refuses above MAX_FILL)
LOW_FILL = 0.3            # below this a failed placement is not about area
TARGET_FILL = 0.4         # THE threshold for a board size: recommend_size gives a size that covers at most this share, and a board covered more is called
                          # too small (estimated parts: "may be tight"). A size the system recommended can therefore never be called too small.
_PASSIVE_MM2 = (("0201", 1.6), ("0402", 3.0), ("0603", 5.0), ("0805", 7.5), ("1206", 12.0), ("1210", 17.0), ("2512", 40.0))
_REF_MM2 = {"R": 5.0, "C": 5.0, "L": 8.0, "FB": 5.0, "F": 8.0, "D": 6.0, "LED": 5.0, "Q": 9.0, "U": 40.0, "IC": 40.0, "J": 26.0, "P": 30.0,
            "CN": 40.0, "USB": 40.0, "SW": 42.0, "S": 42.0, "Y": 20.0, "X": 20.0, "TP": 4.0, "BT": 80.0, "K": 60.0}


def package_area_mm2(text="", ref=""):
    """Typical courtyard area (mm2) of a part from its footprint/package name (or, with no name, from its designator letters). A rough
    figure for the time before the library is built; the real footprint is used once it exists. The pin count is the number that is
    attached to the package family ('SOP-8', 'QFN-56'), never a dimension or a pitch ('150mil', 'P1.27'); the body size
    ('L4.9-W3.9', with 'LS6.0' the lead span) is used when the name has it."""
    t = str(text or "").lower()
    for key, a in _PASSIVE_MM2:
        if re.search(r"(?<!\d)" + key + r"(?!\d)", t):
            return a
    if re.search(r"sot-?223", t):
        return 45.0
    if re.search(r"sot-?23|sot-?323|sot-?363|sc-?70|sod-?323", t):
        return 9.0
    fam = re.search(r"(lqfp|tqfp|qfp|qfn|dfn|wson|son|tssop|vssop|ssop|msop|soic|sop|bga|lga|so)[-_ ]?(\d{1,3})(?!\d|\.|mil)", t)
    pins = int(fam.group(2)) if fam else 0
    if fam and pins >= 3:
        f = fam.group(1)
        body = re.search(r"l(\d+(?:\.\d+)?)-w(\d+(?:\.\d+)?)", t)
        span = re.search(r"ls(\d+(?:\.\d+)?)", t)
        if body and f in ("soic", "sop", "so", "tssop", "ssop", "msop", "vssop", "qfn", "dfn", "wson", "son", "lqfp", "tqfp", "qfp"):
            width = float(span.group(1)) if span else float(body.group(2))
            return (float(body.group(1)) + 1.0) * (width + 1.0)
        if f in ("qfn", "dfn", "wson", "son"):
            return 1.1 * pins + 8
        if f in ("lqfp", "tqfp", "qfp"):
            return 2.0 * pins + 20
        if f in ("tssop", "ssop", "msop", "vssop"):
            return 3.5 * pins + 6
        if f in ("soic", "sop", "so"):
            return 5.5 * pins + 6
        if f == "lga":
            return 1.0 * pins + 4          # LGA-8 (BME280, 2.5 x 2.5 mm body): about 12
        return 0.9 * pins + 10             # bga
    hdr = re.search(r"(?:header|pin|socket)\D*(\d+)\s*x\s*(\d+)|(\d+)\s*x\s*(\d+)\D*(?:header|pin|socket)", t)
    if hdr:
        n = int(hdr.group(1) or hdr.group(3)) * int(hdr.group(2) or hdr.group(4))
        return (n * 2.54 + 1.0) * (2.54 + 1.0)
    if re.search(r"usb", t):
        return 60.0
    letters = re.match(r"[A-Za-z]+", str(ref or ""))
    return _REF_MM2.get(letters.group(0).upper(), 20.0) if letters else 20.0


def size_words(size):
    """'60 x 60 mm (3600 mm2)': a board size the way every message of the system says it (the numbers are the outline's own width x height)."""
    return f"{size[0]:g} x {size[1]:g} mm ({size[0] * size[1]:.0f} mm2)"


def recommend_size(area, size):
    """The ONE board-size recommendation: (w, h) in whole 5 mm steps with the proportions of `size` that leaves at most TARGET_FILL of the
    board covered by `area` mm2 of parts; None when `size` already does. fit_text (BOM approval, Place warning) and the Place refusal both use it."""
    board = float(size[0]) * float(size[1])
    if board <= 0 or area <= TARGET_FILL * board:
        return None
    k = math.sqrt(area / TARGET_FILL / board)
    return (5 * math.ceil(size[0] * k / 5), 5 * math.ceil(size[1] * k / 5))


def board_fit(parts, size, footprints=None, sides=1):
    """The courtyard area the parts need against the board, per side. parts: [{ref, footprint (name), package/description (optional)}];
    size: (w, h) mm; footprints: {name: footprint} of the built library (the real courtyard is used for the parts it has; the others
    are estimated from their package). Returns {"area", "board", "fill", "tight", "from_library", "estimated", "parts", "suggest"}
    (suggest: a (w, h) in whole 5 mm steps with the same proportions, or None when the board is not too tight) or None (no size or no parts)."""
    if not size or not parts or not (size[0] > 0 and size[1] > 0):
        return None
    sides = max(1, int(sides or 1))
    area, lib, est = 0.0, 0, 0
    for p in parts:
        fp = (footprints or {}).get(p.get("footprint"))
        box = footprint_box(fp) if fp else None
        if box is not None:
            area += (box[2] - box[0]) * (box[3] - box[1])
            lib += 1
        else:
            area += package_area_mm2(" ".join(str(p.get(k) or "") for k in ("footprint", "package", "description")), p.get("ref") or "")
            est += 1
    area /= sides
    board = float(size[0]) * float(size[1])
    fill = area / board
    tight = fill > TIGHT_FILL
    soft = not tight and est > 0 and fill > TARGET_FILL        # estimated sizes can be 20% off: a possible problem, said more gently
    suggest = recommend_size(area, size) if tight or soft else None
    return {"area": area, "board": board, "fill": fill, "tight": tight, "soft": soft, "from_library": lib, "estimated": est, "parts": len(parts),
            "suggest": suggest}


def fit_text(fit, size):
    """One plain sentence for a board_fit result that is tight (the figures and a size to try); '' when the board is fine."""
    if not fit or not (fit["tight"] or fit["soft"]):
        return ""
    where = {"file": "the outline in the board file", "idea": "the idea's board size"}.get(fit.get("source"), "")
    how = ("from the library footprints" if not fit["estimated"] else
           "estimated from typical package sizes" if not fit["from_library"] else "from the library footprints and typical package sizes")
    sw, sh = fit["suggest"]
    return (f"The {fit['parts']} parts need about {fit['area']:.0f} mm2 of board on one side ({how}); the {size[0]:g} x {size[1]:g} mm board "
            f"has {fit['board']:.0f} mm2{f' ({where})' if where else ''}, so {100 * fit['fill']:.0f}% would be covered and "
            + ("little is left for tracks" if fit["tight"] else "it may be tight (the sizes are estimates)") + f". Try about "
            f"{sw:g} x {sh:g} mm ({sw * sh:.0f} mm2). The board size was not changed.")


def _pad_rect(p):
    """[x0, y0, x1, y1] of a read_pcblib pad (mil units in, mm out), relative to the footprint origin; a pad turned 90 or 270
    degrees swaps its sides, any other angle takes the square that holds it."""
    x, y = p["x"] * MIL, p["y"] * MIL
    sx, sy = p.get("xsize", 0) * MIL, p.get("ysize", 0) * MIL
    rot = float(p.get("rotation") or 0) % 180
    if abs(rot - 90) < 0.5:
        sx, sy = sy, sx
    elif min(rot, 180 - rot) > 0.5:
        sx = sy = math.hypot(sx, sy)
    return [x - sx / 2, y - sy / 2, x + sx / 2, y + sy / 2]


def _union(boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]


def pads_box(fp):
    """The box of the copper of a read_pcblib footprint, mm, relative to its origin (None without sized pads)."""
    return _union([_pad_rect(p) for p in fp.get("pads", []) if "x" in p])


def footprint_extent(fp):
    """The real extent of a read_pcblib footprint, mm, relative to its origin: the union of its pads (turned as they are), its
    silkscreen, its mechanical layers (courtyard, assembly) and the outline of its 3D body. A part is as big as the biggest of them,
    not as its pads: a connector's shell and plug end are far outside its pads. None when there is nothing."""
    return _union(_extent_boxes(fp))


STRAY_BODY_MM = 3.0     # a 3D body outline farther than this from the part's own copper and silkscreen is a model that sits beside the part


def _touches(a, b, gap):
    return a[0] - gap <= b[2] and b[0] - gap <= a[2] and a[1] - gap <= b[3] and b[1] - gap <= a[3]


def stray_body(pads, silk, mech, body, gap=STRAY_BODY_MM):
    """True when a 3D body box is a model that sits beside its part, not the part: it does not come within `gap` of the pad box AND a
    silkscreen or mechanical outline stands elsewhere (one that does not touch the body: the part's own outline is there, so the body is
    not what the part is drawn round). A part with no outline other than the body's (a lying TO-220 with no silk) keeps its body, and so
    does one whose courtyard holds both the pads and the body. All boxes in one frame (mm)."""
    if not body or not pads or _touches(pads, body, gap):
        return False
    return any(b and not _touches(b, body, 0.0) for b in [silk] + list(mech))


def stray_wrappers(mech, body):
    """The mechanical layers that are a wrapper round a stray body: their box touches the body. A layer's own courtyard on a layer of
    its own, away from the body, stays (stray_body already needs one outline that does not touch the body)."""
    return [m for m in mech if _touches(m, body, 0.0)]


def stray_body_mm(fp):
    """How far (mm) the 3D body of a read_pcblib footprint sits from its pads when it is a stray model (stray_body), else None."""
    ext = fp.get("extent") or {}
    pads, silk = pads_box(fp), _silk_box(fp)
    body = [v * MIL for v in ext["body"]] if ext.get("body") else None
    mech = ([[v * MIL for v in b] for b in fp["mech_layers"].values()] if fp.get("mech_layers")
            else [[v * MIL for v in ext["mech"]]] if ext.get("mech") else [])
    if not stray_body(pads, silk, mech, body):
        return None
    return round(max(0.0, max(pads[0] - body[2], body[0] - pads[2]), max(pads[1] - body[3], body[1] - pads[3])), 1)


def stray_body_text(name, mm):
    """The one library finding for a footprint whose 3D model sits away from its pads."""
    return (f"{name}: its 3D model sits {mm:g} mm away from its pads, so the tool leaves it out of the part's size. In Altium's PCB Library "
            "select the 3D body of this footprint and move it onto the pads (or delete it) and save the library: otherwise the board's "
            "Component Clearance check will flag it where it lies")


def _extent_boxes(fp):
    """The boxes (mm, relative to the origin) a footprint takes room with: pads, silkscreen, mechanical outlines, 3D body. A 3D body that
    stands apart from the pads (stray_body) is an offset model, not the part (a library import that put the model beside the footprint),
    and the mechanical outline that wraps it alone (a generated courtyard) goes with it: counted, they wall off an area several times the
    part's own (a SIM socket of 47 x 26 mm round a 15 mm part), and no board is placed round that."""
    ext = fp.get("extent") or {}
    pads, silk = pads_box(fp), _silk_box(fp)
    body = [v * MIL for v in ext["body"]] if ext.get("body") else None
    mech = ([[v * MIL for v in b] for b in fp["mech_layers"].values()] if fp.get("mech_layers")
            else [[v * MIL for v in ext["mech"]]] if ext.get("mech") else [])
    if stray_body(pads, silk, mech, body):
        gone = stray_wrappers(mech, body)
        mech = [m for m in mech if m not in gone]
        body = None
    return [pads, silk] + mech + [body]


def _silk_box(fp):
    """The box of the silkscreen of a read_pcblib footprint, mm, relative to its origin (None when it has none)."""
    silk = (fp.get("extent") or {}).get("silk")
    return [v * MIL for v in silk] if silk else None


def footprint_box(fp, margin=COURT_MM):
    """footprint_extent grown by `margin`: the box other parts keep out of. None when the footprint has no pads with a size."""
    e = footprint_extent(fp)
    if e is None or pads_box(fp) is None:
        return None
    return [e[0] - margin, e[1] - margin, e[2] + margin, e[3] + margin]


def opening_dir(fp):
    """The way a connector footprint opens (degrees, 0 = +x, 90 = +y, rotation 0), from where the part reaches out from its pads:
    the silkscreen and mechanical outline (the plug side) against the centre of the copper. None when it cannot be told (the outline
    is centred on the pads, less than OPEN_MIN_MM off)."""
    pb = pads_box(fp)
    outline = _union(_extent_boxes(fp)[1:-1])         # silkscreen and mechanical outlines, a stray 3D body's wrapper left out
    if pb is None or outline is None:
        return None
    pads = [_pad_rect(p) for p in fp.get("pads", []) if "x" in p]
    px = sum((b[0] + b[2]) / 2 for b in pads) / len(pads)
    py = sum((b[1] + b[3]) / 2 for b in pads) / len(pads)
    dx, dy = (outline[0] + outline[2]) / 2 - px, (outline[1] + outline[3]) / 2 - py
    if math.hypot(dx, dy) < OPEN_MIN_MM:
        return None
    return int(round(math.degrees(math.atan2(dy, dx)) / 90.0)) % 4 * 90


_TERMINAL = re.compile(r"terminal|screw|\bKF\d|\bDG\d|\bKF-?\d{3}|\bDG-?\d{3}|wire.to.board|phoenix|\bMKDS", re.I)
_HEADER = re.compile(r"header|pin.?head|\bHDR\b|\bIDC\b|\bJST\b|\bXH\b|\bPH\b|2\.54|1x\d+|2x\d+", re.I)
_VERT = re.compile(r"(?<![A-Za-z0-9])(?:V|VERT|VERTICAL|STRAIGHT|UPRIGHT)(?![A-Za-z0-9])", re.I)
_RIGHT_ANGLE = re.compile(r"right.?angle|horizontal|(?<![A-Za-z0-9])(?:RA|H|R/A)(?![A-Za-z0-9])|side.?entry|90\s*deg", re.I)
_DEG_WORD = {0: "+x", 90: "+y", 180: "-x", 270: "-y"}


def _dir_of(dx, dy):
    return int(round(math.degrees(math.atan2(dy, dx)) / 90.0)) % 4 * 90


def _pad_rows(fp):
    """(axis, rows): the pads of a 1- or 2-row part ("x" = the rows run along x), or (None, 0) when the pads are not in 1 or 2 rows."""
    pads = [p for p in fp.get("pads", []) if "x" in p]
    if len(pads) < 2:
        return None, 0
    xs = sorted({round(p["x"] * MIL, 1) for p in pads})
    ys = sorted({round(p["y"] * MIL, 1) for p in pads})
    for axis, across, along in (("x", ys, xs), ("y", xs, ys)):
        if len(across) <= 2 and len(along) >= len(across):
            return axis, len(across)
    return None, 0


def is_vertical_header(fp, part=None):
    """A pin header that stands up from the board (its footprint name says vertical: "...-V-...", "vertical", "straight"): its pins
    rise out of the board, nothing opens towards an edge, so the planner does not put it flush on an edge (J3 of the 27/11 run, a
    2x5 1.27 mm SWD header, sat 0.30 mm from the edge). A right-angle header, a terminal block and a part with no header word
    are not. Never decides for a part the caller asked to be on an edge or whose direction the caller gave."""
    name = str((fp or {}).get("name") or "")
    text = part_text(part or {}) + " " + name          # the library's free-text description is not read: "Thru-Hole, Vertical ... 2.54" is a TO-220
    if not _HEADER.search(text) or _TERMINAL.search(text) or _RIGHT_ANGLE.search(name):
        return False
    return bool(_VERT.search(name) or re.search(r"vertical|straight|upright", text, re.I))


def opening_guess(fp, part=None):
    """(degrees, source) of the way a connector opens at rotation 0, never None: the evidence in order
      "outline"   the silkscreen/mechanical outline reaches out from the pads (opening_dir)
      "3d body"   the outline of the 3D body does
      "pad rows"  the pad rows of a 1- or 2-row header or terminal block sit off the footprint origin: the opening is the other side
      "kind"      a terminal block or header opens along its short axis (across its pad rows), towards the side its body reaches
                  farther from the pads
      "guess"     nothing tells: the longer body side runs along the edge and the side the body reaches farther from the pad centre
                  faces out (on a tie -y). The caller says so and asks for one confirmation."""
    d = opening_dir(fp)
    if d is not None:
        return d, "outline"
    pb = pads_box(fp)
    if pb is None:
        return 270, "guess"
    pads = [_pad_rect(p) for p in fp.get("pads", []) if "x" in p]
    px = sum((b[0] + b[2]) / 2 for b in pads) / len(pads)
    py = sum((b[1] + b[3]) / 2 for b in pads) / len(pads)
    axis, rows = _pad_rows(fp)
    body = _extent_boxes(fp)[-1]            # mm; None for a body that stands apart from its pads (an offset model tells nothing)
    if body:
        bx, by = (body[0] + body[2]) / 2 - px, (body[1] + body[3]) / 2 - py
        if axis and rows:                   # a part with pad rows opens across them: the body offset along the rows tells nothing
            bx, by = (0.0, by) if axis == "x" else (bx, 0.0)
        if math.hypot(bx, by) >= OPEN_MIN_MM:
            return _dir_of(bx, by), "3d body"
    text = part_text(part or {}) + " " + str(fp.get("name") or "") + " " + str(fp.get("description") or "")
    ref = str((part or {}).get("ref") or "")
    kind = bool(_TERMINAL.search(text) or _HEADER.search(text) or re.match(r"^TERM\d", ref, re.I))
    if axis and rows:
        off = py if axis == "x" else px            # the rows' offset from the origin, across the rows
        on_pad = any(b[0] - 1e-6 <= 0 <= b[2] + 1e-6 and b[1] - 1e-6 <= 0 <= b[3] + 1e-6 for b in pads)   # origin on pin 1: no evidence
        if abs(off) >= OPEN_MIN_MM and not on_pad:
            return (270 if off > 0 else 90) if axis == "x" else (180 if off > 0 else 0), "pad rows"
    ext = footprint_extent(fp) or pb
    reach = {0: ext[2] - px, 180: px - ext[0], 90: ext[3] - py, 270: py - ext[1]}
    if axis and rows and kind:              # the short axis, and the side the body (the wire entry) reaches farther out to; a tie tells nothing
        a, b = (90, 270) if axis == "x" else (0, 180)
        if abs(reach[a] - reach[b]) > OPEN_MIN_MM:
            return (a if reach[a] > reach[b] else b), "kind"
    if ext[2] - ext[0] >= ext[3] - ext[1]:          # long side along x: the opening is +y or -y
        return (90 if reach[90] > reach[270] + 0.05 else 270), "guess"
    return (0 if reach[0] > reach[180] + 0.05 else 180), "guess"


# ---- radio modules and their antennas (E6): which parts get the "antenna" rule without anybody asking for it
RF_MODULE = re.compile(r"\blte\b|\bgsm\b|\bgprs\b|\b[45]g\b|cat-?1\b|cat-?m|nb-?iot|cellular|\bwi-?fi\b|\bwlan\b|\bble\b|"
                       r"bluetooth|esp32|esp8266|\bnrf\d|\bnrf\b|a76\d\d|sim7\d{3}|sim8\d\d|sim900|wh-?lte|\bec2\d|\bbg9\d|"
                       r"\bsara-|quectel|\blora\b|sx12\d\d|zigbee|\brf module|radio module|wroom|wrover", re.I)
ANT_PIN = re.compile(r"^(?:\w*_)?ANT(?:ENNA)?\d*(?:_\w+)?$|^RF_?(?:OUT|IN|IO|ANT)\w*$|^RFIO\w*$", re.I)
RF_CONN = re.compile(r"u\.?fl\b|\bipex\b|i-pex|\bmhf\b|w\.fl|\bsma\b|\bmmcx\b|\bufl\b|antenna conn", re.I)
RF_TALL_MM = 3.0            # nothing taller than TALL_MM within this of an antenna connector: the cable plug must reach it
TALL_MM = 3.0


def _height_mm(fp):
    """The tallest 3D body of a read_pcblib footprint (mm), or None. OVERALLHEIGHT carries a unit ("3.5mm", "137.8mil"); bare = mil."""
    best = None
    for b in fp.get("bodies") or []:
        m = re.match(r"\s*([-+]?\d+(?:\.\d+)?)\s*(mm|mil)?", str(b.get("height") or ""), re.I)
        if m:
            v = float(m.group(1)) * (1.0 if (m.group(2) or "").lower() == "mm" else MIL)
            best = v if best is None else max(best, v)
    return best


def antenna_side(fp, part=None):
    """(degrees, keep-out box mm in footprint coordinates, source) of a radio module's antenna end at rotation 0, or (None, None, "")
    when it cannot be told. "outline": a side of the outline free of pads by ANTENNA_MIN_MM or more (the antenna area of an ESP32
    module, the same heuristic as partlib_mech.rf_module; the keep-out is that strip); "antenna pin": the side of the pad that
    carries ANT / RF_OUT."""
    pb = pads_box(fp)
    if pb is None:
        return None, None, ""
    ext = footprint_extent(fp) or pb
    gaps = {0: ext[2] - pb[2], 180: pb[0] - ext[0], 90: ext[3] - pb[3], 270: pb[1] - ext[1]}
    side = max(gaps, key=gaps.get)
    if gaps[side] >= ANTENNA_MIN_MM:
        box = {0: [pb[2], ext[1], ext[2], ext[3]], 180: [ext[0], ext[1], pb[0], ext[3]],
               90: [ext[0], pb[3], ext[2], ext[3]], 270: [ext[0], ext[1], ext[2], pb[1]]}[side]
        return side, [round(v, 3) for v in box], "outline"
    names = {str(q.get("num", q.get("number", ""))): str(q.get("name") or "") for q in (part or {}).get("pins", [])}
    cx, cy = (pb[0] + pb[2]) / 2, (pb[1] + pb[3]) / 2
    for p in fp.get("pads", []):
        if "x" in p and ANT_PIN.match(names.get(p["name"], "") or p["name"]):
            nx, ny = (p["x"] * MIL - cx) / max(pb[2] - cx, 1e-6), (p["y"] * MIL - cy) / max(pb[3] - cy, 1e-6)
            if max(abs(nx), abs(ny)) >= 0.5:            # on an outer row, not in the middle
                return (_dir_of(nx, 0) if abs(nx) >= abs(ny) else _dir_of(0, ny)), None, "antenna pin"
    return None, None, ""


ANTENNA_MIN_MM = 2.0


def rf_rules(parts, footprints):
    """The placement rules a board's radio parts call for, derived without anybody asking (kiln LTE run, E6: the A7670 module sat in
    the middle of the board with no keep-out). A part is a radio module when its BOM role, value, description or footprint names
    one (RF_MODULE: LTE, GSM, WiFi, BLE, ESP32, nRF, A7670, SIM7600, WH-LTE ...), when one of its pins is an antenna pin (ANT,
    RF_OUT), or when it is the part (more than 4 pads) a U.FL / IPEX / SMA connector's signal net reaches, directly or through one
    two-pad part (a matching network).
    Returns {"antenna": {ref: degrees} (the antenna end is known: the module goes to an edge, antenna outwards),
             "edge": {ref: ""} (a module whose antenna end is not known: it still goes to an edge),
             "keepouts": {ref: [x0, y0, x1, y1] mm in footprint coordinates} (copper keep-out over the antenna area),
             "apart": [(rf connector, part, RF_TALL_MM)] (no tall part right beside an antenna connector),
             "notes": [text]}"""
    by_ref = {p["ref"]: p for p in parts}
    nets_of = {p["ref"]: {str(q.get("net") or "") for q in p.get("pins", []) if q.get("net") and not is_gnd(q.get("net"))} for p in parts}
    on_net = {}
    for r, ns in nets_of.items():
        for n in ns:
            on_net.setdefault(n, set()).add(r)
    npads = {p["ref"]: len((footprints.get(p.get("footprint") or "") or {}).get("pads", [])) or len(p.get("pins", [])) for p in parts}
    # the BOM role ("100nF decoupling for LTE module") names the part's job, not what it is: it never makes a radio module
    text = {p["ref"]: " ".join(str(p.get(k) or "") for k in ("bom_value", "value", "bom_description", "description", "lib_ref", "symbol", "comment"))
            + " " + str(p.get("footprint") or "") + " " + str(p.get("mpn") or p.get("bom_mpn") or "") for p in parts}
    why = {}
    for p in parts:
        r = p["ref"]
        if is_connector(r):
            continue
        if RF_MODULE.search(text[r]) and npads[r] > 4:
            why[r] = "a radio module by its BOM text"
        elif any(ANT_PIN.match(str(q.get("name") or "")) for q in p.get("pins", [])) and npads[r] > 4:
            why[r] = "it has an antenna pin"
    rf_conns = [r for r in by_ref if is_connector(r) and RF_CONN.search(text[r])]
    conn_of = {}
    for c in rf_conns:
        near = set()
        for n in nets_of[c]:
            for o in on_net.get(n, ()):
                if o == c:
                    continue
                if npads.get(o, 0) > 4:
                    near.add(o)
                elif npads.get(o, 0) == 2:              # a series part of a matching network
                    for n2 in nets_of[o] - {n}:
                        near |= {o2 for o2 in on_net.get(n2, ()) if o2 not in (c, o) and npads.get(o2, 0) > 4}
        for m in sorted(near):
            why.setdefault(m, f"it connects to the antenna connector {c}")
            conn_of.setdefault(c, m)
    out = {"antenna": {}, "edge": {}, "keepouts": {}, "apart": [], "notes": []}
    for r in sorted(why):
        fp = footprints.get(by_ref[r].get("footprint") or "")
        deg, box, src = antenna_side(fp, by_ref[r]) if fp else (None, None, "")
        if deg is not None:
            out["antenna"][r] = deg
            if box:
                out["keepouts"][r] = box
            out["notes"].append(f"{r}: {why[r]}, so it goes to a board edge with its antenna end ({_DEG_WORD[deg]} side of the footprint, "
                                f"read from the {src}) outwards" + (", with a copper keep-out over the antenna area" if box else ""))
        else:
            out["edge"][r] = ""
            out["notes"].append(f"{r}: {why[r]}, so it goes to a board edge; which end is the antenna cannot be told from its footprint"
                                + (" (its antenna is reached through " + ", ".join(c for c, m in conn_of.items() if m == r) + ")"
                                   if r in conn_of.values() else "") + ": check that the antenna end faces out")
    for c in rf_conns:
        for o, p in by_ref.items():
            if o in (c, conn_of.get(c)):
                continue
            fp = footprints.get(p.get("footprint") or "") or {}
            h = _height_mm(fp)
            tall = (h is not None and h >= TALL_MM) or (h is None and (is_connector(o) or re.search(r"electrolytic|relay|transformer|heat.?sink", text[o], re.I)))
            if tall:
                out["apart"].append((c, o, RF_TALL_MM))
        out["notes"].append(f"{c}: antenna connector, kept at a board edge with nothing tall within {RF_TALL_MM:g} mm so the cable plug reaches it")
    return out


def label_size(ref):
    """(width, height) mm of a designator drawn at LABEL_H."""
    return max(len(ref), 1) * LABEL_W, LABEL_H


def label_rotation(part_rot, vertical=False):
    """Text rotation of a designator, degrees: 0 (horizontal) or 90 (vertical), never 180 or 270 (upside down, or reading the wrong
    way). The part's own rotation must not carry over: Altium turns a component's designator with it, so a part at 180 came out
    upside down (C6, C9, U2, J2 of the Live-STM32 board). The label boxes this module reserves are horizontal, so 0 unless asked."""
    return (90 if vertical else 0) % 180


def rot_point(x, y, rot):
    r = int(rot) % 360
    return {0: (x, y), 90: (-y, x), 180: (-x, -y), 270: (y, -x)}[r]


def rot_box(box, rot):
    pts = [rot_point(x, y, rot) for x in (box[0], box[2]) for y in (box[1], box[3])]
    return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]


def _hit(a, b, gap):
    return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap


def _box_gap(a, b):
    """Distance between two boxes (0 when they touch or overlap)."""
    return math.hypot(max(b[0] - a[2], a[0] - b[2], 0.0), max(b[1] - a[3], a[1] - b[3], 0.0))


def _inside(box, outline, edge):
    return box[0] >= outline[0] + edge and box[1] >= outline[1] + edge and box[2] <= outline[2] - edge and box[3] <= outline[3] - edge


def _moved(box, x, y):
    return [box[0] + x, box[1] + y, box[2] + x, box[3] + y]


def _pads_of(part, fp):
    """{pad name: (x, y, net)} relative to the footprint origin, mm."""
    nets = {str(p.get("num", p.get("number", ""))): str(p.get("net") or "") for p in part.get("pins", [])}
    out = {}
    for p in fp.get("pads", []):
        if "x" in p:
            out[p["name"]] = (p["x"] * MIL, p["y"] * MIL, nets.get(p["name"], ""))
    return out


def _label_rect(box, ref, side):
    """The designator's box above ("top") or below the part box, centred on it, or (when neither fits) left or right of it, centred
    on it (the text is drawn upright, whatever the part's turn)."""
    w, h = label_size(ref)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    if side == "top":
        return [cx - w / 2, box[3] + LABEL_GAP, cx + w / 2, box[3] + LABEL_GAP + h]
    if side == "left":
        return [box[0] - LABEL_GAP - w, cy - h / 2, box[0] - LABEL_GAP, cy + h / 2]
    if side == "right":
        return [box[2] + LABEL_GAP, cy - h / 2, box[2] + LABEL_GAP + w, cy + h / 2]
    return [cx - w / 2, box[1] - LABEL_GAP - h, cx + w / 2, box[1] - LABEL_GAP]


def wirelength(places, parts, footprints):
    """The placement's estimated wiring, mm: the sum over the signal and supply nets (ground is left out: it goes to the pour) of the
    half perimeter of the box round the net's pads. Used to choose between plans that are equally good otherwise."""
    nets_of = {p["ref"]: {str(q.get("num", q.get("number", ""))): str(q.get("net") or "") for q in p.get("pins", [])} for p in parts}
    boxes = {}
    for pl in places:
        fp = footprints.get(pl.get("footprint") or "") or {}
        nets = nets_of.get(pl["ref"], {})
        for q in fp.get("pads", []):
            n = nets.get(q.get("name"), "")
            if "x" not in q or not n or is_gnd(n) or n.upper() in ("NC", "N/C"):
                continue
            rx, ry = rot_point(q["x"] * MIL, q["y"] * MIL, pl.get("rot", 0))
            x, y = pl["x"] + rx, pl["y"] + ry
            b = boxes.get(n)
            boxes[n] = [x, y, x, y] if b is None else [min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)]
    return sum(b[2] - b[0] + b[3] - b[1] for b in boxes.values())


def plan_placement(parts, footprints, outline, clearance_mm=0.0, keep=None, connector_dirs=None, edge_copper_mm=EDGE_COPPER_MM, rules=None,
                   previous=None, poses=None):
    """The placement (see _plan_placement). Connectors go to the edges first and a big one can take the room a regulator needs for its
    caps: when a decoupling cap does not get next to its supply pin, the crystal is farther than XTAL_NEAR_MM from the oscillator pins
    (or a part finds no place), the plan is made again, with the connectors starting on another side of the board (up to three more)
    and, on a board with a crystal, with the crystal placed before the decoupling caps instead of after them (the two compete for the
    room beside the MCU). When no plan is free of findings, the same plans are made once more with the MCU (any IC with a crystal or
    caps to place beside it) tried at other places and turns: where the board edge leaves room for them beside its pins (a first place
    that leaves a crystal or a supply pin without room is the usual reason for a finding). The best plan is returned: fewest errors,
    then caps too far, then crystals too far, then supply pins left without a cap, then findings, then the shortest wiring (wirelength); the first one on a
    tie. The first pass makes every connector start, the second (MCU trials) stops at the first plan free of findings.
    rules = the student's confirmed physical constraints (constraints.plan_for_board), all keys optional:
      "fixed"    {ref: (x, y, rot)} parts placed first, where they are (mounting holes: they are in "places" too, unlike `keep`)
      "keepouts" [[x0, y0, x1, y1]] board areas no part may enter
      "edge"     {ref: "L"|"R"|"T"|"B"|""} the part goes flush with that edge ("" = any edge), like a connector
      "apart"    [(ref a, ref b, min mm)] the two parts' boxes keep at least that far apart (a hard filter of every candidate place)
      "antenna"  {ref: degrees} the way a radio module's antenna faces at rotation 0: the module goes to an edge, antenna outwards
    NOT USED by place_on since W20 (11/12): a replace plans fresh for repeatability (same inputs -> same board); this is kept for direct callers and tests. Do not pass the board on the table here: it made placement drift (36-39 of 60 parts moved per re-run).
    previous = the records of the last placement (constraint_records): a decoupling cap that was within DECAP_NEAR_MM of its supply pin
    there is first tried at the same offset from that pin, and goes elsewhere only when that place is taken (a re-placement is not
    worse for a cap that could stay as good). poses = {IC ref: (x, y, rot)} where the ICs stood: an IC with such a cap is first tried
    there too (the offset only holds when the IC stands where it stood), the usual search when that place is not free."""
    register_rails(parts)
    rules = rules or {}
    edge_refs = set(rules.get("edge") or {}) | set(rules.get("antenna") or {})
    best, best_key, best_wire = None, None, None

    def settled(plan, key):
        """Nothing more for the MCU trials to fix: no error, no cap or crystal too far, no bare supply pin, no swap, and no finding
        but the role-based near checks (P04), which the key still counts (a plan with fewer is the better one) but which moving the
        MCU does not cure: a load cap that does not fit between the crystal and the MCU stays beyond it at every MCU place, and the
        trials then cost 10 times the first pass for nothing."""
        loose = sum(1 for f in plan.get("findings", []) if not f.get("role_near"))
        return key[:4] == (0, 0, 0, 0) and key[5] == 0 and loose == 0
    for trials in (False, True):
        for shift in range(4 if any(is_connector(p["ref"]) or p["ref"] in edge_refs for p in parts) else 1):
            # the first pass makes every connector start (they are cheap) and keeps, among the plans as good as the best, the one with
            # the shortest wiring: the first clean plan can put a connector on the edge far from the MCU pins its nets go to (a USB-C
            # turned the right way at the bottom while D-/D+ leave the MCU on its right side: three times the routing time)
            plan = _plan_placement(parts, footprints, outline, clearance_mm, keep, connector_dirs, edge_copper_mm, shift,
                                   best_key if trials else None, trials, rules, previous, poses)
            if plan is None:                        # cannot beat the best so far
                continue
            far = sum(1 for f in plan.get("findings", []) if f["level"] == "error")
            xfar = sum(1 for c in plan.get("crystals", []) if c["max_mm"] > XTAL_NEAR_MM)
            key = (len(plan["errors"]), far, xfar, plan.get("bare_pins", 0), len(plan.get("findings", [])), plan.get("decap_swaps", 0))
            wire = wirelength(plan.get("places", []), parts, footprints)
            if best is None or key < best_key or (key == best_key and wire < best_wire - 1e-6):
                best, best_key, best_wire = plan, key, wire
            if trials and settled(plan, key):
                break                               # nothing left to improve
        if settled(best, best_key):
            break
    best.setdefault("findings", [])
    best.setdefault("crystals", [])
    return best


def _plan_placement(parts, footprints, outline, clearance_mm, keep, connector_dirs, edge_copper_mm, shift, bound=None, trials=False, rules=None,
                    previous=None, poses=None):
    """Places every part inside the outline, by its real extent (pads, silkscreen, courtyard, 3D body) plus the strip its designator
    needs, so no two parts and no designator overlap.
    parts: netlist parts [{ref, footprint, pins: [{num, net}]}]; footprints: {footprint name: read_pcblib footprint};
    outline: [x0, y0, x1, y1] mm; clearance_mm: the board's copper clearance rule (parts keep at least this far apart);
    keep: {ref: (x, y, rot)} parts that are already placed and must not move (their boxes are obstacles);
    connector_dirs: {ref: degrees} which way the opening faces at rotation 0 (0 = +x); else read from the footprint (opening_dir).
    Order: connectors flush with an edge (centred along it, turned so the opening faces out, their pads edge_copper_mm inside the
    outline), ICs largest first, then decoupling caps beside the supply pin they serve, then every other part beside the parts it
    shares signal nets with, pulled towards the middle of the board while the board has free area (the ICs are spread out, each keeping a
    halo that only keeps the OTHER ICs away: it never blocks that IC's own caps and crystal, nor the placing of the parts after the ICs). Readable, not optimal.
    Crystals (a Y part, or crystal/xtal/resonator/MHz in its BOM text, whose nets reach MCU oscillator pins by pin name) are placed
    right after the ICs as close as possible to those pins, their load caps (crystal net to GND) next to them; the crystal-to-pin
    distance is reported in "crystals" and a finding says so above XTAL_NEAR_MM (ST AN2867; the threshold is this tool's).
    A decoupling cap whose BOM role names a part goes to that part (decap_hints); without one, small caps go to the supply pins of ICs
    before a regulator's, bulk caps to the regulator first (decap_owners).
    Every supply pin of an IC gets its own nearest decoupling cap while caps are left (smallest value first, so 100 nF is nearest);
    the target is DECAP_NEAR_MM (this tool's threshold) pad to pad, for supply pins by NAME of U parts with more than 4 pads. A regulator's in/out cap has no mm limit: it must sit nearer to the regulator than to any other IC's supply pin on its rail (a warning when it does not). "findings" [{level, ref, text}]: level "error" = a cap that is farther than that (also
    copied into "warnings" as 'placement error: ...', since "errors" stops the placement), "warning" = a supply pin without a cap.
    Returns {"places": [{ref, footprint, x, y, rot, label: [x, y], label_h}], "warnings": [...], "errors": [...], "findings": [...],
    "crystals": [{ref, pins: [{pad, ic, pin, name, mm}], max_mm}]}"""
    errors, warnings, places = [], [], []
    gap = max(GAP_MM, clearance_mm)
    ic_gap = min(gap, max(IC_GAP_MM, clearance_mm - 2 * COURT_MM))       # the two courtyard margins stay between the parts: never closer than the clearance rule
    keep = keep or {}
    rules = rules or {}
    fixed = rules.get("fixed") or {}
    edge_pref = dict(rules.get("edge") or {})
    antenna = dict(rules.get("antenna") or {})
    apart_of = {}                       # ref -> [(other ref, min mm)], both ways round
    for a, b, mm in rules.get("apart") or []:
        apart_of.setdefault(a, []).append((b, mm))
        apart_of.setdefault(b, []).append((a, mm))
    info = {}
    for p in parts:
        fpname = p.get("footprint") or ""
        fp = footprints.get(fpname)
        if fp is None:
            errors.append(f"{p['ref']}: footprint {fpname or '(none)'} is not in the project library")
            continue
        box = footprint_box(fp)
        if box is None:
            errors.append(f"{p['ref']}: footprint {fpname} has no pads")
            continue
        info[p["ref"]] = {"part": p, "fp": fpname, "box": box, "padbox": pads_box(fp), "silk": _silk_box(fp), "pads": _pads_of(p, fp),
                          **dict(zip(("open", "open_src"), opening_guess(fp, p) if is_connector(p["ref"]) else (opening_dir(fp), "outline"))),
                          "names": {str(q.get("num", q.get("number", ""))): str(q.get("name") or "") for q in p.get("pins", [])},
                          "reg": is_regulator(p, fpname), "ldo": is_regulator(p, fpname) and not is_switcher(p)}
    if errors:
        return {"places": [], "warnings": warnings, "errors": errors}
    board = (outline[2] - outline[0]) * (outline[3] - outline[1])
    here = (outline[2] - outline[0], outline[3] - outline[1])
    fit = board_fit([i["part"] for i in info.values() if not i["part"].get("mech")], here, footprints)     # THE coverage function (BOM parts, library courtyards)
    area = fit["area"] if fit else 0.0
    bigger = recommend_size(area, here) if board > 0 else None
    if board > 0 and area / board < LOW_FILL:          # plenty of area: a bigger board is not the answer, the shape or a keep-out is
        figures = (f" (the {len(info)} parts need only about {area:.0f} mm2 of the {board:.0f} mm2 board, {100 * area / board:.0f}%: "
                   "the area is enough, so the cause is the shape of the board or a keep-out, not its size)")
    else:
        # E2E 21/12: "451 mm2 of the 875 mm2 board, 52%" read as if the parts fit. The parts' own outlines are only part of what a board
        # needs: the space between them and for the tracks comes on top, which is why the place search found no room
        figures = (f" (the footprints of the {len(info)} parts alone cover about {area:.0f} mm2, {100 * area / board:.0f}% of the {board:.0f} mm2 board; "
                   "with the space between them and for the tracks they do not fit"
                   + (f"; try about {bigger[0]:g} x {bigger[1]:g} mm)" if bigger else ")"))
    no_room_offer = bigger if bigger and board > 0 and area / board >= LOW_FILL else None      # a size that helps: offered on the refusal's button
    if area > MAX_FILL * board:
        return {"places": [], "warnings": warnings, "size_offer": bigger, "errors": [
            f"the parts need {area:.0f} mm2 (pads, silkscreen, 3D body) and the board outline is {size_words(here)}, so {100 * area / board:.0f}% "
            f"would be covered: no room left for tracks; make the board bigger (at least {size_words(bigger)}) or use fewer parts"]}

    placed = {}
    grid = {}                           # obstacle boxes by 2 mm cell: a candidate is only compared with the boxes near it
    rboxes = {}                         # (ref, rot) -> the part box turned

    def cells(b, pad):
        return [(i, j) for i in range(math.floor((b[0] - pad) / _CELL), math.floor((b[2] + pad) / _CELL) + 1)
                for j in range(math.floor((b[1] - pad) / _CELL), math.floor((b[3] + pad) / _CELL) + 1)]

    def add_obstacle(b):
        for c in cells(b, 0.0):
            grid.setdefault(c, []).append(b)

    def drop_obstacle(b):
        for c in cells(b, 0.0):
            grid[c] = [o for o in grid[c] if o is not b]

    near_box = [None]                   # while the crystal and caps beside an IC are chosen: the courtyard of that IC, which they may stand `ic_gap` from

    def blocked(x0, y0, x1, y1):
        """True when the box is closer than `gap` to an obstacle (the same test as _hit(box, o, gap) for every obstacle; `ic_gap` for the
        courtyard in near_box)."""
        nb = near_box[0]
        for i in range(math.floor((x0 - gap) / _CELL), math.floor((x1 + gap) / _CELL) + 1):
            for j in range(math.floor((y0 - gap) / _CELL), math.floor((y1 + gap) / _CELL) + 1):
                for o in grid.get((i, j), ()):
                    g = ic_gap if o is nb else gap
                    if x0 < o[2] + g and o[0] < x1 + g and y0 < o[3] + g and o[1] < y1 + g:
                        return True
        return False

    def full_box(ref, rot, x, y, side):
        rb = rboxes.get((ref, rot))
        if rb is None:
            rb = rboxes[ref, rot] = rot_box(info[ref]["box"], rot)
        b = _moved(rb, x, y)
        return b, _label_rect(b, ref, side)

    def commit(ref, x, y, rot, side="top"):
        b, lab = full_box(ref, rot, x, y, side)
        add_obstacle(b)                 # two boxes, not their union: a designator strip over an IC's width must not wall off its pins
        add_obstacle(lab)
        placed[ref] = {"x": x, "y": y, "rot": rot, "box": b, "label": lab}

    for ref, (x, y, rot) in keep.items():
        if ref in info:
            commit(ref, x, y, rot)
    for ref, (x, y, rot) in fixed.items():          # mounting holes: placed first, kept in the plan's "places"
        if ref in info:
            commit(ref, x, y, rot)
    for kb in rules.get("keepouts") or []:          # a keep-out is walled off like a part; the label strip of nothing is needed
        add_obstacle([kb[0], kb[1], kb[2], kb[3]])      # blocked() keeps `gap` from every obstacle already

    def fit_sides(ref, rot, x, y, edge):
        """The sides of the designator that fit at this place (top, bottom, left, right: a generator; none: the part does not fit).
        Same arithmetic as _moved / _label_rect / _union / _inside."""
        rb = rboxes.get((ref, rot))
        if rb is None:
            rb = rboxes[ref, rot] = rot_box(info[ref]["box"], rot)
        bx0, by0, bx1, by1 = rb[0] + x, rb[1] + y, rb[2] + x, rb[3] + y
        w, h = label_size(ref)
        cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
        ox0, oy0, ox1, oy1 = outline[0] + edge, outline[1] + edge, outline[2] - edge, outline[3] - edge
        if bx0 < ox0 or bx1 > ox1 or by0 < oy0 or by1 > oy1 or blocked(bx0, by0, bx1, by1):
            return
        for other, mm in apart_of.get(ref, ()):      # keep_apart: a hard filter, whichever of the two is placed second
            o = placed.get(other)
            if o and _box_gap((bx0, by0, bx1, by1), o["box"]) < mm:
                return
        for side in ("top", "bottom", "left", "right"):
            if side == "top":
                lx0, ly0, lx1, ly1 = cx - w / 2, by1 + LABEL_GAP, cx + w / 2, by1 + LABEL_GAP + h
            elif side == "bottom":
                lx0, ly0, lx1, ly1 = cx - w / 2, by0 - LABEL_GAP - h, cx + w / 2, by0 - LABEL_GAP
            elif side == "left":
                lx0, ly0, lx1, ly1 = bx0 - LABEL_GAP - w, cy - h / 2, bx0 - LABEL_GAP, cy + h / 2
            else:
                lx0, ly0, lx1, ly1 = bx1 + LABEL_GAP, cy - h / 2, bx1 + LABEL_GAP + w, cy + h / 2
            if lx0 >= ox0 and lx1 <= ox1 and ly0 >= oy0 and ly1 <= oy1 and not blocked(lx0, ly0, lx1, ly1):
                yield side

    def free(ref, rot, x, y, edge):
        """The first side of the designator that fits (top first), or None."""
        return next(fit_sides(ref, rot, x, y, edge), None)

    def find(ref, tx, ty, edge=EDGE_MM, rots=(0, 90, 180, 270), rmax=None):
        rmax = rmax or max(outline[2] - outline[0], outline[3] - outline[1])
        n = int(rmax / STEP_MM)
        best = None
        for k in range(0, n + 1):                       # rings of growing radius, so the first hit is the nearest
            r = k * STEP_MM
            cands = [(tx, ty)] if k == 0 else _ring(tx, ty, r)
            for x, y in cands:
                x, y = round(x / STEP_MM) * STEP_MM, round(y / STEP_MM) * STEP_MM
                for rot in rots:
                    side = free(ref, rot, x, y, edge)
                    if side:
                        d = math.hypot(x - tx, y - ty)
                        if best is None or d < best[0]:
                            best = (d, x, y, rot, side)
            if best and best[0] <= r:
                return best[1:]
        return best[1:] if best else None

    def centre(ref):
        b = placed[ref]["box"]
        return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2

    def pad_xy(ref, pad):
        px, py, _ = info[ref]["pads"][pad]
        rx, ry = rot_point(px, py, placed[ref]["rot"])
        return placed[ref]["x"] + rx, placed[ref]["y"] + ry

    todo = [r for r in info if r not in placed]
    upright = {r for r in info if is_connector(r) and r not in edge_pref and r not in antenna and r not in (connector_dirs or {})
               and is_vertical_header(footprints.get(info[r]["fp"]), info[r]["part"])}      # no opening: it goes where its nets are, like any part
    conns = sorted([r for r in todo if (is_connector(r) and r not in upright) or r in edge_pref or r in antenna], key=lambda r: -_area(info[r]))
    esd_on_path = esd_paths(parts)             # ESD parts go by their connector, after the connectors, not as ICs round the middle
    cap_of_conn = connector_cap_hints(parts)   # caps whose BOM role names a connector: beside that connector
    ics = sorted([r for r in todo if r not in conns and r not in esd_on_path and re.match(r"^(?:U|IC|Q|M|MOD)\d", r, re.I)],
                 key=lambda r: -_area(info[r]))
    rest = [r for r in todo if r not in conns and r not in ics]
    cx, cy = (outline[0] + outline[2]) / 2, (outline[1] + outline[3]) / 2
    # spread: the search for a free place runs outwards from the target and takes the nearest one, so with nothing else pulling, the
    # parts pack tight round the first placed (a connector on an edge) and leave the rest of the board empty, and the router has no
    # channels. Two pulls: targets are drawn towards the board middle (MIDDLE_PULL of the way, always), and every IC keeps a margin round it that
    # grows with the free area per IC (SPREAD_FILL of the board shared by the ICs), up to SPREAD_MAX_MM.
    ic_cell = board * SPREAD_FILL / max(1, len(ics))

    def toward_middle(tgt):
        """The cluster is drawn towards the middle of the board instead of crowding the connector."""
        return tgt[0] + (cx - tgt[0]) * MIDDLE_PULL, tgt[1] + (cy - tgt[1]) * MIDDLE_PULL

    def spread_mm(ref):
        """Extra margin round an IC: half the difference between the side of its share of the board and its own side."""
        return min(SPREAD_MAX_MM, max(0.0, (math.sqrt(ic_cell) - math.sqrt(_area(info[ref]))) / 2))

    # 1. connectors: flush with an edge, centred along it, opening turned outwards, pads kept edge_copper_mm from the edge
    sides = [("B", 270), ("L", 180), ("R", 0), ("T", 90)]
    cursor = {}

    def along_size(ref, s):
        """How much of edge `s` the connector takes (its box or label along the edge) with its opening turned outwards."""
        face = {"B": 270, "L": 180, "R": 0, "T": 90}[s]
        turned = is_connector(ref) or ref in antenna
        b = rot_box(info[ref]["box"], (face - (antenna.get(ref, (connector_dirs or {}).get(ref, info[ref]["open"])) or 0)) % 360 if turned else 0)
        return (b[3] - b[1]) if s in "LR" else max(b[2] - b[0], label_size(ref)[0])

    held = {s: [r for r in conns if edge_pref.get(r) == s] for s, _ in sides}       # several parts held on one edge are centred as a group
    for n, ref in enumerate(conns):
        done = False
        face0 = antenna.get(ref, (connector_dirs or {}).get(ref, info[ref]["open"]))
        turned = is_connector(ref) or ref in antenna            # a part that is only asked to sit at an edge keeps its rotation
        want = edge_pref.get(ref) or ""
        for s, face in [sf for sf in sides[(n + shift) % 4:] + sides[:(n + shift) % 4] if not want or sf[0] == want]:
            rot = (face - (face0 or 0)) % 360 if turned else 0
            b = rot_box(info[ref]["box"], rot)
            pb = rot_box(info[ref]["padbox"], rot)
            eb = rot_box(info[ref]["silk"], rot) if info[ref]["silk"] else pb                # no silkscreen: the copper again, nothing more is asked
            silk = edge_copper_mm + SILK_EDGE_MM if info[ref]["silk"] else edge_copper_mm
            w, h = b[2] - b[0], b[3] - b[1]
            lw = max(w, label_size(ref)[0])
            horizontal = s in "LR"
            span = (outline[3] - outline[1]) if horizontal else (outline[2] - outline[0])
            size = (h if horizontal else lw) if horizontal else lw
            mates = held[s] if want == s and len(held[s]) > 1 else [ref]
            group = sum(along_size(r, s) for r in mates) + gap * (len(mates) - 1)
            first = max(0.0, (span - max(size, group)) / 2)
            starts = [first] if s not in cursor else []
            starts += _slide(cursor.get(s, 0.0), span - size)
            if s in cursor:
                starts += _slide(0.0, min(cursor[s], span - size))        # past the others did not fit: the room before them
            for c in starts:
                along = round(c / STEP_MM) * STEP_MM
                if horizontal:
                    x = outline[0] - b[0] if s == "L" else outline[2] - b[2]
                    y = outline[1] + along - b[1]
                    pbx, ebx = _moved(pb, x, y), _moved(eb, x, y)
                    d = (max(0.0, outline[0] + edge_copper_mm - pbx[0], outline[0] + silk - ebx[0]) if s == "L"
                         else -max(0.0, pbx[2] - (outline[2] - edge_copper_mm), ebx[2] - (outline[2] - silk)))
                    x += d
                else:
                    y = outline[1] - b[1] if s == "B" else outline[3] - b[3]
                    x = outline[0] + along - b[0] - (lw - w) / 2
                    pbx, ebx = _moved(pb, x, y), _moved(eb, x, y)
                    d = (max(0.0, outline[1] + edge_copper_mm - pbx[1], outline[1] + silk - ebx[1]) if s == "B"
                         else -max(0.0, pbx[3] - (outline[3] - edge_copper_mm), ebx[3] - (outline[3] - silk)))
                    y += d
                side = free(ref, rot, x, y, -1e-6)
                if side:
                    commit(ref, x, y, rot, side)
                    whole = _union([placed[ref]["box"], placed[ref]["label"]])
                    cursor[s] = ((whole[1] if horizontal else whole[0]) - (outline[1] if horizontal else outline[0])
                                 + (whole[3] - whole[1] if horizontal else whole[2] - whole[0]) + gap)
                    done = True
                    break
            if done:
                break
        if not done:
            errors.append(f"{ref}: no room for the connector on " + (f"the {_EDGE_NAME[want]} edge" if want else "an edge") + " of the board")

    caps = [r for r in rest if _decap_rail(info[r]) and r not in cap_of_conn]
    caps.sort(key=lambda r: _farads_or_inf(info[r]))     # smallest value first: the 100 nF gets the pin's nearest place (stable: BOM order on a tie)
    hints = decap_hints(parts)                  # cap -> the pins of the part its BOM role names
    prefs = decap_pin_prefs(parts)              # cap -> the supply pin its role writes (where it goes first, no finding)
    owners = decap_owners(parts, hints)         # cap -> the only ICs it may go to

    def may(c, ic):
        return c not in owners or ic in owners[c]

    # previous/poses: NOT USED by place_on since W20 (11/12): a replace plans fresh for repeatability (same inputs -> same board); this is kept for direct callers and tests. Do not pass the board on the table here: it made placement drift (36-39 of 60 parts moved per re-run).
    prior = {}          # cap -> (IC, pad, (dx, dy) of its rail pad from that pin pad, (dx, dy) of its other pad): where it stood within reach last time
    for c in caps + sorted(cap_of_conn):
        r = (previous or {}).get(c)
        if (isinstance(r, dict) and r.get("kind") == "decap" and r.get("ic") in info and str(r.get("pin")) in info[r["ic"]]["pads"]
                and isinstance(r.get("mm"), (int, float)) and r["mm"] <= (r.get("limit") or DECAP_NEAR_MM) + DECAP_TOL_MM and r.get("off") and r.get("gnd")):
            prior[c] = (r["ic"], str(r["pin"]), tuple(r["off"]), tuple(r["gnd"]))
    last_pose = {r: tuple(v) for r, v in (poses or {}).items() if r in info and isinstance(v, (list, tuple)) and len(v) == 3}
    findings = []
    crystals = []
    all_ics = [r for r in info if is_ic_ref(r)]          # kept ones too; Q parts are not ICs here

    def checked_ic(o):
        """The per-pin rule applies to U/IC parts with more than 4 pads that are not regulators (a regulator is judged by decap_role_findings, not per pin)."""
        return len(info[o]["pads"]) > 4 and not info[o]["reg"]

    def pin_ok(o, pad):
        """A pin a decoupling cap may be placed for: a supply pin by NAME (VDD, VCC, VBAT, VCAP...; a regulator's in/out pins too). A pin
        tied to the rail but named RESET/EN/CE is not one. Pins without a name (a hand-made netlist) all count, as they always did."""
        name = info[o]["names"].get(pad, "").strip()
        return not name or is_supply_pin_name(name) or (info[o]["reg"] and bool(_REG_PIN.match(name)))

    # crystals: a crystal part whose nets reach MCU oscillator pins (by pin name), directly or through a series resistor (Rext); its load
    # caps are the caps between the crystal-side nets and GND
    xtals, loads = {}, {}
    two_pads = {r: i for r, i in info.items() if re.match(r"^R\d", r, re.I) and len(i["pads"]) == 2}

    def osc_pins(net):
        return [(o, opad) for o in all_ics for opad, (_, _, onet) in info[o]["pads"].items()
                if onet == net and is_osc_pin(info[o]["names"].get(opad))]

    def series_osc(net):
        """Oscillator pins reached from `net` through a series resistor (Rext): the crystal still belongs to that pin."""
        out = []
        for ri in two_pads.values():
            ps = list(ri["pads"].values())
            for a, b in (ps, ps[::-1]):
                if a[2] == net and b[2] and not is_gnd(b[2]):
                    out += osc_pins(b[2])
        return out

    for r in rest:
        if r in caps or not is_crystal(info[r]["part"], len(info[r]["pads"])):
            continue
        links = []
        for pad, (_, _, net) in info[r]["pads"].items():
            if not net or is_gnd(net):
                continue
            direct = osc_pins(net)
            via = [] if direct else series_osc(net)
            links += [(pad, o, opad, net) for o, opad in direct + via]
        if links:
            xtals[r] = links
    for c in rest:
        if c in caps or c in xtals or not re.match(r"^C\d", c, re.I) or len(info[c]["pads"]) != 2:
            continue
        pads = info[c]["pads"]
        for yref, links in xtals.items():
            for lnet in {l[3] for l in links}:
                sig = [p for p, (_, _, n) in pads.items() if n == lnet]
                gnd = [p for p, (_, _, n) in pads.items() if is_gnd(n)]
                if len(sig) == 1 and len(gnd) == 1 and c not in loads:
                    loads[c] = (yref, sig[0], lnet)
    others = [r for r in rest if r not in caps and r not in xtals and r not in loads]

    assigned = {}       # (IC, supply net) -> decoupling caps already given to it: caps spread one per IC before a second one goes to the same IC
    pin_caps = {}       # (IC, pad) -> decoupling caps already given to that supply pin
    cap_pin = {}        # decoupling cap -> (IC, pad) it was placed for
    ROTS = (0, 90, 180, 270)

    def pad_abs(ref, pad, x, y, rot):
        px, py, _ = info[ref]["pads"][pad]
        rx, ry = rot_point(px, py, rot)
        return x + rx, y + ry

    def near_places(ref, targets, cost_cap, step=STEP_MM, all_sides=False):
        """The free places by pad distance, cheapest first (a generator): targets [(pad of ref, (x, y) it should be next to)]; every grid
        point and turn around them is costed (sum of pad-to-target distances), those that cost at most cost_cap are tried in order of
        cost. Yields (x, y, rot, side, cost); all_sides: one for every side of the designator that fits, not the first only."""
        tx = sum(t[1][0] for t in targets) / len(targets)
        ty = sum(t[1][1] for t in targets) / len(targets)
        gx, gy = round(tx / step) * step, round(ty / step) * step
        n = int((cost_cap + 3.0) / len(targets) / step) + 1
        offs = [[rot_point(info[ref]["pads"][pad][0], info[ref]["pads"][pad][1], rot) for pad, _ in targets] for rot in ROTS]
        cands = []
        if len(targets) == 1:                   # one target: only the rows and columns that can be within cost_cap are costed
            t = targets[0][1]
            for k, rot in enumerate(ROTS):
                ox, oy = offs[k][0]
                for i in range(-n, n + 1):
                    x = gx + i * step
                    dx = x + ox - t[0]
                    if abs(dx) > cost_cap + 1e-6:
                        continue
                    h = math.sqrt(max(0.0, cost_cap * cost_cap - dx * dx)) + 1e-6
                    for j in range(max(-n, math.floor((t[1] - oy - h - gy) / step)), min(n, math.ceil((t[1] - oy + h - gy) / step)) + 1):
                        y = gy + j * step
                        cost = math.hypot(dx, y + oy - t[1])
                        if cost <= cost_cap:
                            cands.append((cost, x, y, rot))
        else:
            for i in range(-n, n + 1):
                for j in range(-n, n + 1):
                    x, y = gx + i * step, gy + j * step
                    for k, rot in enumerate(ROTS):
                        cost = 0.0
                        for (ox, oy), (_, t) in zip(offs[k], targets):
                            cost += math.hypot(x + ox - t[0], y + oy - t[1])
                        if cost <= cost_cap:
                            cands.append((cost, x, y, rot))
        cands.sort()
        for cost, x, y, rot in cands:
            for side in fit_sides(ref, rot, x, y, EDGE_MM):
                yield x, y, rot, side, cost
                if not all_sides:
                    break

    def find_near(ref, targets, cost_cap, step=STEP_MM):
        """The cheapest free place of near_places, or None."""
        return next(near_places(ref, targets, cost_cap, step), None)

    def prior_entry(ref, ic, pad):
        """The place of a cap at the offset from the pin it had last time (see `prior`): (x, y, rot, side, mm) when the cap fits there
        (a turn that puts both pads where they were, free of other parts and inside the board), else None."""
        ic0, pad0, off, gnd = prior[ref]
        if ic not in placed or ic != ic0 or pad != pad0:
            return None
        rail = _decap_rail(info[ref])
        rp = next(p for p, (_, _, n) in info[ref]["pads"].items() if n == rail)
        op = next((p for p in info[ref]["pads"] if p != rp), None)
        if op is None:
            return None
        tx, ty = pad_xy(ic, pad)
        for rot in ROTS:
            rx, ry = rot_point(info[ref]["pads"][rp][0], info[ref]["pads"][rp][1], rot)
            ox, oy = rot_point(info[ref]["pads"][op][0], info[ref]["pads"][op][1], rot)
            x, y = tx + off[0] - rx, ty + off[1] - ry
            if abs(x + ox - (tx + gnd[0])) > 0.06 or abs(y + oy - (ty + gnd[1])) > 0.06:
                continue
            side = free(ref, rot, x, y, EDGE_MM)
            if side:
                return x, y, rot, side, math.hypot(off[0], off[1])
        return None

    def place_cap(ref, only=None):
        """(target (IC, pad) or None, free place) of a decoupling cap. With `only` = (IC, pad) the cap is for that pin alone (pad None:
        for any pin of that IC) and only the places within DECAP_NEAR_MM of it are accepted: none gives (None, None) and nothing is recorded. The candidates are the supply pins of its net (pin_ok); the cap's
        rail pad is put as near the pin pad as it goes (find_near: the places next to the pin come first, within DECAP_NEAR_MM +
        DECAP_WINDOW_MM). Pins that have no cap yet are tried first (every pin gets its own cap while caps are left; PIN_SHARE_MM),
        the pin with the lowest score wins: pad distance + CAP_SHARE_MM for each cap its IC already has. Only when no pin has a place
        within the window does the old ring search run, for one pin. No IC pin on the rail: the middle of what it shares nets with."""
        rail = _decap_rail(info[ref])
        rp = next(p for p, (_, _, n) in info[ref]["pads"].items() if n == rail)
        others_ = []                # pins this cap may take only when none of its own is within reach
        if ref in hints:
            pins = [(*pad_xy(o, n), o, n) for o, n in hints[ref] if o in placed and n in info[o]["pads"]]
        else:
            every = _decap_pins(ref, info, placed, pad_xy, pin_ok)
            pins = [p for p in every if may(ref, p[2])] or every
            others_ = [p for p in every if p not in pins]
        if only:
            pins = [p for p in pins if p[2] == only[0] and only[1] in (None, p[3])]
            others_ = []
        if not pins:
            return None, (None if only else find(ref, *_target(ref, info, placed, centre, (cx, cy))))
        if ref in prior:                 # it was within reach of this pin last time: the same offset first, the usual search only when that is taken
            fewest = min(pin_caps.get((i, p), 0) for _, _, i, p in pins)      # but not while another pin of the cap has fewer caps (a bare pin first)
            for _, _, ic, pad in pins:
                h = prior_entry(ref, ic, pad) if (ic, pad) == prior[ref][:2] and pin_caps.get((ic, pad), 0) <= fewest else None
                if h:
                    assigned[ic, rail] = assigned.get((ic, rail), 0) + 1
                    pin_caps[ic, pad] = pin_caps.get((ic, pad), 0) + 1
                    return (ic, pad), h[:4]
        best, best_far = None, None
        for group, cnt in [(g, c) for g in (pins, others_) for c in sorted({pin_caps.get((ic, pad), 0) for _, _, ic, pad in g})]:
            for x, y, ic, pad in group:
                if pin_caps.get((ic, pad), 0) != cnt:
                    continue
                h = find_near(ref, [(rp, (x, y))], DECAP_NEAR_MM + DECAP_WINDOW_MM, step=FINE_STEP_MM)
                if h is None:
                    continue
                score = h[4] + CAP_SHARE_MM * assigned.get((ic, rail), 0)
                if h[4] <= DECAP_NEAR_MM + DECAP_TOL_MM:
                    if best is None or score < best[0] - 1e-9:
                        best = (score, h, ic, pad)
                elif group is pins and (best_far is None or score < best_far[0] - 1e-9):
                    best_far = (score, h, ic, pad)         # a place, but farther than DECAP_NEAR_MM: only when no pin has a better one
            if best:
                break
        if best is None and only:
            return None, None
        best = best or best_far
        if best is None:                 # nothing within the window: the nearest free place by the ring search, for the first free pin only
            x, y, ic, pad = min(pins, key=lambda p: (pin_caps.get((p[2], p[3]), 0), assigned.get((p[2], rail), 0)))
            h = find(ref, x, y)
            if h is None:
                return None, None
            ax, ay = pad_abs(ref, rp, h[0], h[1], h[2])
            best = (0.0, (*h, math.hypot(ax - x, ay - y)), ic, pad)
        _, h, ic, pad = best
        assigned[ic, rail] = assigned.get((ic, rail), 0) + 1
        pin_caps[ic, pad] = pin_caps.get((ic, pad), 0) + 1
        return (ic, pad), h[:4]

    done_x = set()
    todo_loads = []

    def record_crystal(yref, links):
        """The distance of a placed crystal to the oscillator pins it connects to (a finding above XTAL_NEAR_MM), its load caps to do."""
        pins = []
        for pad, o, opad, _ in links:
            if o in placed:
                (ax, ay), (bx, by) = pad_xy(yref, pad), pad_xy(o, opad)
                pins.append({"pad": pad, "ic": o, "pin": opad, "name": info[o]["names"].get(opad, ""), "mm": round(math.hypot(ax - bx, ay - by), 2)})
        far = max(pins, key=lambda q: q["mm"])
        crystals.append({"ref": yref, "pins": pins, "max_mm": far["mm"]})
        if far["mm"] > XTAL_NEAR_MM:
            text = (f"{yref} is {far['mm']:.1f} mm from {far['ic']} pin {far['pin']} {far['name']}; place the crystal as close as possible "
                    f"(ST AN2867, Oscillator design guide); {XTAL_NEAR_MM:g} mm is this tool's check threshold")
            fx, fy = pad_xy(far["ic"], far["pin"])
            crowd = sorted(r for r in placed if r not in (yref, far["ic"]) and r in info and any(
                math.hypot(pad_xy(r, q)[0] - fx, pad_xy(r, q)[1] - fy) <= XTAL_NEAR_MM for q in info[r]["pads"]))
            text += (f"; {len(crowd)} other part(s) already sit within {XTAL_NEAR_MM:g} mm of that pin ({', '.join(crowd[:5])}{', ...' if len(crowd) > 5 else ''})"
                     if crowd else "; no free place was found beside the pins")
            findings.append({"level": "warning", "ref": yref, "text": text})
            warnings.append(Warn("other", text))
        todo_loads.append((yref, links))

    def place_crystals(force=False):
        """Crystals that have no place yet, as close as possible to the MCU oscillator pins they connect to (the cheapest free place,
        or the nearest by the ring search), once every IC they connect to is placed (force: with the ones that are placed)."""
        for yref, links in xtals.items():
            if yref in done_x or (not force and any(o not in placed for _, o, _, _ in links)):
                continue
            done_x.add(yref)
            targets = [(pad, pad_xy(o, opad)) for pad, o, opad, _ in links if o in placed]
            if not targets:
                continue
            hit = find_near(yref, targets, len(targets) * (XTAL_NEAR_MM + 3.0))     # bounded: farther than this the ring search below runs once
            if hit is None:
                tgt = (sum(t[1][0] for t in targets) / len(targets), sum(t[1][1] for t in targets) / len(targets))
                hit = find(yref, *tgt)
            if hit is None:
                errors.append(f"{yref}: no free place inside the board; make the board bigger{figures}")
                continue
            commit(yref, *hit[:3], side=hit[3])
            record_crystal(yref, links)

    def entry(ref, x, y, rot, side, cost):
        """A candidate place for solve(): (cost, x, y, rot, side, part box, designator box, the two together)."""
        b, lab = full_box(ref, rot, x, y, side)
        return cost, x, y, rot, side, b, lab, _union([b, lab])

    def solve(doms, keep=(), first=(), budget=CSP_TRIES):
        """Places for a set of parts that must not touch each other: doms [domain]; a domain is the candidate places of one part
        [entry(...)], best first. Depth first with forward checking (a choice that leaves another part no candidate is dropped at once)
        and the part with the fewest candidates left first, within a budget of `budget` choices (CSP_TRIES; so it gives the same answer every
        time). `first` = indices of crystals: they choose first and are the last to be left out (their limit is the harder one).
        `keep` = indices of caps that stood within reach last time and have that place first among their candidates: after the
        crystals they choose before the others (a cap may not lose the place it had to a part that has others) and are left out
        after the others. When no place is found for every part, the part that most often was left without a candidate is left
        out and the search starts again. Returns {index of the part: its entry} for as many parts as it found places for."""
        def clash(e, f):
            u, v = e[7], f[7]
            if u[0] >= v[2] + gap or v[0] >= u[2] + gap or u[1] >= v[3] + gap or v[1] >= u[3] + gap:
                return False
            for a, al in ([(e[5], e[6])] + [(q[5], q[6]) for q in e[8]]) if len(e) > 8 else [(e[5], e[6])]:       # a group (a crystal with its load caps)
                for b, bl in ([(f[5], f[6])] + [(q[5], q[6]) for q in f[8]]) if len(f) > 8 else [(f[5], f[6])]:     # is every box of it
                    if _hit(a, b, gap) or _hit(a, bl, gap) or _hit(al, b, gap) or _hit(al, bl, gap):
                        return True
            return False

        skipped, best_all = set(), {}
        for _ in range(len(doms) + 1):
            tries, chosen, best, wipes = [budget], {}, {}, {}

            def rec(cur):
                if not cur:
                    return True
                i = min(cur, key=lambda k: (k not in first, k not in keep, len(cur[k]), k))
                rest = {k: v for k, v in cur.items() if k != i}
                for e in cur[i]:
                    tries[0] -= 1
                    if tries[0] < 0:
                        return False
                    nxt = {}
                    for k, v in rest.items():
                        nd = [f for f in v if not clash(e, f)]
                        if not nd:
                            wipes[k] = wipes.get(k, 0) + 1
                            break
                        nxt[k] = nd
                    else:
                        chosen[i] = e
                        if len(chosen) > len(best):
                            best.clear()
                            best.update(chosen)
                        if rec(nxt):
                            return True
                        del chosen[i]
                return False

            full = rec({i: d for i, d in enumerate(doms) if i not in skipped})
            if len(best) > len(best_all):
                best_all = dict(best)
            if full or len(skipped) >= len(doms):
                break
            hard = [k for k in wipes if k not in skipped]
            if not hard:
                break
            skipped.add(max(hard, key=lambda k: (k not in first, k not in keep, wipes[k], -k)))
        return best_all

    def fan_bands(pitches=FANOUT_PITCHES):
        """The fan-out band of every placed fine-pitch IC: the box of its pads, grown by `pitches` pitches. A pin of such an IC needs room
        to leave its pad (a via, a track beside it, and a channel along the row to the gaps between parts): a part in the band walls the
        neighbouring pins off. The decoupling caps and the crystal keep out of the narrow one, every other part out of the wide one
        (unless the board is too full)."""
        out = []
        for o in placed:
            if o not in ics or o in band_cache and band_cache[o] is None:
                continue
            if o not in band_cache:
                pts = sorted(set((round(x, 3), round(y, 3)) for x, y, _ in info[o]["pads"].values()))
                pitch = min((math.hypot(a[0] - b[0], a[1] - b[1]) for i, a in enumerate(pts) for b in pts[i + 1:]), default=None)
                band_cache[o] = pitch if pitch is not None and pitch <= FANOUT_PITCH_MM else None
            if band_cache[o] is None:
                continue
            pb = _moved(rot_box(info[o]["padbox"], placed[o]["rot"]), placed[o]["x"], placed[o]["y"])
            d = pitches * band_cache[o]
            out.append([pb[0] - d, pb[1] - d, pb[2] + d, pb[3] + d])
        return out

    band_cache = {}

    def neighbourhood_solution(ic):
        """Right after an IC is placed: the crystal (and the decoupling caps of its supply pins) beside it, all at once, before anything
        else can take the room there. Every named supply pin gets a cap, the smallest values first, and then each rail's caps in proportion
        to this IC's share of the rail's supply pins (a rail with one pin here and two caps gives both to it). Candidates: the crystal
        within XTAL_NEAR_MM of every oscillator pin, a cap within DECAP_NEAR_MM of its pin (pad to pad), every free place and turn on
        the grid; solve() finds places that do not touch. What it cannot place is left to the later steps. Returns how many of the
        crystals and caps it wanted to place it found no place for."""
        parts_out, doms_out = [], []
        parts_all, doms_all = [], []
        xt = {}                                     # crystal -> (its links, its targets): for the places beyond XTAL_NEAR_MM, see relaxed()
        keep_out, keep_all = set(), set()           # the indices of the caps that have the place they had last time as their first candidate
        bands = fan_bands()
        wanted = 0
        for yref, links in xtals.items():
            if yref in done_x or any(o not in placed for _, o, _, _ in links):
                continue
            wanted += 1
            targets = [(pad, pad_xy(o, opad)) for pad, o, opad, _ in links]
            dom = []
            for x, y, rot, side, cost in near_places(yref, targets, len(targets) * XTAL_NEAR_MM, all_sides=True):
                if all(math.hypot(pad_abs(yref, pad, x, y, rot)[0] - t[0], pad_abs(yref, pad, x, y, rot)[1] - t[1]) <= XTAL_NEAR_MM
                       for pad, t in targets):
                    e = entry(yref, x, y, rot, side, cost)
                    if not any(_hit(e[5], r, 0) for r in bands):
                        dom.append(e)
                        if len(dom) >= CSP_DOMAIN:
                            break
            xt[yref] = (links, targets)
            if dom and any(cy == yref for cy, _, _ in loads.values()):
                dom = group_domain(yref, links, dom) + dom          # the crystal with its load caps first, the crystal alone after (its caps then come later)
            if dom:
                item = ("x", yref, links)
                parts_out.append(item)
                doms_out.append(dom)
                parts_all.append(item)
                doms_all.append(dom)
        for net in sorted({n for _, _, n in info[ic]["pads"].values() if is_rail(n)}):
            mine = [p for p, (_, _, n) in info[ic]["pads"].items() if n == net and info[ic]["names"].get(p, "").strip() and pin_ok(ic, p)]
            if not mine:
                continue
            def _nonbulk(c):
                f = cap_farads(part_value(info[c]["part"]))
                return f is None or f <= BULK_F
            def _pins_on(o):
                return [p for p, (_, _, n) in info[o]["pads"].items() if n == net and info[o]["names"].get(p, "").strip() and pin_ok(o, p)]
            def _ic_slots(o):
                n = len(_pins_on(o))
                return min(1, n) if info[o]["reg"] else n
            def _ded_nonbulk(o):
                return sum(1 for c in caps if c not in placed and _decap_rail(info[c]) == net and owners.get(c) == {o} and _nonbulk(c))
            dedicated = [c for c in caps if c not in placed and _decap_rail(info[c]) == net and c in owners and owners[c] == {ic}
                         and (c in hints or _nonbulk(c) or info[ic]["reg"])]
            shared = [c for c in caps if c not in placed and c not in dedicated and _decap_rail(info[c]) == net and may(c, ic)
                      and _nonbulk(c)]
            if not dedicated and not shared:
                continue
            def _mine_first(c):             # the caps that stood at this IC last time first, those that stood at another IC last
                return 0 if c in prior and prior[c][0] == ic else 2 if c in prior else 1                           # (their own IC takes them)
            shared = sorted(shared, key=_mine_first)
            shared_hinted = [c for c in shared if c in hints]
            shared_free = [c for c in shared if c not in hints]
            my_need = _ic_slots(ic)
            unplaced_h = [o for o in info if o != ic and o not in placed and is_ic_ref(o) and _ic_slots(o) > 0
                          and any(o in owners.get(c, ()) for c in shared_hinted)]
            other_h = sum(_ic_slots(o) for o in unplaced_h)
            if info[ic]["reg"]:
                take_h = min(my_need, max(0, len(shared_hinted) - other_h))
            else:
                reserve_h = other_h if len(shared_hinted) >= my_need + other_h else len(unplaced_h)
                take_h = min(my_need, max(0, len(shared_hinted) - reserve_h))
                if len(shared_hinted) > my_need + other_h:
                    take_h = max(take_h, min(len(shared_hinted) - other_h, -(-len(shared_hinted) * my_need // max(1, my_need + other_h))))
            my_unmet = max(0, my_need - _ded_nonbulk(ic) - take_h)
            unplaced_f = [o for o in info if o != ic and o not in placed and is_ic_ref(o)
                          and max(0, _ic_slots(o) - _ded_nonbulk(o)) > 0 and any(may(c, o) for c in shared_free)]
            other_f = sum(max(0, _ic_slots(o) - _ded_nonbulk(o)) for o in unplaced_f)
            if info[ic]["reg"]:
                take_f = min(my_unmet, max(0, len(shared_free) - other_f))
            else:
                reserve_f = other_f if len(shared_free) >= my_unmet + other_f else len(unplaced_f)
                take_f = min(my_unmet, max(0, len(shared_free) - reserve_f))
            surplus = len(shared_free) - other_f - take_f
            if surplus > 0:
                unplaced_any = [o for o in info if o != ic and o not in placed and is_ic_ref(o)
                                and len(_pins_on(o)) > 0 and any(may(c, o) for c in shared_free)]
                if not unplaced_any:
                    take_f += surplus
                elif not info[ic]["reg"]:
                    my_pins = len(mine)
                    tot_pins = my_pins + sum(len(_pins_on(o)) for o in unplaced_any)
                    all_pool = len(shared_free) + _ded_nonbulk(ic) + sum(_ded_nonbulk(o) for o in unplaced_any)
                    want_tot = -(-all_pool * my_pins // max(1, tot_pins))
                    take_f += max(0, min(surplus, want_tot - _ded_nonbulk(ic) - take_h - take_f))
            chosen = sorted(shared_hinted[:take_h] + shared_free[:take_f] + dedicated, key=lambda c: (_farads_or_inf(info[c]), c))
            use = {p: pin_caps.get((ic, p), 0) for p in mine}      # the pin each cap is for: the one its role names, else the pin with the fewest caps
            pad_of = {}
            def pin_bound(c):                                       # a cap of up to REG_CAP_F that names a pin of this IC (a bulk cap: any pin of it)
                f = cap_farads(part_value(info[c]["part"]))
                return (c in hints or c in prefs) and (f is None or f <= REG_CAP_F)
            for c in sorted(chosen, key=lambda c: (not (c in prior and prior[c][0] == ic and prior[c][1] in use), not pin_bound(c))):
                # it stood within reach of that pin last time: it keeps it, unless that takes a cap from a pin that has none (no cap to spare)
                if c in prior and prior[c][0] == ic and prior[c][1] in use and (
                        use[prior[c][1]] == 0                                          # that pin has none yet
                        or len([k for k in chosen if k not in pad_of and k != c])      # the caps still to go, not this one,
                        >= len([p for p in use if use[p] == 0 and p != prior[c][1]])):  # are enough for the other bare pins
                    pad_of[c] = prior[c][1]
                    use[pad_of[c]] += 1
                    continue
                # a cap that names its pin takes it before the others spread over the rest
                own = [p for o, p in prefs.get(c) or hints.get(c, ()) if o == ic and p in use] if pin_bound(c) else []
                if own and len(chosen) <= len(mine):                 # no cap to spare: a named pin that has one waits while another pin has none
                    own = [p for p in own if use[p] == min(use.values())]
                own = own or mine
                pad_of[c] = min(own, key=lambda p: (use[p], mine.index(p)))
                use[pad_of[c]] += 1
            for c in chosen:
                wanted += 1
                pad = pad_of[c]
                rp = next(p for p, (_, _, n) in info[c]["pads"].items() if n == net)
                dom_out, dom_in = [], []
                pe = prior_entry(c, ic, pad) if c in prior else None
                if pe:                   # the place it had last time: the first candidate
                    e = entry(c, *pe)
                    (dom_in if any(_hit(e[5], r, 0) for r in bands) else dom_out).append(e)
                for x, y, rot, side, cost in near_places(c, [(rp, pad_xy(ic, pad))], DECAP_NEAR_MM + DECAP_TOL_MM, step=FINE_STEP_MM, all_sides=True):
                    if pe and (x, y, rot) == pe[:3]:
                        continue
                    e = entry(c, x, y, rot, side, cost)
                    if any(_hit(e[5], r, 0) for r in bands):
                        if len(dom_in) < CSP_DOMAIN:
                            dom_in.append(e)
                    elif len(dom_out) < CSP_DOMAIN:
                        dom_out.append(e)
                    if len(dom_out) >= CSP_DOMAIN and len(dom_in) >= CSP_DOMAIN:
                        break
                if dom_out:
                    if pe and dom_out[0][1:4] == pe[:3]:
                        keep_out.add(len(parts_out))
                    parts_out.append(("c", c, (ic, pad)))
                    doms_out.append(dom_out)
                comb = (dom_out[:CSP_DOMAIN // 2] + dom_in[:CSP_DOMAIN // 2]) if dom_in and len(dom_out) >= CSP_DOMAIN else (dom_out + dom_in)[:CSP_DOMAIN]
                if comb:
                    if pe and comb[0][1:4] == pe[:3]:
                        keep_all.add(len(parts_all))
                    parts_all.append(("c", c, (ic, pad)))
                    doms_all.append(comb)
        def relaxed(plist, dlist, kset, missing):
            """The same parts with the places a little beyond XTAL_NEAR_MM added to the candidates of the crystals in `missing` (after the
            ones within it, the nearest first); the others keep theirs, so that they can still move aside within XTAL_NEAR_MM. Tried only
            when a crystal found no place within XTAL_NEAR_MM beside the others: with those places among the candidates from the start, the
            first crystal would never give way to a place that suits the second."""
            plist, dlist, front = list(plist), [list(d) for d in dlist], []
            for yref, (links, targets) in ((r, v) for r, v in xt.items() if r in missing):
                far = []
                for x, y, rot, side, cost in near_places(yref, targets, len(targets) * (XTAL_NEAR_MM + XTAL_RELAX_MM), all_sides=True):
                    worst = max(math.hypot(pad_abs(yref, pad, x, y, rot)[0] - t[0], pad_abs(yref, pad, x, y, rot)[1] - t[1]) for pad, t in targets)
                    if XTAL_NEAR_MM < worst <= XTAL_NEAR_MM + XTAL_RELAX_MM:
                        e = entry(yref, x, y, rot, side, cost)
                        if not any(_hit(e[5], r, 0) for r in bands):
                            far.append((worst, cost, len(far), e))
                far = [f[3] for f in sorted(far)[:XTAL_RELAX_PLACES]]
                k = next((i for i, q in enumerate(plist) if q[0] == "x" and q[1] == yref), None)
                if k is not None:
                    dlist[k] += far
                elif far:
                    front.append((("x", yref, links), far))
            return [q for q, _ in front] + plist, [d for _, d in front] + dlist, {i + len(front) for i in kset}

        sol, used_parts, used_doms, used_keep = solve(doms_out, keep_out, {i for i, q in enumerate(parts_out) if q[0] == "x"}), parts_out, doms_out, keep_out
        if len(sol) < wanted and doms_all:
            sol2 = solve(doms_all, keep_all, {i for i, q in enumerate(parts_all) if q[0] == "x"})
            if len(sol2) > len(sol):
                sol, used_parts, used_doms, used_keep = sol2, parts_all, doms_all, keep_all
        def beyond(found, plist):
            """How many of the crystals are not within XTAL_NEAR_MM in this solution (a crystal without a place counts)."""
            at = {plist[i][1]: e for i, e in found.items() if plist[i][0] == "x"}
            return sum(1 for yref, (links, targets) in xt.items()
                       if yref not in at or max(math.hypot(pad_abs(yref, pad, at[yref][1], at[yref][2], at[yref][3])[0] - t[0],
                                                           pad_abs(yref, pad, at[yref][1], at[yref][2], at[yref][3])[1] - t[1])
                                                for pad, t in targets) > XTAL_NEAR_MM)

        placed_x = {used_parts[i][1] for i in sol if used_parts[i][0] == "x"}
        missing = {yref for yref in xt if yref not in placed_x}
        if missing:                  # a crystal without a place within XTAL_NEAR_MM: it chooses again among the farther places too
            parts_r, doms_r, keep_r = relaxed(used_parts, used_doms, used_keep, missing)
            sol3 = solve(doms_r, keep_r, {i for i, q in enumerate(parts_r) if q[0] == "x"}, CSP_TRIES // 4)
            if (beyond(sol3, parts_r), -len(sol3)) < (beyond(sol, used_parts), -len(sol)):      # no more crystals too far, and more parts placed
                sol, used_parts = sol3, parts_r
        return sol, used_parts, wanted, beyond(sol, used_parts)

    def neighbourhood(ic):
        """neighbourhood_solution() put on the board. When it leaves a crystal beyond XTAL_NEAR_MM, the same search is made again with the
        crystal and the caps allowed to stand IC_GAP_MM from the courtyard of the IC (instead of GAP_MM); that answer is taken when fewer
        crystals are then too far (or as many, and more parts placed). Returns how many of the crystals and caps found no place."""
        def load_bad(found, plist):
            """How many mm the load caps chosen with their crystal in this solution stand beyond their crystal pad, seen from the IC pin
            (a crystal placed alone has no caps chosen yet: 0)."""
            return round(sum((e[9] if len(e) > 9 else 0.0) for i, e in found.items() if plist[i][0] == "x"), 1)

        sol, used_parts, wanted, far = neighbourhood_solution(ic)
        bad = load_bad(sol, used_parts)
        if far:          # a crystal is too far: again with the courtyard of the IC allowed IC_GAP_MM close
            near_box[0] = placed[ic]["box"]
            try:
                sol2, parts2, _, far2 = neighbourhood_solution(ic)
            finally:
                near_box[0] = None
            if (far2, load_bad(sol2, parts2), -len(sol2)) < (far, bad, -len(sol)):
                sol, used_parts = sol2, parts2
        for i, e in sorted(sol.items()):
            kind, ref, extra = used_parts[i]
            commit(ref, e[1], e[2], e[3], side=e[4])
            if kind == "c":
                cap_pin[ref] = extra
                assigned[extra[0], net_of(ref)] = assigned.get((extra[0], net_of(ref)), 0) + 1
                pin_caps[extra] = pin_caps.get(extra, 0) + 1
            else:
                done_x.add(ref)
                for q in (e[8] if len(e) > 8 else ()):          # the load caps that were chosen with the crystal
                    commit(q[0], q[1], q[2], q[3], side=q[4])
                record_crystal(ref, extra)
        return wanted - len(sol)

    def net_of(c):
        return _decap_rail(info[c])

    def pick_load(c, yref, links, ypad, sig, lnet, strict=False):
        """(place, excess) of a load cap beside its crystal pad: the place within reach of the pad that is nearest to the IC's oscillator pin
        (the first one no farther out than the crystal pad stops the search: a shorter oscillator loop). `excess` = how much farther from
        that pin than the crystal pad the cap's pad stands (mm; 0 = on the IC side; None: no IC pin is placed). Nothing within reach: the
        usual place near the crystal (find_near, then, unless strict, the nearest free one anywhere)."""
        tg = [(sig, pad_xy(yref, ypad))]
        ic_pin = next(((o, opad) for pad, o, opad, n in links if n == lnet and o in placed), None)
        h, excess = None, None
        if ic_pin:
            yx_, yy_ = pad_xy(yref, ypad)
            ix_, iy_ = pad_xy(*ic_pin)
            y_ic = math.hypot(yx_ - ix_, yy_ - iy_)
            best = None
            for cand in near_places(c, tg, LOAD_NEAR_MM - 1.0, all_sides=False):      # every place beside the crystal pad, nearest first
                cx_, cy_ = pad_abs(c, sig, cand[0], cand[1], cand[2])
                d_ic = math.hypot(cx_ - ix_, cy_ - iy_)
                if best is None or d_ic < best[0] - 1e-9:
                    h, best = cand, (d_ic,)
                if d_ic <= y_ic + DECAP_TOL_MM:                         # no farther out than the crystal: good, stop
                    break
            if best:
                excess = max(0.0, best[0] - y_ic - DECAP_TOL_MM)
        if h is None:
            h = find_near(c, tg, 6.0)
        if h is None and not strict:
            h = find(c, *pad_xy(yref, ypad))
        return h, excess

    def loads_of(yref, links):
        """[(cap, crystal pad, cap signal pad, net)] the load caps of a crystal."""
        out = []
        for c, (cy_ref, sig, lnet) in loads.items():
            ypad = next((p for p, _, _, n in links if n == lnet), None) if cy_ref == yref else None
            if ypad is not None:
                out.append((c, ypad, sig, lnet))
        return out

    GROUP_SCAN, GROUP_KEEP = 400, 40        # crystal places tried with their load caps, groups kept

    def group_domain(yref, links, dom):
        """The crystal's candidate places (dom) that leave room for its load caps beside its pads on the IC side, each with its caps' places:
        entries (..., [(cap, x, y, rot, side, box, label box)]). The caps are chosen with the crystal, before the decoupling caps take the
        room between the oscillator pins and the crystal; a place where every cap stands beside its pad on the IC side comes first."""
        mine = loads_of(yref, links)
        out = []
        ics = [info_box for info_box in (placed[o]["box"] for _, o, _, _ in links if o in placed)]
        need = min(min_dim(c) for c, *_ in mine) + (ic_gap if near_box[0] is not None else gap) + gap       # the slot between the IC's courtyard and the crystal's
        seen = set()
        for e in dom[:GROUP_SCAN]:
            if e[1:4] in seen:
                continue            # the same place with the designator on another side: one group
            seen.add(e[1:4])
            if ics and min(_box_gap(e[5], b) for b in ics) < need - 1e-6:
                continue            # no room between the IC and the crystal for a cap: its caps can only stand beside it, as when they are placed after it
            commit(yref, e[1], e[2], e[3], side=e[4])           # tried in place: the crystal and each cap found are taken away again below
            tried, got, bad = [yref], [], 0
            try:
                for c, ypad, sig, lnet in mine:
                    h, excess = pick_load(c, yref, links, ypad, sig, lnet, strict=True)
                    if h is None:
                        got = None
                        break
                    commit(c, *h[:3], side=h[3])
                    tried.append(c)
                    got.append((c, h, excess))
                    bad += excess if excess is not None else LOAD_NEAR_MM
            finally:
                for r in tried:
                    drop_obstacle(placed[r]["box"])
                    drop_obstacle(placed[r]["label"])
                    del placed[r]
            if got is None:
                continue
            extras = []
            for c, h, _ in got:
                b, lab = full_box(c, h[2], h[0], h[1], h[3])
                extras.append((c, h[0], h[1], h[2], h[3], b, lab))
            g = tuple(e[:7]) + (_union([e[7]] + [_union([q[5], q[6]]) for q in extras]), extras, bad)
            out.append((round(bad, 1), e[0], len(out), g))
            if sum(1 for q in out if q[0] <= 0.0) >= GROUP_KEEP:
                break
        return [q[3] for q in sorted(out)[:GROUP_KEEP]]

    def place_loads():
        """The load caps of the crystals placed so far (those not chosen with the crystal), beside their crystal pad."""
        while todo_loads:
            yref, links = todo_loads.pop(0)
            for c, ypad, sig, lnet in loads_of(yref, links):
                if c in placed:
                    continue
                h, _ = pick_load(c, yref, links, ypad, sig, lnet)
                if h is None:
                    errors.append(f"{c}: no free place inside the board; make the board bigger{figures}")
                    continue
                commit(c, *h[:3], side=h[3])

    def role_targets(ref):
        """[(pad of ref, (x, y))] a role-bound part must be next to: an ESD part beside the connector pad of each data net it protects
        (one pad pair per net, as the check measures the nearer pin of a net that passes through the part), a capacitor whose BOM role
        names a connector beside that connector's pin on its rail. Empty: no role (or its connector is not placed)."""
        if ref in cap_of_conn:
            conn, cpins = cap_of_conn[ref]
            rp = next((p for p, (_, _, n) in info[ref]["pads"].items() if n == _decap_rail(info[ref])), None)
            if conn in placed and rp is not None and cpins:
                return [(rp, pad_xy(conn, c)) for c in cpins if c in info[conn]["pads"]][:1]
        if ref in esd_on_path:
            out, nets = [], set()
            for net, conn, cpin, epin, _ in esd_on_path[ref]:
                if net not in nets and conn in placed and cpin in info[conn]["pads"] and epin in info[ref]["pads"]:
                    nets.add(net)
                    out.append((epin, pad_xy(conn, cpin)))
            return out[:2]
        return []

    def pad_rect(ref, pad):
        """[x0, y0, x1, y1] of a placed part's pad on the board (None: its footprint does not size it)."""
        q = next((q for q in footprints[info[ref]["fp"]].get("pads", []) if q.get("name") == pad and "x" in q), None)
        return _moved(rot_box(_pad_rect(q), placed[ref]["rot"]), placed[ref]["x"], placed[ref]["y"]) if q else None

    def role_reach(ref):
        """How far from its target pad a role-bound part may stand: the limit of its check, plus how deep that pad lies in its connector."""
        deep = lambda c, k: _pin_depth(_shrunk(placed[c]["box"], COURT_MM), pad_xy(c, k), pad_rect(c, k)) if c in placed and k in info[c]["pads"] else 0.0
        if ref in cap_of_conn:
            conn, cpins = cap_of_conn[ref]
            return CONN_CAP_NEAR_MM + min([deep(conn, c) for c in cpins] or [0.0])
        return ESD_NEAR_MM + max([deep(c, k) for _, c, k, _, _ in esd_on_path.get(ref, ())] or [0.0])

    def place_role(ref):
        """An ESD part or a connector's supply cap at its place beside the connector pad its role names: the same place the last placement
        gave it when that was within reach, else the cheapest free place within reach, else (nothing free that near) the cheapest within
        a wider reach, and then the nearest free place to the pad itself: the target is the connector, never the middle of its nets.
        True when it was placed."""
        rt = role_targets(ref)
        if not rt:
            return False
        if ref in cap_of_conn and ref in prior:
            conn, cpins = cap_of_conn[ref]
            h = prior_entry(ref, conn, prior[ref][1]) if prior[ref][0] == conn else None
            if h:
                commit(ref, *h[:4])
                return True
        reach = role_reach(ref)
        for cap in (reach, reach + 3.0, 2 * reach + 3.0):
            hit = find_near(ref, rt, len(rt) * cap, step=FINE_STEP_MM)
            if hit is not None:
                commit(ref, *hit[:3], side=hit[3])
                return True
        hit = find(ref, sum(t[1][0] for t in rt) / len(rt), sum(t[1][1] for t in rt) / len(rt))
        if hit is None:
            return False
        commit(ref, *hit[:3], side=hit[3])
        return True

    for ref in sorted((r for r in rest if r in cap_of_conn or r in esd_on_path), key=lambda r: (r in esd_on_path, r)):    # the connectors are placed: their
        place_role(ref)                                                                                       # ESD parts and supply caps take the room beside them first

    # 2. ICs: nearest the middle, then around what they share nets with. Right after each one, before the next IC or any other part
    # can take the room beside its pins: a decoupling cap at each supply pin, then the crystal (and its load caps) at its oscillator pins
    halos = []      # while the ICs are placed, the room round an IC that has supply pins is kept for its caps: the next IC is put outside it

    def snapshot():
        return (dict(placed), {k: list(v) for k, v in grid.items()}, dict(assigned), dict(pin_caps), dict(cap_pin), set(done_x),
                list(crystals), list(findings), list(warnings), list(todo_loads), dict(band_cache), list(errors), list(halos))

    def restore(saved):
        for target, was in zip((placed, grid, assigned, pin_caps, cap_pin, done_x, crystals, findings, warnings, todo_loads, band_cache,
                                errors, halos), saved):
            if isinstance(target, dict):
                target.clear()
                target.update({k: list(v) for k, v in was.items()} if target is grid else was)
            elif isinstance(target, set):
                target.clear()
                target.update(was)
            else:
                target[:] = was

    def min_dim(r):
        b = info[r]["box"]
        return min(b[2] - b[0], b[3] - b[1])

    def pitch_of(o):
        """The smallest centre to centre distance between two pads of an IC (None for one pad)."""
        pts = sorted(set((round(x, 3), round(y, 3)) for x, y, _ in info[o]["pads"].values()))
        return min((math.hypot(a[0] - b[0], a[1] - b[1]) for i, a in enumerate(pts) for b in pts[i + 1:]), default=None)

    def ic_needs(ic):
        """{pad of the IC: the room (mm, across) a part needs beside it} for the parts the neighbourhood puts beside this IC: the
        crystal beside each oscillator pin, the smallest decoupling cap beside each supply pin (only when there are caps for every
        pin: with fewer, which pins get one is not known yet)."""
        out = {}
        for yref, links in xtals.items():
            if yref not in done_x:
                for _, o, opad, _ in links:
                    if o == ic:
                        out[opad] = max(out.get(opad, 0.0), min_dim(yref))
        for net in {n for _, _, n in info[ic]["pads"].values() if is_rail(n)}:
            mine = [p for p, (_, _, n) in info[ic]["pads"].items() if n == net and info[ic]["names"].get(p, "").strip() and pin_ok(ic, p)]
            todo_c = [c for c in caps if c not in placed and _decap_rail(info[c]) == net and may(c, ic)
                      and (cap_farads(part_value(info[c]["part"])) is None or cap_farads(part_value(info[c]["part"])) <= BULK_F)]
            if mine and len(todo_c) >= len(mine):
                d = min(min_dim(c) for c in todo_c)
                for p in mine:
                    out[p] = max(out.get(p, 0.0), d)
        return out

    def room_ok(ic, needs, x, y, rot, band, beside=()):
        """True when, at this place and turn, there is room beside every pad that has a need: on the side of the pad row the pad is on,
        from the pads' box to the keep-out line of the edge there must be the fan-out band and the part, and the nearest place the part
        can have there (beyond the IC's courtyard and the band, within IC_SLIDES along the row) must be free of `beside`, the boxes of
        the parts placed before the IC (a connector or another IC beside the pins takes the room the caps and the crystal need)."""
        pb = _moved(rot_box(info[ic]["padbox"], rot), x, y)
        room = (pb[0] - outline[0] - EDGE_MM, outline[2] - EDGE_MM - pb[2], pb[1] - outline[1] - EDGE_MM, outline[3] - EDGE_MM - pb[3])
        cb = _moved(rot_box(info[ic]["box"], rot), x, y)
        margin = (pb[0] - cb[0], cb[2] - pb[2], pb[1] - cb[1], cb[3] - pb[3])         # the courtyard beyond the pads, per side
        reach = max(band, max(margin) + gap) + max(needs.values(), default=0.0) + gap       # parts farther than this from the pads' box are not beside a pad
        near = None
        for pad, d in needs.items():
            px, py = pad_abs(ic, pad, x, y, rot)
            gaps = (px - pb[0], pb[2] - px, py - pb[1], pb[3] - py)
            side = gaps.index(min(gaps))
            if room[side] < band + d - 1e-6:
                return False
            if near is None:
                near = [o for o in beside if o[0] < pb[2] + reach and o[2] > pb[0] - reach and o[1] < pb[3] + reach and o[3] > pb[1] - reach]
            start = max(band, margin[side] + gap)                 # the nearest the part's box can start to the pads' box
            for slide in IC_SLIDES:
                a, b = (py if side < 2 else px) + slide - d / 2, (py if side < 2 else px) + slide + d / 2
                if side == 0:
                    box = (pb[0] - start - d, a, pb[0] - start, b)
                elif side == 1:
                    box = (pb[2] + start, a, pb[2] + start + d, b)
                elif side == 2:
                    box = (a, pb[1] - start - d, b, pb[1] - start)
                else:
                    box = (a, pb[3] + start, b, pb[3] + start + d)
                if not any(_hit(box, o, gap) for o in near):
                    break
            else:
                return False
        return True

    def ic_poses(ic, tx, ty, edge, needs, band, beside=()):
        """Places and turns for an IC, nearest to (tx, ty) first, that leave room beside its pads (room_ok): (x, y, rot, side of the
        designator), one for every side of the designator that fits."""
        n = int(max(outline[2] - outline[0], outline[3] - outline[1]) / STEP_MM)
        for k in range(n + 1):
            pts = {(round(x / STEP_MM) * STEP_MM, round(y / STEP_MM) * STEP_MM) for x, y in ([(tx, ty)] if k == 0 else _ring(tx, ty, k * STEP_MM))}
            for x, y in sorted(pts, key=lambda q: (math.hypot(q[0] - tx, q[1] - ty), q)):
                for rot in ROTS:
                    if room_ok(ic, needs, x, y, rot, band, beside):
                        for side in fit_sides(ic, rot, x, y, edge):
                            yield x, y, rot, side

    def settle(ic, pose):
        """Put the IC at `pose`, then its crystal and caps beside it. -> how many of them did not get a place within reach."""
        commit(ic, *pose[:3], side=pose[3])
        short = neighbourhood(ic)
        place_crystals()                # a crystal with no place within XTAL_NEAR_MM of its pins: the cheapest free one
        place_loads()                   # after the caps at the supply pins: a load cap is not held to a distance from the MCU
        for yref, links in xtals.items():
            if any(o == ic for _, o, _, _ in links) and all(o in placed for _, o, _, _ in links):
                rec = next((c for c in crystals if c["ref"] == yref), None)
                short += rec is None or rec["max_mm"] > XTAL_NEAR_MM
        return short

    def rail_pins(ic, rail):
        """(the supply pins of the IC on this rail, the decoupling caps placed on it, the pins of the first that have no cap of the second
        within DECAP_NEAR_MM)."""
        pins = [p for p, (_, _, n) in info[ic]["pads"].items() if n == rail and is_supply_pin_name(info[ic]["names"].get(p))]
        mine = [c for c in caps if c in placed and _decap_rail(info[c]) == rail and (cap_farads(part_value(info[c]["part"])) or 0) <= BULK_F]
        bare = []
        for p in pins:
            px, py = pad_xy(ic, p)
            if not any(math.hypot(pad_xy(c, q)[0] - px, pad_xy(c, q)[1] - py) <= DECAP_NEAR_MM + DECAP_TOL_MM
                       for c in mine for q, (_, _, n) in info[c]["pads"].items() if n == rail):
                bare.append(p)
        return pins, mine, bare

    def bare_count(ic):
        """How many supply pins of the IC have no cap within reach so far."""
        if not checked_ic(ic):
            return 0
        return sum(len(rail_pins(ic, r)[2]) for r in {n for _, _, n in info[ic]["pads"].values() if is_rail(n)})

    def settle_best(ic, tgt, hit):
        """The IC at the first free place (`hit`) when its crystal and caps all get a place beside it; else the first of up to IC_TRIES
        other places and turns, nearest to the target first, where they do (the designator may go to another side too), else the one
        that left the fewest without (then the fewest supply pins without a cap). A place where the edge or a part already placed leaves no room beside the pads for them is not tried."""
        base = snapshot()
        beside = [v["box"] for r, v in placed.items() if r != ic]          # the parts beside which the IC is to stand (a try changes `placed`)
        needs = ic_needs(ic) if trials else None
        short = settle(ic, hit)
        if not short or not needs:
            return
        pitch = pitch_of(ic)
        band = FANOUT_PITCHES * pitch if pitch is not None and pitch <= FANOUT_PITCH_MM else COURT_MM + gap
        best, last, tried = ((short, bare_count(ic)), hit), hit, [hit]
        for pose in ic_poses(ic, *tgt, EDGE_MM + 0.5, needs, band, beside):
            if len(tried) >= IC_TRIES:
                break
            if in_halo(ic, pose[2], pose[0], pose[1]):
                continue
            if any(q[2] == pose[2] and q[3] == pose[3] and math.hypot(q[0] - pose[0], q[1] - pose[1]) < IC_TRY_APART_MM for q in tried):
                continue
            tried.append(pose)
            restore(base)
            short, last = settle(ic, pose), pose
            if not short:
                return
            score = (short, bare_count(ic))       # as many parts as the best, but fewer supply pins without a cap: better
            if score < best[0]:
                best = (score, pose)
        if last != best[1]:
            restore(base)
            settle(ic, best[1])

    def in_halo(ic, rot, x, y):
        """True when the IC at this place and turn stands in the halo of an IC placed before it (halos keep ICs apart, nothing else)."""
        rb = rboxes.get((ic, rot))
        if rb is None:
            rb = rboxes[ic, rot] = rot_box(info[ic]["box"], rot)
        return any(rb[0] + x < h[2] and h[0] < rb[2] + x and rb[1] + y < h[3] and h[1] < rb[3] + y for h in halos)

    def find_ic(ref, tgt):
        """The nearest free place for an IC outside the halos; with none, any free place (the halos are dropped, the caps make do)."""
        if halos:
            for h in halos:
                add_obstacle(h)
            try:
                hit = find(ref, *tgt, edge=EDGE_MM + 0.5)
            finally:
                for h in halos:
                    drop_obstacle(h)
            if hit is not None:
                return hit
            halos.clear()
        return find(ref, *tgt, edge=EDGE_MM + 0.5)

    for ref in ics:
        tgt = toward_middle(_target(ref, info, placed, centre, (cx, cy)))
        hit = None
        if ref in last_pose and any(pr[0] == ref for pr in prior.values()):     # where it stood, when it still can: its caps' offsets hold there
            lx, ly, lrot = last_pose[ref]
            side = free(ref, lrot, lx, ly, EDGE_MM + 0.5)
            hit = (lx, ly, lrot, side) if side and not in_halo(ref, lrot, lx, ly) else None
        hit = hit or find_ic(ref, tgt)
        if hit is None:
            errors.append(f"{ref}: no free place inside the board; make the board bigger{figures}")
            continue
        settle_best(ref, tgt, hit)
        if checked_ic(ref) and any(is_rail(n) and pin_ok(ref, pad) and info[ref]["names"].get(pad, "").strip()
                                   for pad, (_, _, n) in info[ref]["pads"].items()):
            b = placed[ref]["box"]
            h = HALO_MM + spread_mm(ref)
            halos.append([b[0] - h, b[1] - h, b[2] + h, b[3] + h])      # not an obstacle: only find_ic and the tries of settle_best look at it
    halos.clear()           # the halos are gone before the deferred crystals and load caps are placed
    place_crystals(force=True)
    place_loads()

    # the placed cluster (ICs with their caps, crystals and loads, but not the connectors nor their role parts) is moved as one block so
    # that its box is centred on the board, when it still fits there (the connectors stay at their edges)
    def hpwl():
        """Total half-perimeter wirelength (mm) of the nets over the pads placed so far."""
        spans = {}
        for r in placed:
            for pad, (_, _, n) in info[r]["pads"].items():
                if n:
                    x, y = pad_xy(r, pad)
                    b = spans.setdefault(n, [x, y, x, y])
                    b[0], b[1], b[2], b[3] = min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y)
        return sum((b[2] - b[0]) + (b[3] - b[1]) for b in spans.values())

    def centre_block():
        """Moves the cluster of the parts placed so far (not the connectors, nor the parts tied to one, nor those the student fixed) as one piece so
        that its box is centred on the board, as far as it can go (see the shifts below)."""
        block = [r for r in placed if r not in conns and r not in keep and r not in fixed and r not in cap_of_conn and r not in esd_on_path]
        if not block or any(r in last_pose for r in block):     # an IC put back where it stood (poses) keeps that spot and its caps' recorded offsets: no block move
            return
        wire0 = hpwl()
        bb = _union([placed[r]["box"] for r in block])
        want_x, want_y = cx - (bb[0] + bb[2]) / 2, cy - (bb[1] + bb[3]) / 2
        tried = set()
        shifts = []         # the whole way first, then shorter ones, then one axis at a time: a dense block rarely has room to move both ways
        for f in (1.0, 0.75, 0.5, 0.25):
            for ax, ay in ((1, 1), (1, 0), (0, 1)):
                sx = round(f * ax * want_x / STEP_MM) * STEP_MM
                sy = round(f * ay * want_y / STEP_MM) * STEP_MM
                if (sx or sy) and (sx, sy) not in tried:
                    tried.add((sx, sy))
                    shifts.append((sx, sy))
        for dx, dy in shifts:
            old = {r: placed[r] for r in block}
            for r in block:
                drop_obstacle(old[r]["box"])
                drop_obstacle(old[r]["label"])
            # the block moves as one piece, so its members keep their gaps to each other (a crystal stands closer to its IC than `gap`
            # and each keeps its designator side): every box and label is moved as it is and judged against the parts that stay
            # (and the board edge) with the block off the board, and only then are they all put down
            ox0, oy0, ox1, oy1 = outline[0] + EDGE_MM + 0.5, outline[1] + EDGE_MM + 0.5, outline[2] - EDGE_MM - 0.5, outline[3] - EDGE_MM - 0.5
            moved = {r: (_moved(old[r]["box"], dx, dy), _moved(old[r]["label"], dx, dy)) for r in block}
            ok = all(
                all(ox0 <= q[0] and q[2] <= ox1 and oy0 <= q[1] and q[3] <= oy1 and not blocked(*q) for q in pair)
                and all(not (o2 and _box_gap(pair[0], o2["box"]) < mm) for other, mm in apart_of.get(r, ())
                        for o2 in [placed.get(other)] if other not in block)
                for r, pair in moved.items())
            if ok:
                for r in block:
                    nb, nl = moved[r]
                    add_obstacle(nb)
                    add_obstacle(nl)
                    placed[r] = {"x": old[r]["x"] + dx, "y": old[r]["y"] + dy, "rot": old[r]["rot"], "box": nb, "label": nl}
                if hpwl() <= wire0 * 1.02 + 1e-9:      # centring never lengthens the wiring (parts tied to a connector at the edge stay near it)
                    break
                for r in block:                        # too much wire: this shift is taken back
                    drop_obstacle(placed[r]["box"])
                    drop_obstacle(placed[r]["label"])
            for r in block:
                placed[r] = old[r]
                add_obstacle(old[r]["box"])
                add_obstacle(old[r]["label"])
    centre_block()

    # 3. decoupling caps first (beside the supply pin), then the others by how tied they are to placed parts
    others.sort(key=lambda r: -len(_shared(r, info, placed)))
    for ref in sorted(caps, key=lambda r: r not in prior):        # a cap with a place from the last placement first: a cap without one cannot take it
        if ref in placed:
            continue
        owner, hit = place_cap(ref)
        if hit is None:
            errors.append(f"{ref}: no free place inside the board; make the board bigger{figures}")
            continue
        commit(ref, *hit[:3], side=hit[3])
        if owner:
            cap_pin[ref] = owner

    # decoupling findings from the final positions: a cap too far from its supply pin (an error; a regulator's cap is judged by decap_role_findings), a supply pin without a cap
    covered = set()             # (IC, rail) a cap's own finding already tells about
    reg_far = 0                 # regulator caps left beyond DECAP_NEAR_MM: no finding, but a plan with fewer of them is better
    for ref in caps:
        if ref not in cap_pin or ref not in placed or ref in hints:
            continue
        ic, pad = cap_pin[ref]
        name = info[ic]["names"].get(pad, "").strip()
        if not name or not (checked_ic(ic) or info[ic]["reg"]) or not pin_ok(ic, pad):
            continue                     # unnamed pins cannot be told from RESET/EN: no finding
        rail = _decap_rail(info[ref])
        rp = next(p for p, (_, _, n) in info[ref]["pads"].items() if n == rail)
        (ax, ay), (bx, by) = pad_xy(ref, rp), pad_xy(ic, pad)
        d = math.hypot(ax - bx, ay - by)
        f = cap_farads(part_value(info[ref]["part"]))
        if d > DECAP_NEAR_MM + DECAP_TOL_MM and (f is None or f <= BULK_F) and info[ic]["ldo"] and _REG_PIN.match(name):      # an LDO's in/out cap: decap_role_findings
            reg_far += 1
        elif d > DECAP_NEAR_MM + DECAP_TOL_MM and (f is None or f <= BULK_F):
            level, text = decap_text(ref, d, ic, pad, name, info[ic]["reg"] and not info[ic]["ldo"], _part_label(info[ic]["part"]))
            findings.append({"level": level, "ref": ref, "text": text})
            warnings.append(Warn("requirement" if level == "error" else "decap_distance", ("placement error: " if level == "error" else "") + text))
            covered.add((ic, rail))

    def placed_pad(ref, num):
        return pad_xy(ref, num) if ref in placed and num in info[ref]["pads"] else None

    for f in decap_role_findings(parts, hints, placed_pad, covered):
        findings.append(f)
        warnings.append(Warn("requirement" if f["level"] == "error" else "decap_distance", ("placement error: " if f["level"] == "error" else "") + f["text"]))
    for ref, pins in hints.items():                  # a role-named regulator cap beyond DECAP_NEAR_MM: no finding either
        a = placed_pad(ref, _cap_pad(info[ref]["part"])[1])          # None: the cap is not placed (yet): nothing to count
        ds = [math.hypot(a[0] - b[0], a[1] - b[1]) for i, n in pins
              if a is not None and info[i]["ldo"] and _REG_PIN.match(info[i]["names"].get(n, "").strip())
              for b in (placed_pad(i, n),) if b is not None]
        reg_far += 1 if ds and min(ds) > DECAP_NEAR_MM + DECAP_TOL_MM else 0
    bare_pins = 0               # the supply pins left without a cap within DECAP_NEAR_MM, over all ICs (one finding names all of an IC's)
    for ic in all_ics:
        if ic not in placed or not checked_ic(ic):
            continue
        for rail in sorted({n for _, _, n in info[ic]["pads"].values() if is_rail(n)}):
            pins, mine, bare = rail_pins(ic, rail)
            bare_pins += len(bare)
            if bare:
                names = ", ".join(f"{p} {info[ic]['names'].get(p, '')}".strip() for p in bare)
                text = (f"{ic}: {len(bare)} of {len(pins)} supply pin(s) on {rail} have no decoupling cap within {DECAP_NEAR_MM:g} mm "
                        f"(pin {names}); datasheets ask for one close to each supply pin, {DECAP_NEAR_MM:g} mm is this tool's threshold")
                # the reason: caps short on the whole rail (every IC on it wants one per supply pin; the placer cannot add a part), else room
                want = sum(1 for o in all_ics if o in placed and checked_ic(o) for p, (_, _, n) in info[o]["pads"].items()
                           if n == rail and is_supply_pin_name(info[o]["names"].get(p)))
                supply = [c for c in mine if not (c in cap_pin and info[cap_pin[c][0]]["ldo"]      # a linear regulator's in/out cap is not
                                                  and _REG_PIN.match(info[cap_pin[c][0]]["names"].get(cap_pin[c][1], "").strip()))]   # one of the supply pins' caps
                ask = ""
                if len(supply) < want:
                    text += f"; the board has {len(supply)} decoupling capacitor(s) on {rail} for {want} supply pins: add {want - len(supply)}"
                    ask = f"Propose {want - len(supply)} more decoupling capacitor(s) on {rail} for {ic}: the BOM has {len(supply)} for {want} supply pins."
                else:
                    text += (f"; the {len(supply)} capacitors on {rail} are enough, but none could be placed within {DECAP_NEAR_MM:g} mm of "
                             f"{'that pin' if len(bare) == 1 else 'those pins'}")
                findings.append({"level": "warning", "ref": ic, "text": text})
                warnings.append(Warn("needs_parts" if ask else "decap_distance", text, ask))
    # the plan is judged by the crystal and the caps, which nothing placed after them can change: a variant that cannot beat `bound`
    # (the key of the best so far, see plan_placement) is dropped here, before the other parts take their time
    swaps = sum(1 for c in caps if c in cap_pin and c in owners and cap_pin[c][0] not in owners[c]) + reg_far   # a cap on a part it did not prefer
    if bound is not None and (len(errors), sum(1 for f in findings if f["level"] == "error"),
                              sum(1 for c in crystals if c["max_mm"] > XTAL_NEAR_MM), bare_pins, len(findings), swaps) >= bound:
        return None
    # 4. every other part, by how tied it is to the placed parts, outside the fan-out bands of the fine-pitch ICs (inside them only when
    # there is no other place: a part there walls off the pins beside it)
    bands = [[r[0] + gap, r[1] + gap, r[2] - gap, r[3] - gap] for r in fan_bands(FANOUT_FREE_PITCHES)]    # an obstacle is kept `gap` away: so the band is
    for r in bands:                                                                                  # FANOUT_FREE_PITCHES from the pads
        add_obstacle(r)
    for ref in others:
        if ref in placed:
            continue
        if place_role(ref):                # a role-bound part whose connector was not placed yet (a pin header goes where its nets are)
            continue
        tgt = _target(ref, info, placed, centre, (cx, cy))         # tied to a placed part: its place is relative to that part, never pulled to the middle
        hit = find(ref, *tgt)
        if hit is None and bands:
            for r in bands:
                drop_obstacle(r)
            bands = []
            hit = find(ref, *tgt)
        if hit is None:
            errors.append(f"{ref}: no free place inside the board; make the board bigger{figures}")
            continue
        commit(ref, *hit[:3], side=hit[3])
    for r in bands:         # nothing is placed any more: the fan-out bands wall off nothing
        drop_obstacle(r)
    centre_block()          # the parts placed since are inside the cluster now: the whole of it is centred again, as far as it can go
    for ref in placed:
        if ref in keep and ref not in fixed:
            continue
        i = info[ref]
        lab = placed[ref]["label"]
        places.append({"ref": ref, "footprint": i["fp"], "x": round(placed[ref]["x"], 3), "y": round(placed[ref]["y"], 3),
                       "rot": placed[ref]["rot"], "label": [round((lab[0] + lab[2]) / 2, 3), round((lab[1] + lab[3]) / 2, 3)],
                       "label_h": LABEL_H, "label_rot": label_rotation(placed[ref]["rot"])})
    for ref in conns:
        if ref in antenna or not is_connector(ref):
            continue
        if ref in placed and ref not in (connector_dirs or {}):
            deg, src = info[ref]["open"], info[ref].get("open_src") or "outline"
            if src == "guess":
                warnings.append(Warn("other", f"{ref}: cannot tell from its footprint which way the connector opens; it was turned so its longer side "
                                f"runs along the board edge and the side its body reaches farther out from the pads ({_DEG_WORD[deg]} of the "
                                f"footprint, {deg} deg) faces out of the board. Please confirm once in 3D: if the opening faces into the "
                                f"board, ask to turn {ref} 180°"))
            else:
                warnings.append(Warn("other", f"{ref}: connector turned to open out of the board edge (opening read from the "
                                f"{'footprint outline' if src == 'outline' else src}, {deg} deg): check the mating face in 3D"))
    seen_fp = set()
    for ref in sorted(placed):          # a library footprint whose 3D model sits away from its pads: one finding per footprint (Altium's own checks see that body)
        name = info[ref]["fp"]
        mm = stray_body_mm(footprints[name]) if name not in seen_fp else None
        seen_fp.add(name)
        if mm is not None and footprints[name].get("model_said"):
            mm = None            # the library line already says this model is in the wrong place (partlib_land.align_model): one rule, one finding
        if mm is not None:
            text = stray_body_text(name, mm)
            findings.append({"level": "warning", "ref": ref, "text": text, "library": True})
            warnings.append(Warn("other", text))
    # every role-based "near X" constraint, all at once, from the final positions (P04): the same checks as the read-back of the saved board
    near = role_near_findings(parts, lambda r, n: placed_pad(r, str(n)) if r in placed and str(n) in info[r]["pads"] else None,
                              lambda r: _shrunk(placed[r]["box"], COURT_MM) if r in placed else None,
                              lambda r, n: pad_rect(r, str(n)) if r in placed and str(n) in info[r]["pads"] else None)
    for f in near:
        findings.append(dict(f, role_near=True))
        warnings.append(Warn("other", f["text"]))
    out = {"places": places, "warnings": warnings, "errors": errors, "findings": findings, "crystals": crystals, "decap_swaps": swaps, "bare_pins": bare_pins}
    if no_room_offer and any("no free place inside the board" in e for e in errors):
        out["size_offer"] = list(no_room_offer)       # E2E 21/12: the refusal itself carries "Set board to W x H mm" as its primary button
    return out


def _area(i):
    return (i["box"][2] - i["box"][0]) * (i["box"][3] - i["box"][1])


_EDGE_NAME = {"L": "left", "R": "right", "T": "top", "B": "bottom"}


def _ring(cx, cy, r):
    pts = []
    n = max(8, int(2 * math.pi * r / STEP_MM))
    for k in range(n):
        a = 2 * math.pi * k / n
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _slide(start, room):
    """Offsets along an edge to try, from `start` on in half-mm steps."""
    out, c = [], max(0.0, start)
    while c <= room + 1e-9:
        out.append(c)
        c += STEP_MM
    return out


def _signal_nets(i):
    return {n for _, _, n in i["pads"].values() if n and not is_gnd(n) and not is_rail(n) and n.upper() not in ("NC", "N/C")}


def _shared(ref, info, placed):
    mine = _signal_nets(info[ref])
    return [o for o in placed if o != ref and mine & _signal_nets(info[o])]


def _target(ref, info, placed, centre, fallback):
    others = _shared(ref, info, placed)
    if not others:
        mine = {n for _, _, n in info[ref]["pads"].values() if is_rail(n)}
        others = [o for o in placed if mine & {n for _, _, n in info[o]["pads"].values() if is_rail(n)}]
    if not others:
        return fallback
    pts = [centre(o) for o in others]
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def _decap_rail(i):
    """The supply net of a small two-pad part that sits between a supply rail and ground (a decoupling cap), else None."""
    if not re.match(r"^C\d", i["part"]["ref"], re.I) or len(i["pads"]) != 2:
        return None
    nets = [n for _, _, n in i["pads"].values()]
    if any(is_gnd(n) for n in nets):
        rails = [n for n in nets if is_rail(n)]
        return rails[0] if rails else None
    return None


def _decap_pins(ref, info, placed, pad_xy, ok=None):
    """The supply pins a decoupling cap can sit beside, as (x, y, IC ref, pad): every pin on its rail net of every placed IC that
    `ok(ic, pad)` accepts (a RESET/EN pin tied to the rail is not a supply pin). Q parts are not ICs."""
    rail = _decap_rail(info[ref])
    found = []
    for o, i in info.items():
        if o not in placed or o == ref or not re.match(r"^(?:U|IC|M|MOD)\d", o, re.I):
            continue
        for name, (_, _, net) in i["pads"].items():
            if net == rail and (ok is None or ok(o, name)):
                x, y = pad_xy(o, name)
                found.append((x, y, o, name))
    return found


def _farads_or_inf(i):
    f = cap_farads(part_value(i["part"]))
    return float("inf") if f is None else f


def pin_text(ic, pad, name="", label=""):
    """The one wording of the pin a cap is measured to: "U1 pin 22 VDD (STM32F103)". The placement finding, the read-back finding, the
    role finding and the 'was N mm in the previous placement' line all name their target through this, so the same cap names the same
    pin the same way in every line (W20)."""
    return f"{ic} pin {pad} {name or ''}".rstrip() + (f" ({label})" if label else "")


def decap_text(cap, d, ic, pad, name, regulator=False, label=""):
    """(level, text) of a decoupling cap that is `d` mm from its supply pin. An LDO's in/out cap never gets here (no mm limit). A switching
    regulator's cap: a warning, as close as possible (see the regulator datasheet's layout section). Any other IC: an error at
    DECAP_NEAR_MM, this tool's own threshold (datasheets only ask for 'as close as possible')."""
    pin = pin_text(ic, pad, name, label)
    if regulator:
        return "warning", f"{cap} is {d:.1f} mm from {pin}: place it as close as possible (see the regulator datasheet's layout section)"
    return "error", (f"{cap} is {d:.1f} mm from {pin}; limit {DECAP_NEAR_MM:g} mm (datasheets ask for decoupling caps as close as possible "
            f"to each supply pin; {DECAP_NEAR_MM:g} mm is this tool's threshold)")


# ---- which part a decoupling cap belongs to (netlist only, no geometry) ----
_DECAP_IC = re.compile(r"^(?:U|IC|M|MOD)\d", re.I)                      # the parts a decoupling cap can sit beside (Q parts are not ICs)
_ROLE_FIELDS = ("bom_role", "role", "bom_description", "description")   # a cap's own words about its job, the first that names a part wins
_NAME_FIELDS = ("bom_mpn", "mpn", "bom_value", "value", "lib_ref", "symbol")    # what a part is called (never its role: that names others)
_REG_KIND = r"(?:ldo|regulator|buck(?:-boost)?|boost|dc-?dc|converter)"
# "LDO output cap", "regulator's input", "output capacitor for the 3.3 V LDO"; not "rail from the LDO" (where the rail comes from)
_REG_HINT = re.compile(rf"\b(?:{_REG_KIND}(?:'s)?[\s-]+)*{_REG_KIND}(?:'s)?[\s-]+(?:input|output|in/out|in-out|caps?|capacitors?|decoupling|bypass|stability)\b"
                       rf"|\b(?:input|output|caps?|capacitors?|decoupling|bypass)\s+(?:of|for|on|at)\s+(?:the\s+)?(?:[\d.]+\s*V\d*\s+)?{_REG_KIND}\b",
                       re.I)


def _num(pin):
    return str(pin.get("num", pin.get("number", "")))


def _net(pin):
    return str(pin.get("net") or "").strip()


def _cap_pin_ok(name, regulator):
    """A pin name a decoupling cap may be placed for: a supply pin (VDD, VCC...), a regulator's in/out pin, or no name at all."""
    name = str(name or "").strip()
    return not name or is_supply_pin_name(name) or (regulator and bool(_REG_PIN.match(name)))


def _reg_pin(regulator, name):
    """A regulator's own in/out pin (or an unnamed pin of a regulator): a part that merely has "converter" in its text (a USB-UART
    bridge) is a regulator on a rail only through such a pin, never through its VCC."""
    name = str(name or "").strip()
    return bool(regulator) and (not name or bool(_REG_PIN.match(name)))


_IN_PIN = re.compile(r"^(?:V?IN\d*|VI|VIN\w*|INPUT)$", re.I)
_OUT_PIN = re.compile(r"^(?:V?OUT\d*|VO|VOUT\w*|OUTPUT|TAB)$", re.I)


def _cap_pad(part):
    """(rail, pin number) of a decoupling cap (a 2-pin C between a supply rail and ground), else (None, None)."""
    pins = part.get("pins", [])
    if not re.match(r"^C[BDP]?\d", part["ref"], re.I) or len(pins) != 2 or not any(is_gnd(_net(q)) for q in pins):
        return None, None
    if not re.match(r"^C\d", part["ref"], re.I) and cap_farads(part_value(part)) is None:
        return None, None            # CB1, CD1: a bypass cap by its designator only when its value reads as a capacitance (CON1, CP1 may be anything)
    return next(((_net(q), _num(q)) for q in pins if is_rail(_net(q))), (None, None))


def _names_part(text, part):
    """The text names this part: its designator (U2, not U21), or its MPN / part name or family ("SHT31" for SHT31-DIS-B,
    "AMS1117" for AMS1117-3.3: sources.mentions_part). A value written in words or a rating ("5V 1A") is not a name."""
    import sources
    if re.search(rf"(?<![A-Za-z0-9_]){re.escape(part['ref'])}(?![A-Za-z0-9_])", text, re.I):
        return True
    names = (str(part.get(k) or "").strip() for k in _NAME_FIELDS)
    return any(re.search(r"\d", n) and re.search(r"[A-Za-z]{2}|\d{2}[A-Za-z]", n) and not re.search(r"\s", n)
               and sources.mentions_part(text, n) for n in names)


_SW_KIND = re.compile(r"buck|boost|dc-?dc|\bswitch(?:er|ing)\b", re.I)
_LDO_KIND = re.compile(r"\bldo\b|linear", re.I)
_REF_NOTE = re.compile(r"\bC\d{1,3}\b")           # only a cap designator makes a note: "(U2)" names the cap's part
REG_CAP_F = 1e-6            # from this value up (and up to BULK_F) a cap is the kind a regulator's input/output wants


def _reg_kind(part):
    """'sw' or 'ldo' when the part's text says one of the two; None (any kind word fits) when it says both or neither."""
    kinds = [k for k, rx in (("sw", _SW_KIND), ("ldo", _LDO_KIND)) if rx.search(part_text(part))]
    return kinds[0] if len(kinds) == 1 else None


_REF_ITEM = rf"{_REF_NOTE.pattern}(?:\s*[-\u2013]\s*{_REF_NOTE.pattern})?"       # "C5" or a range "C5-C8"
_PREFIX_NOTE = re.compile(rf"^\s*((?:{_REF_ITEM})(?:\s*(?:,|&|/|\band\b)\s*{_REF_ITEM})*)\s*(?:[:=]|[-\u2013](?!\s*C\d))\s*(.+?)\s*$", re.I)


def _expand_refs(text):
    """Every cap designator in text; a range "C5-C8" gives C5, C6, C7, C8 (only its two ends when it runs down or is longer than 50)."""
    out = []
    for m in re.finditer(r"\bC(\d{1,3})\b(?:\s*[-\u2013]\s*C(\d{1,3})\b)?", text, re.I):
        lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
        out += [f"C{n}" for n in (range(lo, hi + 1) if 0 <= hi - lo <= 50 else (lo, hi))]
    return out


def _prefix_notes(text):
    """The other way to annotate caps: "C11: MCU VDDA decoupling; C16: LDO input cap on VBUS" (clauses split at ';' or a new line, each
    starting with the designators it is for, a range like "C5-C8" included). ({}, text) when no clause starts that way."""
    notes, shared = {}, []
    for item in re.split(r"\s*;\s*|\s*\n\s*", text):
        m = _PREFIX_NOTE.match(item)
        if m:
            for r in _expand_refs(m.group(1)):
                notes[r] = m.group(2)
        elif item.strip():
            shared.append(item.strip())
    return (notes, ", ".join(shared)) if notes else ({}, text)


def _pin_words(name):
    """The words of a pin name, upper case without separators: "VDDA/VREF+" -> {VDDA, VREF}, "Vdd_IO" -> {VDDIO}."""
    return {re.sub(r"[^A-Z0-9]", "", w) for w in re.split(r"[/\s]+", str(name or "").upper())} - {""}


def _pins_in_text(pins, text):
    """The pins whose name (VDDA, VBAT, VDDIO...) is written in the text; none when the text names several supply pins ("3x VDD, VDDA,
    NRST" speaks for the whole part: which pin each cap is for is not said)."""
    raw = [w for w in re.split(r"[^A-Za-z0-9_]+", text.upper()) if is_supply_pin_name(w)]
    if len({re.sub(r"[^A-Z0-9]", "", w) for w in raw}) > 1:
        return []
    words = {re.sub(r"[^A-Z0-9]", "", w) for w in re.split(r"[^A-Za-z0-9_]+", text.upper())}
    return [q for q in pins if any(len(w) >= 3 and w in words for w in _pin_words(q.get("name")))]


def _role_clauses(text):
    """(notes, shared): a BOM line that annotates caps by designator ("TXS0102 (C16 on V_PAD, C17), modem +3V8 (C18)") says
    what each named cap is for: notes = {cap ref: the words before its note}; shared = the words nothing is annotated for (the
    caps of the line that are not named). A line with no notes: ({}, the whole text)."""
    if not re.search(r"\([^()]*" + _REF_NOTE.pattern + r"[^()]*\)", text):
        return _prefix_notes(text)
    masked = re.sub(r"\([^()]*\)", lambda m: "(" + "x" * (len(m.group()) - 2) + ")", text)
    cuts, last = [], 0
    for m in re.finditer(r"\s*[,;]\s*|\s+and\s+", masked):
        cuts.append(text[last:m.start()])
        last = m.end()
    cuts.append(text[last:])
    notes, shared = {}, []
    for item in cuts:
        m = re.search(r"\(([^()]*)\)\s*$", item)
        refs = _expand_refs(m.group(1)) if m else []
        if refs:
            for r in refs:
                notes[r] = item[:m.start()].strip()
        elif item.strip():
            shared.append(item.strip())
    return notes, ", ".join(shared)


def decap_hints(parts):
    """{cap ref: [(IC ref, pin number)]} for the decoupling caps whose BOM role or description names the part they serve: the
    supply pins, on the cap's rail, of the part(s) named ("SHT31 decoupling", "U2 bypass"), or, when no part is named, of the
    regulators of the kind the words say ("LDO output cap" is a linear regulator's, "buck output" a switcher's, "regulator" any
    one's; no regulator of that kind with a pin on the rail: no hint). A named part with no pin on the cap's rail is not its
    owner. A line that annotates caps by designator ("TXS0102 (C17)") speaks for those caps only; the others share what is left.
    One line for many caps: the line names its parts' supply pins on the rail and that many caps are tied to them, the
    first ones in BOM order (the rest of the line may serve parts it does not name). No entry: the text says nothing."""
    register_rails(parts)
    ics = [p for p in parts if _DECAP_IC.match(p["ref"])]
    wanted = {}                                           # (rail, field, clause) -> [(cap, [(ic, pin)])] in BOM order
    for cap in parts:
        rail, _ = _cap_pad(cap)
        if rail is None:
            continue
        on_rail = {}
        for ic in ics:
            pins = [q for q in ic.get("pins", []) if _net(q) == rail]
            reg = is_regulator(ic)
            good = [q for q in pins if _cap_pin_ok(q.get("name"), reg)] or pins       # a module's "3V3" pin: still that part
            if good:
                on_rail[ic["ref"]] = (ic, [q for q in pins if _reg_pin(reg, q.get("name"))], good)
        for field in _ROLE_FIELDS:
            notes, shared = _role_clauses(str(cap.get(field) or ""))
            text = notes[cap["ref"]] if cap["ref"] in notes else shared
            named = [r for r, (ic, _, _) in on_rail.items() if text and _names_part(text, ic)]
            found = []
            hit = None if named else _REG_HINT.search(text)
            if named:
                found = [(r, _num(q)) for r in named for q in on_rail[r][2]]
            elif hit:                                        # the kind of part, never by the word alone: a regulator pin of that kind here
                direction = _IN_PIN if re.search(r"\binput\b", text, re.I) and not re.search(r"\boutput\b", text, re.I) else \
                    _OUT_PIN if re.search(r"\boutput\b", text, re.I) and not re.search(r"\binput\b", text, re.I) else None
                kinds = {k for k, rx in (("sw", _SW_KIND), ("ldo", _LDO_KIND)) if rx.search(hit.group(0))}
                for r, (ic, rpins, _) in on_rail.items():
                    if kinds and _reg_kind(ic) not in (kinds | {None}):
                        continue
                    mine = [q for q in rpins if direction is None or direction.match(str(q.get("name") or "").strip())] or rpins
                    found += [(r, _num(q)) for q in mine]
            if named:                                   # the role writes one supply pin of it (VDDA): the cap is for that pin only
                found = [(r, _num(q)) for r in named for q in (_pins_in_text(on_rail[r][2], text) or on_rail[r][2])]
            if found:
                wanted.setdefault((rail, field, text.strip().lower()), []).append((cap["ref"], found))
                break
    out = {}
    for group in wanted.values():
        pins = {pin for _, found in group for pin in found}
        for cap, found in group[:len(pins)] if len(group) > len(pins) else group:
            out[cap] = found
    return out


def decap_pin_prefs(parts):
    """{cap ref: [(IC ref, pin number)]} for the caps whose BOM role writes one supply pin name ("MCU VDDA decoupling", "U1 VBAT bypass")
    that exactly one IC has on the cap's rail (or that the named IC has): the pin the cap is for. Only a preference for where the placer
    puts it first (no finding is made of it); a text with several pin names ("3x VDD, VDDA, NRST") says nothing about one cap."""
    register_rails(parts)
    ics = [p for p in parts if _DECAP_IC.match(p["ref"])]
    out = {}
    for cap in parts:
        rail, _ = _cap_pad(cap)
        if rail is None:
            continue
        for field in _ROLE_FIELDS:
            notes, shared = _role_clauses(str(cap.get(field) or ""))
            text = notes[cap["ref"]] if cap["ref"] in notes else shared
            if not text:
                continue
            by_pin = {}
            for ic in ics:
                pins = [q for q in ic.get("pins", []) if _net(q) == rail and _cap_pin_ok(q.get("name"), is_regulator(ic))]
                if pins and _pins_in_text(pins, text):
                    by_pin[ic["ref"]] = [(ic["ref"], _num(q)) for q in _pins_in_text(pins, text)]
            named = [r for r in by_pin if _names_part(text, next(p for p in ics if p["ref"] == r))]
            pick = named if len(named) == 1 else list(by_pin) if len(by_pin) == 1 and not named else []
            if pick:
                out[cap["ref"]] = by_pin[pick[0]]
                break
    return out


def decap_owners(parts, hints):
    """{cap ref: set of IC refs} the parts each cap goes to. A cap with a hint: the parts it names, and no other. Without one (a
    preference: another pin takes it when none of these is within reach), on a rail that feeds both regulators and other ICs
    (a regulator's slot is one of its input/output pins; an IC counts as "other" with more than 4 pins, unless it is a regulator
    that has an input/output pin: a part that only says "converter" or sits in a SOT-23-5 gets caps for its VDD / VCC): bulk caps (above BULK_F) go to the regulators first; then, for each regulator left, the largest cap from REG_CAP_F
    up to BULK_F (a regulator's usual 1-10 uF); the others, smallest first, to the other ICs' supply pins and only then to a
    regulator. A cap with no entry goes wherever it fits best."""
    register_rails(parts)
    out = {c: {ic for ic, _ in pins} for c, pins in hints.items()}
    plain, regs, caps = {}, {}, {}                      # rail -> supply pins of other ICs / regulators / [(farads, ref)]
    for part in parts:
        rail, _ = _cap_pad(part)
        if rail is not None:
            caps.setdefault(rail, []).append((cap_farads(part_value(part)), part["ref"]))
        if not _DECAP_IC.match(part["ref"]):
            continue
        reg = is_regulator(part)
        real = reg and any(_REG_PIN.match(str(q.get("name") or "").strip()) for q in part.get("pins", []))
        checked = len(part.get("pins", [])) > 4 and not real      # a "converter" with no in/out pin is an ordinary IC
        for q in part.get("pins", []):
            if is_rail(_net(q)) and _cap_pin_ok(q.get("name"), reg):
                if _reg_pin(reg, q.get("name")):
                    regs.setdefault(_net(q), set()).add(part["ref"])
                elif checked:
                    plain.setdefault(_net(q), []).append(part["ref"])
    for rail, mine in caps.items():
        if rail not in plain or rail not in regs:
            continue
        served = [(f, out[c]) for f, c in mine if c in out]
        pins = max(0, len(plain[rail]) - sum(1 for f, o in served if o <= set(plain[rail]) and (f is None or f <= BULK_F)))
        slots = len([r for r in regs[rail] if not any(r in o for _, o in served)])
        free = sorted(((f, c) for f, c in mine if c not in out), key=lambda t: float("inf") if t[0] is None else t[0])
        bulk = [c for f, c in free if f is not None and f > BULK_F]
        small = [(f, c) for f, c in free if f is None or f <= BULK_F]
        for c in bulk[:slots]:                                  # a regulator wants the big one
            out[c] = set(regs[rail])
        slots -= min(slots, len(bulk))
        mid = [(f, c) for f, c in small if f is not None and f >= REG_CAP_F][::-1][:slots]     # then the largest of its usual size
        for _, c in mid:
            out[c] = set(regs[rail])
        slots -= len(mid)
        small = [c for _, c in small if c not in out]
        for c in small[:pins]:                                  # the smallest, one for each supply pin of the other ICs
            out[c] = set(plain[rail])
        left = small[pins:]
        for c in left[len(left) - min(slots, len(left)):]:      # then the largest left over for the regulator
            out[c] = set(regs[rail])
    return out


def _part_label(part):
    return next((str(part[k]) for k in ("bom_mpn", "mpn", "bom_value", "value") if part.get(k)), "")


def decap_role_findings(parts, hints, xy, covered=(), limit=DECAP_NEAR_MM):
    """[{level, ref, text}] from where the pads are (xy(ref, pin number) -> (x, y) or None), shared by the plan and the read-back.
    A cap whose BOM role names an IC that is not a regulator and that is farther than `limit` from it: an error (up to BULK_F) or a
    warning. A regulator's in/out cap has no mm limit (the 3 mm is for IC supply pins); it is fine when its rail pad is nearer to the
    regulator's pin than to any other IC's supply pin on that rail, else a warning names the part it sits at. A regulator pin whose
    rail has no capacitor, or none that sits at the regulator: a warning. `covered` holds the (IC, rail) a cap's own finding already
    tells, which the regulator check skips."""
    register_rails(parts)
    by_ref = {p["ref"]: p for p in parts}
    chints = connector_cap_hints(parts)
    covered = set(covered)
    out = []

    def dist(a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1])

    def other_home(a, rail, skip):
        """(distance, text) of the supply pin of another IC, or any pin of a connector (J/P: where the rail comes in), on `rail` that is
        nearest to point a, or None. Inductors and other passives are not places a cap can sit at: a buck's cap is right by its inductor."""
        best = None
        for o in parts:
            conn = is_connector(o["ref"])
            if o["ref"] == skip or not (conn or _DECAP_IC.match(o["ref"])):
                continue
            for q in o.get("pins", []):
                name = str(q.get("name") or "").strip()
                if _net(q) != rail or xy(o["ref"], _num(q)) is None:
                    continue
                if not (conn or is_supply_pin_name(name) or (is_regulator(o) and _REG_PIN.match(name))):
                    continue
                d = dist(a, xy(o["ref"], _num(q)))
                if best is None or d < best[0]:
                    lab = _part_label(o)
                    best = (d, pin_text(o["ref"], _num(q), name, lab))
        return best

    for ref, pins in hints.items():
        rail, num = _cap_pad(by_ref[ref])
        a = xy(ref, num)
        near = [(dist(a, xy(*q)), q) for q in pins if a is not None and xy(*q) is not None]
        if not near:
            continue
        d, (ic, pad) = min(near)
        part = by_ref[ic]
        name = next((str(q.get("name") or "") for q in part.get("pins", []) if _num(q) == pad), "")
        reg = is_linear_in_out(part, name)      # only an LDO's in/out pin; a switcher, or a VDD/VCC/BIAS pin, keeps the 3 mm
        label = _part_label(part)
        pin = pin_text(ic, pad, name, label)
        if reg:
            if d <= limit + DECAP_TOL_MM:                    # a cap this close does sit at the regulator, whatever else is nearer
                continue
            home = other_home(a, rail, ic)
            if home is None or d <= home[0]:
                continue
            covered.add((ic, rail))
            out.append({"level": "warning", "ref": ref, "text":
                        f"{ref} is {d:.1f} mm from {pin}, the part its BOM role names, but {home[0]:.1f} mm from {home[1]}: "
                        f"it sits at that part, not at the regulator (see the regulator datasheet's layout section)"})
            continue
        if d <= limit + DECAP_TOL_MM:
            continue
        f = cap_farads(part_value(by_ref[ref]))
        level = "error" if not is_switcher(part) and (f is None or f <= BULK_F) else "warning"
        out.append({"level": level, "ref": ref, "text":
                    f"{ref} is {d:.1f} mm from {pin}, the part its BOM role names; limit {limit:g} mm (place it as close as possible to that part)"})
    for part in parts:
        ic = part["ref"]
        if not _DECAP_IC.match(ic) or not is_regulator(part):
            continue
        nets = {}
        for q in part.get("pins", []):
            if is_rail(_net(q)) and _REG_PIN.match(str(q.get("name") or "").strip()) and xy(ic, _num(q)) is not None:
                nets.setdefault(_net(q), []).append(q)
        for rail, pins in sorted(nets.items()):
            if (ic, rail) in covered:
                continue
            found = []                     # (distance to the regulator's pins, cap, where the cap sits: other_home or None)
            for cap in parts:
                crail, num = _cap_pad(cap)
                a = xy(cap["ref"], num) if crail == rail and cap["ref"] not in chints else None     # a connector's cap serves the connector
                if a is not None:
                    found.append((min(dist(a, xy(ic, _num(q))) for q in pins), cap["ref"], other_home(a, rail, ic)))
            switcher = is_switcher(part)
            names = ", ".join(f"{_num(q)} {q.get('name')}" for q in pins)
            label = _part_label(part)
            who = f"regulator {ic}" + (f" ({label})" if label else "")
            if not found:
                text = f"{who}: no capacitor on {rail} at its input/output pin {names}; see the regulator datasheet for the one it needs"
            elif any(d <= limit + DECAP_TOL_MM or (not switcher and (home is None or d <= home[0])) for d, _, home in found):
                continue
            elif switcher:                 # the input cap closes the switching loop: it must be within the limit, wherever else it could sit
                d, cap, _ = min(found, key=lambda t: t[0])
                text = (f"{cap} is {d:.1f} mm from {who} pin {names} and is the nearest capacitor on {rail}: none within {limit:g} mm "
                        "(see the regulator datasheet's layout section)")
            else:
                d, cap, home = min(found, key=lambda t: t[0])
                text = (f"{cap} is {d:.1f} mm from {who} pin {names} and is the nearest capacitor on {rail}, but it sits at {home[1]} "
                        f"({home[0]:.1f} mm): no capacitor at the regulator (see the regulator datasheet's layout section)")
            out.append({"level": "warning", "ref": ic, "text": text})
    return out


OUTLINE_LAYER = 57          # Mechanical 1: the layer the shipped OutJob plots as the board outline (.GM1; layer id 16908289)
OUTLINE_WIDTH_MM = 0.15     # JLC: draw the outline 0.15 mm wide (same as scripts/jlc_testboard.py)


def outline_layer_free(doc):
    """(tracks, arcs) a PcbDoc holds on the outline layer that are not part of a footprint: somebody's outline drawing."""
    tracks = [t for t in doc.get("tracks", []) if t.get("layer") == OUTLINE_LAYER and not t.get("in_component")]
    arcs = [a for a in doc.get("arcs", []) if a.get("layer") == OUTLINE_LAYER and not a.get("in_component")]
    return tracks, arcs


def outline_drawing_problems(doc, outline, tol=0.05):
    """What is wrong with the outline layer (Mechanical 1) of a read-back PcbDoc against the board shape `outline` [x0, y0, x1, y1] mm:
    nothing drawn, drawn but not closed, or not the board shape (box off by more than tol mm). [] when it is a closed drawing of it."""
    tracks, arcs = outline_layer_free(doc)
    if not tracks and not arcs:
        return ["the outline layer (Mechanical 1) has no drawing: the board shape is set but nothing is drawn, so the outline Gerber "
                "(.GM1) comes out empty"]
    xs = [v for t in tracks for v in (t["x1_mm"], t["x2_mm"])]
    ys = [v for t in tracks for v in (t["y1_mm"], t["y2_mm"])]
    for a in arcs:       # an arc on the outline: its circle box is a safe outer bound for the extent check
        r = a.get("r_mm") or 0
        xs += [a.get("cx_mm", 0) - r, a.get("cx_mm", 0) + r]
        ys += [a.get("cy_mm", 0) - r, a.get("cy_mm", 0) + r]
    box = [min(xs), min(ys), max(xs), max(ys)]
    probs = []
    if any(abs(a - b) > tol for a, b in zip(box, outline)):
        probs.append(f"the outline drawn on Mechanical 1 is {[round(v, 2) for v in box]} mm, the board shape is {[round(v, 2) for v in outline]} mm")
    if not arcs:
        ends = {}
        for t in tracks:
            for p in ((round(t["x1_mm"] / tol), round(t["y1_mm"] / tol)), (round(t["x2_mm"] / tol), round(t["y2_mm"] / tol))):
                ends[p] = ends.get(p, 0) + 1
        if not tracks or any(n % 2 for n in ends.values()):
            probs.append("the outline drawn on Mechanical 1 is not a closed shape (loose line ends)")
    return probs


def plan_commands(doc, outline, create_outline, places, footprints, parts, pcblib, replace=False, draw_outline=False):
    """Script lines for the bridge. PCBBEGIN doc replace; OUTLINE doc x0 y0 x1 y1 (mm); PLACEFP doc ref footprint pcblib x y rot
    libref sourceid; PADNET doc ref pad net; PCBSAVE doc. A footprint is placed from the project PcbLib and linked like ECO does
    (designator, source designator, library reference, footprint library) and each pad gets its net from the netlist so a later
    Update PCB matches the part instead of adding a duplicate."""
    by_ref = {p["ref"]: p for p in parts}
    d = str(doc)
    cmds = [("PCBBEGIN", d, "1" if replace else "0")]
    if create_outline and outline:
        cmds.append(("OUTLINE", d) + tuple(f"{v:g}" for v in outline))
    if draw_outline and outline:         # the bridge draws nothing when the layer already holds a drawing
        cmds.append(("OUTLINEDRAW", d) + tuple(f"{v:g}" for v in outline) + (f"{OUTLINE_WIDTH_MM:g}",))
    for pl in places:
        p = by_ref[pl["ref"]]
        cmds.append(("PLACEFP", d, pl["ref"], pl["footprint"], str(pcblib), f"{pl['x']:g}", f"{pl['y']:g}", f"{pl['rot']:g}",
                     str(p.get("lib_ref") or p.get("symbol") or ""), str(p.get("value") or ""),
                     f"{(pl.get('label') or [pl['x'], pl['y']])[0]:g}", f"{(pl.get('label') or [pl['x'], pl['y']])[1]:g}",
                     f"{pl.get('label_h', LABEL_H):g}", f"{LABEL_LINE:g}",
                     ("\\" + p["uid"]) if p.get("uid") else "", str(p.get("sheet") or ""),
                     f"{pl.get('label_rot', label_rotation(pl['rot'])):g}"))
        for pin in p.get("pins", []):
            net = str(pin.get("net") or "").strip()
            if net and net.upper() not in ("NC", "N/C"):
                cmds.append(("PADNET", d, pl["ref"], str(pin.get("num", pin.get("number", ""))), net))
    cmds.append(("PCBSAVE", d))
    holes = [float(p["hole_mm"]) for p in parts if p.get("mech") == "hole" and p.get("hole_mm")]
    if holes:                 # the board's own Hole Size rule must cover the holes the system places (Altium's default maximum is 100 mil)
        coord = int(round(max(max(holes), HOLE_RULE_MAX_MM) * 10000 / MIL))
        cmds += [("RULE", d, "HoleSize", "HoleSize", "All", "All", "1", f"MaxLimit={coord}"), ("PCBSAVE", d)]
    return cmds


def text_problems(parts):
    bad = []
    for p in parts:
        names = [p["ref"], p.get("footprint") or ""] + [str(x.get("net") or "") for x in p.get("pins", [])]
        for t in names:
            if not all(32 <= ord(c) < 127 for c in t):
                bad.append(f"{p['ref']}: name {t!r} has a non-ASCII character, a tab or a line break: rename it")
    return sorted(set(bad))


def occupied(doc):
    """What a PcbDoc already holds that placing over would destroy: ({placed refs}, track+via+arc count)."""
    refs = [c["ref"] for c in doc.get("components", []) if c.get("ref")]
    n = len(doc.get("tracks", [])) + len(doc.get("vias", [])) + len(doc.get("arcs", []))
    return refs, n


def _seg_touches_pad(a, b, rect, hw, rounded=False):
    """The track (a, b, half width hw) touches the pad: its box, or for a round / oval pad the ellipse inscribed in the box (the
    corners of the box are not copper)."""
    from altium import route as rt
    if not rounded:
        return rt._seg_rect(a, b, rect) <= hw
    cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
    ha, hb = (rect[2] - rect[0]) / 2 + hw, (rect[3] - rect[1]) / 2 + hw
    if ha <= 0 or hb <= 0:
        return False
    n = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 0.02) + 1)
    for i in range(n + 1):
        x, y = a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n
        if ((x - cx) / ha) ** 2 + ((y - cy) / hb) ** 2 <= 1.0:
            return True
    return False


def unrouted(doc, tol=0.02):
    """[(net, [pad tags])]: for every net with two or more pads, the groups of pads that tracks and vias do not join (copper
    pours and polygons are not read, so a net meant to be poured shows as unrouted: the caller says so). Same rule as Altium: a
    track joins what its body (not only its ends) touches on its layer, a via joins every layer, a through-hole pad joins both."""
    from altium import route as rt
    pads = [p for p in doc.get("pads", []) if p.get("net") and p.get("ref")]
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        parent[find(a)] = find(b)

    rects = [rt._pad_rect(p) for p in pads]
    lay_of = [set(range(1, 33)) if len(ls) == 2 else {1 if ls[0] == rt.TOP else 32}      # through hole: every copper layer, inner ones too
              for ls in (rt._pad_layers(p) for p in pads)]
    tracks = [t for t in doc.get("tracks", []) if t.get("net")]
    vias = [v for v in doc.get("vias", []) if v.get("net")]
    seg = lambda t: ((t["x1_mm"], t["y1_mm"]), (t["x2_mm"], t["y2_mm"]))
    for k, t in enumerate(tracks):
        a, b = seg(t)
        hw = t.get("width_mm", 0) / 2 + tol
        for j, p in enumerate(pads):
            if p["net"] == t["net"] and t["layer"] in lay_of[j] and _seg_touches_pad(a, b, rects[j], hw, rt._round_pad(p)):
                union(("track", k), ("pad", j))
        for m, u in enumerate(tracks[k + 1:], k + 1):
            if u["net"] == t["net"] and u["layer"] == t["layer"]:
                c, d = seg(u)
                if rt._seg_seg(a, b, c, d) <= hw + u.get("width_mm", 0) / 2:
                    union(("track", k), ("track", m))
        for m, v in enumerate(vias):
            if v["net"] == t["net"] and rt._pt_seg(v["x_mm"], v["y_mm"], a[0], a[1], b[0], b[1]) <= hw + max(v.get("dia_mm", 0) / 2, tol):
                union(("track", k), ("via", m))
    for m, v in enumerate(vias):
        r = max(v.get("dia_mm", 0) / 2, tol)
        for j, p in enumerate(pads):
            if p["net"] == v["net"] and rt._seg_rect((v["x_mm"], v["y_mm"]), (v["x_mm"], v["y_mm"]), rects[j]) <= r:
                union(("via", m), ("pad", j))
        for n2, w in enumerate(vias[m + 1:], m + 1):
            if w["net"] == v["net"] and math.hypot(v["x_mm"] - w["x_mm"], v["y_mm"] - w["y_mm"]) <= r + max(w.get("dia_mm", 0) / 2, tol):
                union(("via", m), ("via", n2))
    groups = {}
    for k, p in enumerate(pads):
        groups.setdefault(p["net"], {}).setdefault(find(("pad", k)), []).append(f"{p['ref']}-{p['name']}")
    return [(net, sorted(sum(g.values(), []))) for net, g in sorted(groups.items()) if len(g) > 1]
def _abs_pad_rect(p):
    """[x0, y0, x1, y1] of a read_pcbdoc pad (board mm, with its own turn)."""
    sx, sy = p.get("sx_mm", 0), p.get("sy_mm", 0)
    rot = float(p.get("rot") or 0) % 180
    if abs(rot - 90) < 0.5:
        sx, sy = sy, sx
    elif min(rot, 180 - rot) > 0.5:
        sx = sy = math.hypot(sx, sy)
    return [p["x_mm"] - sx / 2, p["y_mm"] - sy / 2, p["x_mm"] + sx / 2, p["y_mm"] + sy / 2]


def _pad_rects(doc):
    """{(ref, pad name): [x0, y0, x1, y1]} the copper of every pad of a saved board."""
    return {(p.get("ref"), str(p.get("name"))): _abs_pad_rect(p) for p in doc.get("pads", []) if isinstance(p, dict) and p.get("ref") and "x_mm" in p}


def real_body_boxes(comp, pad_rects, fp=None):
    """(body, outline) of a PcbDoc component (body_bbox_mm, outline_bbox_mm; absolute mm) with a stray 3D body left out, by the rule the
    placer plans with (stray_body): the library footprint `fp`, when given, tells it (its body is stray: the board's body and the outline
    that touches it go); without it the body is stray when it keeps away from the pads and the outline stands elsewhere. Planning, the
    read-back (verify_layout) and the opening direction of a connector (checks/board.py) all take their body from here."""
    body, outline = comp.get("body_bbox_mm"), comp.get("outline_bbox_mm")
    pads = _union(pad_rects)
    stray = (stray_body_mm(fp) is not None) if fp is not None and body else stray_body(pads, None, [outline] if outline else [], body)
    if stray:
        return None, (None if outline and _touches(outline, body, 0.0) else outline)
    return body, outline


def real_boxes(doc, footprints=None):
    """{ref: [x0, y0, x1, y1]} the real extent of every part of a saved board (read_pcbdoc with geometry=True gives the body and the
    silkscreen box): pads (turned as they are), 3D body, silkscreen / mechanical outline, and, when `footprints` ({name: read_pcblib
    footprint}) is given, the library's own extent moved and turned to where the part sits."""
    out = {}
    for c in doc.get("components", []):
        ref = c.get("ref")
        pad_rects = [_abs_pad_rect(p) for p in doc.get("pads", []) if p.get("ref") == ref and "x_mm" in p]
        fp = (footprints or {}).get(c.get("pattern"))
        boxes = pad_rects + list(real_body_boxes(c, pad_rects, fp))
        if fp is not None and footprint_extent(fp):
            rot = round(float(c.get("rotation") or 0)) % 360
            if rot % 90 == 0:
                boxes.append(_moved(rot_box(footprint_extent(fp), rot), c.get("x_mm", 0), c.get("y_mm", 0)))
        out[ref] = _union(boxes)
    return {r: b for r, b in out.items() if b}


def _designators(doc):
    """{ref: [x0, y0, x1, y1]} the drawn designators of a saved board (the text origin is its lower left corner)."""
    out = {}
    for t in doc.get("texts") or []:
        if t.get("kind") != "designator":
            continue
        h = t.get("height_mm") or 0
        w = len(t.get("text", "")) * h * 0.6
        if round(t.get("rotation") or 0) % 180 == 90:
            w, h = h, w
        out[t["text"]] = [t["x_mm"], t["y_mm"], t["x_mm"] + w, t["y_mm"] + h]
    return out


def decap_distance_warnings(doc, plan_parts, limit=DECAP_NEAR_MM):
    """Read-back check of the decoupling rule, WARNINGS only (a far cap never undoes a placement): every decoupling cap (a 2-pad C
    between a supply rail and ground, not bulk above BULK_F) whose rail pad is more than `limit` mm (pad centre to pad centre, +
    DECAP_TOL_MM) from the nearest supply pin of a U/IC part on the same rail. Supply pins are told by NAME (VDD, VCC, VBAT, VCAP...: a
    RESET/EN pin is not one), so pins without names are never checked; an IC with 4 pads or fewer is skipped. A regulator's
    own cap is not measured here (no mm limit). Texts are decap_text's. A cap whose BOM role names a part is measured to that part
    instead (any value), and a regulator's caps (nearer to another IC, or none) are told: decap_role_findings."""
    register_rails(plan_parts)
    at = {(p.get("ref"), str(p.get("name"))): (p["x_mm"], p["y_mm"]) for p in doc.get("pads", []) if isinstance(p, dict) and "x_mm" in p and p.get("ref")}
    pad_rects = _pad_rects(doc)
    pins = {}                                        # rail -> [(ic, num, name, (x, y), LDO in/out pin, switcher)]
    for part in plan_parts:
        if not is_ic_ref(part["ref"]):
            continue
        reg = is_regulator(part)
        if len(part.get("pins", [])) <= 4 and not reg:
            continue
        for pin in part.get("pins", []):
            num, net, name = str(pin.get("num", pin.get("number", ""))), str(pin.get("net") or "").strip(), str(pin.get("name") or "").strip()
            if is_rail(net) and (part["ref"], num) in at and (is_supply_pin_name(name) or (reg and _REG_PIN.match(name))):
                pins.setdefault(net, []).append((part["ref"], num, name, at[part["ref"], num], is_linear_in_out(part, name), is_switcher(part)))
    out, covered = [], set()
    hints = decap_hints(plan_parts)
    chints = connector_cap_hints(plan_parts)
    for part in plan_parts:
        rail, cap_num = _cap_pad(part)
        f = cap_farads(part_value(part))
        if rail is None or rail not in pins or part["ref"] in hints or part["ref"] in chints or (f is not None and f > BULK_F):
            continue                       # (a connector's cap is judged by role_near_findings: next to its connector, not at an IC pin)
        xy = at.get((part["ref"], cap_num))
        if xy is None:
            continue
        d, ic, num, name, _, ldo, reg = min(((math.hypot(xy[0] - q[3][0], xy[1] - q[3][1]), *q) for q in pins[rail]), key=lambda t: t[0])
        if d > limit + DECAP_TOL_MM and not ldo:             # the 3 mm limit is for IC supply pins; an LDO's in/out cap follows its datasheet
            level, text = decap_text(part["ref"], d, ic, num, name, reg, _part_label(next((q for q in plan_parts if q["ref"] == ic), {})))
            out.append(Warn("requirement" if level == "error" else "decap_distance", text))
            covered.add((ic, rail))
    xy = lambda r, n: at.get((r, str(n)))
    return (out + [Warn("requirement" if f["level"] == "error" else "decap_distance", f["text"]) for f in decap_role_findings(plan_parts, hints, xy, covered, limit)]
            + [Warn("other", f["text"]) for f in crystal_findings(plan_parts, xy) + role_near_findings(plan_parts, xy, real_boxes(doc).get, lambda r, n: pad_rects.get((r, str(n))))])


def constraint_records(doc, plan_parts):
    """R3 / W24: the typed records a placement is judged by, measured on the read-back board: {"C10": {"kind": "decap", "mm", "ic", "pin"}, "Y1": {"kind":
    "crystal", "mm", "ic", "pin"}}. A decoupling cap (a 2-pad C between a supply rail and ground, not bulk) is measured to its nearest supply pin of a
    U/IC part on the same rail; a crystal to the farthest of the oscillator pins it connects to. What cannot be measured (no pad position) is left out,
    never guessed."""
    register_rails(plan_parts)
    at = {(p.get("ref"), str(p.get("name"))): (p["x_mm"], p["y_mm"]) for p in doc.get("pads", []) if isinstance(p, dict) and "x_mm" in p and p.get("ref")}
    out, pins = {}, {}
    for part in plan_parts:
        if not is_ic_ref(part["ref"]):
            continue
        reg = is_regulator(part)
        if len(part.get("pins", [])) <= 4 and not reg:
            continue
        for pin in part.get("pins", []):
            num, net, name = str(pin.get("num", pin.get("number", ""))), str(pin.get("net") or "").strip(), str(pin.get("name") or "").strip()
            if is_rail(net) and (part["ref"], num) in at and (is_supply_pin_name(name) or (reg and _REG_PIN.match(name))):
                pins.setdefault(net, []).append((part["ref"], num, at[part["ref"], num]))
    hints, chints, boxes = decap_hints(plan_parts), connector_cap_hints(plan_parts), real_boxes(doc)
    pad_rects = _pad_rects(doc)
    for part in plan_parts:
        ref = part["ref"]
        rail, cap_num = _cap_pad(part)
        f = cap_farads(part_value(part))
        if rail is None or (ref not in hints and ref not in chints and (rail not in pins or (f is not None and f > BULK_F))):
            continue
        xy = at.get((ref, cap_num))
        if xy is None:
            continue
        # the target is the one the placer and the findings use: the pins the BOM role names (decap_hints), the connector it names
        # (connector_cap_hints), else the nearest supply pin of any IC on the rail
        if ref in hints:
            cands, limit = [(ic, pin, at.get((ic, pin))) for ic, pin in hints[ref]], DECAP_NEAR_MM
        elif ref in chints:
            conn, cpins = chints[ref]
            cands = [(conn, pin, at.get((conn, pin))) for pin in cpins]
            limit = CONN_CAP_NEAR_MM + min([_pin_depth(boxes.get(conn), c[2], pad_rects.get((conn, c[1]))) for c in cands if c[2] is not None] or [0.0])
        else:
            cands, limit = list(pins[rail]), DECAP_NEAR_MM
            cands = [(c[0], c[1], c[2]) for c in cands]
        cands = [c for c in cands if c[2] is not None]
        if not cands:
            continue
        d, ic, num, pin_xy = min(((math.hypot(xy[0] - c[2][0], xy[1] - c[2][1]), c[0], c[1], c[2]) for c in cands), key=lambda t: t[0])
        other = next((str(q.get("num", q.get("number", ""))) for q in part.get("pins", []) if str(q.get("num", q.get("number", ""))) != cap_num), None)
        oxy = at.get((ref, other))
        out[ref] = {"kind": "decap", "mm": round(d, 2), "ic": ic, "pin": num}
        ic_part = next((q for q in plan_parts if q["ref"] == ic), {})
        pin_name = next((str(q.get("name") or "") for q in ic_part.get("pins", []) if str(q.get("num", q.get("number", ""))) == num), "")
        if pin_name:
            out[ref]["name"] = pin_name
        if _part_label(ic_part):
            out[ref]["label"] = _part_label(ic_part)
        if limit != DECAP_NEAR_MM:
            out[ref]["limit"] = limit
        if oxy is not None:               # where the cap stood: its rail pad and its other pad from the pin pad (only plan_placement's unused-by-place_on previous= path reads it, see W20)
            out[ref].update(off=[round(xy[0] - pin_xy[0], 3), round(xy[1] - pin_xy[1], 3)],
                            gnd=[round(oxy[0] - pin_xy[0], 3), round(oxy[1] - pin_xy[1], 3)])
    for part in plan_parts:
        if not is_crystal(part, len(part.get("pins", []))):        # Y and X designators and the BOM text, as the placement itself finds them
            continue
        far = None
        for pin in part.get("pins", []):
            net, num = str(pin.get("net") or "").strip(), str(pin.get("num", pin.get("number", "")))
            a = at.get((part["ref"], num))
            if not net or is_gnd(net) or a is None:
                continue
            for o in plan_parts:
                if o["ref"] == part["ref"] or not is_ic_ref(o["ref"]):
                    continue
                for q in o.get("pins", []):
                    b = at.get((o["ref"], str(q.get("num", q.get("number", "")))))
                    if str(q.get("net") or "").strip() == net and b is not None:
                        d = math.hypot(a[0] - b[0], a[1] - b[1])
                        if far is None or d > far["mm"]:
                            far = {"kind": "crystal", "mm": round(d, 2), "ic": o["ref"], "pin": str(q.get("num", q.get("number", "")))}
                            if q.get("name"):
                                far["name"] = str(q["name"])
        if far:
            out[part["ref"]] = far
    return out


def regression_warnings(previous, current, tol_mm=0.5):
    """R3 / W24: a placement that moved a constrained part farther from its pin than the previous placement had it names that record:
    ["C13 is 6.4 mm from U1 pin 22 (was 2.1 mm in the previous placement): this placement is worse for it"]. Records only one side has, and records
    whose target (part and pin) changed, are not compared."""
    out = []
    for ref in sorted(set(previous or {}) & set(current or {})):
        a, b = previous[ref], current[ref]
        if (a.get("ic"), str(a.get("pin"))) != (b.get("ic"), str(b.get("pin"))):
            continue                                 # another target than before: the old number measured something else
        if b["mm"] > a["mm"] + tol_mm:
            out.append(Warn("regression", f"{ref} is {b['mm']:.1f} mm from {pin_text(b['ic'], b['pin'], b.get('name', ''), b.get('label', ''))} (was {a['mm']:.1f} mm in the previous placement): this placement is worse for it"))
    return out


def verify_notices(doc) -> list[str]:
    """What verify_layout could not check, as notices (never problems: a problem makes the caller restore the backup,
    and a placement whose designators merely were not read is not a failed placement)."""
    if doc.get("texts") is None:
        return [Warn("other", "designators not read, not checked (the Texts6 stream could not be read, so designator visibility, overlaps and height were skipped)")]
    return []


def verify_layout(doc, plan_parts, outline=None, clearance_mm=0.0, places=None, footprints=None, edge_copper_mm=EDGE_COPPER_MM):
    """Saved PcbDoc (read_pcbdoc dict, ideally geometry=True) against the netlist parts [{ref, footprint, pins}]. Problem strings,
    empty = it matches. Checks: every part there on the right footprint; every pad (every pad of a shared number too) on the net
    the netlist gives it; no stray parts; no two parts whose REAL extents (pads, 3D body, silkscreen) come closer than the clearance;
    every part inside the outline (a connector's body may stick out CONNECTOR_OVERHANG_MM on one side, its mating face) and every pad
    edge_copper_mm inside it; no designator over a pad or over another designator; parts where the plan put them (`places`)."""
    problems = []
    comps = {c["ref"]: c for c in doc.get("components", [])}
    pad_nets = {}
    for p in doc.get("pads", []):
        pad_nets.setdefault((p.get("ref"), str(p.get("name"))), []).append(p.get("net") or "")
    for part in plan_parts:
        c = comps.get(part["ref"])
        if c is None:
            problems.append(f"{part['ref']} is not on the saved board")
            continue
        if part.get("footprint") and c.get("pattern") != part["footprint"]:
            problems.append(f"{part['ref']} has footprint {c.get('pattern')!r}, the netlist says {part['footprint']!r}")
        for pin in part.get("pins", []):
            want = str(pin.get("net") or "").strip()
            if want.upper() in ("NC", "N/C"):
                want = ""
            num = str(pin.get("num", pin.get("number", "")))
            if (part["ref"], num) not in pad_nets:
                problems.append(f"{part['ref']}: footprint has no pad {num} (netlist pin {pin.get('name') or ''})")
                continue
            for got in pad_nets[(part["ref"], num)]:
                if got != want:
                    problems.append(f"{part['ref']}-{num} is on net {got or 'none'}, the netlist says {want or 'none'}")
    extra = sorted(set(comps) - {p["ref"] for p in plan_parts})
    if extra:
        problems.append(f"parts on the board that are not in the netlist: {', '.join(extra)}")
    skip = {p["ref"] for p in plan_parts if p.get("mech") == "keepout"}     # a keep-out is an area, not a part: it may lie under others
    boxes = {r: b for r, b in real_boxes(doc, footprints).items() if r not in skip}
    refs = sorted(boxes)
    gap = clearance_mm if clearance_mm > 0 else 0.0
    for a in range(len(refs)):
        for b in range(a + 1, len(refs)):
            if _hit(boxes[refs[a]], boxes[refs[b]], gap - 1e-6):
                problems.append(f"{refs[a]} and {refs[b]} overlap on the board (pads, 3D body or silkscreen" + (f", closer than {gap:g} mm" if gap else "") + ")")
    if outline:
        for r, b in boxes.items():
            if _inside(b, outline, -1e-6):
                continue
            sides = [(b[0] < outline[0] - 1e-6, outline[0] - b[0]), (b[2] > outline[2] + 1e-6, b[2] - outline[2]),
                     (b[1] < outline[1] - 1e-6, outline[1] - b[1]), (b[3] > outline[3] + 1e-6, b[3] - outline[3])]
            out_sides = [d for hit, d in sides if hit]
            if is_connector(r) and len(out_sides) == 1 and out_sides[0] <= CONNECTOR_OVERHANG_MM + 1e-6:
                continue
            problems.append(f"{r} sticks out of the board outline by {max(out_sides):.2f} mm (3D body, silkscreen or pads)")
        for p in doc.get("pads", []):
            if "x_mm" not in p or not p.get("ref"):
                continue
            pb = _abs_pad_rect(p)
            d = min(pb[0] - outline[0], pb[1] - outline[1], outline[2] - pb[2], outline[3] - pb[3])
            if d < edge_copper_mm - 0.01:
                problems.append(f"{p['ref']}-{p['name']} is {d:.2f} mm from the board edge (copper must keep {edge_copper_mm:g} mm)")
    labels = {r: b for r, b in _designators(doc).items() if r not in skip}
    for ref in [p["ref"] for p in plan_parts if p["ref"] not in skip] if doc.get("texts") is not None else []:
        if ref in comps and ref not in labels:
            problems.append(f"{ref}: designator is not shown on the board")
    pad_boxes = [(f"{p['ref']}-{p['name']}", _abs_pad_rect(p)) for p in doc.get("pads", []) if "x_mm" in p and p.get("ref")]
    for ref, lb in sorted(labels.items()):
        for who, pb in pad_boxes:
            if _hit(lb, pb, -1e-6):
                problems.append(f"designator {ref} is over pad {who}")
                break
        if outline and not _inside(lb, outline, -1e-6):
            problems.append(f"designator {ref} is outside the board outline")
    lrefs = sorted(labels)
    for a in range(len(lrefs)):
        for b in range(a + 1, len(lrefs)):
            if _hit(labels[lrefs[a]], labels[lrefs[b]], -1e-6):
                problems.append(f"designators {lrefs[a]} and {lrefs[b]} overlap")
    for t in doc.get("texts") or []:
        if t.get("kind") == "designator" and (t.get("height_mm") or 0) > LABEL_H * 1.6:
            problems.append(f"designator {t['text']} is {t['height_mm']:g} mm high (more than {LABEL_H * 1.6:g} mm)")
    for pl in places or []:
        c = comps.get(pl["ref"])
        if c is None:
            continue
        dr = abs(((float(c.get("rotation") or 0) - pl["rot"] + 180) % 360) - 180)
        if abs(c.get("x_mm", 0) - pl["x"]) > 0.02 or abs(c.get("y_mm", 0) - pl["y"]) > 0.02 or dr > 0.5:
            problems.append(f"{pl['ref']} sits at ({c.get('x_mm')}, {c.get('y_mm')}) turned {c.get('rotation')}, the plan says "
                            f"({pl['x']}, {pl['y']}) turned {pl['rot']}")
    return problems


# ---- role-based "near X" constraints (netlist roles and topology only, never part names) ----
ESD_NEAR_MM = 5.0         # an ESD / TVS part stands this close to the connector pad whose data net it protects
LOAD_NEAR_MM = 4.0        # a crystal load capacitor stands this close to its crystal pad
CONN_CAP_NEAR_MM = 5.0    # a capacitor whose BOM role names a connector stands this close to that connector's pin on its rail
_ESD_TEXT = re.compile(r"\b(?:esd|tvs|transient|surge\s+protection)\b", re.I)


def _is_esd(part):
    text = " ".join(str(part.get(k) or "") for k in _ROLE_FIELDS + _NAME_FIELDS)
    return bool(_ESD_TEXT.search(text)) and 2 <= len(part.get("pins", [])) <= 8 and not is_connector(part["ref"])


def esd_paths(parts):
    """{ESD ref: [(net, connector ref, connector pin, ESD pin, [(IC ref, IC pin)])]}: for every signal net the ESD part shares with a connector,
    the connector pin, the ESD part's own pin, and the pins of other (non-connector) ICs on that net (where the data goes on to)."""
    out = {}
    by_net = {}
    for p in parts:
        for q in p.get("pins", []):
            n = _net(q)
            if n and not is_gnd(n) and not is_rail(n) and n.upper() not in ("NC", "N/C"):
                by_net.setdefault(n, []).append((p["ref"], _num(q)))
    for part in parts:
        if not _is_esd(part):
            continue
        for q in part.get("pins", []):
            n = _net(q)
            if n not in by_net:
                continue
            conn = [(r, k) for r, k in by_net[n] if is_connector(r) and r != part["ref"]]
            far = [(r, k) for r, k in by_net[n] if not is_connector(r) and r != part["ref"] and _DECAP_IC.match(r)]
            if conn:
                out.setdefault(part["ref"], []).append((n, conn[0][0], conn[0][1], _num(q), far))
    return out


def connector_cap_hints(parts):
    """{cap ref: (connector ref, [pin numbers on the cap's rail])} for the decoupling caps whose BOM role names a connector ("J2 supply")."""
    conns = [p for p in parts if is_connector(p["ref"])]
    out = {}
    for cap in parts:
        rail, _ = _cap_pad(cap)
        if rail is None:
            continue
        for field in _ROLE_FIELDS:
            notes, shared = _role_clauses(str(cap.get(field) or ""))
            text = notes[cap["ref"]] if cap["ref"] in notes else shared
            hit = [c for c in conns if text and re.search(rf"(?<![A-Za-z0-9]){re.escape(c['ref'])}(?![A-Za-z0-9])", text)
                   and any(_net(q) == rail for q in c.get("pins", []))]
            if len(hit) == 1:
                out[cap["ref"]] = (hit[0]["ref"], [_num(q) for q in hit[0].get("pins", []) if _net(q) == rail])
                break
    return out


def crystal_loads(parts):
    """{load cap ref: (crystal ref, crystal pad, net, cap pad)}: a 2-pad C between a crystal pad's net and ground."""
    xt = [p for p in parts if is_crystal(p, len(p.get("pins", [])))]
    out = {}
    for c in parts:
        if not re.match(r"^C\d", c["ref"], re.I) or len(c.get("pins", [])) != 2:
            continue
        sig = [q for q in c["pins"] if _net(q) and not is_gnd(_net(q))]
        if len(sig) != 1 or not any(is_gnd(_net(q)) for q in c["pins"]):
            continue
        for y in xt:
            for q in y.get("pins", []):
                if _net(q) == _net(sig[0]) and not is_gnd(_net(q)):
                    out.setdefault(c["ref"], (y["ref"], _num(q), _net(q), _num(sig[0])))
    return out


def _shrunk(box, m):
    return [box[0] + m, box[1] + m, box[2] - m, box[3] - m]


def _pin_depth(box, p, pad=None):
    """How deep pad `p` lies inside the box of its part (the real extent: pads, body, silkscreen): the distance from the pad's own edge
    (`pad` = its [x0, y0, x1, y1]; without it the pad is a point) to the nearest side of the box, 0 outside it or without a box. A pad on
    the end of a row of pins (every plain header) is 0 deep: the box always reaches its own copper. Only a pin a connector hides in its
    body (a card socket's contacts, the row of a USB-C receptacle) cannot be reached from outside: a part that must be "next to the
    connector" is measured from where the body ends, so the limit of its check counts that depth in."""
    if not box or p is None:
        return 0.0
    x0, y0, x1, y1 = pad or (p[0], p[1], p[0], p[1])
    return max(0.0, min(x0 - box[0], box[2] - x1, y0 - box[1], box[3] - y1))


def _limit_text(base, depth):
    """The limit a "near the connector" warning states: the base, and the depth a pin hidden in its connector body adds (0: the base only)."""
    if depth > 0:
        return f"limit {base:g} mm + {depth:.1f} mm: the pin lies inside the connector body, this tool's threshold"
    return f"limit {base:g} mm, this tool's threshold"


def role_near_findings(parts, xy, box=None, pad=None):
    """[{level, ref, text}] for every role-based "near X" constraint that xy(ref, pin) -> (x, y) | None can measure, all at once: an
    ESD/TVS part on the connector-to-IC data path next to the connector (a data net that passes through the part, one pin on each
    side, counts with its nearer pin), a crystal's load caps next to the crystal and not farther from the
    IC's oscillator pin than the crystal, a capacitor whose role names a connector next to that connector. `box(ref)` -> [x0, y0, x1, y1]
    is the extent of a part and `pad(ref, pin)` -> [x0, y0, x1, y1] the pad's own (a pin deep inside its connector is allowed that depth more: _pin_depth). What cannot be measured is not
    reported (never guessed)."""
    out = []

    def dist(a, b):
        return None if a is None or b is None else math.hypot(a[0] - b[0], a[1] - b[1])

    def depth(ref, pin):
        return _pin_depth(box(ref), xy(ref, pin), pad(ref, pin) if pad else None) if box else 0.0

    for esd, paths in sorted(esd_paths(parts).items()):
        seen = {}
        for net, conn, cpin, epin, far in paths:
            seen.setdefault((net, conn, cpin), ([], far))[0].append(epin)
        for (net, conn, cpin), (epins, far) in seen.items():
            ds_e = [x for x in (dist(xy(esd, e), xy(conn, cpin)) for e in epins) if x is not None]
            if not ds_e:
                continue
            d = min(ds_e)
            near = [e for e in epins if dist(xy(esd, e), xy(conn, cpin)) == d][0]
            ds = [x for x in (dist(xy(esd, near), xy(r, k)) for r, k in far) if x is not None]
            if d > ESD_NEAR_MM + DECAP_TOL_MM + depth(conn, cpin):
                out.append({"level": "warning", "ref": esd, "text":
                            f"{esd} is {d:.1f} mm from {conn} pin {cpin} (net {net}); an ESD part belongs next to the connector on the "
                            f"connector-to-IC data path ({_limit_text(ESD_NEAR_MM, depth(conn, cpin))})"})
            elif ds and d > min(ds) + DECAP_TOL_MM:
                out.append({"level": "warning", "ref": esd, "text":
                            f"{esd} is nearer to the IC ({min(ds):.1f} mm) than to {conn} pin {cpin} ({d:.1f} mm) on net {net}: "
                            "an ESD part belongs on the connector side of the data path"})
    by_ref = {p["ref"]: p for p in parts}
    for cap, (y, ypad, net, cpad) in sorted(crystal_loads(parts).items()):
        a, yp = xy(cap, cpad), xy(y, ypad)
        d = dist(a, yp)
        if d is None:
            continue
        ic_pins = [(r, _num(q)) for r, p in by_ref.items() if _DECAP_IC.match(r) for q in p.get("pins", [])
                   if _net(q) == net and is_osc_pin(q.get("name"))]
        di = [x for x in (dist(a, xy(r, k)) for r, k in ic_pins) if x is not None]
        dy = [x for x in (dist(yp, xy(r, k)) for r, k in ic_pins) if x is not None]
        if d > LOAD_NEAR_MM + DECAP_TOL_MM:
            out.append({"level": "warning", "ref": cap, "text":
                        f"{cap} (load capacitor of {y}) is {d:.1f} mm from {y} pad {ypad}; place it next to the crystal (limit {LOAD_NEAR_MM:g} mm, "
                        "this tool's threshold)"})
        elif di and dy and min(di) > min(dy) + DECAP_TOL_MM:
            out.append({"level": "warning", "ref": cap, "text":
                        f"{cap} (load capacitor of {y}) is {min(di):.1f} mm from the IC oscillator pin, farther than {y} ({min(dy):.1f} mm): "
                        "the load cap sits beyond the crystal and enlarges the oscillator loop"})
    for cap, (conn, pins) in sorted(connector_cap_hints(parts).items()):
        _, num = _cap_pad(by_ref[cap])
        ds = [(x, depth(conn, k)) for k in pins for x in (dist(xy(cap, num), xy(conn, k)),) if x is not None]
        if ds and all(x > CONN_CAP_NEAR_MM + DECAP_TOL_MM + dp for x, dp in ds):
            out.append({"level": "warning", "ref": cap, "text":
                        f"{cap} is {min(x for x, _ in ds):.1f} mm from {conn} (its BOM role names it); place it next to the connector "
                        f"({_limit_text(CONN_CAP_NEAR_MM, min(ds)[1])})"})
    return out


def crystal_findings(parts, xy):
    """[{level, ref, text}] a crystal farther than XTAL_NEAR_MM from an oscillator pin of the IC it connects to (the read-back of the
    placement's own check), measured pad to pad."""
    out = []
    for y in parts:
        if not is_crystal(y, len(y.get("pins", []))):
            continue
        for q in y.get("pins", []):
            n = _net(q)
            a = xy(y["ref"], _num(q))
            if not n or is_gnd(n) or a is None:
                continue
            for o in parts:
                if o["ref"] == y["ref"] or not _DECAP_IC.match(o["ref"]):
                    continue
                for r in o.get("pins", []):
                    b = xy(o["ref"], _num(r))
                    if _net(r) == n and is_osc_pin(r.get("name")) and b is not None:
                        d = math.hypot(a[0] - b[0], a[1] - b[1])
                        if d > XTAL_NEAR_MM + DECAP_TOL_MM:
                            out.append({"level": "warning", "ref": y["ref"], "text":
                                        f"{y['ref']} is {d:.1f} mm from {pin_text(o['ref'], _num(r), str(r.get('name') or ''))}" +
                                        f"; place the crystal as close as possible ({XTAL_NEAR_MM:g} mm is this tool's check threshold)"})
    return out


# ---------------------------------------------------------------- F5: Place after a hand move keeps the other parts where they are

def pose_doc(parts, footprints, poses):
    """A read_pcbdoc-shaped dict of `parts` standing at `poses` {ref: (x, y, rot)} (top side): components and pads in board mm, with the
    footprint's own pad turn. The read-back checks (constraint_records, decap_distance_warnings, real_boxes) then measure a set of poses the
    same way they measure a saved board. A part with no pose or no footprint is left out."""
    comps, pads = [], []
    for p in parts:
        ref, fp = p["ref"], footprints.get(p.get("footprint") or "")
        if ref not in poses or fp is None:
            continue
        x, y, rot = poses[ref][:3]
        comps.append({"ref": ref, "pattern": p.get("footprint"), "x_mm": x, "y_mm": y, "rotation": rot, "layer": "TOP"})
        nets = {str(q.get("num", q.get("number", ""))): str(q.get("net") or "") for q in p.get("pins", [])}
        for q in fp.get("pads", []):
            if "x" not in q:
                continue
            rx, ry = rot_point(q["x"] * MIL, q["y"] * MIL, rot)
            pads.append({"ref": ref, "name": str(q.get("name")), "x_mm": x + rx, "y_mm": y + ry, "net": nets.get(str(q.get("name")), ""),
                         "sx_mm": float(q.get("xsize") or 0) * MIL, "sy_mm": float(q.get("ysize") or 0) * MIL,
                         "rot": (float(q.get("rotation") or 0) + rot) % 360})
    return {"components": comps, "pads": pads, "tracks": [], "arcs": [], "vias": []}


def _part_box(fp, pose):
    return _moved(rot_box(footprint_box(fp), pose[2]), pose[0], pose[1])


def keep_placement(parts, footprints, outline, board, hand, moved_now, clearance_mm=0.0, connector_dirs=None, edge_copper_mm=EDGE_COPPER_MM,
                   rules=None, was=None, changed_fp=None):
    """F5 (owner, 15/12): Place after the student moved parts by hand. The parts placed by hand (`hand`) are never moved; every other part on
    the board (`board` {ref: (x, y, rot)}, as it is now) stays exactly where it is, except:
      (a) a part of the netlist that is not on the board yet gets a place;
      (b) a part that now overlaps a part moved by hand since the last placement (`moved_now`), or comes closer to it than the placer ever puts
          two parts (the IC gap it keeps between an IC and its own caps);
      (c) a decoupling cap or the crystal of a part moved since the last placement that is now beyond its distance limit (the same records the
          read-back judges: constraint_records), and the load caps of a crystal that moves or was moved, beyond LOAD_NEAR_MM.
    A part of (c) first follows the part it belongs to: the hand move's shift and turn applied to where it stood (`was` {ref: pose at the last
    placement} of the parts moved by hand), when that spot is free. The rest is placed by the planner, with every other part FIXED where it
    stands (fixed poses, never a search seeded from them, W20).
    A part of (b) that has caps or a crystal of its own (an IC the records measure to) is not moved: that would take its group along, so the
    answer is a refusal that offers the whole placement.
    A part on the board that the netlist no longer has is dropped. `changed_fp` {ref: footprint}: parts whose footprint on the board is not the
    design's (the BOM pick changed): written again with the new one where they stand; when the new one overlaps or comes too close to a
    neighbour, the part itself moves, else the neighbour, else the answer is a refusal. Same inputs, same answer: nothing here depends on order or time.
    Returns {"unchanged": bool, "places", "move": {ref: why}, "new": [refs], "dropped": [refs], "refusal": "" or why the whole placement must be
    made again (a kept part outside the outline or in a keep-out, two hand-placed parts on top of each other, no free place for a part that
    must move), "warnings", "errors", "findings"}."""
    rules = dict(rules or {})
    by_ref = {p["ref"]: p for p in parts}
    fixed_rule = dict(rules.get("fixed") or {})               # mounting holes and the like: where their rule puts them
    min_gap = min(max(GAP_MM, clearance_mm), max(IC_GAP_MM, clearance_mm - 2 * COURT_MM))
    out = {"unchanged": False, "places": [], "move": {}, "new": [], "dropped": [], "refusal": "", "warnings": [], "errors": [], "findings": [],
           "changed_fp": {}}

    def fp_of(ref):
        return footprints.get(by_ref[ref].get("footprint") or "") if ref in by_ref else None

    def box(ref):
        fp = fp_of(ref)
        return _part_box(fp, board[ref]) if fp is not None and ref in board else None

    hand = sorted(r for r in hand if r in board and r in by_ref)
    moved_now = sorted(r for r in moved_now if r in hand)
    # a kept part must still be a valid part of the board: inside the outline, out of the keep-outs, not on top of another hand-placed part
    for ref in sorted(board):
        b = box(ref)
        if b is None or ref in fixed_rule:
            continue
        pads = pads_box(fp_of(ref))
        copper = _moved(rot_box(pads, board[ref][2]), board[ref][0], board[ref][1]) if pads else b
        if not _inside(copper, outline, 0.0):         # the copper: a connector's body hangs over the edge on purpose
            who = "you placed by hand" if ref in hand else "the last placement put there"
            out["refusal"] = f"{ref}, which {who}, does not fit inside the board outline any more"
            return out
        for kb in rules.get("keepouts") or []:
            if _hit(b, kb, 0.0):
                out["refusal"] = f"{ref} stands in a keep-out area of the board"
                return out
    changed_fp = {r: f for r, f in sorted((changed_fp or {}).items()) if r in board and r in by_ref}
    for i, a in enumerate(hand):
        for b2 in hand[i + 1:]:
            if box(a) and box(b2) and _hit(box(a), box(b2), 0.0):
                grew = next((r for r in (a, b2) if r in changed_fp), None)
                out["refusal"] = (f"{grew} has a new footprint ({changed_fp[grew]}) that now overlaps {b2 if grew == a else a}, and neither can be "
                                  "moved alone. Move one of them in Altium, or place everything again") if grew else f"{a} and {b2}, both placed by hand, overlap"
                return out
    doc = pose_doc(parts, footprints, {r: board[r] for r in board if r in by_ref})
    recs = constraint_records(doc, parts)
    before = {r: tuple((was or {}).get(r, board[r])[:3]) for r in board if r in by_ref}      # the board as the last placement left it
    owner = {r: rec["ic"] for r, rec in constraint_records(pose_doc(parts, footprints, before), parts).items()}     # a cap or crystal -> its part
    loads = crystal_loads(parts)
    owner.update({cap: xt for cap, (xt, *_rest) in loads.items()})
    anchors = set(owner.values())
    move, follow = {}, {}                  # follow: ref -> the part moved by hand it goes along with
    for ref, fp in changed_fp.items():     # a new footprint where the old one stood: it must not overlap a neighbour
        if box(ref) is None:
            continue
        for o in sorted(board):
            if o == ref or o not in by_ref or o in fixed_rule or box(o) is None or not _hit(box(ref), box(o), min_gap):
                continue
            how = "overlapped" if _hit(box(ref), box(o), 0.0) else "stood too close to"
            if ref not in hand and ref not in anchors and ref not in move:
                move[ref] = f"its footprint changed to {fp} and it {how} {o}"
            elif o not in hand and o not in anchors and o not in changed_fp:
                move.setdefault(o, f"it {how} {ref}, whose footprint changed to {fp}")
            else:
                out["refusal"] = (f"{ref} has a new footprint ({fp}) that now overlaps {o}, and neither can be moved alone. Move one of them in "
                                  "Altium, or place everything again")
                return out
            break
    for ref in sorted(board):
        if ref in hand or ref in move or ref not in by_ref or ref in fixed_rule or box(ref) is None:
            continue
        for m in moved_now:
            if box(m) is not None and _hit(box(ref), box(m), min_gap):
                if ref in anchors and owner.get(ref) != m:          # only a part of the moved one's own group goes along with it
                    out["refusal"] = (f"{m}, which you moved, now overlaps {ref}; moving {ref} would take its own caps and crystal along, so the "
                                      f"other parts cannot simply stay. Move {m} to a free spot in Altium, or place everything again")
                    return out
                move[ref] = f"it overlapped {m}, which you moved" if _hit(box(ref), box(m), 0.0) else f"it stood too close to {m}, which you moved"
                if owner.get(ref) == m:
                    follow[ref] = m
                break
    for ref in sorted(recs):
        rec = recs[ref]
        if ref in hand or ref in move or ref not in board or rec.get("ic") not in moved_now:
            continue
        limit = XTAL_NEAR_MM if rec["kind"] == "crystal" else rec.get("limit", DECAP_NEAR_MM)
        if rec["mm"] > limit + DECAP_TOL_MM:
            what = "crystal" if rec["kind"] == "crystal" else "decoupling cap"
            move[ref] = f"the {what} was {rec['mm']:.1f} mm from {rec['ic']} pin {rec['pin']} after you moved {rec['ic']} (limit {limit:g} mm)"
            follow[ref] = rec["ic"]
    at = {(p["ref"], p["name"]): (p["x_mm"], p["y_mm"]) for p in doc["pads"]}
    for cap, (xt, xpad, _net, cpad) in sorted(loads.items()):
        if cap in hand or cap in move or cap not in board or not (xt in moved_now or xt in move):
            continue
        a, y = at.get((cap, str(cpad))), at.get((xt, str(xpad)))
        if xt in move:
            move[cap] = f"its crystal {xt} was moved too"
            follow[cap] = follow.get(xt, xt)
        elif a and y and math.hypot(a[0] - y[0], a[1] - y[1]) > LOAD_NEAR_MM + DECAP_TOL_MM:
            move[cap] = f"the load cap was {math.hypot(a[0] - y[0], a[1] - y[1]):.1f} mm from {xt}, which you moved (limit {LOAD_NEAR_MM:g} mm)"
            follow[cap] = xt
    new = sorted(r for r in by_ref if r not in board and r not in fixed_rule)
    dropped = sorted(r for r in board if r not in by_ref)
    rule_moved = sorted(r for r, pose in fixed_rule.items() if r in by_ref and tuple(board.get(r, ())[:3]) != tuple(pose[:3]))
    out.update(move=move, new=new, dropped=dropped, changed_fp=changed_fp)
    if not move and not new and not dropped and not rule_moved and not changed_fp:
        out["unchanged"] = True
        out["places"] = [{"ref": r, "footprint": by_ref[r]["footprint"], "x": board[r][0], "y": board[r][1], "rot": board[r][2]}
                         for r in sorted(board) if r in by_ref]
        return out
    gap = max(GAP_MM, clearance_mm)

    def kin(a, b):                         # a part and its own cap or crystal, or two of the same part's: the placer's close gap holds between them
        return owner.get(a) == b or owner.get(b) == a or (owner.get(a) is not None and owner.get(a) == owner.get(b))

    def attempt(move, follow):
        """Place `move` (the others fixed where they stand); a part of `follow` first goes along with its part. -> (plan, move with words)."""
        move = dict(move)
        fixed = {r: tuple(board[r][:3]) for r in board if r in by_ref and r not in move}
        fixed.update(fixed_rule)
        depth = {r: (1 if follow[r] in follow or owner.get(r) in follow else 0) for r in follow}      # a crystal before its load caps
        for ref in sorted(follow, key=lambda r: (depth[r], r)):     # the shift and turn of the hand move, applied to where the part stood (when that spot is free)
            m = follow[ref]
            if m not in moved_now or m not in (was or {}) or fp_of(ref) is None:
                continue
            (ox, oy, orot), (nx, ny, nrot) = tuple(was[m][:3]), tuple(board[m][:3])
            turn = (int(nrot) - int(orot)) % 360
            dx, dy = rot_point(board[ref][0] - ox, board[ref][1] - oy, turn)
            pose = (round(nx + dx, 4), round(ny + dy, 4), (int(board[ref][2]) + turn) % 360)
            b = _part_box(fp_of(ref), pose)
            pads = pads_box(fp_of(ref))
            copper = _moved(rot_box(pads, pose[2]), pose[0], pose[1]) if pads else b
            if not _inside(copper, outline, edge_copper_mm) or any(_hit(b, kb, gap) for kb in rules.get("keepouts") or []):
                continue
            if any(fp_of(o) is not None and _hit(b, _part_box(fp_of(o), op), min_gap if kin(ref, o) else gap) for o, op in fixed.items()):
                continue
            fixed[ref] = pose
            move[ref] += f"; it went along with {m}"
        plan = plan_placement(parts, footprints, outline, clearance_mm=clearance_mm, connector_dirs=connector_dirs, edge_copper_mm=edge_copper_mm,
                              rules={**rules, "fixed": fixed})
        return plan, move

    def score(plan, move):
        if plan["errors"]:
            return (1, 0, 0)
        poses = {p["ref"]: (p["x"], p["y"], p["rot"]) for p in plan["places"]}
        return (0, len(decap_distance_warnings(pose_doc(parts, footprints, poses), parts)), len(move))

    tries = [attempt(move, follow)]
    group = {r: m for r, m in sorted(owner.items()) if r in board and r not in hand and r not in fixed_rule and (m in moved_now or owner.get(m) in moved_now)}
    if any(r not in move for r in group):          # the whole group of a part moved by hand, shifted with it: its own layout stays as it was
        whole = dict(move, **{r: f"it belongs to {m if m in moved_now else owner[m]}, which you moved" for r, m in group.items() if r not in move})
        tries.append(attempt(whole, {**follow, **{r: (m if m in moved_now else owner[m]) for r, m in group.items()}}))
    plan, move = min(tries, key=lambda t: score(*t))         # fewer findings first, then fewer parts moved; the first on a tie
    out["move"] = move
    if plan["errors"]:
        out["refusal"] = "the parts that must move find no free place among the parts that stay: " + "; ".join(plan["errors"][:3])
        out["errors"] = plan["errors"]
        return out
    out.update(places=plan["places"], warnings=plan["warnings"], findings=plan.get("findings", []))
    return out


def keep_words(res, hand):
    """The plain sentences of a Place that kept the student's hand moves: what stayed, what moved and why, what was added."""
    said = []
    if hand:
        said.append(f"Kept {names_list(hand, 12)} where you placed {'it' if len(hand) == 1 else 'them'} by hand.")
    if res.get("unchanged"):
        said.append("Nothing else had to move, so the board was not changed: the other parts and the routing are as they were.")
        return said
    said += list(res.get("why_write") or [])          # the design changed: why the board is written although no part had to move
    said += [f"{r} now has footprint {fp} (the BOM changed); it stays where it was." for r, fp in sorted((res.get("changed_fp") or {}).items())
             if r not in (res.get("move") or {})]
    said += [f"Moved {r}: {why}." for r, why in sorted(res.get("move", {}).items())]
    if res.get("new"):
        said.append(f"Placed {', '.join(res['new'][:12])}: not on the board yet.")
    if res.get("dropped"):
        said.append(f"Removed {', '.join(res['dropped'][:12])}: no longer in the netlist.")
    said.append("Every other part stayed where it was. The routing was removed (the earlier board is in the backup).")
    return said
