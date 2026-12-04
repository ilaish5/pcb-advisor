"""S2: a damaged project.json, then a write. Real server, real files. Prints what is in project.json afterwards."""
import json, os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.request
ROOT = pathlib.Path(__file__).resolve().parent.parent
home = pathlib.Path(tempfile.mkdtemp(prefix="s2r-"))
env = dict(os.environ, PCB_ADVISOR_HOME=str(home), PCB_ADVISOR_LOG_DIR=str(home / "logs"))
port = 8980 + os.getpid() % 9
proc = subprocess.Popen([str(ROOT / ".venv/bin/python"), str(ROOT / "pcb.py"), "serve", "--port", str(port), "--no-browser", "--quiet", "--engine", "external"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = f"http://127.0.0.1:{port}"
def call(path, body=None):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=30); return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read())
try:
    for _ in range(40):
        try: urllib.request.urlopen(base + "/api/projects", timeout=1); break
        except Exception: time.sleep(0.25)
    # a good project with a board size, notes and an Altium link
    call("/api/project/meta?project=demo", {"notes": "keep me", "board": {"width_mm": 50, "height_mm": 40}})
    p = home / "projects/demo/project.json"
    good = json.loads(p.read_text(encoding="utf-8"))
    damage = sys.argv[1] if len(sys.argv) > 1 else "json"
    p.write_bytes(p.read_bytes()[:60] if damage == "json" else b"\xff\xfe" + p.read_bytes())       # cut in the middle / not UTF-8
    print("damaged project.json:", p.stat().st_size, "bytes; /api/state ->", call("/api/state?project=demo")[0])
    code, body = call("/api/project/meta?project=demo", {"status": "active"})       # any write that touches project.json
    print("write ->", code, (body.get("error") if isinstance(body, dict) else ""))
    after = p.read_bytes()
    try:
        d = json.loads(after.decode("utf-8")); print("project.json now:", {k: d.get(k) for k in ("title", "notes", "board", "error")})
    except Exception as e: print("project.json now unreadable:", e)
    print("copies kept:", sorted(x.name for x in p.parent.glob("project.json.bad-*")))
finally:
    proc.terminate(); proc.wait(10); shutil.rmtree(home, ignore_errors=True)
