"""S7: a chat turn lost to a server kill. Real server (engine = a stand-in CLI that never answers), real kill by PID, restart.
usage: s7_repro.py [shot <tag>]  - prints what the chat holds after the restart; with `shot` also screenshots the page."""
import json, os, pathlib, shutil, signal, subprocess, sys, tempfile, threading, time, urllib.request, urllib.error
ROOT = pathlib.Path(__file__).resolve().parent.parent
SLOW = os.environ["SLOW_ENGINE"]
home = pathlib.Path(tempfile.mkdtemp(prefix="s7-"))
(home / "config.json").write_text(json.dumps({"agent": {"provider": "claude_code", "providers": {"claude_code": {"command": SLOW, "args": ["-p"]}}}}))
env = dict(os.environ, PCB_ADVISOR_HOME=str(home), PCB_ADVISOR_LOG_DIR=str(home / "logs"))
port = 8910 + os.getpid() % 9
base = f"http://127.0.0.1:{port}"
def start():
    p = subprocess.Popen([str(ROOT / ".venv/bin/python"), str(ROOT / "pcb.py"), "serve", "--port", str(port), "--no-browser", "--quiet"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try: urllib.request.urlopen(base + "/api/projects", timeout=1); return p
        except Exception: time.sleep(0.25)
    raise SystemExit("server did not start")
def call(path, body=None, timeout=30):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())
def thread_of(chat): return [(r.get("role"), r.get("error_kind") or ("error" if r.get("error") else ""), (r.get("text") or "")[:70]) for r in chat]
procs = []
try:
    p = start(); procs.append(p)
    sess = call("/api/sessions?project=demo")["current"]
    t = threading.Thread(target=lambda: _try(lambda: call("/api/chat?project=demo&session=" + sess, {"text": "Add a 3.3 V regulator to the board"}, timeout=120)), daemon=True)
    def _try(f):
        try: f()
        except Exception: pass
    t.start(); time.sleep(4)
    print("while running, chat:", thread_of(call(f"/api/state?project=demo&session={sess}")["chat"]))
    os.kill(p.pid, signal.SIGKILL); p.wait(10)                  # the server dies in the middle of the turn (by its PID)
    p = start(); procs.append(p)
    time.sleep(1)
    st = call(f"/api/state?project=demo&session={sess}")
    print("after restart, chat:", thread_of(st["chat"]))
    if len(sys.argv) > 2 and sys.argv[1] == "shot":
        from playwright.sync_api import sync_playwright
        OUT = ROOT / "docs/cloud-2026-12-04/shots"
        with sync_playwright() as pw:
            b = pw.chromium.launch(executable_path="/opt/pw-browsers/chromium", args=["--no-sandbox"])
            for w, h in ((1440, 900), (1024, 700), (1366, 768)):
                pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
                pg.goto(base + "/?project=demo"); pg.wait_for_timeout(1500)
                pg.wait_for_timeout(1500)
                if not pg.locator("#input").is_visible(): pg.keyboard.press("Control+j")
                pg.wait_for_timeout(2000)
                pg.screenshot(path=str(OUT / f"S7-{sys.argv[2]}-{w}x{h}.png"))
                print(w, h, "chat panel text:", repr(" ".join(pg.inner_text("body").split())[-260:]))
            print("Retry buttons visible:", pg.locator("[data-act=retry]").count())
            pg.click("[data-act=retry]"); pg.wait_for_timeout(3500)
            after = call(f"/api/state?project=demo&session={sess}")["chat"]
            print("after Retry, chat:", thread_of(after), "| page shows working:", pg.locator(".chat-work").count() > 0)
            b.close()
finally:
    for p in procs:
        if p.poll() is None: p.terminate(); p.wait(10)
    shutil.rmtree(home, ignore_errors=True)
