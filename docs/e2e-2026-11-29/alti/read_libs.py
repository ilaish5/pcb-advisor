
import sys,json
sys.path.insert(0,'scripts'); sys.path.insert(0,'scripts/altium')
try:
    from altium.lib import read_schlib, read_pcblib
except Exception:
    from lib import read_schlib, read_pcblib
b='C:/Users/Public/Documents/Altium/Final-E2E-4L-R2/Library/Final-E2E-4L-R2-Lib.'
out={'sch':read_schlib(b+'SchLib'),'pcb':read_pcblib(b+'PcbLib')}
print(json.dumps(out,default=str,indent=1))
