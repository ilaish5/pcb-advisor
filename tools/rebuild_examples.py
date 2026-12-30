"""Rebuild the two example boards of pcb-advisor on a Windows PC with Altium, and pack them back into examples/.

Run it from the repository's folder:            python tools/rebuild_examples.py
Continue after a stop (finished steps are skipped):   the same command again
See what it would do, without Altium:          python tools/rebuild_examples.py --dry-run

It works in its own workspace (the folder example-build next to the repository), so your projects are not touched.
It stops at the first step that fails, says why, and changes nothing in examples/ before both boards are done.
The pins are confirmed by you in the app (the BOM page), like in any project; this script only waits for it.
At the end it stops without packing. Look at both boards in the app, then pack them:   python tools/rebuild_examples.py --pack
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = pathlib.Path(__file__).resolve().parent.parent
DRY = "--dry-run" in sys.argv
PACK = "--pack" in sys.argv          # the person looked at both boards and says they are right
PORT = 8977
HOME = REPO.parent / "example-build"
DONE = HOME / "rebuild-done.json"
REG, BLK = "Regulator-3V3", "Blinker-555"
CAP = {"mpn": "CA45-A010K226T", "lcsc": "C122643", "package": "CASE-A-3216-16(mm)", "value": "22uF",
       "description": "22uF 10V tantalum, case A", "role": "Output cap U1 VOUT (tantalum)"}
CAP_WHY = "The AMS1117 datasheet (section Stability) asks for a 22 uF solid tantalum capacitor on the output"


class Stop(Exception):
    pass


def call(project, path, body=None, timeout=3600):
    url = f"http://localhost:{PORT}{path}{'&' if '?' in path else '?'}project={project}"
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as f:
            out = json.loads(f.read())
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            out = json.loads(raw)
        except ValueError:
            out = {"error": f"HTTP {exc.code}"}
        out.setdefault("error", f"HTTP {exc.code}")
    if isinstance(out, dict) and out.get("error"):
        raise Stop(f"{project} {path}: {out['error']}")
    return out


def done():
    return json.loads(DONE.read_text(encoding="utf-8")) if DONE.exists() else []


def step(name, fn):
    if name in done():
        print(f"  skip  {name} (done before)")
        return
    print(f"  ...   {name}", flush=True)
    t = time.time()
    said = fn()
    DONE.write_text(json.dumps([*done(), name]), encoding="utf-8")
    print(f"  ok    {name} ({time.time() - t:.0f} s){': ' + said if said else ''}", flush=True)


def altium_files(project):
    doc = json.loads((HOME / "projects" / project / "project.json").read_text(encoding="utf-8"))
    return pathlib.Path(doc["altium"]["project_file"])


# ------------------------------------------------------------------ the design changes of the regulator

def change_cap():
    rec = call(REG, "/api/bom/propose", {"line": "C2", "changes": CAP, "reason": CAP_WHY})
    call(REG, "/api/proposal", {"id": rec["proposed"]["id"], "decision": "approved"})
    line = next(x for x in call(REG, "/api/state")["bom"] if x["key"] == "C2")
    if line.get("mpn") != CAP["mpn"]:
        raise Stop(f"C2 is still {line.get('mpn')}")
    return f"C2 = {line['mpn']}"


def add_current():
    call(REG, "/api/idea/item", {"topic": "Max output current", "text": "300 mA (0.5 W in the regulator, about 46 °C above the room)"})
    call(REG, "/api/idea/draft/save", {})
    call(REG, "/api/idea/confirm", {})
    for net in ("+5V", "+3V3"):
        call(REG, "/api/net-currents", {"net": net, "amps": 0.3})
    return "300 mA on +5V and +3V3"


def datasheets():
    got = []
    for line in ("U1", "D1", "C2", "J1", "J2"):
        got.append(call(REG, "/api/parts/datasheet", {"line": line})["datasheet"])
    return ", ".join(got)


PINS = ("U1", "D1", "C2", "J1", "J2")


def open_pins():
    """The parts nobody decided on since this rebuild started: an acceptance from the packed example (no reason, no page) is asked again."""
    for line in PINS:
        cur = next(x for x in call(REG, "/api/state")["bom"] if x["key"] == line)
        if cur.get("pins_status") == "accepted" and (cur.get("pin_decision") or {}).get("basis") == "legacy":
            call(REG, "/api/pins/revoke", {"line": line})
    return "waiting on the BOM page"


def pins_left():
    bom = {x["key"]: x for x in call(REG, "/api/state")["bom"]}
    return [k for k in PINS if bom[k].get("pins_status") not in ("accepted", "verified", "not_applicable")
            or (bom[k].get("pins_basis") == "library_model" and not bom[k].get("pin_decision"))]       # the BOM page asks for these too


def confirm_pins():
    """The person confirms the pins in the app, like in any project. This script only waits; it never confirms anything itself."""
    print(f"        Confirm the pins in the app: http://localhost:{PORT}/?project={REG} (BOM page)", flush=True)
    before = None
    while left := pins_left():
        if left != before:
            print("        waiting for: " + ", ".join(left), flush=True)
            before = left
        time.sleep(3)
    return ", ".join(PINS)


# ------------------------------------------------------------------ the Altium project

def drop_empty_sheet(prj):
    """Take the empty Main.SchDoc out of the project file (Altium closed) and renumber the [DocumentN] sections."""
    text = prj.read_bytes().decode("utf-8-sig")
    parts = re.split(r"(?m)^(?=\[)", text)
    hit = [p for p in parts if re.match(r"\[Document\d+\]\r?\nDocumentPath=Main\.SchDoc\r?\n", p)]
    if not hit:
        return "no empty sheet"
    if len(hit) > 1:
        raise Stop(f"{prj.name} names Main.SchDoc twice; remove it by hand in Altium")
    out, n = [], 0
    for p in parts:
        if p is hit[0]:
            continue
        if re.match(r"\[Document\d+\]", p):
            n += 1
            p = re.sub(r"^\[Document\d+\]", f"[Document{n}]", p, count=1)
        out.append(p)
    prj.with_suffix(".PrjPcb.before").write_bytes(prj.read_bytes())
    prj.write_bytes(b"\xef\xbb\xbf" + "".join(out).encode("utf-8"))
    sheet = prj.parent / "Main.SchDoc"
    if sheet.exists():
        sheet.replace(sheet.with_suffix(".SchDoc.before"))
    return "Main.SchDoc removed"


def altium_open():
    return "X2.EXE" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq X2.EXE"], capture_output=True, text=True).stdout.upper()


def altium_closed():
    if altium_open():
        print("        Altium is open. Save your work and close Altium; this goes on by itself", flush=True)
    while altium_open():
        time.sleep(3)


def said(res):
    notes = [str(res.get("summary") or "")] + [f"NOTE {w}" for w in (res.get("warnings") or [])[:4]]
    if res.get("problems"):
        raise Stop("the step ended with problems: " + "; ".join(str(p) for p in res["problems"][:5]))
    if res.get("stopped"):
        raise Stop("the step was stopped")
    return " | ".join(n for n in notes if n)[:600]


def altium_steps(project):
    yield "library", lambda: said(call(project, "/api/library/build", {}))
    yield "draw", lambda: said(call(project, "/api/altium/draw-schematic", {"replace": True}))
    yield "erc", lambda: said(call(project, "/api/altium/erc", {}))
    yield "place", lambda: said(call(project, "/api/altium/place", {"replace": True, "ignore_hand": True}))
    yield "route", lambda: said(call(project, "/api/altium/route", {"replace": True, "ignore_hand": True}))
    yield "drc", lambda: said(call(project, "/api/altium/drc", {}))
    yield "outputs", lambda: said(call(project, "/api/altium/run-outjob", {}))
    yield "gerber zip", lambda: str(call(project, "/api/jlc/gerber-zip", {}).get("zip") or "")
    yield "order zip", lambda: str(call(project, "/api/jlc/order-zip", {}).get("order_zip") or "")       # else the packed one is older than the files


def pack(project):
    prj = altium_files(project)
    for old in prj.parent.glob("*.before"):
        old.unlink()
    r = subprocess.run([sys.executable, "tools/pack_example.py", str(HOME / "projects" / project), str(prj.parent)],
                       cwd=REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise Stop(f"pack failed: {(r.stderr or r.stdout)[-400:]}")
    return r.stdout.strip()


# ------------------------------------------------------------------ main

def main():
    if not (REPO / "pcb.py").is_file() or not (REPO / "examples" / REG).is_dir():
        sys.exit("Run this from the pcb-advisor folder (the one with pcb.py in it).")
    if os.name != "nt" and not DRY:
        sys.exit("Altium runs on Windows only. Use --dry-run to try the other steps here.")
    env = {**os.environ, "PCB_ADVISOR_HOME": str(HOME), "PYTHONUTF8": "1"}
    HOME.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "pcb.py", "init"], cwd=REPO, env=env, check=True, stdout=subprocess.DEVNULL)
    # the datasheets are looked at by a person here: no engine is needed
    subprocess.run([sys.executable, "pcb.py", "config", "datasheet_reading.auto", "false"], cwd=REPO, env=env, check=True, stdout=subprocess.DEVNULL)
    with open(HOME / "server.log", "a", encoding="utf-8") as log:
        server = subprocess.Popen([sys.executable, "pcb.py", "serve", "--port", str(PORT), "--no-browser"], cwd=REPO, env=env, stdout=log, stderr=log)
    try:
        for _ in range(60):
            try:
                call(REG, "/api/state", timeout=20)
                break
            except (OSError, Stop):
                if server.poll() is not None:
                    raise Stop(f"the server did not start; see {HOME / 'server.log'}") from None
                time.sleep(1)
        print(f"\nWorkspace: {HOME}\nWatch it live: http://localhost:{PORT}\n")
        print(REG)
        step(f"{REG} capacitor", change_cap)
        step(f"{REG} max current", add_current)
        step(f"{REG} datasheets", datasheets)
        if DRY:
            print("  (dry run: here it waits until the pins are confirmed in the app)")
        else:
            step(f"{REG} pins open", open_pins)
            step(f"{REG} pins", confirm_pins)
        if not DRY and any(f"{p} empty sheet" not in done() for p in (REG, BLK)):       # only the project files are edited with Altium closed
            altium_closed()
        for project in (REG, BLK):
            print(project)
            step(f"{project} empty sheet", lambda p=project: drop_empty_sheet(altium_files(p)))
            if DRY:
                print("  (dry run: the Altium steps are " + ", ".join(n for n, _ in altium_steps(project)) + ")")
                continue
            for name, fn in altium_steps(project):
                step(f"{project} {name}", fn)
        if DRY:
            return
        if not PACK:
            print(f"\nBoth boards are done. Look at them once in the app (schematic, layout, 3D): python pcb.py serve, with PCB_ADVISOR_HOME={HOME}\n"
                  "Optional, for a real JLC DFM report: on the DFM page of Regulator-3V3 upload the zip it shows to jlcdfm.com (your JLC account),\n"
                  "then press Upload report > Find my report. When both look right: python tools/rebuild_examples.py --pack")
            return
        for project in (REG, BLK):
            step(f"{project} pack", lambda p=project: pack(p))
        print("\nPacked into examples/. Commit it on a branch of its own.")
    except Stop as exc:
        print(f"\nSTOPPED: {exc}\nNothing after this step ran. Fix it (or send this text to Claude) and run the same command again.")
        sys.exit(1)
    finally:
        server.terminate()


if __name__ == "__main__":
    main()
