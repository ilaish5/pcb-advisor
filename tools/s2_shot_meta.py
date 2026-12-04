"""S2: what the student sees after project.json was damaged and a change was made. usage: s2_shot_meta.py <tag> [unreadable]"""
import json, os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.request, urllib.parse
from playwright.sync_api import sync_playwright
tag = sys.argv[1]; stage = sys.argv[2] if len(sys.argv) > 2 else "replaced"
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs/cloud-2026-12-04/shots"
home = pathlib.Path(tempfile.mkdtemp(prefix="s2m-"))
env = dict(os.environ, PCB_ADVISOR_HOME=str(home), PCB_ADVISOR_LOG_DIR=str(home / "logs"))
port = 8950 + os.getpid() % 9
proc = subprocess.Popen([str(ROOT / ".venv/bin/python"), str(ROOT / "pcb.py"), "serve", "--port", str(port), "--no-browser", "--quiet", "--engine", "external"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = f"http://127.0.0.1:{port}"
name = "לוח-בדיקה"
def call(path, body=None):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())
try:
    for _ in range(40):
        try: urllib.request.urlopen(base + "/api/projects", timeout=1); break
        except Exception: time.sleep(0.25)
    call("/api/projects/new", {"name": name})
    q = "?project=" + urllib.parse.quote(name)
    call("/api/project/meta" + q, {"notes": "keep me", "board": {"width_mm": 50, "height_mm": 40}})
    p = home / "projects" / name / "project.json"
    p.write_bytes(p.read_bytes()[:60])
    if stage == "replaced":
        call("/api/project/meta" + q, {"status": "active"})
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/opt/pw-browsers/chromium", args=["--no-sandbox"])
        for w, h in ((1440, 900), (1024, 700), (1366, 768)):
            pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
            pg.goto(base + "/" + q); pg.wait_for_timeout(2500)
            txt = pg.inner_text("#ready") if pg.locator("#ready").is_visible() else "(no banner)"
            pg.screenshot(path=str(OUT / f"S2-{tag}-{stage}-{w}x{h}.png"))
            print(w, h, repr(txt[:300]))
        b.close()
finally:
    proc.terminate(); proc.wait(10); shutil.rmtree(home, ignore_errors=True)
