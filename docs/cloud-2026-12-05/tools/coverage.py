"""Completeness check: every line of visible text in states/*.txt must match a row of texts.tsv.
A line is covered when an inventory template (variable parts {x} as wildcards) matches the whole line,
or the line is part of an inventory text, or the inventory text covers most of the line.
Prints uncovered lines, most frequent first. Data lines (part names, numbers, file names) will show up too;
judge by eye."""
import csv, re, sys, collections, pathlib
here = pathlib.Path(__file__).resolve().parent.parent
rows = list(csv.reader(open(here/'texts.tsv', encoding='utf-8'), delimiter='\t'))[1:]
texts = [r[4] for r in rows if len(r) > 4]
def norm(s): return re.sub(r'\s+', ' ', s.replace('…', '...').replace('’', "'")).strip()
tmpl = []
for t in texts:
    t = norm(t)
    lit = re.sub(r'\{[^{}]*\}', '', t)
    if len(lit.strip()) < 3: continue
    pat = re.escape(t)
    pat = re.sub(r'\\\{[^{}]*?\\\}', '.*?', pat)
    tmpl.append((t, lit, re.compile('^' + pat + '$', re.S) if '{' in t else None))
plain = '\n'.join(t for t, _, _ in tmpl)
cnt = collections.Counter(); where = {}
for f in sorted((here/'states').glob('*.txt')):
    for line in f.read_text(encoding='utf-8').splitlines():
        l = norm(line)
        if len(l) < 4 or not re.search(r'[A-Za-z֐-׿]{3}', l): continue
        if l in plain: continue
        ok = False
        for t, lit, rx in tmpl:
            if rx is not None and rx.match(l): ok = True; break
            if rx is None and len(t) >= 0.6 * len(l) and t in l: ok = True; break
        if not ok:
            cnt[l] += 1; where.setdefault(l, f.name)
for l, n in cnt.most_common(int(sys.argv[1]) if len(sys.argv) > 1 else 400):
    print(f'{n}\t{where[l]}\t{l[:200]}')
print(f'# uncovered distinct lines: {len(cnt)}', file=sys.stderr)
