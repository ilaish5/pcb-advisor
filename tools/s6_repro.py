"""S6: GET with an unknown ?project= : does a folder appear? Real server."""
import json, os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.request, urllib.error
ROOT = pathlib.Path(__file__).resolve().parent.parent
home = pathlib.Path(tempfile.mkdtemp(prefix="s6-"))
env = dict(os.environ, PCB_ADVISOR_HOME=str(home), PCB_ADVISOR_LOG_DIR=str(home / "logs"))
port = 8930 + os.getpid() % 9
proc = subprocess.Popen([str(ROOT / ".venv/bin/python"), str(ROOT / "pcb.py"), "serve", "--port", str(port), "--no-browser", "--quiet", "--engine", "external"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = f"http://127.0.0.1:{port}"
def get(p):
    try:
        r = urllib.request.urlopen(base + p, timeout=20); return r.status, r.read()[:150]
    except urllib.error.HTTPError as e: return e.code, e.read()[:200]
try:
    for _ in range(40):
        try: urllib.request.urlopen(base + "/api/projects", timeout=1); break
        except Exception: time.sleep(0.25)
    before = sorted(x.name for x in (home / "projects").iterdir())
    for path in ("/api/state?project=typo-nope", "/api/sessions?project=typo2", "/api/bom?project=typo3", "/api/readiness?project=typo4"):
        code, body = get(path); print(path, "->", code, body[:90])
    after = sorted(x.name for x in (home / "projects").iterdir())
    print("folders before:", before, "after:", after)
finally:
    proc.terminate(); proc.wait(10); shutil.rmtree(home, ignore_errors=True)
