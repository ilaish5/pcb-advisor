"""Windows Altium Designer discovery (3-tier) and recent projects.

3-tier discovery order:
  1. Registry HKLM\\SOFTWARE\\Altium\\Builds\\* (64-bit view via KEY_WOW64_64KEY,
     skipping builds where Installed == 'false'), newest Version first.
  2. Running X2.EXE processes (Toolhelp32 snapshot via private kernel32 WinDLL).
  3. Program Files fallback (C:\\Program Files\\Altium\\AD*, highest AD number first).

Ported in part from altium-mcp (MIT): server/altium_install.py and
server/win_processes.py (commit c0f86da).
"""
import ctypes
from ctypes import wintypes
import os
import pathlib
import re

__all__ = [
    "PROGRAM_FILES_ALTIUM",
    "find_altium_exe",
    "find_installs",
    "recent_projects",
    "registry_installs",
    "running_installs",
    "scanned_installs",
]

BUILDS_KEY = r"SOFTWARE\Altium\Builds"
PROGRAM_FILES_ALTIUM = r"C:\Program Files\Altium"

# Win32 Toolhelp32 constants (ported from altium-mcp server/win_processes.py, c0f86da)
_TH32CS_SNAPPROCESS = 0x00000002
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


_kernel32 = None


def _k32():
    """Private kernel32 WinDLL so argtypes never affect other callers in-process."""
    global _kernel32
    if _kernel32 is None:
        if not hasattr(ctypes, "WinDLL"):
            return None
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        k.Process32FirstW.restype = wintypes.BOOL
        k.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
        k.Process32NextW.restype = wintypes.BOOL
        k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.QueryFullProcessImageNameW.restype = wintypes.BOOL
        k.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.DWORD,
            wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD),
        ]
        k.CloseHandle.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        _kernel32 = k
    return _kernel32


def _pids_by_name(exe_name: str) -> list[int]:
    """PIDs of running processes matching exe_name (case-insensitive).

    Raises OSError if the process snapshot cannot be read (non-Windows returns []).
    """
    k = _k32()
    if k is None:
        return []
    snapshot = k.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == _INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        wanted = exe_name.lower()
        pids = []
        more = k.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.szExeFile.lower() == wanted:
                pids.append(int(entry.th32ProcessID))
            more = k.Process32NextW(snapshot, ctypes.byref(entry))
        return pids
    finally:
        k.CloseHandle(snapshot)


def _process_image_path(pid: int) -> str:
    """Full executable path of pid, or '' if it cannot be queried."""
    k = _k32()
    if k is None:
        return ""
    handle = k.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buf))
        if k.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
            return buf.value
        return ""
    finally:
        k.CloseHandle(handle)


def _version_key(v: str) -> tuple[int, ...]:
    """'26.11.1.5' -> (26, 11, 1, 5), for sorting builds newest first."""
    return tuple(int(n) for n in re.findall(r"\d+", str(v or "")))


def _is_uninstalled(val) -> bool:
    """True when a registry Installed value explicitly marks the build uninstalled."""
    if val is None:
        return False
    if isinstance(val, bool):
        return not val
    if isinstance(val, int):
        return val == 0
    return str(val).strip().lower() in ("false", "0")


def _open_key(reg, root, path):
    access = getattr(reg, "KEY_READ", 0) | getattr(reg, "KEY_WOW64_64KEY", 0)
    try:
        return reg.OpenKey(root, path, 0, access)
    except (TypeError, AttributeError):
        return reg.OpenKey(root, path)


class _KeyContext:
    def __init__(self, reg, handle):
        self.reg = reg
        self.handle = handle

    def __enter__(self):
        if hasattr(self.handle, "__enter__"):
            return self.handle.__enter__()
        return self.handle

    def __exit__(self, exc_type, exc_val, exc_tb):
        if hasattr(self.handle, "__exit__"):
            return self.handle.__exit__(exc_type, exc_val, exc_tb)
        if hasattr(self.reg, "CloseKey"):
            try:
                self.reg.CloseKey(self.handle)
            except Exception:
                pass
        elif hasattr(self.handle, "Close"):
            try:
                self.handle.Close()
            except Exception:
                pass


