"""Tests for scripts/altium/registry.py (3-tier discovery + recent projects)."""
import builtins
import sys


from altium import registry


class FakeKey:
    def __init__(self, path, subkeys=None, values=None):
        self.path = path
        self.subkeys = list(subkeys or [])
        self.values = list(values or [])

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


class FakeRegistry:
    HKEY_LOCAL_MACHINE = 1
    HKEY_CURRENT_USER = 2
    KEY_READ = 131097
    KEY_WOW64_64KEY = 0x0100

    def __init__(self, tree=None):
        self.tree = tree or {}
        self.open_calls = []

    def _norm(self, root, path):
        return (root, path.lower().replace("/", "\\").rstrip("\\"))

    def OpenKey(self, root, path, reserved=0, access=0):
        self.open_calls.append((root, path, reserved, access))
        key = self._norm(root, path)
        if key in self.tree:
            return self.tree[key]
        raise OSError(f"Registry key not found: {root}, {path}")

    def EnumKey(self, key, index):
        if 0 <= index < len(key.subkeys):
            return key.subkeys[index]
        raise OSError("No more subkeys")

    def EnumValue(self, key, index):
        if 0 <= index < len(key.values):
            return key.values[index]
        raise OSError("No more values")

    def QueryValueEx(self, key, name):
        for vname, val, vtype in key.values:
            if vname.lower() == name.lower():
                return val, vtype
        raise OSError(f"Value not found: {name}")

    def CloseKey(self, key):
        pass


class ErrorRegistry:
    HKEY_LOCAL_MACHINE = 1
    HKEY_CURRENT_USER = 2
    KEY_READ = 131097
    KEY_WOW64_64KEY = 0x0100

    def OpenKey(self, *args, **kwargs):
        raise OSError("Simulated permission denied")


def _make_exe(folder):
    folder.mkdir(parents=True, exist_ok=True)
    exe = folder / "X2.EXE"
    exe.touch()
    return exe


def test_find_installs_orders_by_version_and_detects_exe(tmp_path):
    dir_old = tmp_path / "AD21"
    dir_old.mkdir()

    dir_new = tmp_path / "AD25"
    exe_file = _make_exe(dir_new)

    tree = {
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds"): FakeKey(
            "software\\altium\\builds",
            subkeys=["Build_21", "Build_25"],
        ),
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds\\build_21"): FakeKey(
            "software\\altium\\builds\\build_21",
            values=[
                ("Version", "21.9.2", 1),
                ("ProgramsInstallPath", str(dir_old), 1),
            ],
        ),
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds\\build_25"): FakeKey(
            "software\\altium\\builds\\build_25",
            values=[
                ("Version", "25.1.0", 1),
                ("ProgramsInstallPath", str(dir_new), 1),
            ],
        ),
    }
    fake_reg = FakeRegistry(tree)
    installs = registry.find_installs(
        reg=fake_reg, include_running=False, program_files_base=None
    )

    assert len(installs) == 2
    # Newest version first (25.1.0 before 21.9.2)
    first, second = installs[0], installs[1]
    assert first["version"] == "25.1.0"
    assert first["build"] == "Build_25"
    assert first["path"] == str(dir_new)
    assert first["exe"] == str(exe_file)
    assert first["source"] == "registry"

    assert second["version"] == "21.9.2"
    assert second["build"] == "Build_21"
    assert second["path"] == str(dir_old)
    assert second["exe"] == ""
    assert second["source"] == "registry"


