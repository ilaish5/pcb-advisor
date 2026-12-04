"""S5: a real server, a 300,000-character field in a chat message; time the answer and the next /api/state. usage: s5_big_field.py"""
import json, os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.request, urllib.error
ROOT = pathlib.Path(__file__).resolve().parent.parent
home = pathlib.Path(tempfile.mkdtemp(prefix="s5-"))
env = dict(os.environ, PCB_ADVISOR_HOME=str(home), PCB_ADVISOR_LOG_DIR=str(home / "logs"))
port = 8990 + os.getpid() % 9
proc = subprocess.Popen([str(ROOT / ".venv/bin/python"), str(ROOT / "pcb.py"), "serve", "--port", str(port), "--no-browser", "--quiet", "--engine", "external"],
                        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = f"http://127.0.0.1:{port}"
try:
    for _ in range(40):
        try: urllib.request.urlopen(base + "/api/projects", timeout=1); break
        except Exception: time.sleep(0.25)
    body = json.dumps({}).encode()
    for label, text in (("one 300k word", "a" * 300000), ("300k words", "word " * 60000)):
        body = json.dumps({"text": text}).encode()
        t = time.time()
        try:
            r = urllib.request.urlopen(urllib.request.Request(base + "/api/chat?project=demo", data=body, headers={"Content-Type": "application/json"}), timeout=120)
            code = r.status
        except urllib.error.HTTPError as e: code = e.code
        dt = time.time() - t
        t = time.time(); urllib.request.urlopen(base + "/api/state?project=demo", timeout=120).read(); ds = time.time() - t
        print(f"{label}: chat answered {code} in {dt:.2f}s; next /api/state in {ds:.2f}s")
    rows = [json.loads(l) for l in (home / "projects/demo/usage-log.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()] if (home / "projects/demo/usage-log.jsonl").exists() else []
    print("usage rows:", len(rows), "longest text in log:", max((len(str(r.get("text", ""))) for r in rows), default=0))
finally:
    proc.terminate(); proc.wait(10); shutil.rmtree(home, ignore_errors=True)
