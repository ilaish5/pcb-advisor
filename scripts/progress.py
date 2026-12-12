"""The ONE progress record of a heavy Altium run, and the one place that builds it.

    {"what_now": "Placed 10 of 14 parts", "text": same words (older readers), "done": 10, "total": 14, "unit": "parts",
     "phases": {"index": 3, "count": 5}}

Every field comes from an event that really happened (a net routed, a sheet read back, a stage of the step entered); nothing is
derived from the clock. `done` / `total` / `unit` are present only when the work was counted; `phases` is present when the run is
told as stages. The page shows `what_now`, and its bar is `fraction(record)` (counts first, else stages, else none = indeterminate).
"""


def make(what_now, done=None, total=None, unit="", phase=None, phases=None, **extra):
    """The record. `phase`/`phases`: the stage the run is in (1-based) and how many stages it has."""
    rec = {"what_now": str(what_now), "text": str(what_now), **extra}
    if total:
        rec.update(done=max(0, min(int(done or 0), int(total))), total=int(total), unit=str(unit or ""))
    if phase and phases:
        rec["phases"] = {"index": int(phase), "count": int(phases)}
    return rec


def fraction(rec):
    """0..1 for the bar, or None (a thin moving bar): counted work first, else the stage the run is in. A stage that is running is not
    yet done, so stage 3 of 5 is 2/5."""
    if not isinstance(rec, dict):
        return None
    total = rec.get("total")
    if isinstance(total, (int, float)) and total > 0 and isinstance(rec.get("done"), (int, float)):
        return max(0.0, min(1.0, rec["done"] / total))
    ph = rec.get("phases")
    if isinstance(ph, dict) and ph.get("count"):
        return max(0.0, min(1.0, (ph.get("index", 1) - 1) / ph["count"]))
    return None


HISTORY_MAX = 12


class Cancelled(Exception):
    """The student pressed Stop while the router was planning (nothing is drawn yet): raised from the progress report, ends the planning."""


def event(text, ok=None, live=False):
    """One finished (or retried) part of the run, told as a report that carries no stage words: {"event": {"text", "ok"}}. ok: True went well,
    False failed, None is being retried / still open. The server keeps these as the run's history (add_history)."""
    ev = {"text": " ".join(str(text).split())[:240], "ok": ok}
    if live:
        ev["live"] = True       # a line that is still moving (round n, nets open now): the next one takes its place in the history
    return {"event": ev}


def add_history(history, ev, secs):
    """The run's history with `ev` ({text, ok}) added as {text, ok, secs} (secs: how long this part took). At most HISTORY_MAX entries: the first
    and the latest are kept, the oldest between them go. Returns the same list."""
    row = {"text": str(ev.get("text", "")), "ok": ev.get("ok") if ev.get("ok") in (True, False) else None, "secs": max(0, round(secs))}
    if history and history[-1].get("live"):
        history.pop()           # the moving line was only the latest state: it is replaced, not piled up
    if ev.get("live"):
        row["live"] = True
    history.append(row)
    while len(history) > HISTORY_MAX:
        del history[1]
    return history


class Phases:
    """A step told as stages: `ph = Phases(report, 4); ph.go("Placing 14 parts in Altium")`. Each go() enters the next stage and reports it;
    `report` is the bridge's report_progress. A step that skips a stage just ends with its bar not full (the page clears the record at the end)."""

    def __init__(self, report, count):
        self.report, self.count, self.index = report, count, 0

    def go(self, what_now, **counted):
        """Enter the next stage. `counted` (done, total, unit) says a count that is real for this stage, e.g. sheets read back."""
        self.index = min(self.index + 1, self.count)
        self.report(make(what_now, phase=self.index, phases=self.count, **counted))

    def end(self, text, ok=True):
        """A part of the run ended: its line goes to the run's history ("Checked the board: 2 to fix", ok=False)."""
        self.report(event(text, ok))

    def count_in_stage(self, what_now, done, total, unit, event_text=None):
        """A real count inside the current stage (sheet 2 of 4 read back); the stage stays. `event_text`: the history line of the part just finished."""
        if event_text:
            self.report(event(event_text, True))
        self.report(make(what_now, done=done, total=total, unit=unit, phase=self.index or 1, phases=self.count))
