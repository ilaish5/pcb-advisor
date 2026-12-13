import ctypes, ctypes.wintypes as W, sys
u=ctypes.windll.user32
h=int(sys.argv[1])
out=[]
@ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
def cb(c,l):
    n=u.GetWindowTextLengthW(c); b=ctypes.create_unicode_buffer(n+1); u.GetWindowTextW(c,b,n+1)
    k=ctypes.create_unicode_buffer(128); u.GetClassNameW(c,k,128)
    if b.value: out.append((c,k.value,b.value, bool(u.IsWindowVisible(c)), bool(u.IsWindowEnabled(c))))
    return True
u.EnumChildWindows(h,cb,0)
for o in out: print(o)
