"""The running Windows processes and Altium's resources, read in-process (no tasklist).

Ported from altium-mcp (MIT), commit c0f86da: server/win_processes.py (the Toolhelp snapshot, on a private WinDLL so no other
caller's argtypes change) and server/main.py altium_resources / altium_limit_problem (the USER handle and memory limits).
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

TH32CS_SNAPPROCESS = 0x00000002
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
USER_OBJECT_RESERVE = 1000      # warn while there is still room to save
MEMORY_SHARE_LIMIT = 0.5        # of physical RAM


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD), ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD), ("pcPriClassBase", wintypes.LONG), ("dwFlags", wintypes.DWORD),
                ("szExeFile", wintypes.WCHAR * 260)]


class _Memory(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
        (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
                                       "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                                       "PrivateUsage")]


class _Status(ctypes.Structure):
    _fields_ = [("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD)] + [
        (n, ctypes.c_ulonglong) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile", "ullTotalVirtual",
                                          "ullAvailVirtual", "ullAvailExtendedVirtual")]


_dll = None


def _k32():
    global _dll
    if _dll is None:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        k.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
        for f in (k.Process32FirstW, k.Process32NextW):
            f.restype = wintypes.BOOL
            f.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.CloseHandle.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.GlobalMemoryStatusEx.restype = wintypes.BOOL
        k.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_Status)]
        k.K32GetProcessMemoryInfo.restype = wintypes.BOOL
        k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Memory), wintypes.DWORD]
        _dll = k
    return _dll


def pids_by_name(exe_name: str) -> set[int]:
    """IDs of the running processes whose executable is exe_name (any case). OSError (or AttributeError off Windows) when the
    process list cannot be read, so "not running" and "unknown" stay apart."""
    k = _k32()
    snapshot = k.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if not snapshot or snapshot == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        wanted, pids = exe_name.lower(), set()
        more = k.Process32FirstW(snapshot, ctypes.byref(entry))
        if not more:
            raise ctypes.WinError(ctypes.get_last_error())
        while more:
            if entry.szExeFile.lower() == wanted:
                pids.add(int(entry.th32ProcessID))
            more = k.Process32NextW(snapshot, ctypes.byref(entry))
        return pids
    finally:
        k.CloseHandle(snapshot)


def _user_quota() -> int:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Windows") as key:
            return int(winreg.QueryValueEx(key, "USERProcessHandleQuota")[0])
    except (OSError, ImportError, ValueError):
        return 10000


def resources(pid: int) -> dict | None:
    """{"user_objects", "quota", "private_mb", "ram_mb"} of one process; None when it cannot be read."""
    try:
        k = _k32()
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.GetGuiResources.restype = wintypes.DWORD
        user32.GetGuiResources.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        handle = k.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return None
        try:
            mem, status = _Memory(), _Status()
            mem.cb, status.dwLength = ctypes.sizeof(_Memory), ctypes.sizeof(_Status)
            if not k.K32GetProcessMemoryInfo(handle, ctypes.byref(mem), mem.cb) or not k.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return {"user_objects": int(user32.GetGuiResources(handle, 1)), "quota": _user_quota(),          # 1 = GR_USEROBJECTS
                    "private_mb": mem.PrivateUsage / 2 ** 20, "ram_mb": status.ullTotalPhys / 2 ** 20}
        finally:
            k.CloseHandle(handle)
    except Exception:       # noqa: BLE001 - not known
        return None


def limit_warning(r: dict | None) -> str:
    """What to tell the student when Altium is close to a limit at which it fails and crashes (unsaved work is lost); "" otherwise,
    and "" when nothing was read."""
    if not r:
        return ""
    if r["user_objects"] > r["quota"] - USER_OBJECT_RESERVE:
        return (f"**Altium is close to its window-handle limit** ({r['user_objects']} of {r['quota']}) - it can crash soon. Save your "
                "work in Altium and restart it.")
    if r["private_mb"] > MEMORY_SHARE_LIMIT * r["ram_mb"]:
        return (f"**Altium is using {r['private_mb'] / 1024:.1f} GB of memory** (the computer has {r['ram_mb'] / 1024:.0f} GB) - it can "
                "run out. Save your work in Altium and restart it.")
    return ""
