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


def _gm_limits(text):
    """[(line, value in A/V)] for the oscillator tables' maximum critical crystal gm lines."""
    out = []
    for ln in text.splitlines():
        if not re.search(r"g\s?m\s*crit|critical\s+crystal\s+g\s?m|gm_?crit", ln, re.I):
            continue
        m = re.search(rf"{_NUM}\s*([mµuµ]?)A\s*/\s*V", ln, re.I)
        if m:
            u = m.group(2).lower().replace("µ", "u").replace("µ", "u")
            out.append((ln, float(m.group(1)) * {"m": 1e-3, "u": 1e-6, "": 1.0}[u]))
    return out


def _fmt_gm(v):
    return f"{v * 1e3:.3g} mA/V"


def _mcu_limit(project, bom, text_hint, osc_hint, freq):
    """(limit A/V, mcu mpn) from the BOM line the card names (or any BOM line whose datasheet has the table), else None."""
    cands = []
    for l in bom:
        ref_hit = any(str(r).upper() in text_hint.upper().split() or re.search(rf"\b{re.escape(str(r))}\b", text_hint, re.I)
                      for r in (l.get("refs") or []))
        t = _datasheet_text(project, l)
        lim = _gm_limits(t)
        if lim:
            cands.append((ref_hit, l, lim))
    if not cands:
        return None
    cands.sort(key=lambda c: not c[0])
    _, line, lim = cands[0]
    if len(lim) > 1:
        want = osc_hint or ("LSE" if freq and freq < 1e6 else "HSE")
        pick = [x for x in lim if re.search(want, x[0], re.I)]
        lim = pick or lim
    return min(v for _, v in lim), line.get("mpn") or line.get("value") or "the MCU"


def check_crystal(project, rec, bom, role, reason, ref):
    text = f"{role} {reason}"
    xt = _datasheet_text(project, rec)
    f = _freq_hz(xt) or _freq_hz(str(rec.get("value") or ""))
    cl = _cap_f(r"load\s+capacitance|\bCL\b", xt) or _cap_f(r"load\s+capacitance|\bCL\b", str(rec.get("value") or "") + " ") or None
    if cl is None:
        m = _find(rf"{_NUM}\s*pF", str(rec.get("value") or ""))
        cl = float(m.group(1)) * 1e-12 if m else None
    c0 = _cap_f(r"shunt\s+capacitance|\bC0\b", xt)
    esr = _esr_ohm(xt)
    missing = [n for n, v in (("frequency", f), ("ESR", esr), ("C0", c0), ("CL", cl)) if v is None]
    if missing:
        return None, f"{ref}: crystal gm_crit not determined, the crystal datasheet does not give {', '.join(missing)} (read from sources/): add it or check gm_crit by hand"
    osc = (re.search(r"\b(HSE|LSE|HSI|LSI)\b", text, re.I) or [None, None])[1]
    lim = _mcu_limit(project, bom, text, osc, f)
    if lim is None:
        return None, f"{ref}: crystal gm_crit not determined, no MCU datasheet with a maximum critical crystal gm is among the sources"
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
    tamb = None
    for it in items:
        m = _find(rf"(?:ambient|temperature|operating)[^\n\d]{{0,40}}{_NUM}\s*(?:°|deg\w*\s*)?C\b", it)
        if m:
            tamb = max(tamb or -273, float(m.group(1)))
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
