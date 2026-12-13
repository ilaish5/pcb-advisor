"""UX 24: the list of nets to check across sheets comes from every netlist sheet, not from what the agent remembers (11 of 22)."""
import json

import ledger
import store


def sheet(project, sid, *nets):
    d = store.netlist_dir(project)
    d.mkdir(parents=True, exist_ok=True)
    pins = [{"num": str(i), "net": n} for i, n in enumerate(nets, 1)]
    (d / f"{sid}.json").write_text(json.dumps({"id": sid, "parts": [{"ref": f"U_{sid}", "pins": pins}]}), encoding="utf-8")


def three_sheets(project):
    sheet(project, "Main", "SPI1_SCK", "SD_CS", "NRST", "GND", "+3V3", "NC", "LOCAL")
    sheet(project, "02", "SPI1_SCK", "SD_CS", "GND", "+3V3", "NC")
    sheet(project, "03", "NRST", "GND", "VBUS")


def joins(project):
    return [i for i in ledger.view(project)["items"] if i["key"] == ledger.SHEETS_KEY]


def test_lists_every_signal_net_of_all_sheets(empty):
    three_sheets(empty)
    nets, unread = ledger.cross_sheet_nets(empty)
    assert nets == {"NRST": ["03", "Main"], "SD_CS": ["02", "Main"], "SPI1_SCK": ["02", "Main"]} and not unread
    [it] = joins(empty)
    assert "3 nets" in it["title"] and all(n in it["detail"] for n in nets)
    assert "LOCAL" not in it["detail"] and "GND" not in it["detail"]


def test_a_long_list_is_never_cut(empty):
    many = [f"SIGNAL_NUMBER_{n:04d}" for n in range(200)]
    sheet(empty, "Main", *many)
    sheet(empty, "02", *many)
    [it] = joins(empty)
    assert all(n in it["detail"] for n in many)


def test_the_agents_partial_list_folds_into_the_full_one(empty):
    three_sheets(empty)
    ledger.add(empty, ledger.key_of("old"), "hand_step", "Compile and check NRST joins across sheets", source="agent")
    out = ledger._action(empty, {"type": "ledger.track", "title": "Compile and check NRST and SD_CS join across sheets"}, None)
    reply = ledger.track_message(empty, "Open the project in Altium and check that NRST connects across sheets.")
    [full] = joins(empty)
    assert out == f"ledger.track:{full['id']}" and reply["id"] == full["id"]
    open_ = [i for i in ledger.view(empty)["items"] if i["state"] in ledger.OPEN_STATES]
    assert [i["id"] for i in open_] == [full["id"]]


def test_a_step_that_is_not_a_check_stays_its_own(empty):
    three_sheets(empty)
    out = ledger._action(empty, {"type": "ledger.track", "title": "Add a port so NRST connects across sheets"}, None)
    [full] = joins(empty)
    mine = [i for i in ledger.view(empty)["items"] if i["id"] == out.split(":")[1]]
    assert out != f"ledger.track:{full['id']}" and mine[0]["state"] == "open"


def test_a_new_crossing_reopens_and_none_left_closes(empty):
    three_sheets(empty)
    [it] = joins(empty)
    ledger.accept(empty, it["id"], "I checked them in Altium")
    assert joins(empty)[0]["state"] == "accepted"
    sheet(empty, "03", "NRST", "LOCAL")
    assert joins(empty)[0]["state"] == "open"
    (store.netlist_dir(empty) / "02.json").write_text("{broken", encoding="utf-8")
    assert "NOT complete" in joins(empty)[0]["detail"]
    (store.netlist_dir(empty) / "02.json").unlink()
    (store.netlist_dir(empty) / "03.json").unlink()
    assert joins(empty)[0]["state"] == "closed"
