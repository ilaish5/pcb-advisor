
import sys,json
sys.path.insert(0,'scripts')
from altium.schdoc import read_schdoc
AD=r'C:/Users/Public/Documents/Altium/Final-E2E-4L-R2/'
for sid,fn in [('Main','Main.SchDoc'),('02','02 Sensors and storage.SchDoc'),('03','03 Clocks, debug and UI.SchDoc')]:
    d=read_schdoc(AD+fn); j=json.load(open('projects/Final-E2E-4L-R2/netlist/'+sid+'.json',encoding='utf8'))
    jp={p['ref']:p for p in j['parts']}
    for c in d['components']:
        r=c['ref']
        if r[0] in 'UJDYS' and r!='U1':
            nm={p['num']:p for p in jp[r]['pins']}
            print(r,jp[r].get('pins_source'),'; '.join(f"{p['number']}:{p['name']}"+('' if nm[p['number']].get('name') in (None,p['name']) else '(netlist '+nm[p['number']]['name']+')')+'='+nm[p['number']]['net'] for p in sorted(c['pins'],key=lambda x:(len(x['number']),x['number']))))
    print(sid,'notes',j['notes'])
b=json.load(open('projects/Final-E2E-4L-R2/bom.json',encoding='utf8'))
for l in b:
    if l['key'][0] in 'UJD': print(l['key'],l.get('pins_status'),l.get('pins_basis'),(l.get('pin_decision') or ''),(l.get('library_entry') or {}).get('accepted'))
