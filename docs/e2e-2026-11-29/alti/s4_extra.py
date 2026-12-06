
import sys,json,collections,re,configparser
sys.path.insert(0,'scripts')
from altium.schdoc import read_schdoc,pin_tip
AD=r'C:/Users/Public/Documents/Altium/Final-E2E-4L-R2/'
el=collections.Counter();lone=collections.Counter()
for fn in ['Main.SchDoc','02 Sensors and storage.SchDoc','03 Clocks, debug and UI.SchDoc']:
    d=read_schdoc(AD+fn)
    for c in d['components']:
        for p in c['pins']: el[p['electrical']]+=1
        if c['ref'] in('Y2',): print('Y2 graphics',c['graphics'])
        if c['ref'] in('U1',): print('U1 el',collections.Counter(p['electrical'] for p in c['pins']),[p['electrical'] for p in c['pins'] if p['number']=='44'])
    # wires joining pins of two different parts
    tips=[(pin_tip(p),c['ref']) for c in d['components'] for p in c['pins']]
    n=0
    for w in d['wires']:
        ends={r for t,r in tips for e in w['points'] if abs(t[0]-e[0])<.05 and abs(t[1]-e[1])<.05}
        n+=len(ends)>1
    print(fn,'single wires touching two parts',n,'frames',d['text_frames'][:1])
print('electrical',el)
t=open(AD+'Final-E2E-4L-R2.PrjPcb',encoding='cp1252').read()
for sec in re.split(r'\n(?=\[)',t):
    h=sec.split('\n')[0]
    if 'Level' in h or 'ERC' in h or 'Connection' in h:
        print(h,len(sec.split('\n')), [l for l in sec.split('\n') if re.search(r'Duplicate|SinglePin|OneePin|OnePin|FloatingNetLabel|Floating',l,re.I)][:12])
