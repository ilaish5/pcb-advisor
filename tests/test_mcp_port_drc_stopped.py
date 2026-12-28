"""Item 23: a design rule check Altium stopped at its violation limit is never read as a full one."""
import random

from altium import bridge


def _report(tmp_path, n, extra=""):
    f = tmp_path / "drc.txt"
    f.write_text(f"{extra}Rule Violations|Clearance Constraint (Gap=6mil)|{n}\nRule Violations|Total|{n}\n", encoding="cp1252")
    return bridge.parse_drc(f)


def test_a_total_at_the_limit_is_cut_off(tmp_path):
    r = _report(tmp_path, bridge.DRC_LIMIT + random.SystemRandom().randrange(50))
    assert r["stopped"] and not r["complete"] and not r["clean"] and not bridge.drc_clean(r)
    assert "violation limit" in bridge.drc_line(r) and bridge.drc_line(r).startswith("unchecked")


def test_altiums_own_stop_line_counts_whatever_the_total(tmp_path):
    r = _report(tmp_path, 0, "ERROR : More than 500 violations detected, DRC was stopped\n\n")
    assert r["stopped"] and not r["clean"] and not bridge.drc_clean(r)


def test_a_full_report_is_not_stopped_and_a_message_with_the_word_is_not_a_stop_line(tmp_path):
    n = random.SystemRandom().randrange(1, bridge.DRC_LIMIT)
    r = _report(tmp_path, n, "Clearance Constraint|||Net stopped_error: DRC was stopped\n")
    assert not r["stopped"] and r["complete"]


def test_another_error_line_leaves_the_report_incomplete_without_calling_it_stopped(tmp_path):
    r = _report(tmp_path, 0, "ERROR | something went wrong\n")
    assert not r["complete"] and not r["clean"] and not r["stopped"]


def test_the_route_record_keeps_the_stop_flag():
    import board_results
    res = {"drc_total": 500, "drc_rules": {}, "drc_stopped": True}
    assert board_results._drc_of("route", res)["stopped"] is True
