"""Altium-judged behaviour metric: U4, a rejected route is not a dead end.

27/11 (S6-17/18): raw Altium text and "437"; "board put back" hidden under details (previews.js:588). ACCEPTANCE U4: the end message
  (1) names the cause in words as object pairs,
  (2) says the board was restored from the backup, and the backup's sha256 equals the current PcbDoc,
  (3) offers at least 1 action.

Observation: the same one the width metrics use (metrics.altium_ops.width_obs, cached, so Altium is asked once): a width rule that no copper
can satisfy is written into the scratch board on one random fine-pitch net, then the product's own Route button is clicked, a real Chrome
watches the page to the end, and the product's backups of the board made during the run are hashed. The rejection is therefore
the product's "this cannot be routed" path with an injected cause (the net and its pins are known to the oracle); a DRC-short rejection
(437 on 27/11) is not injected, so the 'count = oracle DRC' clause is recorded as n/a when the message states no count.

Elements, each judged on the page as the student sees it (the visible text of the end message, never the collapsed Details):
  cause     the message names the injected net and at least one of its pins in words, with no raw Altium text / float noise
  restored  the visible message says the board is as it was (put back / restored / unchanged) AND, if the product made a backup during the
            run, that backup's sha256 equals the PcbDoc now (the board really is the backed-up one); with no backup made it is NOT restored
            (a backup is required)
  action    the end of the run offers a new button (not Dismiss / Details / Copy / Stop / Close / OK) or the visible text proposes one
Nothing here imports product code (A2)."""
from __future__ import annotations

import re

from lib import Result, metric
from live_altium import failview, obs

CONTROLS: dict = {}

RESTORED = re.compile(r"put back|restored|back as it was|as it was before|as it was\b|unchanged|nothing (?:was )?changed|not changed|left alone", re.I)
# an offered action: an invitation, or an imperative that does something ("Lower the minimum width ... then route again", "you can relax the
# rule", "want me to route it with 0.2 mm?"). The bare words "rule" / "change" ("no track fits the width rule") are a cause, not an offer.
_ACT = r"(?:change|relax|lower|widen|loosen|reduce|edit|adjust|raise|increase|route|retry|allow|choose|pick)"
OFFER = re.compile(r"\b(?:you can|you could|try|want me to|shall i|should i|would you like|i can|let me|click|press)\b[^.\n?]{0,60}?\b" + _ACT + r"\b|"
                   r"(?:^|[.\n:;]\s*)(?:change|relax|lower|widen|loosen|reduce|edit|adjust|raise|increase|retry)\s+(?:the |a |an |your |its |this )?(?:[\w+-]+ ){0,3}?"
                   r"(?:width|rule|rules|clearance|minimum|limit|track|route|again|it|them)\b|"
                   r"\broute\s+(?:it |them |the \w+ )?again\b|\btry\b[^.\n]{0,30}\bagain\b", re.I)
GENERIC = failview._BUTTON_WORDS


def _err(msg: str) -> Result:
    return Result("error", detail=msg)


def _new_buttons(o: dict) -> list[str]:
    first = {(b.get("text"), b.get("act")) for s in o.get("snaps", [])[:1] for b in s.get("buttons", [])}
    end = (o.get("end") or {}).get("buttons") or []
    return [b["text"] for b in end if (b.get("text"), b.get("act")) not in first and b.get("text") and not GENERIC.match(b["text"].strip())]


