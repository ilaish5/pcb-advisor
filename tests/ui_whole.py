"""Run UI code in node the way the browser loads it: whole files, in index.html order, never single functions cut out of them.
A function cut out of its file misses every helper added to the file later (chatToolsFailLine, bomNextBtn); the whole file cannot."""
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
UI = HERE.parent / "ui"


def ui_source(*rels):
    """A node script prefix: a permissive browser stub (window, document, location, storage), then each UI file whole, in the order given."""
    parts = [(HERE / "ui_stub.js").read_text(encoding="utf-8")]
    parts += [(UI / r).read_text(encoding="utf-8") for r in rels]
    return "\n;\n".join(parts) + "\n;\n"
