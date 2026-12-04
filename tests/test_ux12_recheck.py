"""UX 12 (C44, C48): a role for two chips on one part is flagged ("Check qty") also on auto-applied edits; a part swap that un-verifies Idea
requirements says so in the chat, and the Idea header calls them "unverified", not "proposed"."""
import pytest

import role_refs
import serve
import store
from test_wave4_verify_fixes import _fn, _run, _src


def test_a_role_for_two_chips_on_one_part_is_flagged():
    role = "MCU VDDA HF decoupling and IMU VDDIO decoupling"
    assert role_refs.parts_named(role) == 2
    assert role_refs.finding({"key": "C22", "role": role, "refs": ["C22"]})
    assert not role_refs.finding({"key": "C22", "role": role, "refs": ["C22", "C23"]})


@pytest.mark.parametrize("role", ["VDD decoupling and VDDIO decoupling", "MCU decoupling and MCU decoupling", "Decoupling and bypass",
                                  "MCU decoupling and bypass", "pull-up and pull-down"])
def test_one_chip_roles_are_not_flagged(role):
    assert role_refs.parts_named(role) < 2


def test_the_direct_propose_route_does_not_auto_apply_a_short_line():
    text = open(serve.__file__, encoding="utf-8").read()
    i = text.index('if path == "/api/bom/propose":')
    block = text[i:i + 1500]
    assert 'store.may_auto_apply(rec) and not store.proposal_role_finding(proj, rec["id"])' in block


def test_a_swap_that_unverifies_idea_requirements_is_said_in_the_chat(monkeypatch):
    said, state = [], {"agreed": [{"topic": "IMU", "status": "confirmed"}, {"topic": "Memory", "status": "confirmed"}]}
    monkeypatch.setattr(store, "load_idea_working", lambda project: state)
    monkeypatch.setattr(serve, "say", lambda project, sess, rec: said.append(rec["text"]))
    before = serve._unverified_topics("p")
    assert before == set()
    for i in state["agreed"]:
        i["status"] = "unverified"
    serve._say_idea_recheck("p", "s", before)
    assert len(said) == 1 and said[0].startswith("2 Idea requirements need re-checking") and "IMU" in said[0] and "Memory" in said[0]
    said.clear()
    serve._say_idea_recheck("p", "s", serve._unverified_topics("p"))        # nothing new: silent
    assert said == []


def test_the_idea_header_says_unverified_not_proposed(tmp_path):
    idea = _src("js/views/idea.js")
    script = ("globalThis.addEventListener = () => {};\nglobalThis.document ={addEventListener() {}, querySelector() { return null; }, documentElement: {}};\n"
              "globalThis.window = globalThis; globalThis.localStorage = {getItem() { return null; }, setItem() {}};\n" + _src("js/kit.js") + "\n"
              + _fn(idea, "ideaHeaderHTML") + r"""
var S = {idea: {confirmed: true}, idea_draft: {}};
var ideaItems = () => [{status: 'unverified'}, {status: 'unverified'}, {status: 'confirmed'}];
var ideaOpenCount = () => 0, ideaUnverifiedCount = () => 2;     // R5: the proposed count no longer includes unverified items
var ideaDate = () => '';
console.log(JSON.stringify({h: ideaHeaderHTML()}));
""")
    h = _run(script, tmp_path)["h"]
    assert "unverified" in h and "<b>2</b> unverified" in h and "proposed" not in h
