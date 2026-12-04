"""S6: a typo in ?project= (screenshots), and the New project button still creating a project. usage: s6_shot.py <tag>"""
import os, pathlib, shutil, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright
tag = sys.argv[1]
ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "docs/cloud-2026-12-04/shots"
home = pathlib.Path(tempfile.mkdtemp(prefix="s6s-"))
env = dict(os.environ, PCB_ADVISOR_HOME=str(home), PCB_ADVISOR_LOG_DIR=str(home / "logs"))
port = 8920 + os.getpid() % 9
proc = subprocess.Popen([str(ROOT / ".venv/bin/python"), str(ROOT / "pcb.py"), "serve", "--port", str(port), "--no-browser", "--quiet", "--engine", "external"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = f"http://127.0.0.1:{port}"
folders = lambda: sorted(x.name for x in (home / "projects").iterdir())
try:
    for _ in range(40):
        try: urllib.request.urlopen(base + "/api/projects", timeout=1); break
        except Exception: time.sleep(0.25)
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/opt/pw-browsers/chromium", args=["--no-sandbox"])
        for w, h in ((1440, 900), (1024, 700), (1366, 768)):
            pg = b.new_page(viewport={"width": w, "height": h}, device_scale_factor=1)
            pg.goto(base + "/?project=temprature-typo"); pg.wait_for_timeout(2500)
            pg.screenshot(path=str(OUT / f"S6-{tag}-typo-{w}x{h}.png"))
            print(w, h, repr(pg.inner_text("body")[:140]).replace("\\n", " "))
        print("folders after typo:", folders())
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        pg.goto(base + "/?project=demo"); pg.wait_for_timeout(2000)
        pg.click("[data-nav=proj]"); pg.wait_for_timeout(300)
        pg.click("[data-act=newproj]"); pg.wait_for_timeout(500)
        pg.keyboard.type("Real new board"); pg.keyboard.press("Enter"); pg.wait_for_timeout(3000)
        print("after New project: url", pg.url.split("/", 3)[3], "| folders:", folders(), "| title:", pg.title())
        pg.screenshot(path=str(OUT / f"S6-{tag}-newproject.png"))
        b.close()
finally:
    proc.terminate(); proc.wait(10); shutil.rmtree(home, ignore_errors=True)
