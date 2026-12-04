"""S3: 6 threads x 30 load-modify-save cycles on project.json; how many of the 180 keys survive, and does the file still parse."""
import json, os, pathlib, sys, tempfile, threading
ROOT = pathlib.Path(__file__).resolve().parent.parent
os.environ["PCB_ADVISOR_HOME"] = tempfile.mkdtemp(prefix="s3-")
os.environ["PCB_ADVISOR_LOG_DIR"] = os.environ["PCB_ADVISOR_HOME"] + "/logs"
sys.path.insert(0, str(ROOT / "scripts"))
import project, workspace
project.ensure("t")
mode = sys.argv[1] if len(sys.argv) > 1 else "meta"
def work(i):
    for j in range(30):
        if mode == "touch":
            project.touch("t", **{f"k{i}_{j}": 1})
        else:
            m = project.load_meta("t"); m[f"k{i}_{j}"] = 1; project.save_meta("t", m)
ts = [threading.Thread(target=work, args=(i,)) for i in range(6)]
[t.start() for t in ts]; [t.join() for t in ts]
raw = (workspace.project_dir("t") / "project.json").read_text(encoding="utf-8")
try:
    d = json.loads(raw); kept = sum(k.startswith("k") for k in d); print(f"{mode}: kept {kept} of 180 keys, file parses")
except Exception as e:
    print(f"{mode}: kept ?/180, file does NOT parse: {e}")
