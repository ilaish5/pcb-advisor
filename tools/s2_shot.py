"""Cloud round S2: screenshot what the student sees when a project file is unreadable. usage: s2_shot.py <tag> <case>
cases: torn-log (log ends in a torn Hebrew letter), unreadable (a folder where bom-log.jsonl should be)."""
import json, os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright

tag, case = sys.argv[1], sys.argv[2]
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs/cloud-2026-12-04/shots"
home = pathlib.Path(tempfile.mkdtemp(prefix="s2shot-"))
env = dict(os.environ, PCB_ADVISOR_HOME=str(home), PCB_ADVISOR_LOG_DIR=str(home / "logs"))
port = 8970 + (os.getpid() % 20)
proc = subprocess.Popen([str(ROOT / ".venv/bin/python"), str(ROOT / "pcb.py"), "serve", "--port", str(port), "--no-browser", "--quiet"],
                        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
try:
    for _ in range(40):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/api/projects", timeout=1); break
        except Exception:
            time.sleep(0.25)
    req = urllib.request.Request(f"http://127.0.0.1:{port}/api/projects/new", data=json.dumps({"name": "לוח בדיקה"}).encode(),
                                 headers={"Content-Type": "application/json"})
    try: print("new:", urllib.request.urlopen(req, timeout=10).read()[:80])
    except Exception as e: print("new project:", e)
    p = home / "projects/demo"
    if case == "torn-log":
        with open(p / "bom-log.jsonl", "ab") as f: f.write('{"a": "שלום"}\n{"a": "ש'.encode()[:-1])
    elif case == "hebrew":
        p = home / "projects/לוח-בדיקה"
        (p / "supply-log.jsonl").unlink(missing_ok=True); (p / "supply-log.jsonl").mkdir()
    else:
        (p / "bom-log.jsonl").unlink(missing_ok=True); (p / "bom-log.jsonl").mkdir()
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path='/opt/pw-browsers/chromium', args=['--no-sandbox'])
        for w, h in ((1440, 900), (1024, 700), (1366, 768)):
            pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
            pg.goto(f"http://127.0.0.1:{port}/?project=" + ("לוח-בדיקה" if case == "hebrew" else "demo")); pg.wait_for_timeout(2500)
            pg.screenshot(path=str(OUT / f"S1-{tag}-{case}-{w}x{h}.png"))
            print(w, h, repr(pg.inner_text("body")[:260]))
        b.close()
finally:
    proc.terminate(); proc.wait(10); shutil.rmtree(home, ignore_errors=True)
