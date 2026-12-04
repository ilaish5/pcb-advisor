"""Linux stand-in for two Windows checks: a ~240-character workspace path, and 20 quick edits (no *.tmp left, every key kept)."""
import os, pathlib, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parents[4]
base = pathlib.Path(tempfile.mkdtemp(prefix="lp-"))
deep = base
while len(str(deep)) < 200:
    deep = deep / ("d" * 20)
home = deep / "workspace-with-a-long-name"
os.makedirs(home)
os.environ["PCB_ADVISOR_HOME"] = str(home); os.environ["PCB_ADVISOR_LOG_DIR"] = str(home / "logs")
sys.path.insert(0, str(ROOT / "scripts"))
import project, session, store, workspace
project.ensure("Long path board")
p = workspace.project_dir("Long path board")
print("project path length:", len(str(p / "chats" / "index.json")))
for i in range(20):
    project.touch("Long path board", **{f"k{i}": i})
    session.touch("Long path board", session.current("Long path board"), title=f"t{i}")
meta = project.load_meta("Long path board")
print("keys kept:", sum(k.startswith("k") for k in meta), "of 20 | tmp files left:", [x.name for x in p.rglob("*.tmp")])
import json
store.append("Long path board", "bom-log.jsonl", {"n": 1})
with open(p / "bom-log.jsonl", "ab") as f: f.write('{"a":"ש'.encode()[:-1])
print("torn Hebrew line, records read:", len(store.read_jsonl(p / "bom-log.jsonl")))
