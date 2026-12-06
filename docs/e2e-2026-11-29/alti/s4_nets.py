
import json,sys,collections
sys.path.insert(0,'scripts')
from altium.schdoc import read_schdoc,pin_tip
AD=r'C:/Users/Public/Documents/Altium/Final-E2E-4L-R2'
P='projects/Final-E2E-4L-R2/'
sheets={'Main':'Main.SchDoc','02':'02 Sensors and storage.SchDoc','03':'03 Clocks, debug and UI.SchDoc'}
def onseg(p,a,b):
    if a[0]==b[0]: return abs(p[0]-a[0])<0.05 and min(a[1],b[1])-0.05<=p[1]<=max(a[1],b[1])+0.05
    if a[1]==b[1]: return abs(p[1]-a[1])<0.05 and min(a[0],b[0])-0.05<=p[0]<=max(a[0],b[0])+0.05
    return False
par={}
def f(x):
    while par.setdefault(x,x)!=x:
        par[x]=par[par[x]]; x=par[x]
    return x
def u(a,b): par[f(a)]=f(b)
pins={};names=collections.defaultdict(set);want={};wantparts={};info={}
for sid,fn in sheets.items():
    d=read_schdoc(AD+'/'+fn)
    j=json.load(open(P+'netlist/'+sid+'.json',encoding='utf8'))
    print(sid,'parts',len(d['components']),'netlist',len(j['parts']),'wires',len(d['wires']),'labels',len(d['net_labels']),'power',len(d['power_ports']),'ports',len(d['ports']),'junc',len(d['junctions']),'noerc',len(d['no_erc']),'style',d['sheet_style'])
    segs=[]
    for wi,w in enumerate(d['wires']):
        pts=[tuple(p) for p in w['points']]
        for a,b in zip(pts,pts[1:]):
            segs.append((a,b,(sid,'w',wi)))
        f((sid,'w',wi))
    pts=[]
    for c in d['components']:
        info[c['ref']]=(sid,c['lib_ref'],c['comment'],c['footprint'])
        for p in c['pins']:
            k=(sid,'pin',c['ref'],p['number']); t=pin_tip(p); pts.append((t,k)); pins[k]=t; f(k)
    # wire ends and junctions connect to wires they touch
    for a,b,k in segs: pass
    for wi,w in enumerate(d['wires']):
        for e in (tuple(w['points'][0]),tuple(w['points'][-1])):
            for a,b,k in segs:
                if onseg(e,a,b): u((sid,'w',wi),k)
    for q in d['junctions']:
        hit=[k for a,b,k in segs if onseg((q['x'],q['y']),a,b)]
        for k in hit[1:]: u(hit[0],k)
    for i,(t,k) in enumerate(pts):
        for a,b,wk in segs:
            if onseg(t,a,b): u(k,wk)
        for t2,k2 in pts[i+1:]:
            if abs(t[0]-t2[0])<0.05 and abs(t[1]-t2[1])<0.05: u(k,k2)
    for kind in ('net_labels','power_ports','ports'):
        for i,l in enumerate(d[kind]):
            k=(sid,kind,i); pt=(l['x'],l['y']); hit=False
            for a,b,wk in segs:
                if onseg(pt,a,b): u(k,wk); hit=True
            for t,pk in pts:
                if abs(t[0]-pt[0])<0.05 and abs(t[1]-pt[1])<0.05: u(k,pk); hit=True
            if not hit: print('  DANGLING',kind,l['name'],pt)
            names[l['name']].add(k); f(k)
    for pt in j['parts']:
        wantparts[pt['ref']]=sid
        for p in pt['pins']: want[(pt['ref'],p['num'])]=p['net']
for n,ks in names.items():
    ks=list(ks)
    for k in ks[1:]: u(ks[0],k)
gname={}
for n,ks in names.items():
    for k in ks: gname.setdefault(f(k),set()).add(n)
print('SHORTS',[v for v in gname.values() if len(v)>1])
print('parts missing',set(wantparts)-set(info),'extra',set(info)-set(wantparts),'wrong sheet',[r for r in wantparts if r in info and info[r][0]!=wantparts[r]])
drawn={}
for k in pins: drawn[(k[2],k[3])]=f(k)
print('pins drawn',len(drawn),'netlist pins',len(want))
print('missing pins',[k for k in want if k not in drawn][:30]); print('extra pins',[k for k in drawn if k not in want][:30])
bad=[]
members=collections.defaultdict(list)
for k,r in drawn.items(): members[r].append(k)
for k,n in want.items():
    if k not in drawn: continue
    r=drawn[k]; g=gname.get(r,set())
    if n in ('NC','',None):
        if len(members[r])>1 or g: bad.append((k,'NC but connected',g,members[r][:4]))
    elif n not in g: bad.append((k,n,g,members[r][:4]))
print('MISMATCH',len(bad),bad[:20])
# per net partition
wn=collections.defaultdict(set)
for k,n in want.items():
    if n not in ('NC','',None): wn[n].add(k)
print('nets',len(wn),'single-pin nets',{n:sorted(v) for n,v in wn.items() if len(v)<2})
cross={n:sorted({wantparts[k[0]] for k in v}) for n,v in wn.items()}
print('cross-sheet',{n:s for n,s in cross.items() if len(s)>1})
snap=json.load(open(P+'mcp-netlist-snapshots/Final-E2E-4L-R2_cacf70a37dc5__last.json'))['pins']
sm=[(f'{a}-{b}',n,snap.get(f'{a}-{b}')) for (a,b),n in want.items() if (snap.get(f'{a}-{b}') or '')!=('' if n=='NC' else n)]
print('snapshot diffs',len(sm),sm[:25])
bom={}
for l in json.load(open(P+'bom.json',encoding='utf8')):
    for r in l['refs']: bom[r]=(l.get('value'),l.get('mpn'),l.get('package'))
print('bom not drawn',set(bom)-set(info),'drawn not bom',set(info)-set(bom))
for r in sorted(info): print(r,info[r],bom.get(r))
