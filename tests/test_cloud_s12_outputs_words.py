"""K3: the Outputs page says once whether outputs exist. Real server, frozen project, Chromium."""
import shutil
import re
import store
from test_cloud_s10_three_numbers import frozen, _page_text  # noqa: F401  (fixture and helper)


STALE = ("Not made yet: the board changed since its last check (that check counted DRC Un-Routed 0), so nothing on record says "
         "the copper is complete. Next: press Route board, or route by hand in Altium and press Check board.")     # the text the walk saw


def test_files_made_before_and_board_stale_says_not_made_again_and_the_warning_does_not_claim_files(frozen, monkeypatch):
    monkeypatch.setattr(store, "route_block", lambda p: STALE)
    base, b, pdir = frozen
    t = _page_text(base, b, "outputs")
    assert "Out of date" in t                                    # the table: made, out of date
    assert "Not made again yet: the board changed since its last check" in t
    assert not re.search(r"Not made yet", t)                     # files exist: "not made yet" would be false
    assert "outputs are still made" not in t
    assert "Warning (this does not stop the outputs): 10 parts" in t


def test_nothing_made_says_not_made_yet(frozen, monkeypatch):
    monkeypatch.setattr(store, "route_block", lambda p: STALE)
    base, b, pdir = frozen
    shutil.rmtree(pdir / "exports", ignore_errors=True)
    t = _page_text(base, b, "outputs")
    assert "Out of date" not in t and "Not made again" not in t
    assert "Not made yet: the board changed since its last check" in t
    assert "outputs are still made" not in t and "this does not stop the outputs" in t
