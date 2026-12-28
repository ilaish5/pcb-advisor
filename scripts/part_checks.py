"""R3 / W13: the checks a datasheet makes mandatory run on every BOM card, and a failing part is flagged with the numbers.

  - crystal:   gm_crit = 4 * ESR * (2 pi F)^2 * (C0 + CL)^2 must stay below the MCU datasheet's maximum critical crystal gm
               (ST AN2867 section 3.4)
  - regulator: Tj = Tamb_max + (Vin - Vout) * Iout * thetaJA must stay below Tj max (a linear regulator; Tamb_max from the idea)

Fail closed: when an input cannot be read ("ESR not found", no ambient temperature in the idea) the card says "not determined" and
names the missing input; it never passes by guessing. A card is never refused here (informs only); a part that passes adds no number.
`check_card(project, line, changes, reason)` returns {"flags": [...], "not_determined": [...], "checked": [...]}."""
import math
import re

_NUM = r"(\d+(?:\.\d+)?)"


def _read(project, name):
    import store
    if not name:
        return ""
    base = store.pdir(project) / "sources"
    for n in (f"{name}.txt", f"{name}.pdf.txt", f"{str(name).rsplit('.', 1)[0]}.pdf.txt"):
        p = base / n
        if p.is_file():
            try:
                return p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return ""
    return ""


def _datasheet_text(project, rec):
    for name in (rec.get("datasheet"), rec.get("mpn")):
        t = _read(project, name)
        if t:
            return t
    return ""


def _scaled(num, unit, table):
    return float(num) * table.get((unit or "").lower().replace("µ", "u"), 1.0)


def _find(rx, text, flags=re.I):
    m = re.search(rx, text, flags)
    return m


def _freq_hz(text):
    m = _find(rf"{_NUM}\s*(k|M|G)?\s*Hz", text)
    if not m:
        return None
    return float(m.group(1)) * {"k": 1e3, "m": 1e6, "g": 1e9}.get((m.group(2) or "").lower(), 1.0)


def _crystal_freq(rec, text, ds):
    """The crystal's frequency: the card's value first, then the role and reason, then the datasheet only when it names one single frequency
    (a range or a list of frequencies is not the frequency of this part)."""
    for src in (str(rec.get("value") or ""), text):
        f = _freq_hz(src)
        if f:
            return f
    found = {round(float(m.group(1)) * {"k": 1e3, "m": 1e6, "g": 1e9}.get((m.group(2) or "").lower(), 1.0), 1)
             for m in re.finditer(rf"{_NUM}\s*(k|M|G)?\s*Hz", ds, re.I)}
    return found.pop() if len(found) == 1 else None