def _enum_keys(reg, key_handle):
    subkeys = []
    i = 0
    while True:
        try:
            subkeys.append(reg.EnumKey(key_handle, i))
            i += 1
        except OSError:
            break
    return subkeys


def _enum_values(reg, key_handle):
    values = []
    i = 0
    while True:
        try:
            values.append(reg.EnumValue(key_handle, i))
            i += 1
        except OSError:
            break
    return values


def _query_value(reg, key_handle, name):
    try:
        val, _ = reg.QueryValueEx(key_handle, name)
        return val
    except (OSError, AttributeError):
        for vname, vval, *_ in _enum_values(reg, key_handle):
            if vname.lower() == name.lower():
                return vval
        return None


def registry_installs(reg=None) -> list[dict]:
    """Tier 1: installed Altium Designer builds from HKLM\\SOFTWARE\\Altium\\Builds\\*
    (64-bit registry view via KEY_WOW64_64KEY, skipping Installed == 'false' and
    pathless entries), sorted newest version first."""
    if reg is None:
        try:
            import winreg
            reg = winreg
        except ImportError:
            return []

    root = getattr(reg, "HKEY_LOCAL_MACHINE", None)
    if root is None:
        return []

    try:
        k = _open_key(reg, root, BUILDS_KEY)
    except OSError:
        return []

    with _KeyContext(reg, k) as builds_k:
        build_names = _enum_keys(reg, builds_k)

    installs = []
    for b_name in build_names:
        try:
            sub_k = _open_key(reg, root, rf"{BUILDS_KEY}\{b_name}")
        except OSError:
            continue
        with _KeyContext(reg, sub_k) as bk:
            path_val = _query_value(reg, bk, "ProgramsInstallPath") or ""
            version_val = _query_value(reg, bk, "Version") or ""
            installed_val = _query_value(reg, bk, "Installed")

        if _is_uninstalled(installed_val):
            continue

        p_str = str(path_val).strip()
        if not p_str:
            continue

        exe_path = ""
        try:
            candidate = pathlib.Path(p_str) / "X2.EXE"
            if candidate.is_file():
                exe_path = str(candidate)
        except OSError:
            exe_path = ""

        installs.append({
            "build": b_name,
            "version": str(version_val),
            "path": p_str,
            "exe": exe_path,
            "source": "registry",
        })

    installs.sort(key=lambda x: _version_key(x["version"]), reverse=True)
    return installs


def running_installs() -> list[str]:
    """Tier 2: X2.EXE paths of currently running Altium Designer instances."""
    paths = [_process_image_path(pid) for pid in _pids_by_name("X2.EXE")]
    return [p for p in paths if p]


def scanned_installs(base: str | os.PathLike = PROGRAM_FILES_ALTIUM) -> list[str]:
    """Tier 3: candidate X2.EXE paths under base\\AD<n>, highest <n> first."""
    base_path = pathlib.Path(base)
    if not base_path.is_dir():
        return []

    def ad_number(folder: pathlib.Path) -> int:
        match = re.search(r"AD(\d+)", folder.name, re.IGNORECASE)
        return int(match.group(1)) if match else 0

    try:
        folders = sorted(
            (p for p in base_path.iterdir() if p.is_dir() and p.name.upper().startswith("AD")),
            key=ad_number,
            reverse=True,
        )
    except OSError:
        return []
    return [str(folder / "X2.EXE") for folder in folders]


