
import sys,struct,olefile
sys.path.insert(0,'scripts'); sys.path.insert(0,'scripts/altium')
from altium.lib import _blocks
o=olefile.OleFileIO('C:/Users/Public/Documents/Altium/Final-E2E-4L-R2/Library/Final-E2E-4L-R2-Lib.PcbLib')
for st in ('USB-C_SMD-TYPE-C-31-M-12_1','TF-SMD_TF-015'):
    d=o.openstream([st[:31],'Data']).read()
    i=4+struct.unpack('<I',d[:4])[0]
    while i<len(d):
        k=d[i]; i+=1
        if k==2:
            (name,_,_,_,geo,ss),i=_blocks(d,i,6)
            h=struct.unpack('<i',geo[45:49])[0]/10000*0.0254
            if h:
                extra=(ss[262],round(struct.unpack('<i',ss[263:267])[0]/10000*.0254,3),struct.unpack('<d',ss[267:275])[0]) if len(ss)>=275 else ('no size/shape block',len(ss))
                print(st,name[1:].decode(),'hole',round(h,3),'plated',bool(geo[60]),'shapes',list(geo[49:52]),'(holetype,slotlen,rot)',extra)
        elif k in (1,3,4,6,11,12): _,i=_blocks(d,i,1)
        elif k==5: _,i=_blocks(d,i,2)
        else: break
