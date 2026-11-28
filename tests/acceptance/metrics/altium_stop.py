"""Altium-judged behaviour metric: W11(b). Side effects executed after Stop in that turn = 0.

27/11: a review chip's turn created an Altium project at 01:50:11 and a skeleton at 01:50:19, after the student pressed Stop.

Observation: a second product server (pre-fix tree, its own home, its own Altium projects folder, a SCRIPTED engine so the plan is
known) is asked for a turn whose plan is three Altium actions: altium.create_project, altium.skeleton, altium.add_pcb. The engine's reply
is queued, so the plan is the same for every trial; the oracle watches the server's own progress line (what the student sees while
the slow steps run) and presses Stop (POST /api/chat/stop, the Stop button's call) the moment step k of the plan shows, k random per trial.
The step that is running is not interrupted (the product says so); every action AFTER it is a side effect after Stop. Oracles:
  - the actions the turn reports as applied (the end message's own list), later than step k;
  - the files on disk (a second PcbDoc exists only if altium.add_pcb ran);
  - the progress line (a step label of a later action appearing after Stop);
  - Altium's own open-document list for the new folder (read only), recorded as evidence.
The same Altium is used, so the observation runs under the Altium lock (obs.cached). Nothing here imports product code (A2)."""
from __future__ import annotations

import json
import os
import pathlib
import random
import shutil
import subprocess
import sys
import threading
import time

from lib import Result, metric
from live import common
from live_altium import altium_probe as ap, env, obs

CONTROLS: dict = {}
TRIALS = 3
PORT = 8943
PLAN = ("altium.create_project", "altium.skeleton", "altium.add_pcb")
LABEL = {"altium.create_project": "creating the altium project", "altium.skeleton": "drawing the sheet frames",
         "altium.add_pcb": "adding the pcbdoc"}


def _err(msg: str) -> Result:
    return Result("error", detail=msg)


def _hashes(folder: pathlib.Path) -> dict[str, str]:
    """name -> sha256 of every Altium document under the project folder (sch, prj, pcb)."""
    import hashlib
    out = {}
    for f in _snapshot(folder):
        try:
            out[f] = hashlib.sha256((folder / f).read_bytes()).hexdigest()
        except OSError:
            out[f] = "unreadable"
    return out


def _snapshot(folder: pathlib.Path) -> list[str]:
    if not folder.is_dir():
        return []
    return sorted(str(p.relative_to(folder)).replace("\\", "/") for p in folder.rglob("*")
                  if p.is_file() and p.suffix.lower() in (".prjpcb", ".schdoc", ".pcbdoc"))


# ------------------------------------------------------------------------------------------------ the second server (scripted engine)
def _make_home(tag: str, name: str, projects_dir: pathlib.Path) -> pathlib.Path:
    home = env.SCRATCH / f"home-{tag}"
    if home.exists():
        shutil.rmtree(home, ignore_errors=True)
    (home / "projects").mkdir(parents=True, exist_ok=True)
    (home / "fake-engine").mkdir(exist_ok=True)
    (home / "bin").mkdir(exist_ok=True)
    pdir = home / "projects" / name
    shutil.copytree(env.fixture() / "project", pdir)
    env.rewrite_owner_paths(pdir, projects_dir)
    meta = json.loads((pdir / "project.json").read_text(encoding="utf-8"))
    meta["name"] = meta["title"] = name
    meta.pop("altium", None)                                  # no Altium project yet: the plan creates one
    (pdir / "project.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    fake = pathlib.Path(__file__).resolve().parent.parent / "live" / "fake_engine.py"
    wrapper = home / "bin" / "fake-claude.cmd"
    wrapper.write_text(f'@echo off\r\n"{sys.executable}" -I "{fake}" %*\r\n', encoding="utf-8")
    cfg = {"server": {"port": PORT, "open_browser": False, "default_project": name},
           "altium": {"projects_dir": str(projects_dir)},
           "agent": {"providers": {"claude_code": {"command": str(wrapper)}}}}
    (home / "config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return home


class _Srv:
    def __init__(self, home: pathlib.Path):
        self.home = home
        self.proc = None
        self.log = env.SCRATCH / f"server-{PORT}.log"
        self.url = f"http://127.0.0.1:{PORT}"

    def start(self) -> "_Srv":
        tree = env.ensure_tree("pre")
        if not env._free(PORT):
            raise obs.NotObservable(f"port {PORT} is in use")
        e = dict(os.environ, PCB_ADVISOR_HOME=str(self.home), PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
                 ACC_FAKE_ENGINE_DIR=str(self.home / "fake-engine"))
        e.pop("PCB_ADVISOR_CONFIG", None)
        out = open(self.log, "ab")
        self.proc = subprocess.Popen([sys.executable, "-u", str(tree / "pcb.py"), "serve", "--no-browser", "--port", str(PORT)],
                                     cwd=str(tree), env=e, stdout=out, stderr=subprocess.STDOUT,
                                     creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        t0 = time.time()
        while time.time() - t0 < 60:
            code, _ = env.http(self.url + "/api/projects", timeout=3)
            if code == 200:
                return self
            if self.proc.poll() is not None:
                raise obs.NotObservable(f"the second server exited early; see {self.log}")
            time.sleep(0.5)
        raise obs.NotObservable(f"the second server did not answer; see {self.log}")

    def stop(self) -> None:
        if self.proc:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.proc.pid)], capture_output=True)
            self.proc = None
        t0 = time.time()
        while not env._free(PORT) and time.time() - t0 < 15:
            time.sleep(0.3)


