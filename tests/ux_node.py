"""Run whole UI files in node and return what a trailing script prints as JSON (shared by tests/test_ux_behaviour_*.py)."""
import json
import shutil
import subprocess

import pytest

from ui_whole import ui_source


def run_ui(files, script, tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    extra = "globalThis.matchMedia = () => ({matches: false, addEventListener() {}, addListener() {}});\n" + "".join(f"globalThis.{n} = class {{ observe() {{}} disconnect() {{}} unobserve() {{}} }};\n" for n in ("MutationObserver", "ResizeObserver", "IntersectionObserver"))
    src = ui_source(*files)
    (tmp_path / "t.js").write_text(extra + src + script, encoding="utf-8")
    r = subprocess.run([node, str(tmp_path / "t.js")], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])
