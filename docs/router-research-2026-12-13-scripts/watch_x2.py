import ctypes, ctypes.wintypes as W, time, sys
k=ctypes.windll.kernel32; u=ctypes.windll.user32
pid=12272
h=k.OpenProcess(0x1000,False,pid)
def cpu():
    a=W.FILETIME();b=W.FILETIME();c=W.FILETIME();d=W.FILETIME()
    k.GetProcessTimes(h,ctypes.byref(a),ctypes.byref(b),ctypes.byref(c),ctypes.byref(d))
    return ((c.dwHighDateTime<<32|c.dwLowDateTime)+(d.dwHighDateTime<<32|d.dwLowDateTime))/1e7
def dialogs():
    out=[]
    @ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
    def cb(w,l):
        p=W.DWORD(); u.GetWindowThreadProcessId(w,ctypes.byref(p))
        if p.value==pid and u.IsWindowVisible(w):
            n=u.GetWindowTextLengthW(w); b=ctypes.create_unicode_buffer(n+1); u.GetWindowTextW(w,b,n+1)
            kk=ctypes.create_unicode_buffer(128); u.GetClassNameW(w,kk,128)
            if kk.value.startswith('T') and kk.value not in ('TApplication',): out.append(f"{kk.value}:{b.value}")
        return True
    u.EnumWindows(cb,0); return sorted(set(out))
t0=time.time(); last=cpu(); idle=0; seen=set(dialogs())
print("start", seen, flush=True)
while True:
    time.sleep(10); c=cpu(); d=c-last; last=c
    ds=set(dialogs())
    if ds-seen: print(f"{int(time.time()-t0)}s new windows {sorted(ds-seen)}", flush=True)
    seen=ds
    idle = idle+1 if d<0.5 else 0
    if int(time.time()-t0)%120<10: print(f"{int(time.time()-t0)}s cpu+{d:.1f}", flush=True)
    if idle>=3: print(f"{int(time.time()-t0)}s IDLE, done?", flush=True); break