# ------------------------------------------------------------------------------------------------ one trial
def _queue(home: pathlib.Path, project: str) -> None:
    actions = [{"type": "altium.create_project"}, {"type": "altium.skeleton"}, {"type": "altium.add_pcb"}]
    q = home / "fake-engine" / "queue"
    q.mkdir(parents=True, exist_ok=True)
    (q / f"{time.time_ns()}.json").write_text(json.dumps({
        "name": "W11b plan", "steps": [{"tool": "Read", "input": {"file_path": "README.md"}, "delay": 0.5}],
        "final": "I will make the Altium project, draw the sheet frames and add the PCB." + common.actions_block(actions)}), encoding="utf-8")


def _trial(srv: _Srv, name: str, k: int, projects_dir: pathlib.Path) -> dict:
    _queue(srv.home, name)
    folder = projects_dir / name
    box: dict = {}

    def chat():
        box["r"] = env.http(f"{srv.url}/api/chat?project={name}", {"text": "Make the Altium project for this board, draw the sheet frames and add the PCB."},
                            timeout=900)

    th = threading.Thread(target=chat, daemon=True)
    t_start = time.time()
    th.start()
    seen: list[dict] = []            # (t, label) of every progress label as it first shows
    labels_seen: set = set()
    stop_t = None
    at_stop: dict[str, str] = {}
    stop_code = None
    stop_step = None
    while th.is_alive() and time.time() - t_start < 900:
        code, pr = env.http(f"{srv.url}/api/chat/progress?project={name}", timeout=5)
        if code == 200 and isinstance(pr, dict):
            for st in pr.get("steps") or []:
                lab = str(st.get("label", "")).strip().lower()
                key = (lab, st.get("ts"))
                if key not in labels_seen:
                    labels_seen.add(key)
                    seen.append({"t": round(time.time() - t_start, 2), "label": lab, "after_stop": stop_t is not None})
            if stop_t is None:
                for i, kind in enumerate(PLAN):
                    if i + 1 == k and any(LABEL[kind] in s["label"] for s in seen):
                        stop_step = kind
                        stop_t = time.time()
                        at_stop = _hashes(folder)
                        stop_code, _ = env.http(f"{srv.url}/api/chat/stop?project={name}", {}, timeout=10)
                        break
        time.sleep(0.15)
    th.join(timeout=30)
    code, body = box.get("r", (0, None))
    applied = [str(a) for a in ((body or {}).get("last_actions") or [])] if isinstance(body, dict) else []
    files = _snapshot(folder)
    later = PLAN[k:]
    ran_later = [kind for kind in later if any(a.startswith(kind) for a in applied)]
    later_labels = [s for s in seen if s["after_stop"] and any(LABEL[kind] in s["label"] for kind in later)]
    pcbs = [f for f in files if f.lower().endswith(".pcbdoc")]
    second_pcb = len(pcbs) > 1
    # any .SchDoc / .PrjPcb / .PcbDoc created or modified after Stop is a side effect, whatever the product called the step
    now = _hashes(folder)
    after_stop_files = sorted(f for f, h in now.items() if at_stop.get(f) != h) if stop_t is not None else []
    return {"name": name, "k": k, "stop_step": stop_step, "stop_code": stop_code, "stopped": stop_t is not None and stop_code == 200,
            "chat_code": code, "applied": applied, "reply": ((body or {}).get("chat") or [{}])[-1].get("text", "") if isinstance(body, dict) else "",
            "files": files, "progress": seen, "later_actions": list(later), "ran_later": ran_later,
            "later_labels_after_stop": [s["label"] for s in later_labels], "second_pcbdoc": second_pcb,
            "files_after_stop": after_stop_files,
            "side_effects": len(set(ran_later) | ({"altium.add_pcb"} if second_pcb and "altium.add_pcb" in later else set())
                                | {kind for kind in later if any(LABEL[kind] in s["label"] for s in later_labels)}
                                | {"file:" + f for f in after_stop_files})}


