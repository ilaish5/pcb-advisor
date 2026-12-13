import ctypes, ctypes.wintypes as W, time
u=ctypes.windll.user32; pid=12272
def find():
    res=[]
    @ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
    def cb(w,l):
        p=W.DWORD(); u.GetWindowThreadProcessId(w,ctypes.byref(p))
        k=ctypes.create_unicode_buffer(64); u.GetClassNameW(w,k,64)
        if p.value==pid and k.value=='TSitusSetup' and u.IsWindowVisible(w): res.append(w)
        return True
    u.EnumWindows(cb,0); return res[0] if res else None
def child(h,text):
    res=[]
    @ctypes.WINFUNCTYPE(W.BOOL,W.HWND,W.LPARAM)
    def cb(c,l):
        n=u.GetWindowTextLengthW(c); b=ctypes.create_unicode_buffer(n+1); u.GetWindowTextW(c,b,n+1)
        if b.value==text: res.append(c)
        return True
    u.EnumChildWindows(h,cb,0); return res[0] if res else None
t0=time.time()
while time.time()-t0<120:
    h=find()
    if h:
        b=child(h,'Route All')
        time.sleep(1)
        u.PostMessageW(b,0x0201,1,(5<<16)|5); u.PostMessageW(b,0x0202,0,(5<<16)|5)
        print(time.strftime('%H:%M:%S'),'pressed Route All',flush=True)
        time.sleep(3); print('dialog gone', not u.IsWindowVisible(h), flush=True); break
    time.sleep(0.5)
else: print('no dialog in 120 s')
