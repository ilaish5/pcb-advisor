"""S6 review: archive the only project, then open the page the UI goes to and "/"; New project must work from there."""
import json, os, pathlib, shutil, subprocess, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[4]
home = pathlib.Path(tempfile.mkdtemp(prefix="s6a-"))
env = dict(os.environ, PCB_ADVISOR_HOME=str(home), PCB_ADVISOR_LOG_DIR=str(home / "logs"))
port = 8900 + os.getpid() % 9
proc = subprocess.Popen([str(ROOT / ".venv/bin/python"), str(ROOT / "pcb.py"), "serve", "--port", str(port), "--no-browser", "--quiet", "--engine", "external"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = f"http://127.0.0.1:{port}"
try:
    for _ in range(40):
        try: urllib.request.urlopen(base + "/api/projects", timeout=1); break
        except Exception: time.sleep(0.25)
    r = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/projects/archive", data=json.dumps({"name": "demo"}).encode(), headers={"Content-Type": "application/json"})).read())
    print("archive ->", r["archived"], "projects:", r["projects"], "default:", r["default"])
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/opt/pw-browsers/chromium", args=["--no-sandbox"])
        for url in (f"/?project={r['default']}", "/"):
            pg = b.new_page(viewport={"width": 1366, "height": 768}); pg.goto(base + url); pg.wait_for_timeout(2500)
            print(url, "->", pg.title(), "| bootFailed screen:", "could not be opened" in pg.inner_text("body"))
        pg.click("[data-nav=proj]"); pg.wait_for_timeout(300); pg.click("[data-act=newproj]"); pg.wait_for_timeout(500)
        pg.keyboard.type("Next board"); pg.keyboard.press("Enter"); pg.wait_for_timeout(3000)
        print("after New project:", pg.url.split("/", 3)[3], "|", pg.title(), "| archived list:", [x.name for x in (home / "projects/.archive").iterdir()])
        b.close()
finally:
    proc.terminate(); proc.wait(10); shutil.rmtree(home, ignore_errors=True)
