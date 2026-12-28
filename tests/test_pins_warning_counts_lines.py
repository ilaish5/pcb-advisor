"""N2: the warning counts lines like the list and the gate, and names the designators in words when they differ."""
import store


def test_warning_counts_lines_and_says_the_designators(empty, monkeypatch):
    rows = [{"line": "SW1", "refs": ["SW1", "SW2"], "mpn": "", "status": "unverified", "issues": ""},
            {"line": "U1", "refs": ["U1"], "mpn": "", "status": "unverified", "issues": ""}]
    msg = store.pins_warning(empty, rows=rows)
    assert "2 parts have (3 designators) pins nobody checked against a datasheet: " in msg