def judge_u4(o: dict) -> Result:
    note = None
    notes = [n for n in (o.get("end") or {}).get("notes", []) if n.get("text") and "pv-run" not in n.get("cls", "") and "loading" not in n.get("cls", "")]
    if notes:
        note = notes[-1]
    if not note:
        return Result("fail", measured="0 of 3 elements", expected="cause named in words, board restored from a backup that equals the PcbDoc, an action offered",
                      detail="no end message in the DOM")
    visible = note.get("text", "")
    # 1. the cause: the injected net and a pin of it, in words, free of raw Altium text
    net_named = bool(re.search(r"(?<![\w+-])" + re.escape(o["net"]) + r"(?![\w])", visible, re.I))
    pins_named = [p for p in o.get("pins", []) if re.search(r"(?<![\w])" + re.escape(p) + r"(?![\w])", visible, re.I)]
    raw = [h for h in failview.hits(visible) if h[0] in ("raw-altium", "float-noise", "error-class", "path")]
    cause = net_named and bool(pins_named) and not raw
    # 2. restored: said in the visible text, and the backup sha equals the file now
    says = bool(RESTORED.search(visible))
    backups = o.get("backups") or {}
    if backups:
        same = o["sha_after"] in set(backups.values())
        why_b = f"a backup equals the PcbDoc now: {same}"
    else:
        same = False       # ACCEPTANCE U4: the backup's sha256 equals the PcbDoc; with no backup there is nothing to restore from = not restored
        why_b = "no backup exists (a backup equal to the PcbDoc is required)"
    restored = says and same
    # 3. an action
    nb = _new_buttons(o)
    action = bool(nb) or bool(OFFER.search(visible))
    n = sum([cause, restored, action])
    return Result("pass" if n == 3 else "fail", measured=f"{n} of 3 elements",
                  expected="the end message names the cause (net + pin) in words, says the board was put back with a backup equal to the PcbDoc, offers an action",
                  detail=f"cause: net named {net_named}, pins named {pins_named or 'none'}, raw text {[h[1] for h in raw[:3]] or 'none'}; "
                         f"restored: visible says so {says}, {why_b}; action: new buttons {nb or 'none'}, offer words in text {bool(OFFER.search(visible))}; "
                         f"visible message: {visible[:200]!r}")


@metric(id="U4", title="A rejected route says the cause in words, that the board was put back from a backup equal to the file, and offers an action",
        root="R5", level="B", kind="behaviour", p0=("P0-2",))
def u4(ctx):
    from metrics import altium_ops as ops
    try:
        o = ops.width_obs(ctx)
    except (obs.NotObservable, FileNotFoundError, ValueError, OSError) as e:
        return _err(str(e))
    return judge_u4(o)


def _synth(good: bool) -> dict:
    text = ("Route stopped on +3V3\nNo track fits at 0.4 mm at U1-7.\nThe board is as it was before; the backup is kept.\n"
            "Lower the minimum width of +3V3 in Rules, then route again." if good else
            "no tracks drawn: could not route U1-9 (net SDIO_D1): width 0.399999 mm (Clearance=6mil) OSError 437")
    sha = "a" * 64
    return {"net": "+3V3" if good else "SDIO_D1", "pins": ["U1-7"] if good else ["U1-9"], "sha_after": sha, "sha_edited": sha,
            "backups": {"20261128": sha if good else "b" * 64},
            "snaps": [{"buttons": [{"text": "Route board", "act": "altium-step"}]}],
            "end": {"notes": [{"cls": "note bad", "text": text, "full": text}],
                    "buttons": [{"text": "Route board", "act": "altium-step"}] + ([{"text": "Open Rules", "act": "go-rules"}] if good else [])}}


CONTROLS["U4"] = (judge_u4, _synth(True), _synth(False))


def _bare_cause() -> dict:
    """The task's counter-example: names the cause and says unchanged, backup exists, but offers nothing (no new button, no action verb)."""
    o = _synth(True)
    text = "Route stopped on SDIO_D1 at U1-9: no track fits the width rule. The board is unchanged."
    o.update(net="SDIO_D1", pins=["U1-9"])
    o["end"] = {"notes": [{"cls": "note bad", "text": text, "full": text}], "buttons": [{"text": "Route board", "act": "altium-step"}]}
    return o


def _no_backup() -> dict:
    o = _synth(True)
    o["backups"] = {}
    return o


CONTROLS["U4.bare-cause"] = (judge_u4, _synth(True), _bare_cause())
CONTROLS["U4.no-backup"] = (judge_u4, _synth(True), _no_backup())
