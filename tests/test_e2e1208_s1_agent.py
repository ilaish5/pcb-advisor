"""S1: the agent is told the same `now` the header shows (agent context, chat prompt)."""
import stages
from test_e2e1208_s1 import _all, _s


def _now_model():
    sts = _all(pcb=_s("pcb", "not_started", "Parts not placed yet"))
    now = stages.derive_now({"idea": {"confirmed": True}, "proposals": [{"status": "pending", "kind": "bom"}]}, sts, 0)
    stages._mark_primary(sts, now)
    return {"stages": sts, "now": now}


def test_the_agent_context_carries_now_and_the_current_stage_is_now_0():
    import agent
    m = _now_model()
    rows = agent._stages(m)
    assert [r["id"] for r in rows if r.get("current")] == ["bom"]
    line = agent.now_line(m)
    assert m["now"][0]["what"] in line and "bom" in line.lower()
    assert agent.now_line({"now": []}) == "" and agent.now_line({}) == ""
    assert agent.context_now(m)[0]["what"] == m["now"][0]["what"]


def test_the_chat_prompt_names_now_not_the_pages_old_next_step():
    import serve
    m = _now_model()
    ask = serve.chat_now_ask("hello", serve.chat_next_step({"to": "idea", "label": "Next: Idea"}), m)
    assert m["now"][0]["what"] in ask and "Next: Idea" not in ask and ask.endswith("hello")
    blocked = serve.chat_next_step({"to": "pcb", "label": "Next: Layout", "blocked": True, "why": "Draw the schematic first."})
    ask = serve.chat_now_ask("hi", blocked, m)
    assert m["now"][0]["what"] in ask and "Draw the schematic first." in ask
    assert serve.chat_now_ask("x", None, {}) == "x"
    # without a now list the old page-next line is kept
    assert "Next: Idea" in serve.chat_now_ask("x", serve.chat_next_step({"to": "idea", "label": "Next: Idea"}), {})