def test_registry_uses_wow64_64key_and_filters_uninstalled_and_pathless(tmp_path):
    kept_dir = tmp_path / "AD25"
    kept_exe = _make_exe(kept_dir)
    ghost_dir = tmp_path / "AD26_Ghost"
    _make_exe(ghost_dir)
    ghost_zero_dir = tmp_path / "AD27_Zero"
    _make_exe(ghost_zero_dir)

    tree = {
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds"): FakeKey(
            "software\\altium\\builds",
            subkeys=["GhostFalse", "GhostZero", "NoPath", "Kept"],
        ),
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds\\ghostfalse"): FakeKey(
            "software\\altium\\builds\\ghostfalse",
            values=[
                ("Version", "26.1.0", 1),
                ("ProgramsInstallPath", str(ghost_dir), 1),
                ("Installed", "False", 1),
            ],
        ),
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds\\ghostzero"): FakeKey(
            "software\\altium\\builds\\ghostzero",
            values=[
                ("Version", "27.0.0", 1),
                ("ProgramsInstallPath", str(ghost_zero_dir), 1),
                ("Installed", 0, 4),
            ],
        ),
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds\\nopath"): FakeKey(
            "software\\altium\\builds\\nopath",
            values=[
                ("Version", "28.0.0", 1),
                ("Installed", "True", 1),
            ],
        ),
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds\\kept"): FakeKey(
            "software\\altium\\builds\\kept",
            values=[
                ("Version", "25.0.0", 1),
                ("ProgramsInstallPath", str(kept_dir), 1),
                ("Installed", "True", 1),
            ],
        ),
    }
    fake_reg = FakeRegistry(tree)
    installs = registry.registry_installs(reg=fake_reg)

    assert len(installs) == 1
    assert installs[0]["build"] == "Kept"
    assert installs[0]["exe"] == str(kept_exe)
    # Every OpenKey call must include KEY_WOW64_64KEY
    assert fake_reg.open_calls
    for _, _, _, access in fake_reg.open_calls:
        assert access & FakeRegistry.KEY_WOW64_64KEY
        assert access & FakeRegistry.KEY_READ


def test_scanned_installs_orders_highest_ad_number_first(tmp_path):
    for name in ("AD9", "AD24", "AD25", "Other"):
        (tmp_path / name).mkdir()
    found = registry.scanned_installs(tmp_path)
    assert [p.split("\\")[-2] if "\\" in p else p.split("/")[-2] for p in found] == [
        "AD25",
        "AD24",
        "AD9",
    ]
    assert registry.scanned_installs(tmp_path / "does_not_exist") == []


def test_three_tier_precedence_and_fallthrough(tmp_path, monkeypatch):
    reg_exe = _make_exe(tmp_path / "reg" / "AD25")
    run_exe = _make_exe(tmp_path / "run" / "AD26")
    pf_base = tmp_path / "pf"
    pf_exe = _make_exe(pf_base / "AD24")

    reg_tree = {
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds"): FakeKey(
            "software\\altium\\builds", subkeys=["B25"]
        ),
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds\\b25"): FakeKey(
            "software\\altium\\builds\\b25",
            values=[("Version", "25.2.0", 1), ("ProgramsInstallPath", str(reg_exe.parent), 1)],
        ),
    }

    # Tier 1 (registry) wins over Tier 2 (running) and Tier 3 (Program Files)
    monkeypatch.setattr(registry, "running_installs", lambda: [str(run_exe)])
    installs = registry.find_installs(reg=FakeRegistry(reg_tree), program_files_base=pf_base)
    assert [i["source"] for i in installs] == ["registry", "running", "program_files"]
    assert registry.find_altium_exe(reg=FakeRegistry(reg_tree), program_files_base=pf_base) == str(reg_exe)

    # Deduplication: running X2.EXE matching registry is not listed twice
    monkeypatch.setattr(registry, "running_installs", lambda: [str(reg_exe)])
    deduped = registry.find_installs(reg=FakeRegistry(reg_tree), program_files_base=None)
    assert len(deduped) == 1
    assert deduped[0]["source"] == "registry"

    # Tier 2 (running) wins when registry fails or has only dead paths
    monkeypatch.setattr(registry, "running_installs", lambda: [str(run_exe)])
    assert registry.find_altium_exe(reg=ErrorRegistry(), program_files_base=pf_base) == str(run_exe)

    # Dead registry entry (missing X2.EXE) does not shadow live running install
    dead_dir = tmp_path / "dead"
    dead_dir.mkdir()
    dead_tree = {
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds"): FakeKey(
            "software\\altium\\builds", subkeys=["Dead"]
        ),
        (FakeRegistry.HKEY_LOCAL_MACHINE, "software\\altium\\builds\\dead"): FakeKey(
            "software\\altium\\builds\\dead",
            values=[("Version", "29.0.0", 1), ("ProgramsInstallPath", str(dead_dir), 1)],
        ),
    }
    insts_dead = registry.find_installs(reg=FakeRegistry(dead_tree), program_files_base=None)
    assert insts_dead[0]["exe"] == str(run_exe)
    assert insts_dead[0]["source"] == "running"
    assert insts_dead[1]["exe"] == ""

    # Tier 3 (Program Files) wins when registry fails and running_installs raises OSError
    def fail_running():
        raise OSError("snapshot failed")

    monkeypatch.setattr(registry, "running_installs", fail_running)
    assert registry.find_altium_exe(reg=ErrorRegistry(), program_files_base=pf_base) == str(pf_exe)

    # Nothing found anywhere returns empty string
    assert registry.find_altium_exe(reg=ErrorRegistry(), program_files_base=tmp_path / "empty") == ""


