
import sys,json,glob,math
sys.path.insert(0,'scripts')
from partlib_land import read_body, step_points
P='C:/Users/Public/Documents/Altium/Final-E2E-4L-R2/Library/3D/'
rot={}
for l in open('projects/Final-E2E-4L-R2/library/build/altium/attach3d.txt',encoding='cp1252'):
    f=l.strip().split('|')
    if f[0]=='FP': rot[f[1]]=(f[3:], f[2])
for n,(v,p) in rot.items():
    m={'rx':v[0],'ry':v[1],'rz':v[2]}
    pts,why=step_points(open(p,encoding='latin-1').read())
    if not pts: print(n,why); continue
    from partlib_land import body_box
    b=body_box(pts,m)
    zs=[q[2] for q in pts]
    print(n,'attach',v,'box',[round(x,2) for x in b],'size',round(b[2]-b[0],2),round(b[3]-b[1],2),'z',round(min(zs),2),round(max(zs),2))