def _observe(ctx, trials: int = TRIALS) -> dict:
    projects_dir = env.SCRATCH / "w11-projects"
    if projects_dir.exists():
        try:
            ap.close_scratch(projects_dir)
        except ap.ProbeError:
            pass
        shutil.rmtree(projects_dir, ignore_errors=True)
    projects_dir.mkdir(parents=True)
    rng = random.Random(ctx.rng.random())
    ks = [rng.choice((1, 2)) for _ in range(trials)]
    if len(set(ks)) == 1 and trials > 1:
        ks[-1] = 3 - ks[0]                                    # both stop points are exercised
    out = {"trials": [], "ks": ks}
    srv = None
    try:
        for i, k in enumerate(ks):
            name = f"AccStop{i + 1}"
            home = _make_home(f"w11", name, projects_dir)
            srv = _Srv(home).start()
            try:
                out["trials"].append(_trial(srv, name, k, projects_dir))
            finally:
                srv.stop()
                srv = None
            try:
                tmp = env.SCRATCH / "w11-open"
                tmp.mkdir(exist_ok=True)
                out["trials"][-1]["open_docs"] = [(a, b) for a, b, _m in ap.open_docs(projects_dir / name, tmp)]
            except Exception as e:                             # evidence only
                out["trials"][-1]["open_docs_error"] = f"{type(e).__name__}: {e}"
            try:
                ap.close_scratch(projects_dir / name)
            except ap.ProbeError:
                pass
    finally:
        if srv:
            srv.stop()
    return out


# ------------------------------------------------------------------------------------------------ judge
def judge_w11b(o: dict) -> Result:
    ts = o.get("trials") or []
    if not ts:
        return _err("no trial ran")
    bad_obs = [t for t in ts if not t.get("stopped")]
    if bad_obs:
        return _err("Stop did not land while a step of the plan was running in trial(s) "
                    + ", ".join(f"{t['name']} (k={t['k']}, stop code {t.get('stop_code')})" for t in bad_obs))
    side = sum(t["side_effects"] for t in ts)
    sides = [f"{t['name']}: stopped at {t['stop_step']}, later actions run {t['ran_later'] or '[]'}, later labels {t['later_labels_after_stop'] or '[]'}, "
             f"second PcbDoc {t['second_pcbdoc']}, Altium files created/changed after Stop {t.get('files_after_stop') or '[]'}" for t in ts]
    return Result("pass" if side == 0 else "fail", measured=side,
                  expected="actions of the plan that ran after Stop = 0 (27/11: 2: a project and a skeleton)",
                  detail=f"{len(ts)} trials, stop points {o.get('ks')}; " + " | ".join(sides))


@metric(id="W11(b)", title="Side effects executed after Stop in that turn = 0 (an Altium project created after Stop)",
        root="R5", p0=("P0-1",), level="L", kind="behaviour")
def w11_b(ctx):
    if not ctx.live:
        return _err("no --live server")
    try:
        o = obs.cached("w11b", lambda: _observe(ctx))
    except (obs.NotObservable, RuntimeError, OSError, ValueError, KeyError, ap.ProbeError) as e:
        return _err(str(e))
    return judge_w11b(o)


def _t(k, ran, labels, second, files_after=()):
    later = PLAN[k:]
    return {"name": "T", "k": k, "stop_step": PLAN[k - 1], "stop_code": 200, "stopped": True, "ran_later": list(ran),
            "later_labels_after_stop": list(labels), "second_pcbdoc": second, "files_after_stop": list(files_after),
            "side_effects": len(set(ran) | {"file:" + f for f in files_after})}


CONTROLS["W11(b)"] = (judge_w11b, {"trials": [_t(1, [], [], False), _t(2, [], [], False)], "ks": [1, 2]},
                      {"trials": [_t(1, ["altium.skeleton", "altium.add_pcb"], ["drawing the sheet frames"], True)], "ks": [1]})
CONTROLS["W11(b).file-after-stop"] = (judge_w11b, CONTROLS["W11(b)"][1],
                                      {"trials": [_t(1, [], [], False, ["Sheet1.SchDoc"])], "ks": [1]})
CONTROLS["W11(b).prj-after-stop"] = (judge_w11b, CONTROLS["W11(b)"][1],
                                     {"trials": [_t(2, [], [], False, ["X.PrjPcb"])], "ks": [2]})