def test_running_installs_queries_x2_and_skips_unreadable_pids(monkeypatch):
    seen_names = []

    def fake_pids(name):
        seen_names.append(name)
        return [101, 202]

    monkeypatch.setattr(registry, "_pids_by_name", fake_pids)
    monkeypatch.setattr(
        registry,
        "_process_image_path",
        lambda pid: r"D:\Altium\AD26\X2.EXE" if pid == 202 else "",
    )
    assert registry.running_installs() == [r"D:\Altium\AD26\X2.EXE"]
    assert seen_names == ["X2.EXE"]



def test_recent_projects_filters_dedupes_and_checks_exists(tmp_path):
    existing_prj = tmp_path / "board.PrjPcb"
    existing_prj.touch()
    sch_file = tmp_path / "sheet.SchDoc"
    sch_file.touch()
    missing_prj = tmp_path / "missing.PrjPcb"

    tree = {
        (FakeRegistry.HKEY_CURRENT_USER, "software\\altium"): FakeKey(
            "software\\altium",
            subkeys=["Build_25"],
        ),
        (FakeRegistry.HKEY_CURRENT_USER, "software\\altium\\build_25\\designexplorer\\recent documents"): FakeKey(
            "recent documents",
            values=[
                ("RecentDocument1", str(existing_prj), 1),
                ("RecentDocument2", str(sch_file), 1),       # should be filtered out
                ("RecentDocument3", str(existing_prj), 1),   # duplicate, should be deduped
                ("RecentDocument4", str(missing_prj), 1),    # missing file, exists=False
                ("RecentDocumentCount", 4, 4),               # non-document value
            ],
        ),
    }
    fake_reg = FakeRegistry(tree)
    recent = registry.recent_projects(reg=fake_reg)

    assert len(recent) == 2
    first, second = recent[0], recent[1]
    assert first["path"] == str(existing_prj)
    assert first["name"] == "board"
    assert first["exists"] is True
    assert first["build"] == "Build_25"

    assert second["path"] == str(missing_prj)
    assert second["name"] == "missing"
    assert second["exists"] is False
    assert second["build"] == "Build_25"


def test_error_registry_returns_empty_lists(monkeypatch):
    err_reg = ErrorRegistry()
    monkeypatch.setattr(registry, "running_installs", lambda: [])
    assert registry.registry_installs(reg=err_reg) == []
    assert registry.find_installs(reg=err_reg, program_files_base=None) == []
    assert registry.recent_projects(reg=err_reg) == []


def test_reg_none_without_winreg(monkeypatch):
    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "winreg":
            raise ImportError("No module named 'winreg'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.setitem(sys.modules, "winreg", None)
    monkeypatch.setattr(registry, "running_installs", lambda: [])

    assert registry.registry_installs(reg=None) == []
    assert registry.find_installs(reg=None, program_files_base=None) == []
    assert registry.recent_projects(reg=None) == []
