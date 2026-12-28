"""Size text: a size the STUDENT wrote with no "board" word next to it ("I want about 50x50 mm") is never rewritten silently when the board
size changes, and the Idea page offers the same one click (Update the text) for it. idea_stale.marks alone misses it: it knows no old size.
(A student's text with the "board" word next to the size already gets the offer: test_size_text_follow.py.)
A real serve.py on a temp project; the notice is drawn by the whole idea.js in node."""
import json
import threading
import urllib.request

import pytest

import idea_stale
import store
from ux_node import run_ui

FILES = ("js/kit.js", "js/core.js", "js/shell.js", "js/chat.js", "js/views/idea.js")
DRAW = r"""
const st = %s;
PROJECT = 'p'; S = Object.assign({bom: [], chat: [], proposals: []}, st);
console.log(JSON.stringify({html: sizeStaleHTML()}));
"""


@pytest.fixture
def server(home, monkeypatch):
    from http.server import ThreadingHTTPServer
    import serve
    monkeypatch.setattr(serve, "QUIET", True)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _post(base, path, project, body):
    req = urllib.request.Request(f"{base}{path}?project={project}", method="POST", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def _seed(project):
    idea = store.load_idea(project)
    idea["goal"] = "A small sensor node, about 50x50 mm, powered by USB"
    idea["goal_by"] = "agent"
    idea["agreed"] = [{"topic": "Mine", "text": "I want about 50x50 mm, with an OLED 27 x 27 mm", "status": "confirmed", "by": "student"}]
    store.save_idea(project, idea)
    store.set_board_size(project, 50, 50)


def test_the_students_size_words_get_the_one_click_and_are_never_rewritten_alone(server, empty, tmp_path):
    _seed(empty)
    st = _post(server, "/api/idea/board", empty, {"width": 60, "height": 60})
    idea = store.load_idea_working(empty)
    assert idea["goal"] == "A small sensor node, about 60 x 60 mm, powered by USB"                     # the system's own text follows
    assert idea["agreed"][0]["text"] == "I want about 50x50 mm, with an OLED 27 x 27 mm"              # the student's words stay
    assert not [m for m in idea_stale.marks(empty) if m.get("fix") == "size"]                         # what the old check alone shows: nothing
    assert idea["size_text_left"] == [{"field": "requirement Mine", "said": "50x50 mm", "was": [50.0, 50.0]}]   # the OLED's size is not listed
    html = run_ui(FILES, DRAW % json.dumps(st), tmp_path)["html"]
    assert 'Requirement &quot;Mine&quot; says 50x50 mm, but the board is now 60 x 60 mm.' in html and 'data-act="stale-size"' in html

    st = _post(server, "/api/idea/board", empty, {"width": 70, "height": 70})                         # a second change: still listed
    assert store.load_idea_working(empty)["size_text_left"][0]["said"] == "50x50 mm"
    assert "the board is now 70 x 70 mm" in run_ui(FILES, DRAW % json.dumps(st), tmp_path)["html"]

    st = _post(server, "/api/idea/size-text", empty, {})                                              # the student's one click
    idea = store.load_idea_working(empty)
    assert idea["agreed"][0]["text"] == "I want about 70 x 70 mm, with an OLED 27 x 27 mm" and "size_text_left" not in idea
    assert run_ui(FILES, DRAW % json.dumps(st), tmp_path)["html"] == ""


def test_the_offer_goes_when_the_board_is_that_size_again_or_the_words_changed(server, empty, tmp_path):
    _seed(empty)
    _post(server, "/api/idea/board", empty, {"width": 60, "height": 60})
    st = _post(server, "/api/idea/board", empty, {"width": 50, "height": 50})                         # back to what the student wrote
    assert "size_text_left" not in store.load_idea_working(empty)
    assert run_ui(FILES, DRAW % json.dumps(st), tmp_path)["html"] == ""
    st = _post(server, "/api/idea/board", empty, {"width": 60, "height": 60})
    st["idea"]["agreed"][0]["text"] = "I want it small"                                               # their own edit: the phrase is gone
    assert run_ui(FILES, DRAW % json.dumps(st), tmp_path)["html"] == ""


def test_a_student_text_the_old_check_already_marks_is_not_listed_twice(empty):
    idea = store.load_idea(empty)
    idea["agreed"] = [{"topic": "Mine", "text": "I want a 50x50 mm board please", "status": "confirmed", "by": "student"}]
    store.save_idea(empty, idea)
    store.set_board_size(empty, 50, 50)
    store.set_board_size_following(empty, 60, 60)
    assert [m["field"] for m in idea_stale.marks(empty) if m.get("fix") == "size"] == ["requirement Mine"]
    assert "size_text_left" not in store.load_idea_working(empty)