def find_installs(
    reg=None,
    *,
    include_running: bool = True,
    program_files_base: str | os.PathLike | None = PROGRAM_FILES_ALTIUM,
) -> list[dict]:
    """Find installed Altium Designer builds across 3 tiers:
    1. Registry HKLM\\SOFTWARE\\Altium\\Builds\\* (KEY_WOW64_64KEY, Installed filter).
    2. Running X2.EXE processes.
    3. Program Files fallback (C:\\Program Files\\Altium\\AD*, highest AD number first).

    Working installs (existing X2.EXE) come before registry entries whose X2.EXE is missing,
    in tier order (registry newest-first, then running, then Program Files).
    """
    reg_list = registry_installs(reg=reg)
    working = [inst for inst in reg_list if inst.get("exe")]
    missing_exe = [inst for inst in reg_list if not inst.get("exe")]

    seen_exes = {
        os.path.normcase(os.path.normpath(inst["exe"]))
        for inst in working
    }
    seen_dirs = {
        os.path.normcase(os.path.normpath(inst["path"]))
        for inst in working
        if inst.get("path")
    }

    def _add_exe(exe_str: str, source: str) -> None:
        if not exe_str:
            return
        try:
            p = pathlib.Path(exe_str)
            if not p.is_file():
                return
        except OSError:
            return
        norm_exe = os.path.normcase(os.path.normpath(str(p)))
        norm_dir = os.path.normcase(os.path.normpath(str(p.parent)))
        if norm_exe in seen_exes or norm_dir in seen_dirs:
            return
        seen_exes.add(norm_exe)
        seen_dirs.add(norm_dir)
        working.append({
            "build": p.parent.name,
            "version": "",
            "path": str(p.parent),
            "exe": str(p),
            "source": source,
        })

    if include_running:
        try:
            for exe_str in running_installs():
                _add_exe(exe_str, "running")
        except OSError:
            pass

    if program_files_base is not None:
        try:
            for exe_str in scanned_installs(program_files_base):
                _add_exe(exe_str, "program_files")
        except OSError:
            pass

    return working + missing_exe


def find_altium_exe(
    reg=None,
    *,
    include_running: bool = True,
    program_files_base: str | os.PathLike | None = PROGRAM_FILES_ALTIUM,
) -> str:
    """Return X2.EXE of the newest Altium found across all 3 tiers, or '' if none."""
    for inst in find_installs(
        reg=reg,
        include_running=include_running,
        program_files_base=program_files_base,
    ):
        if inst.get("exe"):
            return inst["exe"]
    return ""


def recent_projects(reg=None, limit: int = 20) -> list[dict]:
    """Find recent .PrjPcb projects across all builds in HKCU\\Software\\Altium."""
    if reg is None:
        try:
            import winreg
            reg = winreg
        except ImportError:
            return []

    root = getattr(reg, "HKEY_CURRENT_USER", None)
    if root is None:
        return []

    try:
        k = _open_key(reg, root, r"Software\Altium")
    except OSError:
        return []

    with _KeyContext(reg, k) as altium_k:
        subkeys = _enum_keys(reg, altium_k)

    ordered_builds = []
    try:
        for inst in registry_installs(reg):
            b = inst.get("build")
            if b and b in subkeys and b not in ordered_builds:
                ordered_builds.append(b)
    except Exception:
        pass
    for b in subkeys:
        if b not in ordered_builds:
            ordered_builds.append(b)

    seen = set()
    results = []

    for build in ordered_builds:
        rec_path = rf"Software\Altium\{build}\DesignExplorer\Recent Documents"
        try:
            rec_k = _open_key(reg, root, rec_path)
        except OSError:
            continue
        with _KeyContext(reg, rec_k) as rk:
            vals = _enum_values(reg, rk)

        doc_pairs = []
        for item in vals:
            if not item or len(item) < 2:
                continue
            vname, vval = item[0], item[1]
            m = re.match(r"^RecentDocument(\d+)$", str(vname), re.IGNORECASE)
            if m and isinstance(vval, str):
                doc_pairs.append((int(m.group(1)), vval))

        doc_pairs.sort(key=lambda x: x[0])

        for _, raw in doc_pairs:
            raw_stripped = raw.strip()
            if not raw_stripped.lower().endswith(".prjpcb"):
                continue
            norm = os.path.normcase(os.path.normpath(raw_stripped))
            if norm in seen:
                continue
            seen.add(norm)

            p = pathlib.Path(raw_stripped)
            try:
                exists = p.is_file()
            except OSError:
                exists = False

            results.append({
                "path": str(p),
                "name": p.stem,
                "exists": bool(exists),
                "build": build,
            })
            if len(results) >= limit:
                return results

    return results[:limit]
