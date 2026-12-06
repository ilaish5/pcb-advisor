
import sys
sys.path.insert(0,'scripts')
from partlib_land import step_points
P='C:/Users/Public/Documents/Altium/Final-E2E-4L-R2/Library/3D/'
for n,zl in (('USB-C_SMD-TYPE-C-31-M-12_1',-0.2),('TF-SMD_TF-015',-0.1),('HDR-SMD_10P-P1.27-V-M-R2-C5-S1.27-LS5.5',-0.1)):
    pts,_=step_points(open(P+n+'.step',encoding='latin-1').read())
    low=[p for p in pts if p[2]<zl]
    cl=[]
    for x,y,z in low:
        for c in cl:
            if x>c[0]-0.5 and x<c[2]+0.5 and y>c[1]-0.5 and y<c[3]+0.5:
                c[0]=min(c[0],x);c[1]=min(c[1],y);c[2]=max(c[2],x);c[3]=max(c[3],y);c[4]=min(c[4],z);break
        else: cl.append([x,y,x,y,z])
    print(n,'below board (UNROTATED step coords): centre x,y, w,h, zmin')
    for c in sorted(cl): print('   ',round((c[0]+c[2])/2,2),round((c[1]+c[3])/2,2),round(c[2]-c[0],2),round(c[3]-c[1],2),round(c[4],2))
    for z0,z1 in ((-0.01,0.3),(0.3,5)):
        s=[p for p in pts if z0<p[2]<=z1]
        if s: print('  z',z0,z1,'x',round(min(p[0] for p in s),2),round(max(p[0] for p in s),2),'y',round(min(p[1] for p in s),2),round(max(p[1] for p in s),2))