def _cap_f(label_rx, text):
    m = _find(rf"(?:{label_rx})[^\n\d]{{0,40}}{_NUM}\s*([pnuµ]?)F\b", text)
    if not m:
        return None
    return float(m.group(1)) * {"p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "": 1.0}[m.group(2).lower()]


def _esr_ohm(text):
    m = _find(rf"\bESR\b[^\n\d]{{0,30}}{_NUM}\s*(k?)\s*(?:Ω|ohms?|R)\b", text)
    if not m:
        return None
    return float(m.group(1)) * (1e3 if m.group(2).lower() == "k" else 1.0)


def _squeeze(ln):
    """A PDF text line with its digits spread out ("0 . 5 6 uA/V") read as one number ("0.56 uA/V")."""
    for _ in range(3):
        ln = re.sub(r"(?<=\d)\s+(?=[\d.])|(?<=\.)\s+(?=\d)", "", ln)
    return ln


_GM_LABEL = re.compile(r"g\s?m\s*_?\s*crit|critical\s+crystal\s+g\s?m", re.I)
_OSC_WORD = re.compile(r"\b(HSE|LSE)\b|high[- ]speed\s+external|low[- ]speed\s+external", re.I)


def _osc_of(text):
    m = _OSC_WORD.search(text or "")
    if not m:
        return None
    w = m.group(0).upper()
    return "HSE" if w.startswith(("HSE", "HIGH")) else "LSE"


def _gm_limits(text):
    """[(oscillator or None, value in A/V, label)] of the maximum critical crystal gm limits. The oscillator (HSE or LSE) is the one named on the
    limit's own line or in the heading of the table it is in ("Table 38. LSE oscillator characteristics"). A value may sit on the lines after the
    label (one per drive mode); each is a limit of that oscillator. A limit whose oscillator is not told is returned with None."""
    out, lines, heading = [], text.splitlines(), None
    for i, ln in enumerate(lines):
        h = re.match(r"\s*Table\s+\d+[.:]?\s+(.*)", ln, re.I)
        if h:
            heading = _osc_of(h.group(1))
            continue
        if not _GM_LABEL.search(ln):
            continue
        osc = _osc_of(ln) or heading
        window = [lines[i]]
        for j in range(i + 1, min(i + 9, len(lines))):
            if _GM_LABEL.search(lines[j]) or re.match(r"\s*Table\s+\d+", lines[j], re.I):
                break
            window.append(lines[j])
        seg = _squeeze("\n".join(window))            # the unit may be on the line after the number
        scale = None
        for m in re.finditer(rf"{_NUM}\s*([mµu]?)A\s*/\s*V", seg, re.I):
            u = m.group(2).lower().replace("µ", "u")
            out.append((osc, float(m.group(1)) * {"m": 1e-3, "u": 1e-6, "": 1.0}[u], " ".join(window)[:120]))
            scale = {"m": 1e-3, "u": 1e-6, "": 1.0}[u]
        if scale is not None:            # drive-mode rows that share the unit written once ("mode -- 1 . 5 0" under "0 . 5 6 uA/V")
            seen = {round(v, 12) for o, v, _ in out if o == osc}
            for m in re.finditer(rf"mode\s*-+\s*{_NUM}\s*(?:\n|$)", seg, re.I):
                v = round(float(m.group(1)) * scale, 12)
                if v not in seen:
                    seen.add(v)
                    out.append((osc, v, " ".join(window)[:120]))
    return out


def _fmt_gm(v):
    return f"{v * 1e3:.3g} mA/V" + (f" ({v * 1e6:.3g} uA/V)" if v < 1e-3 else "")


def _mcu_limit(project, bom, text_hint, osc_hint, freq):
    """(limit A/V, mcu mpn, None) from the BOM line the card names (or any BOM line whose datasheet has the table); the limit is the one of the
    crystal's own oscillator (HSE or LSE, from the role or the frequency), paired by the table or the row label. (None, mpn, why) when that
    oscillator's limit cannot be told: it is never taken from the other oscillator's table, and never from "all the lines"."""
    cands = []
    for ln in bom:
        ref_hit = any(str(r).upper() in text_hint.upper().split() or re.search(rf"\b{re.escape(str(r))}\b", text_hint, re.I)
                      for r in (ln.get("refs") or []))
        lim = _gm_limits(_datasheet_text(project, ln))
        if lim:
            cands.append((ref_hit, ln, lim))
    if not cands:
        return None
    cands.sort(key=lambda c: not c[0])
    _, line, lim = cands[0]
    mpn = line.get("mpn") or line.get("value") or "the MCU"
    want = osc_hint or ("LSE" if freq and freq < 1e6 else "HSE")
    pick = [v for o, v, _ in lim if o == want]
    if not pick:
        return None, mpn, f"the {mpn} datasheet gives no maximum critical gm that is marked {want} (by its table or row), so the {want} crystal cannot be paired with a limit"
    return max(pick), mpn, None        # the most the oscillator can start (its strongest drive mode): above that it cannot start in any mode


def check_crystal(project, rec, bom, role, reason, ref):
    text = f"{role} {reason}"
    xt = _datasheet_text(project, rec)
    f = _crystal_freq(rec, text, xt)
    cl = _cap_f(r"load\s+capacitance|\bCL\b", xt) or _cap_f(r"load\s+capacitance|\bCL\b", str(rec.get("value") or "") + " ") or None
    if cl is None:
        m = _find(rf"{_NUM}\s*pF", str(rec.get("value") or ""))
        cl = float(m.group(1)) * 1e-12 if m else None
    c0 = _cap_f(r"shunt\s+capacitance|\bC0\b", xt)
    esr = _esr_ohm(xt)
    missing = [n for n, v in (("frequency", f), ("ESR", esr), ("C0", c0), ("CL", cl)) if v is None]
    if missing:
        return None, f"{ref}: crystal gm_crit not determined, the crystal datasheet does not give {', '.join(missing)} (read from sources/): add it or check gm_crit by hand"
    osc = _osc_of(text)
    lim = _mcu_limit(project, bom, text, osc, f)
    if lim is None:
        return None, f"{ref}: crystal gm_crit not determined, no MCU datasheet with a maximum critical crystal gm is among the sources"
    if lim[0] is None:
        return None, f"{ref}: crystal gm_crit not determined, {lim[2]}"
    gm = 4 * esr * (2 * math.pi * f) ** 2 * (c0 + cl) ** 2
    if gm > lim[0]:
        return (f"{ref}: crystal gm_crit {_fmt_gm(gm)} (4 x ESR {esr:g} ohm x (2 pi x {f / 1e6:g} MHz)^2 x (C0 {c0 * 1e12:g} pF + CL {cl * 1e12:g} pF)^2) "
                f"is above the maximum critical gm {_fmt_gm(lim[0])} that the {lim[1]} datasheet allows: the oscillator may not start; "
                f"pick a crystal with a lower ESR or load capacitance"), None
    return "ok", None


_THETA = (rf"(?:R\s?th\s?JA|theta\s?-?JA|θ\s?JA|junction[- ]to[- ]ambient)[^\n\d]{{0,50}}{_NUM}",)


def _linear_reg(role, value, reason, ds):
    t = f"{role} {value} {reason} {ds[:600]}"
    if re.search(r"\b(?:LDO|low[- ]dropout|linear)\b", t, re.I):
        return True
    return bool(re.search(r"regulator", t, re.I)) and not re.search(r"\b(?:buck|boost|switching|DC[- ]DC|SMPS|inductor)\b", t, re.I)


def _idea_items(project):
    import store
    try:
        idea = store.load_idea(project) or {}
    except Exception:
        return []
    return [f"{i.get('topic', '')}. {i.get('text', '')}" for i in idea.get("agreed") or []
            if i.get("status") in (None, "confirmed", "agreed") and (i.get("text") or "")]


_SIGN = r"[+\-−–]?"
_T_UNIT = r"\s*(?:°\s*|deg\w*\s*)?C\b"
_T_RANGE = re.compile(rf"({_SIGN}\s?\d+(?:\.\d+)?)\s*(?:°\s*C|C)?\s*(?:to|\.{{2,3}}|…|–|—|~|-|and)\s*({_SIGN}\s?\d+(?:\.\d+)?){_T_UNIT}", re.I)
_T_ONE = re.compile(rf"(?<![\d.])({_SIGN}\s?\d+(?:\.\d+)?){_T_UNIT}", re.I)
_T_WORDS = re.compile(r"ambient|temperature|operating|environment|outdoor|indoor|enclosure", re.I)


def _num(tok):
    return float(re.sub(r"[\s−–]", lambda m: "-" if m.group(0) != " " else "", tok))


def _tamb_max(items):
    """The highest ambient temperature the idea states (signs and ranges read: "-10 C ... +50 C" is 50), over the items that speak of the
    ambient, the operating temperature or the environment and not of storage; None when no temperature can be read."""
    best = None
    for it in items:
        if not _T_WORDS.search(it) or re.search(r"\bstorage\b", it, re.I):
            continue
        vals = []
        for m in _T_RANGE.finditer(it):
            vals += [_num(m.group(1)), _num(m.group(2))]
        vals += [_num(m.group(1)) for m in _T_ONE.finditer(it)]
        if vals:
            best = max(vals) if best is None else max(best, max(vals))
    return best


def check_regulator(project, rec, role, reason, ref):
    ds = _datasheet_text(project, rec)
    value, text = str(rec.get("value") or ""), f"{role}. {reason}. {rec.get('value') or ''}"
    theta = None
    for rx in _THETA:
        m = _find(rx, ds)
        if m:
            theta = float(m.group(1))
    m = _find(rf"(?:T\s?J\s?max|T\s?j\(?max\)?|maximum\s+junction\s+temperature)[^\n\d]{{0,30}}{_NUM}", ds)
    tjmax = float(m.group(1)) if m else None
    m = (_find(rf"{_NUM}\s*V\s*(?:LDO|regulator|rail|output|supply)", text) or _find(rf"output\s+voltage[^\n\d]{{0,20}}{_NUM}\s*V", ds)
         or _find(rf"{_NUM}\s*V", value))
    vout = float(m.group(1)) if m else None
    m = _find(rf"(?<![A-Za-z])(?:from|input|in|vin|powered by)\s+{_NUM}\s*V", text)
    vin = float(m.group(1)) if m else None
    cur = None
    m = _find(rf"(?:load|draws?|up to|max(?:imum)?|iout|current)[^\n\d]{{0,15}}{_NUM}\s*(mA|A)\b", text)
    if m:
        cur = float(m.group(1)) * (1e-3 if m.group(2).lower() == "ma" else 1.0)
    items = _idea_items(project)
    if cur is None and vout:
        for it in items:
            if re.search(rf"(?<![\d.]){vout:g}\s*V\b", it):
                m = _find(rf"(?:draws?|load|up to|max(?:imum)?|current)[^\n\d]{{0,15}}{_NUM}\s*(mA|A)\b", it)
                if m:
                    cur = float(m.group(1)) * (1e-3 if m.group(2).lower() == "ma" else 1.0)
                    break
    tamb = _tamb_max(items)
    need = [(n, v) for n, v in (("thetaJA", theta), ("Tj max", tjmax), ("output voltage", vout), ("input voltage", vin), ("load current", cur),
                               ("Tamb_max (an ambient temperature in the idea)", tamb)) if v is None]
    if need:
        return None, f"{ref}: regulator Tj not determined, not read: {', '.join(n for n, _ in need)}; Tj was not checked"
    tj = tamb + (vin - vout) * cur * theta
    if tj > tjmax:
        return (f"{ref}: regulator Tj {tj:.0f} C exceeds the junction limit {tjmax:g} C: Tamb_max {tamb:g} C + ({vin:g} - {vout:g}) V x {cur:g} A "
                f"x thetaJA {theta:g} C/W; use a switching regulator, a lower-dropout or lower-theta package, or less load"), None
    return "ok", None


def check_card(project, line, changes, reason=""):
    """The checks for one BOM card (before it is approved). Never raises: a check that cannot run says so."""
    out = {"flags": [], "not_determined": [], "checked": []}
    try:
        import store
        bom = [l for l in store.bom_lines(project) if l.get("key") != line]
        existing = next((l for l in store.bom_lines(project) if l.get("key") == line), {})
        rec = {**existing, **{k: v for k, v in (changes or {}).items() if v not in (None, "")}}
        refs = rec.get("refs") or [line]
        ref = str(refs[0] if refs else line)
        role, why = str(rec.get("role") or ""), str(reason or "")
        text = f"{role} {why} {rec.get('value') or ''}"
        ds = _datasheet_text(project, rec)
        is_xtal = bool(re.match(r"(?:Y|X)\d+$", ref, re.I) or re.search(r"\bcrystal\b|\bresonator\b", f"{role} {rec.get('value') or ''}", re.I))
        is_reg = not is_xtal and bool(re.match(r"U\d+$", ref, re.I) or re.search(r"regulator|\bLDO\b", text, re.I)) \
            and bool(re.search(r"regulator|\bLDO\b|low[- ]dropout", text, re.I)) and _linear_reg(role, rec.get("value") or "", why, ds)
        for want, fn, name in ((is_xtal, lambda: check_crystal(project, rec, bom, role, why, ref), "crystal start-up"),
                               (is_reg, lambda: check_regulator(project, rec, role, why, ref), "regulator thermal")):
            if not want:
                continue
            res, nd = fn()
            if nd:
                out["not_determined"].append(nd)
            elif res == "ok":
                out["checked"].append(name)
            elif res:
                out["flags"].append(res)
    except Exception as e:                        # a check that breaks says so; it never blocks a card
        out["not_determined"].append(f"part checks not run: {type(e).__name__}")
    return out
