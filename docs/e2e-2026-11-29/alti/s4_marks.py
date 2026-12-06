
import sys,json,collections
sys.path.insert(0,'scripts')
from altium.schdoc import read_schdoc,pin_tip
from altium import read_any
AD=r'C:/Users/Public/Documents/Altium/Final-E2E-4L-R2/'
for sid,fn in [('Main','Main.SchDoc'),('02','02 Sensors and storage.SchDoc'),('03','03 Clocks, debug and UI.SchDoc')]:
    d=read_schdoc(AD+fn)
    nc={(p['num'],q['ref']) for q in json.load(open('projects/Final-E2E-4L-R2/netlist/'+sid+'.json',encoding='utf8'))['parts'] for p in q['pins'] if p['net'] in('NC','')}
    tips={(round(pin_tip(p)[0]),round(pin_tip(p)[1])):(p['number'],c['ref']) for c in d['components'] for p in c['pins']}
    m={tips.get((round(e['x']),round(e['y']))) for e in d['no_erc']}
    print(sid,'NC',len(nc),'crosses',len(d['no_erc']),'nc without cross',nc-m,'cross not on nc',m-nc)
    print(' frames',d['text_frames'])
    print(' power',collections.Counter((p['name'],p['style']) for p in d['power_ports']))
    for c in d['components']:
        if c['ref'] in ('Y1','Y2','D1','C1','U1','U3'):
            print(' ',c['ref'],{k:v for k,v in c['params'].items()}, [(p['number'],p['name'],p['electrical']) for p in c['pins']][:8], 'comment hidden',(c['comment_text'] or {}).get('hidden'))
print(read_any(AD+'Final-E2E-4L-R2.PrjPcb'))
