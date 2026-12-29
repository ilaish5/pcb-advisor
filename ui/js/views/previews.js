/* PCB Advisor UI - schematic and layout previews: sheet tabs, a pan and zoom canvas, selection, net highlight.
   Picking a part or a net only toggles classes on the drawn picture (applyFocus, highlightNet); the SVG is never rebuilt for
   it, so the zoom and the pan stay. What is selected is shown by the inspector (inspector.js). */

/* A sentence that ends in a period before the next is added (live 21/12: "...or use fewer parts The board ..."); the rule of names_text.sentence */
const endDot = t => { t = String(t || '').trim(); return !t || /[.!?:]$/.test(t) ? t : t + '.'; };
const PV_MIN = 0.3, PV_MAX = 8;
let pvReveal = null;        // {kind: 'sch' | 'pcb', ref?, net?}: bring this into view as soon as its picture is drawn
let pvSchErr = '', pvPcbErr = '', pvSchBusy = '', pcbFetching = null;

/* ---------- zoom and pan ---------- */
const pvClamp = s => Math.max(PV_MIN, Math.min(PV_MAX, s));
// Zoom by `factor` and keep the point (px, py), measured from the canvas centre, where it is on screen.
function zoomAt(wrap, z, factor, px, py) {
  const s1 = pvClamp(z.scale * factor), k = s1 / z.scale;
  z.x = px - k * (px - z.x);
  z.y = py - k * (py - z.y);
  z.scale = s1;
  updateZoomTransform(wrap, z);
}
function applyZoom(a, b, c) {
  let wrap, z, factor;
  if (typeof a === 'string' || (a && a.nodeType)) {
    wrap = typeof a === 'string' ? document.getElementById(a) : a;
    z = b;
    factor = c;
  } else {
    z = a;
    factor = b;
    wrap = typeof c === 'string' ? document.getElementById(c) : c;
  }
  if (!wrap || !z) return;
  zoomAt(wrap, z, factor || 1, 0, 0);
}
function resetZoom(a, b) {
  let wrap, z;
  if (typeof a === 'string' || (a && a.nodeType)) {
    wrap = typeof a === 'string' ? document.getElementById(a) : a;
    z = b;
  } else {
    z = a;
    wrap = typeof b === 'string' ? document.getElementById(b) : b;
  }
  if (!wrap || !z) return;
  z.scale = 1;
  z.x = 0;
  z.y = 0;
  pvFitContent(wrap);
  updateZoomTransform(wrap, z);
}
/* Fit means the DRAWING fills the view, not the page it sits on: the picture's viewBox keeps its margins, so at scale 1 a small sheet
   took a fifth of the width. The viewBox is narrowed to the drawn content (plus a margin); the first one is kept to give back. */
function pvFitContent(wrap) {
  const svg = wrap && wrap.querySelector && wrap.querySelector('svg');
  if (!svg || !svg.viewBox || !svg.viewBox.baseVal || !svg.getBBox) return;
  try {
    if (!svg.dataset.vb0) { const v = svg.viewBox.baseVal; svg.dataset.vb0 = [v.x, v.y, v.width, v.height].join(' '); }
    const [x, y, w, h] = svg.dataset.vb0.split(' ').map(Number), b = svg.getBBox();
    if (!(b.width > 0 && b.height > 0 && w > 0 && h > 0)) return;
    if (b.width * b.height > 0.8 * w * h) { svg.setAttribute('viewBox', svg.dataset.vb0); return; }      // the drawing already fills it
    const m = 0.04 * Math.max(b.width, b.height);
    svg.setAttribute('viewBox', [Math.max(x, b.x - m), Math.max(y, b.y - m), Math.min(w, b.width + 2 * m), Math.min(h, b.height + 2 * m)].join(' '));
  } catch (err) { /* the picture stays as it is */ }
}
function updateZoomTransform(wrap, z) {
  if (!wrap) return;
  const svg = wrap.querySelector('svg');
  if (!svg) return;
  if (z.scale === 1 && z.x === 0 && z.y === 0) svg.style.transform = '';
  else svg.style.transform = `translate(${z.x}px, ${z.y}px) scale(${z.scale})`;
  svg.style.transformOrigin = 'center center';
}
const PV_HIT = 'g.part, g.net-label, g.power-port, g.port, g.pcb-comp, g.plan-group, rect.pad, line.track, path.track, g.via, text[data-net], button, a, input, select';
function initZoomPan(wrapId, zoomState) {
  const wrap = typeof wrapId === 'string' ? document.getElementById(wrapId) : wrapId;
  if (!wrap || wrap.dataset.zoomInited) return;
  wrap.dataset.zoomInited = '1';

  wrap.addEventListener('wheel', e => {
    if (!(e.ctrlKey || e.metaKey)) return;       // U11: the plain wheel scrolls the page; Ctrl+wheel (or pinch) and the buttons zoom
    e.preventDefault();
    const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
    const r = wrap.getBoundingClientRect();
    zoomAt(wrap, zoomState, Math.exp(-dy * (e.ctrlKey ? 0.01 : 0.0015)), e.clientX - r.left - r.width / 2, e.clientY - r.top - r.height / 2);
  }, {passive: false});

  // a press on the empty canvas puts the keyboard here: + and - zoom, 0 fits, the arrows pan
  wrap.addEventListener('mousedown', e => {
    if (e.button === 0 && !(e.target.closest && e.target.closest(PV_HIT))) wrap.focus({preventScroll: true});
  });
  wrap.addEventListener('keydown', e => {
    if (e.target !== wrap || e.ctrlKey || e.metaKey || e.altKey) return;
    const step = {ArrowLeft: [60, 0], ArrowRight: [-60, 0], ArrowUp: [0, 60], ArrowDown: [0, -60]}[e.key];
    if (e.key === '+' || e.key === '=') zoomAt(wrap, zoomState, 1.25, 0, 0);
    else if (e.key === '-' || e.key === '_') zoomAt(wrap, zoomState, 0.8, 0, 0);
    else if (e.key === '0') resetZoom(wrap, zoomState);
    else if (step) { zoomState.x += step[0]; zoomState.y += step[1]; updateZoomTransform(wrap, zoomState); }
    else return;
    e.preventDefault();
  });

  const panHelperFn = (typeof window !== 'undefined' && window.attachPanHelper) || (typeof DiagramEditor !== 'undefined' && DiagramEditor.attachPanHelper);
  if (panHelperFn) {
    panHelperFn(wrap, {
      getPan: () => ({ x: zoomState.x, y: zoomState.y }),
      setPan: (x, y) => {
        zoomState.x = x;
        zoomState.y = y;
        updateZoomTransform(wrap, zoomState);
      },
      canPan: (e) => {
        // the middle and the right button always pan; the left button pans on the empty canvas only
        if (e.button === 2 || e.button === 1) return true;
        if (e.button === 0) {
          const interactive = e.target.closest && e.target.closest('g.part, g.net-label, g.power-port, g.port, g.pcb-comp, g.plan-group, rect.pad, line.track, path.track, g.via, text[data-net], button, a, input, select');
          return !interactive;
        }
        return false;
      },
      onDown: (e) => {
        zoomState.dragging = true;
        zoomState.didDrag = false;
        zoomState.downX = e.clientX;
        zoomState.downY = e.clientY;
        zoomState.startX = e.clientX - zoomState.x;
        zoomState.startY = e.clientY - zoomState.y;
      },
      onDragStart: () => {
        zoomState.didDrag = true;
      },
      onUp: (e, { didDrag }) => {
        zoomState.dragging = false;
        if (didDrag) {
          zoomState.didDrag = true;
        }
      }
    });
  }
}
// Move and zoom so that the elements are in the middle of the canvas, with a short transition.
// The inspector is a drawer over the right edge of the sheet. What it covers of the canvas is not part of the view.
function pvViewport(wrap) {
  const w = wrap.getBoundingClientRect(), d = $('#detail');
  let right = w.right;
  if (d && !d.hidden) { const r = d.getBoundingClientRect(); if (r.width && r.left > w.left + 120 && r.left < w.right) right = r.left; }
  return {left: w.left, top: w.top, width: right - w.left, height: w.height, right, center: {x: w.left + w.width / 2, y: w.top + w.height / 2}};
}
function revealElements(wrap, z, els, wide) {
  const rects = els.map(el => el.getBoundingClientRect()).filter(r => r.width || r.height);
  const svg = wrap && wrap.querySelector('svg');
  if (!rects.length || !svg) return;
  const u = {l: Math.min(...rects.map(r => r.left)), t: Math.min(...rects.map(r => r.top)), r: Math.max(...rects.map(r => r.right)), b: Math.max(...rects.map(r => r.bottom))};
  const v = pvViewport(wrap), s0 = z.scale;
  const fit = Math.min(v.width * 0.6 / Math.max((u.r - u.l) / s0, 1), v.height * 0.6 / Math.max((u.b - u.t) / s0, 1));
  const s1 = pvClamp(Math.min(fit, wide ? 4 : 2.5)), k = s1 / s0;
  const px = (u.l + u.r) / 2 - v.center.x, py = (u.t + u.b) / 2 - v.center.y;
  // the point to bring to the middle of the free area, measured from the middle of the canvas
  const tx = (v.left + v.width / 2) - v.center.x;
  z.x = tx - k * (px - z.x);
  z.y = -k * (py - z.y);
  z.scale = s1;
  svg.style.transition = 'transform .28s ease';
  updateZoomTransform(wrap, z);
  setTimeout(() => { svg.style.transition = ''; }, 320);
}
// After something is picked on the drawing: if the inspector opens over it, slide the drawing aside. The zoom stays.
function pvKeepClear() {
  for (const kind of ['sch', 'pcb']) {
    const wrap = pvVisible(kind), svg = wrap && wrap.querySelector('svg');
    if (!svg) continue;
    const els = [...svg.querySelectorAll('g.part.sel, g.pcb-comp.sel, g.plan-group.sel, .hl-net')];
    const rects = els.map(el => el.getBoundingClientRect()).filter(r => r.width || r.height);
    if (!rects.length) continue;
    const v = pvViewport(wrap), z = kind === 'sch' ? schZoom : pcbZoom;
    const l = Math.min(...rects.map(r => r.left)), r = Math.max(...rects.map(r => r.right));
    const t = Math.min(...rects.map(r => r.top)), b = Math.max(...rects.map(r => r.bottom));
    let dx = 0, dy = 0;
    if (r > v.right - 16) dx = Math.max(-(r - (v.right - 24)), -(l - (v.left + 16)));      // out of the free area, to the right
    if (l < v.left + 8) dx = (v.left + 24) - l;
    const w = wrap.getBoundingClientRect();
    if (t < w.top + 8) dy = (w.top + 24) - t;
    else if (b > w.bottom - 8) dy = -(b - (w.bottom - 24));
    if (!dx && !dy) continue;
    z.x += dx; z.y += dy;
    svg.style.transition = 'transform .22s ease';
    updateZoomTransform(wrap, z);
    setTimeout(() => { svg.style.transition = ''; }, 260);
  }
}

/* ---------- selection and net highlight (class toggles only) ---------- */
function pvSelRefs() {
  const l = sel && lineByKey(sel);
  if (l) return new Set(l.refs || []);
  if (selThing && selThing.kind === 'ref') return new Set([selThing.ref]);
  return null;
}
const pvSvgs = () => ['#schwrap svg', '#pcbwrap svg'].map(s => $(s)).filter(Boolean);
function highlightNet(net) {
  for (const svg of pvSvgs()) {
    svg.querySelectorAll('.hl-net').forEach(el => el.classList.remove('hl-net'));
    svg.classList.toggle('netfocus', !!net);
    if (net) svg.querySelectorAll('[data-net]').forEach(el => { if (el.dataset.net === net) el.classList.add('hl-net'); });
  }
}
function applyFocus() {
  if (typeof inspNormalize === 'function') inspNormalize();
  const refs = pvSelRefs();
  const net = !refs && selNet ? selNet : null;
  const zone = selThing && selThing.kind === 'zone' ? selThing.name : null;
  const sch = $('#schwrap svg') || $('#sch');
  if (sch) {
    sch.classList.toggle('focus', !!refs);
    sch.querySelectorAll('g.part').forEach(g => g.classList.toggle('sel', !!refs && refs.has(g.dataset.ref)));
  }
  const pcb = $('#pcbwrap svg');
  if (pcb) {
    pcb.classList.toggle('focus', !!refs);
    pcb.querySelectorAll('g.pcb-comp').forEach(g => g.classList.toggle('sel', !!refs && refs.has(g.dataset.ref)));
    pcb.querySelectorAll('rect.pad').forEach(p => p.classList.toggle('sel', !!refs && refs.has(p.dataset.ref)));
    pcb.querySelectorAll('g.plan-group').forEach(g => g.classList.toggle('sel', !!zone && g.dataset.group === zone));
  }
  highlightNet(net);
}
// what the inspector's lists call to bring something into view in a preview that is open
function pvVisible(kind) {
  const w = $(kind === 'sch' ? '#schwrap' : '#pcbwrap');
  return w && w.querySelector('svg') ? w : null;
}
function pvRunReveal(kind) {
  const r = pvReveal;
  if (!r || r.kind !== kind) return;
  const wrap = pvVisible(kind);
  if (!wrap) return;                       // not drawn yet: afterSheet / afterPcb ask again
  pvReveal = null;
  const svg = wrap.querySelector('svg');
  const els = r.net ? [...svg.querySelectorAll('.hl-net')]
    : [...svg.querySelectorAll(kind === 'sch' ? 'g.part' : 'g.pcb-comp')].filter(g => g.dataset.ref === r.ref);
  revealElements(wrap, kind === 'sch' ? schZoom : pcbZoom, els, !!r.net);
}
function revealNet(net) {
  for (const kind of ['sch', 'pcb']) if (pvVisible(kind)) { pvReveal = {kind, net}; pvRunReveal(kind); }
}
function revealRef(ref) {
  for (const kind of ['sch', 'pcb']) if (pvVisible(kind)) { pvReveal = {kind, ref}; pvRunReveal(kind); }
}
function pvSetSheet(id) {
  if (!id || id === sheetId) return false;
  sheetId = id;
  svgCache = {key: '', text: ''};
  pvSchErr = '';
  schZoom.scale = 1; schZoom.x = 0; schZoom.y = 0;
  updateZoomTransform($('#schwrap'), schZoom);
  return true;
}
function showOnSchematic(key, sheet, ref) {
  const l = key ? lineByKey(key) : null;
  if (l) { selNet = null; selThing = null; sel = key; }
  const r = ref || (l ? (l.refs || [])[0] : '') || '';
  let sh = sheet || '';
  if (!sh && l) { const w = sheetsOfLine(l).find(x => x.ref === r) || sheetsOfLine(l)[0]; sh = (w && w.sheet) || l.sheet || ''; }
  if (sh && !(S.sheets || []).some(s => s.id === sh)) sh = '';
  pvReveal = {kind: 'sch', ref: r};
  if (!inspViews().includes('sch')) { pvSetSheet(sh); go('workspace', 'sch'); return; }
  if (pvSetSheet(sh)) { renderCenter(true); return; }
  applyFocus(); renderDetail(); pvRunReveal('sch');
}
function showOnLayout(key, ref) {
  const l = key ? lineByKey(key) : null;
  if (l) { selNet = null; selThing = null; sel = key; }
  pvReveal = {kind: 'pcb', ref: ref || (l ? (l.refs || [])[0] : '') || ''};
  if (!inspViews().includes('pcb')) { go('workspace', 'pcb'); return; }
  applyFocus(); renderDetail(); pvRunReveal('pcb');
}
function showNetOnSchematic(net) {
  pvReveal = {kind: 'sch', net};
  go('workspace', 'sch');
}

/* ---------- clicks on the drawn picture: one delegate per canvas ---------- */
function pvTarget(el, kind) {
  return el && el.closest ? el.closest(kind === 'sch' ? 'g.part, g.net-label, g.power-port, g.port, text[data-net]' : 'g.pcb-comp, rect.pad, g.plan-group, line.track, path.track, g.via') : null;
}
function pvActivate(t, kind) {
  if (t.matches('g.part, g.pcb-comp')) { pickPart(t.dataset.ref || (t.id || '').replace(/^pcb-comp-/, ''), kind === 'sch' ? sheetId : ''); return; }
  if (t.matches('g.plan-group')) { pickZone(t.dataset.group); return; }
  const net = t.dataset.net || t.dataset.port || (t.textContent || '').trim();
  if (net) pickNet(net);
}
function pvBind(wrap, kind) {
  if (wrap.dataset.pvBound) return;
  wrap.dataset.pvBound = '1';
  const z = kind === 'sch' ? schZoom : pcbZoom;
  wrap.addEventListener('click', e => {
    if (z.didDrag) return;                                  // the click that ends a pan
    const t = pvTarget(e.target, kind);
    if (t) { e.stopPropagation(); pvActivate(t, kind); return; }
    if (sel || selNet || selThing) closeInspector();        // the empty canvas clears the selection
  });
  wrap.addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const t = pvTarget(e.target, kind);
    if (t && t === e.target) { e.preventDefault(); pvActivate(t, kind); }
  });
}
function pvLabel(ref) {
  const l = lineOfRef(ref);
  return l ? `${ref}, ${l.value || l.mpn || ''}`.replace(/, $/, '') : ref;
}

/* ---------- schematic ---------- */
/* A sheet's name is its title, not its file: a sheet only Altium has is named by its file ("Main"), but when the plan has the sheet of
   that number the plan's title is the real one ("02 Power"). The file name stays in the tooltip. */
const pvSheetNum = s => (String(s.altium ? (s.file || s.id) : s.id).trim().match(/^\d+/) || [''])[0];
function pvSheetTitle(s) {
  if (s.title && s.title !== s.id && s.title !== String(s.id).replace(/\.schdoc$/i, '')) return s.title;
  const n = s.altium ? pvSheetNum(s) : '';
  const plan = n ? ((S && S.sheets) || []).find(x => !x.altium && pvSheetNum(x) === n && x.title && x.title !== x.id) : null;
  return plan ? plan.title : '';
}
const pvSheetLabel = s => { const base = String(s.id).replace(/\.schdoc$/i, ''), t = pvSheetTitle(s); return t ? `${base} ${t}` : base; };
/* The plan sheet (netlist preview) and the sheet read from Altium can carry the same name: when both exist they are
   "01 Plan" and "01 Altium"; the full name stays as the tooltip. */
function pvTabLabel(s, all) {
  if (!(all || []).some(x => x.altium) || !(all || []).some(x => !x.altium)) { const t = pvSheetTitle(s); return t ? `${String(s.id).replace(/\.schdoc$/i, '')} · ${t}` : pvSheetLabel(s); }
  const num = (String(s.altium ? (s.file || s.id) : s.id).trim().match(/^\S+/) || [''])[0].replace(/\.schdoc$/i, '');
  return `${num} ${s.altium ? 'Altium' : 'Plan'}`;
}
const pvZoomHTML = kind => `<div class="pv-zoom" role="group" aria-label="Zoom">` +
  btn('', {icon: 'zoomout', size: 'sm', title: 'Zoom out', act: kind + '-zoom-out'}) +
  btn('', {icon: 'zoomin', size: 'sm', title: 'Zoom in', act: kind + '-zoom-in'}) +
  btn('Fit', {icon: 'fit', size: 'sm', title: 'Fit the drawing to the view', act: kind + '-zoom-fit'}) + '</div>';

/* ---------- the Altium step buttons: the click is the consent (the agent asks in words instead) ---------- */
const PV_STEPS = {
  draw: {url: '/api/altium/draw-schematic', page: 'sch', doing: 'Drawing', ask: 'Replacing redraws every sheet that already has a drawing, from the netlist: edits you made by hand in Altium are lost; each file as it is now is copied to the backup folder of the project first.', label: 'Draw in Altium', again: 'Replace the existing drawing', busy: 'Altium is drawing the schematic. It may take a minute and flash while it works.',
         title: 'Altium draws the netlist on the schematic sheet, with the parts from the project library, and the saved sheet is checked against the netlist. Any file it changes is copied to the backup folder of the project first.'},
  place: {url: '/api/altium/place', page: 'pcb', doing: 'Placing', ask: 'Replacing removes the copper on the board and places the parts again from the plan. A part you moved by hand in Altium and saved stays where you put it; the others are placed around it. The file as it is now is copied to the backup folder of the project first.', label: 'Place parts', again: 'Replace the existing placement', busy: 'Altium is placing the parts. It may take a minute and flash while it works.',
          title: 'Altium places the parts of the netlist on the board file, and makes the board outline from the board size when there is none. The saved board is checked. The board file is copied to the backup folder of the project first.'},
  route: {url: '/api/altium/route', page: 'pcb', doing: 'Routing', ask: 'Routes again: the nets you routed by hand in Altium and saved are kept, the others are routed anew; the file as it is now is copied to the backup folder of the project first.', askLose: 'Routes again and removes every track, via and pour, the nets you routed by hand included (on this board the rest cannot be routed around them); the file as it is now is copied to the backup folder of the project first.', label: 'Route board', again: 'Route again (nets you routed by hand are kept)', againLose: 'Route again (nets you routed by hand are removed)', busy: 'Altium is routing the board. Altium will flash while it works.',
          title: 'Draws the tracks and vias on the placed board, plus a ground pour when it can, then checks the result with the design rule check. The board file is copied to the backup folder of the project before it draws, and put back if a check fails.'},
  drc: {url: '/api/altium/drc', page: 'pcb', doing: 'Checking', label: 'Check board', busy: 'Altium is checking the board against every design rule. It may take a minute and flash while it works.',
         title: "Runs Altium's design rule check on the board file and keeps the answer. Nothing on the board is changed."},
  erc: {url: '/api/altium/erc', page: 'sch', doing: 'Checking', label: 'Check in Altium', busy: "Altium is running its own electrical rules check (Compile) on the schematic. It may take a minute and flash while it works.",
        title: "Runs Altium's own electrical rules check on the schematic and shows what Altium says, read from the report file it writes. Nothing in your project is changed."},
  /* Rules (Rules page) and outputs (Outputs page) run the same machinery: the live list, Stop, and the answer after a reload. They never replace. */
  rules: {url: '/api/altium/import-rules', page: 'rules', doing: 'Applying', label: 'Apply rules in Altium', busy: 'Altium is applying the rules. It may take a minute and flash while it works.',
          title: 'Puts these rules into the linked board file by name; your own rules stay. The board file is copied to the backup folder of the project first.',
          after: () => { if (typeof loadRules === 'function') loadRules(true); }},
  outputs: {url: '/api/altium/run-outjob', page: 'outputs', doing: 'Generating', label: 'Generate outputs in Altium', busy: 'Altium is generating the outputs. It may take a minute and flash while it works.',
            title: 'Altium runs the project OutJob: Gerber, NC drill, BOM and pick and place go into its outputs folder. Ours is added to the project first when it has none.',
            after: () => { if (typeof outLoadAlt === 'function') outLoadAlt(); }},
};
/* The board's own design rule check as one sentence and one tone, from S.board_check (the server keeps it): the Rules header and the
   Layout page's note both say it, so a reload or a dismissed note does not lose it. */
/* The dot of a board check is the WORST class present: JLC-reject (or not classified) red, JLC-accept amber, cosmetic only neutral. */
const drcClassTone = bc => (bc['JLC-reject'] || 0) + (bc.unclassified || 0) > 0 ? 'bad' : (bc['JLC-accept'] || 0) > 0 ? 'warn' : '';
function drcSummary(c) {
  // the server stamps records with an ISO time (store.now_ms); a bare number is epoch ms. outAgo says '' for anything it cannot read.
  const when = c && c.ts && typeof outAgo === 'function' ? outAgo(/^\d+$/.test(String(c.ts)) ? new Date(Number(c.ts)).toISOString() : String(c.ts)) : '';
  let tone = '', text;
  if (!c) text = 'Board DRC: not run yet';
  else if (c.complete === false) { tone = 'warn'; text = 'Board DRC: the report was incomplete, run it again'; }
  else if (typeof c.total !== 'number') { tone = 'warn'; text = 'Board DRC: the report gave no violation count, so nothing says the board is clean'; }
  else if (c.total) {
    tone = 'bad'; text = `Board DRC: ${plural(c.total, 'violation')}`;
    // ONE definition of the count on every page: by who rejects it at JLC (the readiness classifier, the same numbers as Outputs' "Before you order")
    const r = typeof outReady === 'function' ? outReady() : null, d = r && r.drc, bc = d && d.state === 'checked' ? d.by_class : null;
    const took = bc && d.accepted && d.accepted.length && !d.accepted.some(a => a.anyway) ? c.total - d.total : 0;       // findings the student accepted for this very file
    if (bc && ['JLC-reject', 'JLC-accept', 'cosmetic', 'unclassified'].reduce((n, k) => n + (bc[k] || 0), 0) + took === c.total) {
      const fix = (bc['JLC-reject'] || 0) + (bc.unclassified || 0);
      text = `Board DRC: ${fix} to fix · ${bc['JLC-accept'] || 0} OK at JLC · ${bc.cosmetic || 0} cosmetic` + (took ? ` · ${took} accepted` : '') + (bc.unclassified ? ` (${bc.unclassified} not classified)` : '');
      tone = drcClassTone(bc);
    }
  }
  else { tone = c.stale ? 'warn' : 'ok'; text = 'Board DRC: clean'; }
  // a stale check is never milder than amber, whatever its classes
  if (c && c.stale) { tone = tone === 'bad' ? 'bad' : 'warn'; text += ', but the board changed since: check it again'; }
  else if (c && when) text += ', ' + when;
  return {tone, text};
}
const pvSeedGone = {};       // page -> the board_check ts whose seeded note was dismissed
/* PLACE-SEED BEGIN */
/* After a reload the Layout page has no note in memory. The newest answer of the two (Place, board check) is the one it shows, as the same chip with the
   same grouped warnings. lp = S.last_place (server: board_results, the record of the last successful Place), chk = S.board_check, gone = the ts of a
   Place answer the student dismissed. Returns the note, or null when the board check is the newer one (its own seed note is shown) or the answer was dismissed. */
function pvPlaceSeed(lp, chk, gone, fileGone) {
  if (fileGone || !lp || !lp.ts || lp.ts === gone) return null;       // no board file linked: an old answer says nothing about it
  if (chk && chk.ts && String(chk.ts) > String(lp.ts)) return null;
  const warnings = (lp.warnings || []).map(String);
  const text = (lp.summary ? 'Altium: ' + (typeof endDot === 'function' ? endDot : String)(lp.summary) : 'Altium placed the parts.') + (lp.stale ? ' The board changed after this placement.' : '');
  return {kind: warnings.length && (!Array.isArray(lp.warning_items) || !lp.warning_items.length || pvWarnNeedsYou(lp.warning_items)) ? 'warn' : 'ok', text, warnings, items: Array.isArray(lp.warning_items) && lp.warning_items.length ? lp.warning_items : undefined, step: 'place', seeded: true, seedTs: lp.ts};
}
/* PLACE-SEED END */
/* C2: the last route answer, with the time it took (the server keeps it in the summary), as a chip of the Layout page: not only in the chat. */
function pvRouteChip(lr) {
  if (!lr || !lr.ts || !lr.summary) return null;
  const c = pvCompact(lr.summary, []), when = String(lr.ts).replace('T', ' ').slice(0, 16);
  const took = lr.took ? ` (took ${lr.took})` : '';
  return {k: 'pcb:lastroute', type: 'info', tone: lr.ok === false ? 'warn' : '', label: 'Last route' + took + ': ' + (c.head.length > 90 ? c.head.slice(0, 90) + ' ...' : c.head), title: lr.summary,
    panel: `<p>${esc(lr.summary)}</p><p class="muted">Ran ${esc(when)}${esc(took)}.${lr.stale ? ' The board changed after this route.' : ''}</p>`};
}
function pvSeedNote(page) {       // after a reload there is no note in memory: the last Place answer or board check is the one on the Layout page
  const rest = page === 'pcb' && S && !pcbFileGone() ? pvRest() : null;       // a partly routed board says so on the page, with its two buttons, whatever the last run was
  if (rest && pvSeedGone['pcb:rest'] !== rest.open.join(',')) return {kind: 'warn', seeded: true, warnings: [], partial: rest.no_rest ? undefined : rest.open, sizeOffer: rest.size || null, sizePrimary: !!rest.no_rest,
    text: rest.no_rest ? rest.no_rest + ` ${rest.routed} nets are routed.` : `${rest.open.length === 1 ? '1 net is' : rest.open.length + ' nets are'} still open on the board: ${rest.open.join(', ')}. ${rest.routed} nets are routed and stay as they are.`};
  const pl = page === 'pcb' && S && pvPlaceSeed(S.last_place, S.board_check, pvSeedGone['pcb:place'], pcbFileGone());
  if (pl) return pl;
  const c = page === 'pcb' && S && S.board_check;
  if (!c || pcbFileGone() || pvSeedGone[page] === c.ts) return null;
  const s = drcSummary(c);
  return {kind: s.tone, text: s.text + '.', warnings: [], seeded: true};       // the same tone as the live answer (pvResultTone): cosmetic only is neutral ('') on reload too
}
/* The board's own design rule check as a chip of the notice area (Rules, Outputs; the Layout page draws the same words as its step answer):
   ONE wording and one tone for the same fact on every page. The button to run it again stays beside the chip. */
function drcChip(page) {
  if (pcbFileGone()) return {k: page + ':drc', type: 'check', tone: 'warn', label: 'The board file is not there', title: 'The linked PCB file is missing, so the board cannot be checked.', panel: '<p>The linked PCB file is missing, so the board cannot be checked. The Layout page says where it was looked for.</p>'};
  const c = S && S.board_check, s = drcSummary(c);
  const more = c && c.stale ? 'The board changed since this check: run it again.' : c ? "Altium's design rule check of the board file, as of its last run." : "The board's design rule check has not run. Altium checks the board file when you press the button.";
  return {k: page + ':drc', type: 'check', tone: s.tone, label: s.text, title: s.text, panel: `<p>${esc(s.text)}. ${c && c.total ? esc(plural(c.total, 'violation') + ' in all, counted by who rejects them at JLC. ') : ''}${esc(more)}</p>`, acts: pvStepBtn('drc', {kind: 'link'})};
}
/* The notices of a page that is not a drawing: the live line of a step on top (spinner, m:ss clock, Stop), then the notice area. The answer of
   the page's last step is one more chip of the area (never a banner under the header). */
function pvPageNotices(page, chips, aside) {
  return pvStepNote(page, true) + noticeArea(page, [...(chips || []), pvResultChip(page)], aside);
}
let pvBusy = '';             // the step Altium is working on now: its line stays on the page until the answer comes
/* A warning line; when the server says it comes from a library footprint (fix: warning text -> refs) the one button asks the agent to fix that footprint.
   The same for every popup that lists the answer of a step (route, Check board, Place). */
function pvWarnLi(w, fix) {
  const refs = fix && Array.isArray(fix[w]) ? fix[w] : [];
  const ask = refs.length && typeof btn === 'function' ? ' ' + btn('Ask the agent to fix this footprint', {kind: 'line', size: 'sm', act: 'ask-agent', ask: 'Fix the library footprint of ' + refs.join(', ') + ': ' + w + ' Rebuild it with the datasheet land pattern and tell me what you changed.', title: 'Sends this to the agent in the chat'}) : '';
  return `<li>${esc(w)}${ask}</li>`;
}
let pvNote = {};             // page ('sch' | 'pcb') -> {kind, text, warnings, replace}: what the last step answered, kept until dismissed
const PV_PREP = {'library.build': 'built the library', 'altium.add_pcb': 'added a PcbDoc', 'altium.import_rules': 'imported the JLC rules', 'outjob.generate': 'added the OutJob'};
let pvStartedAt = 0;         // when the step on screen began (ms): the server's start when it says one, else the click
/* "1:05": the time since the step began. Altium can work for minutes without a word, so the line says how long it has been. */
const pvClock = ms => { const s = Math.max(0, Math.floor(ms / 1000)); return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'); };
/* F-A: the time a step usually takes is the server's p10-p90 of the last runs (S.ops); with fewer than 3 finished runs nothing is promised */
const opsSay = kind => { const o = ((S && S.ops) || {})[kind]; return o && o.say ? o.say : ''; };
const pvElapsedHTML = () => `<span class="pv-elapsed muted" aria-hidden="true">${pvClock(Date.now() - (pvStartedAt || Date.now()))}</span>` + (opsSay(pvBusy) ? ` <span class="pv-usual muted">${esc(opsSay(pvBusy))}</span>` : '');
setInterval(() => {       // only the clock text is touched: the page is not redrawn once a second
  if (!pvBusy && !(typeof libBusy === 'string' && libBusy)) return;
  document.querySelectorAll('.pv-elapsed').forEach(el => {
    const t = pvClock(Date.now() - (el.dataset.kind ? pvStartOf(el.dataset.kind, Number(el.dataset.seen)) : (pvStartedAt || Number(el.dataset.seen) || Date.now())));
    if (el.textContent !== t) el.textContent = t;
  });
}, 1000);
let pvStopping = false;      // Stop was pressed for the run on screen; the run ends before its next step
const pvPrepNames = r => (r.prepared || []).map(x => PV_PREP[String(x).split(':')[0]]).filter(Boolean).join(' and ');
let pvTimer = null, pvRun = null, pvRunSig = '', pvResumed = false;       // pvRun: what the server says about the run in progress (its list of steps)
let pvPollBusy = false, pvRunDrawn = 0;
const PV_REDRAW_MS = 10000;
/* C5: a full redraw rebuilds the whole board drawing. A change of a step's state (or Stop, or a wait) redraws at once; a new line of progress
   history alone redraws at most once in PV_REDRAW_MS (the run line and its bar move in place meanwhile, pvShowDetail). */
function pvRedrawDue(sig, last, sinceMs) {
  if (sig === last) return false;
  const core = x => String(x).replace(/\|h\d+$/, '');
  return core(sig) !== core(last) || sinceMs >= PV_REDRAW_MS;
}
function pvPollStart(resumed) {       // while a step runs: ask the server how far it is, about every 1.5 s; a failed read is ignored
  if (pvTimer) return;
  pvTimer = setInterval(async () => {
    if (!pvBusy) { pvPollStop(); return; }
    if (pvPollBusy) return;       // C5: the last read has not answered yet (a busy server): never a second one on top, or they pile up and each redraws the page
    let r = null;
    pvPollBusy = true;
    try { r = await api('/api/altium/step-status' + (resumed ? '?take=1' : ''), undefined, {soft: true}); } catch (err) { return; } finally { pvPollBusy = false; }
    if (!pvBusy || !pvTimer || !r) return;
    if (r.running) {
      const sig = JSON.stringify((r.steps || []).map(x => x.state)) + (r.stopping ? 'stopping' : '') + (r.waiting ? 'waiting' : '') + '|h' + (r.history || []).length;       // a wait for a window of Altium's redraws the line: Stop appears
      pvRun = r;
      pvShowDetail();
      if (r.started && !pvStartedAt) pvStartedAt = r.started * 1000;
      if (r.stopping) pvStopping = true;
      if (pvRedrawDue(sig, pvRunSig, Date.now() - pvRunDrawn)) { pvRunSig = sig; pvRunDrawn = Date.now(); renderCenter(true); }          // only when a step changed: the picture is not redrawn for nothing
    } else if (resumed) {        // a reloaded page: the run ended. Its answer is here, or the page that started it already took it
      const step = pvBusy;
      pvPollStop();
      await pvFinish(step, r.step ? r : {gone: true}, false);
    }
  }, 1500);
}
function pvPollStop() { if (pvTimer) clearInterval(pvTimer); pvTimer = null; pvRun = null; pvRunSig = ''; pvRunDrawn = 0; }
function pvAltiumLinked() {       // only when an Altium project is linked; the link is read once, then the view redraws
  if (!ALTIUM_DATA && !ALTIUM_ERR && typeof loadAltium === 'function') loadAltium().then(() => { if (ALTIUM_DATA && ALTIUM_DATA.linked) renderCenter(true); });
  return !!(ALTIUM_DATA && ALTIUM_DATA.linked && ALTIUM_DATA.linked.project_file);
}
/* REPLACE-ACTION BEGIN */
/* "Replace the existing ..." as a visible button next to the step's own button (not only inside the note's chip panel): the step answered that something
   is already there and a replace is the one way on. Its words say what is lost (W20: Place is deterministic, so a replace drops hand moves). */
const PV_REPLACE_WORDS = {
  place: 'Replace the placement (routing is lost, parts you moved by hand stay)',
  draw: 'Replace the drawing (hand edits are lost)',
  route: 'Route again (nets you routed by hand are kept)',
};
/* ONE saying of what a route again does with the hand-routed nets, for the gate's text, the top button and the secondary button: kept, except on a
   board whose rest cannot be routed (copper on inner layers; the server says it in S.route_rest.no_rest and S.route_keeps_hand): then removed. */
const pvKeepsHand = () => !(S && (S.route_keeps_hand === false || (S.route_rest && S.route_rest.no_rest)));
const pvAskOf = step => step === 'route' && !pvKeepsHand() ? PV_STEPS.route.askLose : PV_STEPS[step].ask;
const pvAgainOf = step => step === 'route' && !pvKeepsHand() ? PV_STEPS.route.againLose : PV_STEPS[step].again;
function pvReplaceAction(step, note, busy) {
  if (!note || note.replace !== step || busy || !PV_REPLACE_WORDS[step]) return null;
  return {label: step === 'route' ? pvAgainOf('route') : PV_REPLACE_WORDS[step]};
}
/* REPLACE-ACTION END */
/* A partly routed board (the server reads it from the saved route plan and the board: S.route_rest = {open, routed}): "Route the rest" is the
   primary route action, whatever the last run's memory says, and "Route board" asks once before it routes all again. */
const pvRest = () => (S && S.route_rest && Array.isArray(S.route_rest.open) && S.route_rest.open.length && S.route_rest.routed > 0) ? S.route_rest : null;
const pvRestOk = () => { const r = pvRest(); return r && !r.no_rest ? r : null; };       // the rest run can work on this board (the server decided it from the board's layers)
const pvRestBtn = (names, kind) => btn('Route the rest and leave ' + names.join(', ') + ' open', {size: kind ? undefined : 'sm', kind: kind || 'line', act: 'altium-step', step: 'route', partial: '1', disabled: pvBusy ? true : undefined,
  title: 'Routes every net that can be routed, keeps those tracks, and leaves ' + names.join(', ') + ' unrouted for you to finish in Altium'});
function pvIgnoreBtn(step) {       // "do it all anew": in the step answer's own panel
  return btn(step === 'route' ? 'Route again, ignoring my hand routing' : 'Place again, ignoring my hand moves', {size: 'sm', kind: 'line', act: 'altium-step', step, replace: '1', ignorehand: '1', disabled: pvBusy ? true : undefined,
    title: step === 'route' ? 'Routes every net anew, the tracks you routed or moved by hand in Altium included' : 'Places every part anew, the parts you moved by hand in Altium included'});
}
function pvUnsyncedBtns(n) {       // the refusal of Draw with saved edits not taken in: Update from Altium first (primary), Draw anyway as the one-click second way
  if (!n || !n.unsyncedOffer) return '';
  return btn('Update from Altium', {size: 'sm', kind: 'pri', act: 'alt-update-now', title: 'Takes your saved changes in Altium into the netlist (shows what changes first)'}) +
    btn('Draw anyway (your changes are lost)', {size: 'sm', kind: 'line', act: 'altium-step', step: 'draw', replace: '1', discardunsynced: '1', disabled: pvBusy ? true : undefined,
      title: 'Draws the schematic again from the system\'s netlist: the changes you saved in Altium are not in it and are lost (the old file is kept in the backup folder of the project)'});
}
const pvSitusBtn = rest => rest.situs ? btn(rest.situs, {kind: 'line', act: 'altium-step', step: 'route', situs: '1', disabled: pvBusy ? true : undefined,
  title: "Altium's own autorouter routes the open nets with everything already routed locked; our router then closes what it leaves. If the result is not clean (open nets, shorts, clearance, planes), your board is put back as it is now."}) : '';
function pvStepBtn(step, o) {       // o.disabled / o.title: the page can hold the button back with its reason (Outputs: unverified pins)
  const c = PV_STEPS[step];
  o = o || {};
  if (step === 'place' && typeof constraintTargetsOpen === 'function' && constraintTargetsOpen().length) o = {...o, disabled: true, title: PV_PLACE_TARGETS};
  const rest = step === 'route' && !pvBusy && pvAltiumLinked() ? pvRestOk() : null;
  if (rest) return pvRestBtn(rest.open, 'pri') + pvSitusBtn(rest) + btn(c.label, {kind: 'line', act: 'altium-step', step, title: c.title});       // the rest first; the full route asks once (the click handler)
  const rep = pvAltiumLinked() ? pvReplaceAction(step, pvNote[c.page], pvBusy) : null;       // the replace is offered where the step is offered
  if (rep) return btn(rep.label, {kind: 'pri', act: 'altium-step', step, replace: '1', title: pvAskOf(step), disabled: o.disabled ? true : undefined});       // INSTEAD of the step's own button: pressing that again would only repeat the refusal
  const nowStep = typeof nextStepOf === 'function' ? nextStepOf() : null, isNow = !!nowStep && nowStep.to === c.page && nowStep.run === step;       // the header's Now starts this step: it is the filled button of its own page
  return pvAltiumLinked() ? btn(pvBusy === step ? c.doing : c.label, {kind: o.kind || (isNow ? 'pri' : 'line'), act: 'altium-step', step, title: o.title || c.title, disabled: pvBusy || o.disabled ? true : undefined}) : '';
}
function pvStepText(st, i, all) {       // the words of one step of the live list
  return st.state === 'running' && i === all.length - 1 ? PV_STEPS[pvBusy].busy : st.label + (st.state === 'done' && st.note ? ': ' + st.note : '');
}
/* What the slow operation inside the step says it is doing (routing: "Routing: 31 of 45 nets routed, attempt 2 of 4", then "Still routing, segment 2: ...";
   Altium: its last log line). Kept in .pv-detail spans that the poll rewrites in place: the page is not redrawn for it. */
const pvDetail = () => (pvRun && pvRun.running && pvRun.progress && pvRun.progress.text) || '';
const pvDetailHTML = () => `<span class="pv-detail muted">${esc(pvDetail())}</span>`;
function pvShowDetail() {
  const t = pvDetail(); document.querySelectorAll('.pv-detail').forEach(el => { if (el.textContent !== t) el.textContent = t; });
  const w = pvRunWords(), f = pvBarFrac(pvRun && pvRun.progress);       // the one run line: its words and its bar move in place, nothing is redrawn
  document.querySelectorAll('.pv-run-txt').forEach(el => { if (el.textContent !== w) el.textContent = w; el.title = w; });
  document.querySelectorAll('.run-bar').forEach(el => pvBarSet(el, f));
}
function pvStepLine(st, i, all) {       // one line of the live list: done, running (spinner) or waiting; the step itself keeps its long hint
  const text = esc(pvStepText(st, i, all));
  if (st.state === 'running') return `<div class="loading" role="status"><span class="spin" aria-hidden="true"></span>${text} ${pvElapsedHTML()} ${pvDetailHTML()}</div>`;
  return `<div class="loading"><span aria-hidden="true">${st.state === 'done' ? '✓' : '&middot;'}</span>${text}${st.state === 'waiting' ? ' (waiting)' : st.state === 'stopped' ? ' (stopped)' : ''}</div>`;
}
const PV_NOSTOP = 'This step cannot be cut short. It ends by itself.';
function pvStopBtn() {       // the run stops before its next step; the last step is one Altium operation that cannot be cut
  const st = (pvRun && pvRun.steps) || [];
  // Place works in chunks of parts and the unsaved board is closed between them: Stop is a request that takes effect at the next chunk boundary
  const last = st.length && st[st.length - 1].state === 'running' && pvBusy !== 'place' && pvBusy !== 'route';       // a route is planned in the server: Stop ends the planning, nothing is drawn
  // nothing left to stop (the one operation Altium is on is the last): no dead button for the whole step, a line that says why instead.
  // Except while the run waits for a window of Altium's own (Sign In): the wait ends by Stop, so Stop is there (also on a one-step run)
  if (last && !pvStopping && !(pvRun && pvRun.waiting)) return `<span class="muted pv-nostop" tabindex="0" role="img" aria-label="${PV_NOSTOP}" title="${PV_NOSTOP}">${icon('info')}</span>`;
  return btn(pvStopping ? 'Stopping…' : 'Stop', {size: 'sm', kind: 'line', act: 'altium-step-stop', disabled: pvStopping ? true : undefined,
    title: pvBusy === 'place' ? 'Stops placing at the next group of parts. The board file stays as it was.' : pvBusy === 'route' ? 'Stops the routing now. Nothing is drawn: the board stays as it is.' : 'Ends the run before its next step. The step Altium is working on finishes first.'});
}
const PV_LOG_OP = {draw: 'draw-schematic', place: 'place-pcb', route: 'route-pcb'};
/* A failure note is a message about a cause. When the cause is gone from the current state the note goes, with no click (E16):
   "There is no netlist sheet to draw" only while there is none; "Sheet 03 cannot be drawn" only while that sheet is there as it was
   when the draw refused it (a changed or removed sheet is a new question the next draw answers). pvNoteCause reads the cause once, from the
   words, and keeps what it was about; pvCauseGone looks at the state now. */
const pvNetlistSheets = () => (S && S.sheets || []).filter(x => !x.altium);
const pvSheetSig = id => { const x = pvNetlistSheets().find(y => String(y.id) === String(id)); return x ? JSON.stringify([x.sections, x.parts]) : ''; };
const pvAltChanged = () => !!(S && S.altium_changes && (S.altium_changes.changed || []).length);
function pvNoteCause(n) {
  if (!n || n.cause !== undefined) return n;
  const t = String(n.text || '');
  if (n.kind === 'ok') n.cause = null;
  else if (/There is no netlist sheet to draw/.test(t)) n.cause = {kind: 'no_netlist'};
  else if (n.unsyncedOffer || /saved changes in Altium are not taken in/.test(t)) n.cause = {kind: 'unsynced', seen: pvAltChanged()};       // C38: gone when Update from Altium took them in
  else {
    const ids = [...t.matchAll(/Sheet (\S+) cannot be drawn/g)].map(m => m[1]);
    n.cause = ids.length ? {kind: 'sheets', sigs: Object.fromEntries(ids.map(id => [id, pvSheetSig(id)]))} : null;
  }
  return n;
}
function pvCauseGone(n) {
  const c = n && n.cause;
  if (!c || !S) return false;
  if (c.kind === 'unsynced') {       // the changes saved in Altium are taken in (the bar is gone): the chip and the notice say the same. Only once they were seen, so a lagging poll keeps the note
    if (pvAltChanged()) c.seen = true;
    return !!c.seen && !pvAltChanged() && !(S.altium_changes && S.altium_changes.busy);
  }
  if (c.kind === 'no_netlist') return pvNetlistSheets().some(x => Object.keys(x.parts || {}).length);
  if (c.kind === 'sheets') return Object.entries(c.sigs).every(([id, sig]) => pvSheetSig(id) !== sig);
  return false;
}
function pvLaterOk(n) {        // the same step succeeded after this note was made: the note is stale
  const ok = (S && S.altium_ok) || {}, t = n.step && ok[PV_LOG_OP[n.step]];
  if (!(t && n.at && new Date(t).getTime() > n.at)) return false;
  if (n.step !== 'draw') return true;
  const named = [...String(n.text || '').matchAll(/Sheet (\S+) cannot be drawn/g)].map(m => m[1]);
  if (!named.length) return true;                  // the note names no sheet: any good draw answers it
  const drawn = (ok.draw_sheets || []).filter(d => new Date(d.ts).getTime() > n.at).flatMap(d => d.sheets);
  return named.every(id => drawn.some(st => st === id || st.startsWith(id + ' ')));      // a draw of other sheets leaves it standing
}
/* slim: the schematic and layout pages show this on the canvas (pvBarHTML): the run is ONE status line (pvRunLine) that opens to the full
   list, and the answer is a compact banner. Rules and Outputs call it without slim: the full list under their header. */
/* SAVE-OFFER BEGIN */
/* The step refused because the board is open in Altium with unsaved changes: one click saves it there and runs the step again. */
function pvSaveOffer(n, busy) {
  if (!n || !n.saveOffer || busy) return null;
  const sheets = n.saveOffer.kind === 'sheets';       // C18: a save that did not happen: the same button saves the sheets through the bridge and runs the step again
  return {step: n.saveOffer.step, replace: n.saveOffer.replace ? '1' : '', partial: n.saveOffer.partial ? '1' : '', kind: sheets ? 'sheets' : '', label: n.saveOffer.step === 'erc' ? 'Save in Altium and check again' : 'Save in Altium and run again',
    title: 'Saves ' + (sheets ? 'the sheets' : 'the board') + ' in Altium (your edits are kept) and ' + (n.saveOffer.step === 'erc' ? 'checks again' : 'runs this step again')};
}
/* SAVE-OFFER END */
/* The recommended board size (the server's one rule, layout.recommend_size) on the existing resize path; it is gated like the resize button. */
function pvSizeBtn(size, primary) {
  const w = Number(size[0]), h = Number(size[1]);
  return pcbResizeBtnOr(btn(`Set board to ${w} × ${h} mm`, {size: 'sm', kind: primary ? 'pri' : 'line', act: 'pcb-size-set', w: String(w), h: String(h), disabled: pvBusy ? true : undefined,
    title: 'Changes the board outline in the PcbDoc to the size the system recommends and sets the idea to it; the file is backed up first and the parts stay where they are'}));
}
function pvNoteActs(n, page, inRow) {       // the buttons of a step's answer; inRow: the chip's line already shows Save and run again (kit.js `keep`): its panel does not repeat it
  const so = inRow ? null : pvSaveOffer(n, pvBusy);
  return pvUnsyncedBtns(n) + (n.reloadOffer ? btn(n.reloadOffer === 'sheet' ? 'Reload the sheets from disk' : 'Reload the board from disk', {size: 'sm', kind: 'pri', act: 'altium-reload-board', kind2: n.reloadOffer, disabled: pvBusy ? true : undefined,
    title: 'Altium closes the board without saving and opens the same file again: every unsaved change to it in Altium is discarded; the file on disk is kept'}) : '') +
    (so ? btn(so.label, {size: 'sm', kind: 'pri', act: 'altium-save-board', step: so.step, replace: so.replace, partial: so.partial, savekind: so.kind, title: so.title}) : '') +
    (n.partial ? btn('Route the rest and leave ' + n.partial.join(', ') + ' open', {size: 'sm', kind: 'line', act: 'altium-step', step: 'route', partial: '1', disabled: pvBusy ? true : undefined,
      title: 'Routes every net that can be routed, keeps those tracks, and leaves ' + n.partial.join(', ') + ' unrouted for you to finish in Altium'}) : '') +
    (n.sizeOffer && !(inRow && n.kind === 'bad') ? pvSizeBtn(n.sizeOffer, n.sizePrimary) : '') +       // a refusal for room shows it beside its chip (keep), not inside the panel
    (n.fullOffer ? btn('Place everything again', {size: 'sm', kind: 'pri', act: 'altium-step', step: 'place', replace: '1', ignorehand: '1', disabled: pvBusy ? true : undefined,
      title: 'Places every part anew, the parts you moved by hand too, and removes the routing (the board as it is now is copied to the backup folder of the project first)'}) : '') +
    (n.kind === 'bad' && n.step && PV_STEPS[n.step] && PV_STEPS[n.step].again && !n.replace && !n.again && !n.closeOffer && !n.saveOffer && !n.reloadOffer && !n.unsyncedOffer && !n.outcome && !n.fullOffer && !n.sizeOffer && !n.partial
      ? btn('Try again', {size: 'sm', kind: 'pri', act: 'altium-step', step: n.step, replace: typeof pvLastRun !== 'undefined' && (pvLastRun[n.step] || {}).replace ? '1' : undefined, disabled: pvBusy ? true : undefined}) : '') +       // C40: a failed run always has a way on: the same run again, never a replace the student did not ask for
    ((n.replace || n.again) ? btn(n.againLabel || pvAgainOf(n.replace || n.again), {size: 'sm', kind: 'line', act: 'altium-step', step: n.replace || n.again, replace: '1', disabled: pvBusy ? true : undefined}) : '') +
    (n.closeOffer && n.step ? btn('Close Altium and retry', {size: 'sm', kind: 'pri', act: 'altium-close-retry', step: n.step, docs: (n.closeOffer.docs || []).join('|'), pid: n.closeOffer.pid || '', known: n.closeOffer.docs_known ? '1' : '', disabled: pvBusy ? true : undefined,
      title: 'Closes the stuck Altium (anything unsaved in it is lost), opens it again and runs this step again'}) : '') +
    (n.ignoreHand ? pvIgnoreBtn(n.ignoreHand) : '') +
    (n && (n.step === 'place' || n.step === 'route') && n.kind !== 'bad' && typeof S !== 'undefined' && S && S.previous_placement && S.previous_placement.made ? btn('Back to the previous placement', {size: 'sm', kind: 'line', act: 'altium-place-back', disabled: pvBusy ? true : undefined,
      title: 'Brings back the board as it was before the placement of ' + S.previous_placement.made + (n.step === 'route' ? '; this also removes the routing just made;' : ', its routing too;') + ' the board as it is now is copied to the backup folder of the project first, so the same button leads forward again'}) : '') +
    btn(n.replace ? 'Keep it' : 'Dismiss', {size: 'sm', kind: n.replace ? 'pri' : 'line', act: 'altium-step-dismiss', page});
}
/* live 17/12: the way back to the earlier board stays after a reload (the step answer that also offers it is gone then): one quiet menu */
function pvBackMenu() {
  const prev = typeof S !== 'undefined' && S && S.previous_placement && S.previous_placement.made ? S.previous_placement : null;
  if (!prev || !pvAltiumLinked()) return '';
  return menu({label: '⋯', kind: 'line', title: 'More board actions'}, [{label: 'Back to the previous placement', hint: 'The board as it was before ' + prev.made,
    act: 'altium-place-back', disabled: pvBusy ? true : undefined, title: 'Puts the board saved before ' + prev.made + ' back in Altium; the board as it is now is kept, and the same button brings it back'}]);
}
function pvStepNote(page, busyOnly, slim) {       // under the header: Altium is working, or what the last step answered
  pvResume();
  const busy = pvBusy && PV_STEPS[pvBusy].page === page ? pvRunLine() : '';       // one row everywhere (slim or not)
  if (pvNote[page] && pvNote[page].waiting) return `<div class="pv-note"><div class="loading" role="status"><span class="spin" aria-hidden="true"></span>${esc(pvNote[page].text)}</div></div>`;       // Back to the previous placement: Altium works, no step run
  if (pvNote[page] && pvNote[page].kind !== 'ok' && (pvLaterOk(pvNote[page]) || pvCauseGone(pvNote[page]))) delete pvNote[page];
  const n = pvNote[page] || pvSeedNote(page);
  if (busy || !n || busyOnly) return busy;
  const acts = pvNoteActs(n, page);
  if (n.outcome) return pvOutcomeHTML(page, n, acts);       // a rejected route: title, what was restored, what to do (U4)
  const c = pvCompact(n.text, n.from === 999 ? [] : n.warnings || []);
  const op = k => pvMoreOpen[page + ':' + k] ? ' open' : '';
  const more = c.warnings.length ? `<details class="pv-more" data-pvk="${page}:w"${op('w')}><summary>Show ${c.warnings.length} ${c.warnings.length === 1 ? 'warning' : 'warnings'}</summary><ul>${c.warnings.map(w => pvWarnLi(w, n.fix)).join('')}</ul></details>` : '';
  const rest = c.rest ? `<details class="pv-more" data-pvk="${page}:r"${op('r')}><summary>Show details</summary><p>${esc(c.rest)}</p></details>` : '';
  return `<div class="pv-note">${banner({tone: n.kind, html: `${esc(c.head)}${rest}${more}`, actions: acts, cls: 'note-stack'})}</div>`;       // 20/12: the whole sentence first, the buttons on their own line
}
let pvRunOpen = false;       // the full list of the run on screen is open under its status line (kept across redraws)
const pvFirstSentence = t => String(t).split(/(?<=\.)\s/)[0];
/* ONE progress model for every heavy Altium run (scripts/progress.py): the server's record is {what_now, done, total, unit, phases:{index,count}},
   made only from events that happened. The bar is the counted work (done of total) first, else the stage the run is in (stage 3 of 5 = 2/5, the
   running stage is not yet done), else none: a thin moving bar. Same rule as progress.fraction(). */
function pvBarFrac(r) {
  if (!r) return null;
  if (typeof r.total === 'number' && r.total > 0 && typeof r.done === 'number') return Math.max(0, Math.min(1, r.done / r.total));
  const p = r.phases;
  if (p && p.count > 0) return Math.max(0, Math.min(1, ((p.index || 1) - 1) / p.count));
  return null;
}
function pvBarSet(el, f) {
  el.classList.toggle('run-bar-indet', f === null);
  const fill = el.firstElementChild;
  if (f === null) { if (fill) fill.style.width = ''; el.removeAttribute('aria-valuenow'); return; }
  const pct = Math.round(f * 100);
  if (fill) fill.style.width = (f * 100).toFixed(1) + '%';
  el.setAttribute('aria-valuenow', String(pct));
}
const pvBarHTML2 = f => `<span class="run-bar${f === null ? ' run-bar-indet' : ''}" role="progressbar" aria-label="Progress" aria-valuemin="0" aria-valuemax="100"` +
  `${f === null ? '' : ` aria-valuenow="${Math.round(f * 100)}"`}><i${f === null ? '' : ` style="width:${(f * 100).toFixed(1)}%"`}></i></span>`;
/* what was done and what is left, in the server's words ("Placed 10 of 14 parts"); before the first report only that Altium is starting */
/* C33: the nets-routed count can sit still (only the router's own heartbeat, which carries ceiling_s; the drawing stage that follows reports the same count and is not the router working)  for minutes while the router works on the last nets. After 90 s without a new net the words say what it is doing. */
let pvStall = {key: '', since: 0};
/* F4: ONE format for every wait: what is being done, on what, how far, how long. Plain values in, one string out.
   o = {what: 'Routing', on: 'the board', done, total, unit, note: 'extra clause', usual: 'usually 12-17 min'}.
   A `what` that already says the count ("Routed 15 of 32 nets") is not given a second count. */
const pvProgressFormat = o => {
  let t = String(o.what || '');
  if (o.on) t += ' ' + o.on;
  if (o.total > 0 && typeof o.done === 'number' && !/\d/.test(t)) t += ', ' + o.done + ' of ' + o.total + (o.unit ? ' ' + o.unit : '');
  if (o.note) t += ' - ' + o.note;
  if (o.usual) t += (o.note ? '; ' : ' - ') + o.usual;
  return t;
};
function pvStallWords(p) {
  if (!p || p.unit !== 'nets' || !(p.total > 0) || typeof p.done !== 'number' || p.done >= p.total || p.stopped || typeof p.ceiling_s !== 'number') { pvStall = {key: '', since: 0}; return ''; }
  const key = p.done + '/' + p.total;
  if (pvStall.key !== key) { pvStall = {key, since: Date.now()}; return ''; }
  const s = Math.floor((Date.now() - pvStall.since) / 1000);
  if (s < 90) return '';
  const left = p.total - p.done;
  const usual = pvUsualShort(opsSay(pvBusy));       // "usually 12-17 min" from earlier runs, when there are any: the only honest time left
  return ' - ' + pvProgressFormat({what: 'improving', on: left === 1 ? 'the last net' : 'the last ' + left + ' nets',
    note: 'no new net routed for ' + (s >= 120 ? Math.floor(s / 60) + ' min' : s + ' s') + '; it keeps trying other ways', usual: usual ? usual + ' in all' : ''});
}
const pvRunWords = () => { const p = pvRun && pvRun.running && pvRun.progress; return pvStartingWords(p) + pvStallWords(p); };
/* before the work is counted (no total yet, or 0) the row says only "Starting" with the moving bar: never "0 of 0 nets" */
const pvStartingWords = p => (p && !(p.total === 0 || p.total === null) && (p.what_now || p.text)) || 'Starting';
/* "usually 12 min to 17 min (last 4 runs)" as one short muted string: "usually 12-17 min" */
const pvUsualShort = t => String(t || '').replace(/\s*\(last[^)]*\)/, '').replace(/(\d+) (min|s) to (\d+) (min|s)/, (m, a, u1, b, u2) => u1 === u2 ? `${a}-${b} ${u1}` : m);
/* the clock of a running job reads the server's start whenever it is known (pvStartedAt, libStartedAt: they arrive after the first paint on a reload);
   until then the moment the row was first drawn, so a running job never shows 0:00 for good */
const pvStartOf = (kind, seen) => (kind === 'library' ? libStartedAt : pvStartedAt) || seen || Date.now();
const pvTimeHTML = (t0, kind) => `<span class="pv-run-time muted"><span class="pv-elapsed" data-kind="${esc(kind || '')}" data-seen="${Date.now()}" aria-hidden="true">${pvClock(Date.now() - pvStartOf(kind, 0))}</span>` +
  `${opsSay(kind) ? ' · ' + esc(pvUsualShort(opsSay(kind))) : ''}</span>`;
/* The run's history (the server's list of finished parts: {text, ok: true|false|null, secs}): the latest as one muted line under the bar,
   all of them as a list with marks (✓ went well, ✗ failed, ↻ retrying) in Details and, after the run, in the result notice's Details. */
const PV_MARK = {true: ['✓', 'ok'], false: ['✗', 'bad'], null: ['↻', 'retry']};
const pvHistSecs = n => n >= 60 ? Math.floor(n / 60) + ' min ' + (n % 60 ? n % 60 + ' s' : '').trim() : n + ' s';
const pvHistLine = h => { const m = PV_MARK[h.ok === true || h.ok === false ? h.ok : null]; return `<span class="pv-hist-mark ${m[1]}" aria-hidden="true">${m[0]}</span> ${esc(h.text)}${h.secs ? ` <span class="muted">${esc(pvHistSecs(h.secs))}</span>` : ''}`; };
const pvHistLatestHTML = hist => Array.isArray(hist) && hist.length ? `<div class="pv-run-hist muted" title="${esc(hist[hist.length - 1].text)}">${pvHistLine(hist[hist.length - 1])}</div>` : '';
const pvHistListHTML = hist => Array.isArray(hist) && hist.length ? `<ol class="pv-hist" aria-label="What happened in this run">${hist.map(h => `<li>${pvHistLine(h)}</li>`).join('')}</ol>` : '';
/* the one row, built from plain values: the step runs (pvRunLine) and the library build (bom.js) both end here */
const runRowHTML = o => `<div class="pv-run-line" role="status"><span class="spin" aria-hidden="true"></span><span class="pv-run-label">${esc(o.label)}</span>` +
  `${pvBarHTML2(o.frac)}<span class="pv-run-txt" title="${esc(o.words)}">${esc(o.words)}</span>${pvTimeHTML(o.t0, o.kind)}${o.toggle || ''}${o.stop || ''}</div>${pvHistLatestHTML(o.hist)}`;
/* The run as ONE row, whatever the step: [spinner] [label] [bar] [what is done] [clock, usual time] [Details] [Stop, or a muted "cannot be cut short" icon].
   Every text cell has min-width:0 and an ellipsis: nothing wraps into a narrow column. The long hint of the step is said once, in Details. */
function pvRunLine() {
  const st = pvRun && pvRun.running ? pvRun.steps || [] : [], multi = st.length > 1;
  let i = multi ? st.findIndex(x => x.state === 'running') : -1;
  if (multi && i < 0) i = st.findIndex(x => x.state === 'waiting');
  if (multi && i < 0) i = st.length - 1;
  const waiting = st.filter(x => x.state === 'waiting').length, done = st.filter(x => x.state === 'done').length;
  const label = multi ? st[i].label : PV_STEPS[pvBusy].doing || PV_STEPS[pvBusy].label;
  const words = pvRunWords(), f = pvBarFrac(pvRun && pvRun.progress);
  const toggle = btn(waiting ? waiting + ' more' : 'Details', {size: 'sm', kind: 'link', iconAfter: pvRunOpen ? 'chevu' : 'chev', act: 'pv-run-toggle', 'aria-expanded': String(pvRunOpen),
    title: multi ? `${plural(waiting, 'step')} waiting${done ? ', ' + done + ' done' : ''}. Show every step of this run.` : 'Show the whole text of this step.'});
  const list = multi ? st.map(pvStepLine).join('') : `<div class="loading">${esc(PV_STEPS[pvBusy].busy)}</div>`;
  const hist = pvRun && pvRun.running ? pvRun.history : null;
  const body = pvRunOpen ? `<div class="pv-steps">${pvHistListHTML(hist)}${list}</div>` : '';
  return `<div class="pv-note pv-run">${runRowHTML({label, frac: f, words, t0: pvStartedAt || Date.now(), kind: pvBusy, toggle, stop: pvStopBtn(), hist})}${body}</div>`;
}

/* The floating bar at the top of a canvas: the status of the step and its answer on the left, the layer switches on the right. It sits
   over the drawing, so the drawing keeps the whole height; its right edge keeps clear of the inspector drawer (previews.css). */
/* The answer of the last step (a board check, a route, ...) as a status chip with its details and buttons in the panel: it never floats over the drawing. */
function pvResultChip(page) {
  pvResume();
  if (pvBusy && PV_STEPS[pvBusy].page === page) return null;       // the live line stays on the canvas
  if (pvNote[page] && pvNote[page].kind !== 'ok' && (pvLaterOk(pvNote[page]) || pvCauseGone(pvNote[page]))) delete pvNote[page];
  const n = pvNote[page] || pvSeedNote(page);
  if (!n) return null;
  const acts = pvNoteActs(n, page, true), tone = n.kind === 'ok' ? 'ok' : n.kind === 'bad' ? 'bad' : n.kind === 'warn' ? 'warn' : '';
  if (n.outcome) {
    const o = n.outcome, full = [n.raw, ...(n.warnings || [])].filter(Boolean);
    const next = (o.next || []).map(x => x.id === 'findings' ? btn(x.label, {size: 'sm', kind: 'pri', act: 'ledger-show', page})
      : x.id === 'partial' ? btn(x.label, {size: 'sm', kind: 'line', act: 'altium-step', step: 'route', partial: '1', disabled: pvBusy ? true : undefined})
      : btn('Route again', {size: 'sm', kind: 'line', act: 'altium-step', step: 'route', disabled: pvBusy ? true : undefined, title: x.label})).join('');
    const pairs = (o.causes || []).slice(0, 3).map(r => r.words).join('; ') + ((o.causes || []).length > 3 ? ` and ${(o.causes || []).length - 3} more` : '');
    return {k: page + ':step', type: 'check', result: true, tone: o.restored ? 'warn' : 'bad', label: String(o.title).replace(/\.$/, ''), title: o.title,
      panel: `<p>${esc(o.restored_text)}${pairs || o.cause_text ? `<br>${esc('Cause: ' + (pairs || o.cause_text))}` : ''}</p>${full.length ? `<ul>${full.map(w => pvWarnLi(w, n.fix)).join('')}</ul>` : ''}${pvHistListHTML(n.history)}<div class="acts">${next}${btn('Dismiss', {size: 'sm', kind: 'link', act: 'altium-step-dismiss', page})}</div>`};
  }
  const c = pvCompact(n.text, n.from === 999 ? [] : n.warnings || []);
  const rest = c.rest ? `<p>${esc(c.rest)}</p>` : '';
  let warns = c.warnings.length ? `<ul>${c.warnings.map(w => pvWarnLi(w, n.fix)).join('')}</ul>` : '', label = String(c.head).replace(/\.$/, '');
  if (n.step === 'place' && c.warnings.length) {       // Place: ONE grouped list (by the kind the server gave each warning), the label counts them
    const groups = groupWarnings(n.items && n.items.length ? n.items : c.warnings.map(text => ({kind: 'other', text})));
    warns = pvWarnGroupsHTML(groups, page, pvMoreOpen);
    label = String(c.head).replace(/^Altium:\s*/, '').replace(/\.$/, '') + ' · ' + pvWarnLabel(groups, pvPlaceFindings()).replace(/^Place: /, '');       // C39: the answer first ("Kept R5, nothing else moved"), then the count
  }
  const grouped = n.seeded && !n.step && page === 'pcb' && S && S.board_check && S.board_check.total ? `<p class="muted">${esc(plural(S.board_check.total, 'violation'))} in all, counted by who rejects them at JLC. The Findings under the drawing are the open findings (one per cause): a different count.</p>` : '';
  const so = pvSaveOffer(n, pvBusy);       // the refusal "the board was not saved": its one click stays beside the chip in the line (kit.js `keep`), the only button that does
  const soBtn = so ? btn(so.label, {size: 'sm', kind: 'pri', act: 'altium-save-board', step: so.step, replace: so.replace, partial: so.partial, savekind: so.kind, title: so.title})
    : n.kind === 'bad' && n.sizeOffer ? pvSizeBtn(n.sizeOffer, true) : '';       // E2E 21/12: a Place refused for room: "Set board to W x H mm" is its one visible button, never folded away
  return {k: page + ':step', fact: n.step === 'erc' ? 'erc' : undefined, type: 'check', result: true, tone, label, title: c.head, keep: soBtn || undefined, panel: `<p>${esc(c.head)}</p>${rest}${n.diff ? `<p class="muted">${esc(`The last placement had ${plural(n.diff.was, 'warning')}, this one has ${n.diff.now}: ${n.diff.hand ? 'parts you moved by hand stay where you put them and the others are placed around them, so the distances can differ.' : 'the placement was made anew, so the distances can differ.'}`)}</p>` : ''}<div class="acts">${acts}</div>${warns}${grouped}${pvHistListHTML(n.history)}`};
}
/* Layout's notes, all as chips of one status row (never banners above the drawing): constraints to settle, the Update PCB hint, the routing audit,
   the board-size offer and the last step's answer. */
function pcbStatusHTML() {
  const fix = typeof constraintFixHTML === 'function' ? constraintFixHTML() : '';
  const hint = typeof constraintAltiumNoteHTML === 'function' ? constraintAltiumNoteHTML() : '';
  const notices = S && S.routing_audit && Array.isArray(S.routing_audit.notices) ? S.routing_audit.notices : [];
  const o = pcbOutline, mm = v => Math.round(v * 10) / 10;
  const outline = o && o.differs && o.idea && o.pcb && pvAltiumLinked() ? {k: 'pcb:outline', tone: 'warn', label: 'Board size differs from the idea', title: 'The board in Altium is not the size the idea says',
    panel: `<p>The board in Altium is ${mm(o.pcb[0])} × ${mm(o.pcb[1])} mm, the idea says ${mm(o.idea[0])} × ${mm(o.idea[1])} mm.</p><div class="acts">` +
      pcbResizeBtnOr(btn(`Set board to ${mm(o.idea[0])} × ${mm(o.idea[1])} mm`, {size: 'sm', kind: 'line', act: 'pcb-outline-resize', disabled: pvBusy ? true : undefined, title: 'Changes the board outline in the PcbDoc; the file is backed up first and the parts stay where they are'})) + '</div>'} : null;
  const layersChip = o && o.layers_differ && pvAltiumLinked() ? (() => {
    const adds = o.layers === 4 && o.pcb_layers === 2;
    const text = `The project says ${o.layers} copper layers, the board in Altium has ${o.pcb_layers}.` +
      (adds ? (o.parts > 0 ? ' Placing again adds the two inner layers and replaces the current placement.' : ' Placing the parts adds the two inner layers.') : ' This tool cannot take layers out of a board: make a new board, or set the layers on the Idea page.');
    return {k: 'pcb:layers-differ', tone: 'warn', label: 'Layer count differs from the idea', title: 'The board in Altium has a different number of copper layers than the project',
      panel: `<p>${esc(text)}</p>` + (adds ? `<div class="acts">${pvStepBtn('place')}</div>` : '')};
  })() : null;
  return pvStatusRow('pcb', [
    fix ? {k: 'pcb:fix', tone: 'warn', label: 'Constraints to settle', title: 'Placement needs a decision', panel: fix} : null,
    hint ? {k: 'pcb:hint', type: 'info', tone: '', label: 'Update PCB in Altium: keep the holes', title: 'Holes and keep-outs are placed as parts. When the Altium Update PCB offers to remove them, answer No.', panel: '<p>Holes and keep-outs are placed as parts. When the Altium Update PCB offers to remove them, answer No.</p>'} : null,
    pvBusy === 'route' || (pvNote.pcb && pvNote.pcb.step === 'route') ? null : pvRouteChip(S && S.last_route),       // the live answer of a route just run says the same
    notices.length ? {k: 'pcb:audit', type: 'info', tone: '', label: notices.length === 1 ? 'Routing note' : `${notices.length} routing notes`, title: notices[0], panel: notices.map(x => `<p>${esc(x)}</p>`).join('')} : null,
    outline, layersChip, pvResultChip('pcb')]);
}
/* The open panel floats over the drawing (previews.css), so its height is a share of the stage's: the stage height goes to --pv-stage-h (the stage
   never changes size for a panel, so this does not feed back). */
const pvStageSeen = new WeakSet();
function pvStageSync() {
  document.querySelectorAll('.pv').forEach(pv => {
    const st = pv.querySelector(':scope > .pv-stage');
    if (!st) return;
    if (st.offsetHeight) { pv.style.setProperty('--pv-stage-h', st.offsetHeight + 'px'); pv.style.setProperty('--pv-stage-top', st.offsetTop + 'px'); }
    if (!pvStageSeen.has(st) && typeof ResizeObserver === 'function') { pvStageSeen.add(st); new ResizeObserver(() => pvStageSync()).observe(st); }
  });
}
window.addEventListener('resize', pvStageSync);
onAct('pv-panel-close', el => { const p = el.closest('.pv-status-panel'), chip = p && document.querySelector(`[data-act="pv-chip"][aria-controls="${p.id}"]`); if (chip) { chip.click(); chip.focus(); } });
document.addEventListener('keydown', function pvChipEscape(e) {       // Escape closes the open chip panel (like the findings dock) and returns to its chip
  if (e.key !== 'Escape' || e.defaultPrevented || !e.target || !e.target.closest) return;
  let chip = e.target.closest('[data-act="pv-chip"][aria-expanded="true"]');       // an open chip: it closes (inside "more", back to the list)
  if (!chip) {
    let panel = e.target.closest('.pv-status-panel:not([hidden])');
    if (panel && panel.classList.contains('na-more')) panel = panel.querySelector('.na-sub:not([hidden])') || panel;       // the list: its open row first, then the list
    chip = panel ? document.querySelector(`[data-act="pv-chip"][aria-controls="${panel.id}"]`) : null;
  }
  if (!chip && !e.target.closest('input, textarea, select, [contenteditable], dialog, .modal, #chat, .chat-drawer')) {       // a floating panel is open and the focus is on the page (the drawing): Escape closes it
    const open = document.querySelector('.pv > .pv-status-panel:not([hidden])');
    chip = open && document.querySelector(`[data-act="pv-chip"][aria-controls="${open.id}"]`);
  }
  if (!chip) return;
  e.preventDefault();
  chip.click();
  chip.focus();
}, true);
function pvBarHTML(page, extra) {
  const note = pvStepNote(page, true, true);       // only the live run is on the canvas; its answer is a chip in the status row
  return note || extra ? `<div class="pv-bar">${note ? `<div class="pv-bar-main">${note}</div>` : ''}${extra || ''}</div>` : '';
}
/* The layer switches: one "Layers" button on the canvas that opens the list (a checkbox look, the same buttons and toggle-layer as ever).
   The summary says how many are hidden, so a hidden layer is never a mystery. */
function pvLayersHTML(layers) {
  const hidden = layers.filter(l => !pcbLayers[l.value]).length, on = layers.filter(l => pcbLayers[l.value]).map(l => l.value);
  return `<details class="pv-layers" data-pvk="pcb:layers"${pvMoreOpen['pcb:layers'] ? ' open' : ''}><summary title="Show or hide the layers of the board">${icon('layers', 's')}<span>Layers</span>` +
    `<span class="pv-lhid"${hidden ? '' : ' hidden'}>${hidden} hidden</span></summary>${seg(layers, on, {act: 'toggle-layer', label: 'Layers'})}</details>`;
}
const pvMoreOpen = {};       // which "Show ..." toggles of the step notes are open, kept across redraws
document.addEventListener('toggle', e => { const k = e.target && e.target.dataset && e.target.dataset.pvk; if (k) pvMoreOpen[k] = e.target.open; }, true);
/* One summary for a step's note. The head keeps what matters: the first sentence, Altium's own check, the DRC line reduced to the rules
   with violations (and the total), and a partial route's open nets. The "(N warnings: ...)" tail moves into the warnings list (placement
   errors stay in the head), the other segments go behind "Show details". Nothing is dropped, so the board preview keeps its size.
   The two regexes are read by tests/test_ui_findings.py, which runs the same logic on the real strings. */
/* WARN-GROUPS BEGIN */
/* The Place warnings, grouped by the KIND the server made them with (warning_items: [{kind, text}]; scripts/altium/layout.py WARNING_KINDS).
   Only item.kind is read, never the words: a missing or unknown kind is "Other". The requirement group starts open, the others closed. */
const PV_WARN_KINDS = ['requirement', 'needs_parts', 'decap_distance', 'regression', 'holes', 'unchecked', 'chance', 'other'];       // mirrors layout.WARNING_KINDS (tests compare the two)
const PV_WARN_GROUPS = [['requirement', 'Requirements not met'], ['needs_parts', 'Parts to add to the BOM'], ['decap_distance', 'Decoupling distance'],
  ['regression', 'Worse than the previous placement'], ['other', 'Other']];       // holes, unchecked and chance have no group of their own: listed under Other
let pvPlaceWarned = null;       // {project, n}: the number of warnings of this project's last Place answer
const PV_WARN_ROWS = 5;
const PV_WARN_INFORM = ['decap_distance', 'holes', 'chance'];       // these only inform: a Place answer with nothing else is not orange
function pvWarnNeedsYou(items) { return (items || []).some(it => !PV_WARN_INFORM.includes(it && typeof it === 'object' && it.kind ? it.kind : 'other')); }
function groupWarnings(items) {
  const by = {};
  for (const it of items || []) {
    const text = it == null ? '' : typeof it === 'string' ? it : it.text == null ? '' : String(it.text);
    if (!text) continue;
    const kind = it && typeof it === 'object' && PV_WARN_GROUPS.some(g => g[0] === it.kind) ? it.kind : 'other';
    const g = by[kind] || (by[kind] = {kind, count: 0, rows: []});
    g.count++;
    const row = g.rows.find(r => r.text === text);
    if (row) row.n++;
    else {
      const nr = {text, n: 1};
      if (it && typeof it === 'object' && it.ask) nr.ask = String(it.ask);       // the request the row's button sends to the agent
      if (it && typeof it === 'object' && Array.isArray(it.size) && it.size.length === 2) nr.size = it.size;       // the recommended board size
      g.rows.push(nr);
    }
  }
  return PV_WARN_GROUPS.filter(g => by[g[0]]).map(g => Object.assign({title: g[1]}, by[g[0]]));
}
/* the Findings list under the drawing holds the decoupling-distance warnings (the ledger takes them from the Place answer, source "place"): the chip says
   which of its warnings are there too, so its numbers and the list's agree (C24). Every other warning that does not need a decision only informs. */
const PV_WARN_IN_FINDINGS = ['decap_distance'];
const pvPlaceFindings = () => (((S && S.ledger) || {}).items || []).filter(i => i && i.source === 'place' && (i.state === 'open' || i.state === 'student_fixed')).length;       // C3: the open Findings that came from Place
function pvWarnLabel(groups, fromPlace) {
  const cnt = fn => groups.filter(fn).reduce((a, g) => a + g.count, 0);
  const total = cnt(() => true), need = cnt(g => g.kind === 'requirement' || g.kind === 'needs_parts'), inF = cnt(g => PV_WARN_IN_FINDINGS.includes(g.kind)), info = total - need - inF;
  const parts = [need ? `${need} ${need === 1 ? 'needs' : 'need'} you` : '', inF ? `${inF} also in Findings` : '', info && (need || inF) ? `${info} for information` : ''].filter(Boolean);
  const tie = fromPlace > 0 && fromPlace !== inF ? `, Findings lists ${fromPlace} from Place` : '';       // C3: the chip's count and the Findings list are tied in words
  return `Place: ${total} ${total === 1 ? 'warning' : 'warnings'}${parts.length ? ` (${parts.join(', ')})` : ''}${tie}`;
}
function pvWarnGroupsHTML(groups, page, state) {       // state: data-pvk -> open (what the student toggled); nothing toggled = only the requirement group open
  const size = r => !r.size ? '' : typeof btn === 'function' ? ' ' + pcbResizeBtnOr(btn(`Set board to ${r.size[0]} × ${r.size[1]} mm`, {kind: 'line', size: 'sm', act: 'pcb-size-set', w: String(r.size[0]), h: String(r.size[1]), title: 'Changes the board outline to the recommended size'}))
    : ` <button type="button" class="btn line sm" data-act="pcb-size-set" data-w="${esc(r.size[0])}" data-h="${esc(r.size[1])}"><span>Set board to ${esc(r.size[0])} × ${esc(r.size[1])} mm</span></button>`;
  const ask = r => !r.ask ? '' : typeof btn === 'function' ? ' ' + btn('Ask the agent to add them', {kind: 'line', size: 'sm', act: 'ask-agent', ask: r.ask, title: 'Sends this to the agent in the chat'})
    : ` <button type="button" class="btn line sm" data-act="ask-agent" data-ask="${esc(r.ask)}"><span>Ask the agent to add them</span></button>`;
  const li = r => `<li>${esc(r.text)}${r.n > 1 ? ` <span class="pv-x">×${r.n}</span>` : ''}${ask(r)}${size(r)}</li>`;
  const isOpen = (k, dflt) => (state && state[k] !== undefined ? state[k] : dflt) ? ' open' : '';
  return groups.map(g => {
    const k = `${page}:wg:${g.kind}`, ka = `${page}:wa:${g.kind}`, head = g.rows.slice(0, PV_WARN_ROWS), rest = g.rows.slice(PV_WARN_ROWS);
    const all = rest.length ? `<details class="pv-wg-all" data-pvk="${ka}"${isOpen(ka, false)}><summary>Show all ${g.rows.length}</summary><ul>${rest.map(li).join('')}</ul></details>` : '';
    return `<details class="pv-wg" data-pvk="${k}"${isOpen(k, g.kind === 'requirement' || g.kind === 'needs_parts')}><summary>${esc(g.title)} <span class="pv-wg-n">${g.count}</span></summary><ul>${head.map(li).join('')}</ul>${all}</details>`;
  }).join('');
}
/* WARN-GROUPS END */
const PV_TAIL_RE = /\s*\((\d+) warnings?: ([^]*)\)\.?\s*$/;
const PV_DRC_RE = /(Altium DRC(?:, every rule)?: )((?:[A-Za-z][^,()]*(?:\([^,()]*\))? \d+, )+total \d+)( \(clean\))?/g;
function pvSegments(t) {       // split at "; " outside brackets: a parenthesis may hold a "; " of its own
  const out = [];
  let depth = 0, from = 0;
  for (let i = 0; i < t.length; i++) {
    if (t[i] === '(') depth++;
    else if (t[i] === ')') depth = Math.max(0, depth - 1);
    else if (depth === 0 && t[i] === ';' && t[i + 1] === ' ') { out.push(t.slice(from, i)); from = i + 2; }
  }
  out.push(t.slice(from));
  return out;
}
function pvCompact(text, warnings) {
  let t = String(text || '');
  let warns = (warnings || []).map(String);
  const tail = t.match(PV_TAIL_RE);
  if (tail) { t = t.slice(0, tail.index); if (!warns.length) warns = tail[2].split('; ').filter(Boolean); }
  t = t.replace(PV_DRC_RE, (m, lead, list, clean) => {
    const items = list.split(', '), total = items.pop();
    const bad = items.filter(i => !/ 0$/.test(i));
    return lead + (bad.length ? bad.join(', ') + ', ' + total : clean ? 'clean' : total);
  });
  const segs = pvSegments(t), keepRe = /^own check|Altium DRC|^JLC classes|^PARTIAL ROUTE|^kept as you routed/;
  if (segs.length > 1 && (/^Altium\b/.test(t) || segs.some((x, i) => i > 0 && keepRe.test(x)))) {       // a step's own summary ("Altium: ...; own check: ..."): its clauses; a "; " in prose is mid-sentence and never a break
    const keep = (x, i) => i === 0 || keepRe.test(x);
    return {head: segs.filter(keep).map(x => /^kept as you routed/.test(x) ? x.replace(/\.\s.*$/, '').replace(/\.$/, '') : x).join('; '), rest: segs.filter((x, i) => !keep(x, i)).join('; '), warnings: warns};
  }
  const max = 220;
  if (t.length <= max) return {head: t, rest: '', warnings: warns};
  const sp = pvSentenceBreak(t, max);       // 20/12: only at a sentence or paragraph end; none: the whole text, never a cut sentence
  return sp > 0 ? {head: t.slice(0, sp).trim(), rest: t.slice(sp).trim(), warnings: warns} : {head: t, rest: '', warnings: warns};
}
/* The last sentence or paragraph end at or before `max` (the index where the rest starts), 0 when there is none. A sentence ends at . ! ?
   (with a closing quote or bracket) followed by space and a capital, a digit, an opening quote or bracket or a Hebrew letter: "e.g. the",
   "3.3 V" and "R4.1" are no ends. A line break is a paragraph end. */
const PV_SENT_END = /[.!?]["')\]]?(?=\s+["'(\[A-Z0-9\u0590-\u05FF])|\n/g;
function pvSentenceBreak(t, max) {
  let at = 0;
  for (const m of String(t).matchAll(PV_SENT_END)) {
    const end = m.index + m[0].length;
    if (end > max) break;
    if (String(t).slice(end).trim()) at = end;
  }
  return at;
}
const pvLastRun = {};       // per step: the resize and ignoreHand of its last run, so that the retry after "Save board" is the same click
/* C4: Place on a board that already holds placed parts always ends in the replace question. The page knows it (the outline's count of parts), so the
   question comes FIRST, with no progress line flashing before it. Unknown count: the server's own refusal asks, as before. */
const pvAsksFirst = (step, replace, outline) => step === 'place' && !replace && !!outline && outline.parts > 0;
/* 4.4: before that question the server is asked, read only, whether Place would refuse for another reason (a draft schematic, a part not drawn,
   a constraint with no part, footprint errors, the layer count). Such a refusal shows at once, as a refused Place shows it, and nothing is asked.
   A check that fails or cannot be reached never stops Place: the question comes as before and the Place checks everything itself.
   The answer is an object ({can_place, refusal, ...}) so it can carry more later. pvChecking: a second click while it runs does nothing. */
let pvChecking = false;
async function pvPlaceCheck() {       // the whole answer (F5: it also names the parts moved by hand and those not on the board yet), or null
  pvChecking = true;
  try { return (await api('/api/altium/place-check', undefined, {soft: true})) || null; } catch (err) { return null; } finally { pvChecking = false; }
}
const pvRefusalOf = r => r && r.can_place === false && r.refusal && r.refusal.error ? r.refusal : null;
async function pvPlaceRefusal() { return pvRefusalOf(await pvPlaceCheck()); }
/* F5: parts moved by hand in Altium since the last placement: ONE question names them and offers the two ways, each said in one sentence.
   true: keep the other parts (Place with replace, hand moves kept); 'alt': place everything again (ignore_hand); false: Cancel, nothing changes. */
const pvNames = a => a.slice(0, 8).join(', ') + (a.length > 8 ? ` and ${a.length - 8} more` : '');
function pvHandAsk(chk) {
  const hand = chk.hand, missing = Array.isArray(chk.missing) ? chk.missing : [];
  const them = hand.length === 1 ? 'it' : 'them';
  const fresh = !Array.isArray(chk.moved_now) || chk.moved_now.length > 0;       // C54: a move an earlier Place already kept is not told as a new one
  return askConfirm({title: 'Place the parts again?',
    text: `${fresh ? `You moved ${pvNames(hand)} by hand.` : `You placed ${pvNames(hand)} by hand earlier.`} Keep the other parts where they are: ${hand.length === 1 ? 'it stays' : 'they stay'} where you put ${them}, every other part stays too and only a part in ${them === 'it' ? 'its' : 'their'} way or too far from its chip moves` +
      (missing.length ? `, and ${pvNames(missing)} ${missing.length === 1 ? 'is' : 'are'} placed` : '') + '; the routing is removed only if something moves. ' +
      `Place everything again: every part is placed anew, ${pvNames(hand)} too, and the routing is removed.`,
    confirm: 'Keep the other parts where they are', alt: 'Place everything again'});
}
const pvHandOf = chk => chk && Array.isArray(chk.hand) && chk.hand.length ? chk : null;
/* C54: nothing moved since the last Place kept the hand moves: no question. Place runs without replace: the server answers "nothing had to move"
   (the answer offers Place everything again), or, when the board would have to change after all, refuses and the question comes then. */
const pvSettled = chk => !!pvHandOf(chk) && ['moved_now', 'missing', 'flipped'].every(k => Array.isArray(chk[k]) && !chk[k].length);
async function pvRunStep(step, replace, partial, closeAltium, resize, ignoreHand, discardUnsynced, situs) {
  const c = PV_STEPS[step];
  if (pvBusy || pvChecking) return;
  if (pvAsksFirst(step, replace, pcbOutline)) {
    const chk = await pvPlaceCheck();
    if (pvBusy) return;
    const refused = pvRefusalOf(chk);
    if (refused) { await pvFinish(step, refused, false, {replace: false}); return; }
    const hand = ignoreHand ? null : pvHandOf(chk), settled = !!hand && !resize && pvSettled(chk);
    if (settled) {
      // nothing to ask
    } else if (hand) {
      const ans = await pvHandAsk(hand);
      if (!ans || pvBusy) return;
      ignoreHand = ans === 'alt';
    } else {
      const n = pcbOutline.parts;
      const ans = await askConfirm({title: 'Place the parts again?', text: `The board already holds ${n === 1 ? '1 placed part' : n + ' placed parts'}. ` + pvAskOf(step),
        confirm: ignoreHand ? 'Replace the placement, move every part anew' : 'Replace the placement, keep my hand moves'});
      if (!ans || pvBusy) return;
    }
    if (!settled) replace = true;
  }
  pvLastRun[step] = {resize: resize || null, ignoreHand: !!ignoreHand, discardUnsynced: !!discardUnsynced, situs: !!situs, replace: !!replace};
  pvBusy = step;
  pvStartedAt = Date.now();
  pvStall = {key: '', since: 0};
  delete pvNote[c.page];
  renderCenter(true);
  pvPollStart(false);
  let r = null, lost = false;
  try { r = await api(c.url, {replace: !!replace, ...(partial ? {keep_partial: true} : {}), ...(closeAltium ? {close_altium: true} : {}), ...(resize ? {resize} : {}), ...(ignoreHand ? {ignore_hand: true} : {}), ...(discardUnsynced ? {discard_unsynced: true} : {}), ...(situs ? {situs: true} : {})}, {soft: true}); } catch (err) { lost = true; }
  pvPollStop();
  if (r && r.needs_replace && !replace && !lost) {       // C26/C35/C36: something is already there: ONE visible question whose buttons say what happens (no label swap, no second click on the same button)
    pvBusy = ''; pvStartedAt = 0; pvStopping = false;
    renderCenter(true);
    const found = String(r.error || '').replace(/^Altium refused a step: /, '').replace(/; nothing was changed[^]*$/, '').split('. ')[0].replace(/\.$/, '');
    const what = step === 'route' ? (pvKeepsHand() && !ignoreHand ? 'Route again, keep my hand routing' : 'Route again, remove hand routing') : step === 'place' ? (ignoreHand ? 'Replace the placement, move every part anew' : 'Replace the placement, keep my hand moves') : 'Replace the drawing, lose my hand edits';
    const first = r.done_first ? r.done_first + ' ' : '';
    const hand = step === 'place' && !ignoreHand ? pvHandOf(await pvPlaceCheck()) : null;       // F5: the same one question as before the run
    if (hand) {
      const pick = await pvHandAsk(hand);
      if (pick && !pvBusy) return pvRunStep(step, true, partial, closeAltium, resize, pick === 'alt', discardUnsynced, situs);
      return;
    }
    const ans = await askConfirm({title: step === 'route' ? 'Route the board again?' : step === 'place' ? 'Place the parts again?' : 'Draw again?',
      text: first + (found ? found.charAt(0).toUpperCase() + found.slice(1) + '. ' : '') + pvAskOf(step), confirm: what});
    if (ans) return pvRunStep(step, true, partial, closeAltium, resize, ignoreHand, discardUnsynced, situs);
    return;
  }
  await pvFinish(step, r, lost, {replace: !!replace, partial: !!partial});
}
/* The tone of a finished step's note comes from what the step READ BACK, never from "it ran": a design rule check with violations or an
   incomplete report is never green, and a route that left DRC violations is not green either (R2, U3, U2). */
function pvResultTone(step, r) {
  const total = step === 'drc' ? r.total : step === 'route' ? r.drc_total : null;
  if (step === 'drc' && (r.total > 0 || r.unrouted > 0)) {
    const t = r.unrouted > 0 || !r.by_class ? 'bad' : drcClassTone(r.by_class);       // no classes in the answer: never milder than red
    return t === 'bad' || (r.complete !== false && r.drc_complete !== false) ? t : 'warn';       // an incomplete report is never milder than amber
  }
  if ((step === 'drc' || step === 'route') && (r.complete === false || r.drc_complete === false)) return 'warn';
  if (total > 0) return 'warn';
  if (step === 'drc' && (total === undefined || total === null)) return 'warn';       // no total in the answer: nothing says the board is clean
  if (step === 'place' && (r.warnings || []).length) { const inform = Array.isArray(r.warning_items) && r.warning_items.length && !pvWarnNeedsYou(r.warning_items); return inform ? 'ok' : 'warn'; }       // warnings that only inform are not orange
  return (r.warnings || []).length ? 'warn' : 'ok';
}
async function pvFinish(step, r, lost, flags) {      // the answer of a step (from its own POST, or read after a reload): the note, then the pages read again
  const at0 = Date.now();
  const c = PV_STEPS[step];
  pvBusy = '';
  pvStartedAt = 0;
  pvStopping = false;
  const first = r && r.done_first ? r.done_first + ' ' : '';        // a preparation ran and then the step itself stopped
  if (r && r.needs_replace) {
    // never replaced without a second click: the note says what is there and offers it. The first sentence says what is there; the rest is worded for the chat
    const found = r.error.replace(/^Altium refused a step: /, '').replace(/; nothing was changed[^]*$/, '').split('. ')[0].replace(/\.$/, '');       // without the script's own step log
    pvNote[c.page] = {kind: 'warn', text: first + found.charAt(0).toUpperCase() + found.slice(1) + '. ' + pvAskOf(step), replace: step};
  } else {
    if (lost) pvNote[c.page] = {kind: 'bad', text: 'Lost contact with the server while Altium was working. The step may still be running or may have finished: look at the board in Altium, and at the chat for its result, before starting it again.'};
    else if (r && r.gone) pvNote[c.page] = {kind: 'warn', text: 'The step ended while this page was loading, and its answer went to the page that started it. Look at the board in Altium, and at the chat, before starting it again.'};       // ended, not "succeeded": this page never saw the answer
    else if (r && r.stopped) pvNote[c.page] = {kind: 'warn', stopped: true, text: (pvPrepNames(r) ? 'Altium ' + pvPrepNames(r) + '. ' : '') + r.message};       // Stop: "Stopped after <step>; nothing after it ran."
    else if (r && r.outcome && r.outcome.rejected) pvNote[c.page] = {kind: 'warn', text: first + (r.error || r.summary || r.outcome.message || ''), outcome: r.outcome, raw: r.summary_raw || r.error || '', warnings: r.warnings || [], fix: r.warning_fix, from: 0};       // a rejected route always raises: its outcome is shown, with the error text inside it (U4)
    else if (!r || r.error) pvNote[c.page] = {kind: 'bad', text: first + ((r && r.error) || 'no answer from the server'), partial: r && Array.isArray(r.partial_offer) && r.partial_offer.length ? r.partial_offer : undefined, sizeOffer: r && Array.isArray(r.size_offer) && r.size_offer.length === 2 ? r.size_offer : undefined, sizePrimary: !!(r && Array.isArray(r.size_offer) && r.size_offer.length === 2), closeOffer: r && r.close_offer ? r.close_offer : undefined, saveOffer: r && r.save_offer ? {kind: r.save_kind, byHand: r.save_by_hand, step, replace: !!(flags && flags.replace), partial: !!(flags && flags.partial)} : undefined, reloadOffer: r && r.reload_offer ? r.reload_offer : undefined, fullOffer: step === 'place' && r && r.full_offer ? true : undefined};
    else pvNote[c.page] = {kind: pvResultTone(step, r), text: 'Altium: ' + (pvPrepNames(r) ? pvPrepNames(r) + ', then: ' : '') + (r.summary || 'done.'), warnings: r.warnings || [], fix: r.warning_fix, items: Array.isArray(r.warning_items) ? r.warning_items : undefined, sizeOffer: Array.isArray(r.size_offer) && r.size_offer.length === 2 ? r.size_offer : undefined, from: c.page === 'outputs' ? 0 : c.page === 'rules' ? 999 : undefined, step};       // outputs: all warnings are listed; rules: the summary already says each one, so the list adds none
    if (pvNote[c.page] && step === 'place' && r && !r.error && !r.needs_replace) {       // C28: the count of warnings of the last placement; a different count after Place again is explained, not left as a riddle
      const now = Array.isArray(r.warning_items) ? r.warning_items.length : (r.warnings || []).length;
      if (pvPlaceWarned && pvPlaceWarned.project === PROJECT && pvPlaceWarned.n !== now) pvNote[c.page].diff = {was: pvPlaceWarned.n, now, hand: Array.isArray(r.kept_by_hand) && r.kept_by_hand.length > 0};
      pvPlaceWarned = {project: PROJECT, n: now};
    }
    if (pvNote[c.page] && step === 'place' && r && !r.error && r.unchanged) pvNote[c.page].fullOffer = true;       // C54: nothing had to move: the other way is one click away
    if (pvNote[c.page] && step === 'draw' && r && r.unsynced_offer) Object.assign(pvNote[c.page], {kind: 'warn', unsyncedOffer: true});       // saved edits in Altium not taken in: refused before any confirm; Update from Altium, or Draw anyway
    if (pvNote[c.page] && step === 'route' && r && !r.error && Array.isArray(r.kept_by_hand) && r.kept_by_hand.length) pvNote[c.page].ignoreHand = step;       // hand routing was kept: one secondary button to do it all anew (Place asks its one question before the run instead, F5)
    if (pvNote[c.page] && step === 'route' && !(r && r.error) && (r.warnings || []).some(w => String(w).startsWith('crystal rule, open finding'))) {
      Object.assign(pvNote[c.page], {kind: 'warn', replace: 'route', againLabel: 'Route again'});       // R3 / W31: drawn, with the crystal finding open: one click to route again, one to keep it
    }
    if (pvNote[c.page]) { pvNote[c.page].step = step; pvNote[c.page].at = at0; if (r && Array.isArray(r.history) && r.history.length) pvNote[c.page].history = r.history; }       // lets a later success (by button or chat) retire a failure note
    if (step === 'place' && pvNote[c.page]) {       // C25: the Place result is a closed chip of the notice area, opened by a click: its panel never covers the board by itself
      Object.keys(pvMoreOpen).filter(k => k.startsWith(c.page + ':w')).forEach(k => delete pvMoreOpen[k]);       // a new answer starts from the default groups (an unmet requirement first)
      if (pvChipOpen[c.page] === c.page + ':step') pvChipOpen[c.page] = '';
    }
    const nn = pvNote[c.page];       // C36, C40: a refused or failed run opens its answer at once, its buttons on top
    if (nn && (nn.kind === 'bad' || nn.unsyncedOffer || nn.saveOffer || nn.outcome)) pvChipOpen[c.page] = c.page + ':step';
    // a step that failed may still have changed a file (a drawing that does not match the netlist stays on disk): always read again
    try { await refresh(true); } catch (err) { /* the note still says what happened */ }
    if (pvNote[c.page]) pvNoteCause(pvNote[c.page]);       // the cause as the fresh state shows it: the note leaves when that changes (E16)
    if (typeof loadAltium === 'function') loadAltium(true);      // a draw can add a sheet to the project
    svgCache = {key: '', text: ''}; pvSchErr = ''; pcbSvgCache = {key: '', text: ''}; pvPcbErr = '';       // the picture is read again
  }
  if (c.after) c.after();       // the Rules and Outputs pages read what Altium holds again
  renderCenter(true);
}
async function pvResume() {       // once per page load: a step started before a reload is still running, or has left its answer to read
  if (pvResumed) return;
  pvResumed = true;
  let r = null;
  try { r = await api('/api/altium/step-status?take=1', undefined, {soft: true}); } catch (err) { return; }
  if (pvBusy || !r || !PV_STEPS[r.step]) return;
  pvBusy = r.step;
  if (r.started) pvStartedAt = r.started * 1000;
  if (r.running) { pvRun = r; renderCenter(true); pvPollStart(true); }
  else await pvFinish(r.step, r, false);
}
onAct('altium-step', async (el, d, e) => {
  if (el.disabled || !PV_STEPS[d.step]) return;
  const rest = d.step === 'route' && d.partial !== '1' && d.replace !== '1' && d.situs !== '1' ? pvRestOk() : null;
  if (rest) {       // routing all again on a partly routed board: ONE visible question, a button per way, no typed reason
    const ans = await askConfirm({title: 'Route the board again?', text: `${rest.routed} nets are routed and ${rest.open.length === 1 ? '1 net is' : rest.open.length + ' nets are'} still open (${rest.open.join(', ')}). Route the rest keeps the routed nets and takes much less time; Route all again takes them up and routes everything anew (about 20 min).`,
      confirm: 'Route the rest', alt: 'Route all again'});
    if (ans === true) await pvRunStep('route', false, true);
    else if (ans === 'alt') await pvRunStep('route', true);
    return;
  }
  await pvRunStep(d.step, d.replace === '1', d.partial === '1', false, null, d.ignorehand === '1', d.discardunsynced === '1', d.situs === '1');
});
/* C32 -> E2E 20/12 #1: a Next that names a step (Route the board, Place parts, Draw in Altium ...) is pressed on its page by shell.js
   nextRunPress: the page's own altium-step button, with its own questions. No second copy of the run lives here. */
onAct('alt-update-now', () => { const b = document.querySelector('[data-alt-update]'); if (b) b.click(); else toast('The saved changes show in the bar at the top: press Update from Altium there.'); });       // the banner's own button (altiumsync.js)
onAct('altium-save-board', async (el, d) => {       // the click is the consent: Altium saves the board (nothing is lost), then the step runs again
  if (el.disabled || pvBusy || !PV_STEPS[d.step]) return;
  const r = await api('/api/altium/save-board', d.savekind === 'sheets' ? {kind: 'sheets'} : {}, {soft: true});
  if (!r || r.error) { const t = (r && r.error) || "Couldn't save in Altium."; if (!naFail(t)) toast(t, null, {bad: true}); return; }
  const last = pvLastRun[d.step] || {};
  await pvRunStep(d.step, d.replace === '1', d.partial === '1', false, last.resize, d.ignorehand === '1' || !!last.ignoreHand, !!last.discardUnsynced, !!last.situs);       // the same click as the refused one (resize and ignoreHand as it was)
});
/* F5 B: "Back to the previous placement" in the Place result, shown while the server knows a real earlier placement (S.previous_placement, also after a reload). */
onAct('altium-place-back', async el => {
  if ((el && el.disabled) || pvBusy || pvChecking) return;
  let prev = null;
  try { prev = await api('/api/altium/previous-placement', undefined, {soft: true}); } catch (err) { prev = null; }
  if (!prev || !prev.offer) { toast('There is no earlier placement to go back to.'); return; }
  if (prev.changed && !(await askConfirm({title: 'Back to the previous placement?',
    text: `The board changed after that placement: going back removes ${prev.what}. The board as it is now is copied to the backup folder of the project first, and the same button brings it back.`,
    confirm: 'Go back'}))) return;
  if (pvBusy || pvChecking) return;
  pvChecking = true;       // a second click (or a step button) does nothing while Altium puts the board back
  pvNote.pcb = {kind: 'ok', text: 'Altium is putting the earlier board back (about half a minute)...', step: 'place', at: Date.now(), waiting: true};       // live 17/12: 35 s with nothing on screen
  renderCenter(true);
  let r = null;
  try { r = await api('/api/altium/place-back', prev.changed ? {changed_ok: true} : {}, {soft: true}); } catch (err) { r = null; } finally { pvChecking = false; }
  pvNote.pcb = r && !r.error ? {kind: 'ok', text: r.message, warnings: [], step: 'place', at: Date.now()}
    : {kind: 'bad', text: (r && r.error) || 'no answer from the server', step: 'place', at: Date.now()};
  try { await refresh(true); } catch (err) { /* the note still says what happened */ }
  pcbSvgCache = {key: '', text: ''}; pvPcbErr = '';
  renderCenter(true);
});
onAct('altium-reload-board', async (el, d) => {       // the click is the consent: Altium closes the board without saving, the file on disk stays
  if (el.disabled || pvBusy) return;
  const r = await api('/api/altium/reload-board', {kind: d.kind2 === 'sheet' ? 'sheet' : 'board'}, {soft: true});
  if (!r || r.error) { const t = (r && r.error) || "Couldn't reload the board."; if (!naFail(t)) toast(t, null, {bad: true}); return; }
  Object.keys(pvNote).forEach(k => { if (pvNote[k] && pvNote[k].reloadOffer) delete pvNote[k]; });
  toast(r.message || 'Reloaded from disk: the document is open in Altium again.');
  renderCenter(true);
});
/* The click is the consent, after a plain warning: unsaved work in Altium is lost. The retry is the same click as the one that hung (pvLastRun). When it
   replaces what is on the board (Place on a board that holds placed parts: pvAsksFirst; or the hung run was already a replace), that is said in this
   ONE question and pvRunStep is told replace, so it does not ask a second time. */
function pvCloseRetryAsk(step, d, outline, last) {
  const docs = String(d.docs || '').split('|').filter(Boolean);
  const which = 'Altium process ' + (d.pid || '?');
  const n = pvAsksFirst(step, false, outline) ? outline.parts : 0;
  const replace = n > 0 || !!(last && last.replace);
  const ask = step === 'place' && last && last.ignoreHand
    ? 'Replacing removes the copper on the board and places every part anew, the parts you moved by hand too. The file as it is now is copied to the backup folder of the project first.'
    : pvAskOf(step);
  const also = replace ? ' ' + (n ? `The board holds ${n === 1 ? '1 placed part' : n + ' placed parts'}, and the new placement replaces it. ` : '') + ask : '';
  const place = replace && step === 'place';
  return {replace, title: place ? 'Close Altium and place the parts again?' : 'Close Altium and retry?', no: false,
    yes: place ? 'Close Altium, replace the placement' : 'Yes, close Altium and retry',
    list: [which + (docs.length ? ' - open now: ' + docs.join(', ') : (d.known === '1' ? ' - no document is open in it' : ' - could not read which documents are open'))],
    text: 'Altium is not responding. Closing it loses any work in it that you have not saved. Altium is then opened again and this step runs again.' + also};
}
onAct('altium-close-retry', async (el, d, e) => {
  if (el.disabled || pvBusy || pvChecking || !PV_STEPS[d.step]) return;
  const last = pvLastRun[d.step] || {};
  if (d.step === 'place') {       // 4.4: an unrelated refusal comes before the question here too (the check needs no Altium)
    const refused = await pvPlaceRefusal();
    if (pvBusy) return;
    if (refused) { await pvFinish(d.step, refused, false, {replace: false}); return; }
  }
  const q = pvCloseRetryAsk(d.step, d, pcbOutline, last);
  const pick = await askChoice(q);
  if (pick !== true || pvBusy) return;
  await pvRunStep(d.step, q.replace, false, true, last.resize, last.ignoreHand, last.discardUnsynced, last.situs);
});
onAct('altium-step-stop', async (el, d, e) => {       // the run ends before its next step; the answer arrives through the same path as any run
  if (!pvBusy || pvStopping) return;
  pvStopping = true;
  renderCenter(true);
  try {
    const r = await api('/api/altium/step-stop', {}, {soft: true});
    if (r && r.error) { pvStopping = false; renderCenter(true); }       // 409: it had ended already; its answer is on the way
  } catch (err) { pvStopping = false; renderCenter(true); }
});
onAct('altium-step-dismiss', async (el, d, e) => {
  delete pvNote[d.page];
  if (S && S.board_check && d.page === 'pcb') pvSeedGone.pcb = S.board_check.ts;
  if (S && S.last_place && d.page === 'pcb') pvSeedGone['pcb:place'] = S.last_place.ts;
  if (S && S.route_rest && d.page === 'pcb') pvSeedGone['pcb:rest'] = (S.route_rest.open || []).join(',');
  renderCenter(true);
});

/* Altium's own Compile / ERC messages (S.erc, from erc_results.public: the server read the report file Altium wrote). It is marked as coming
   from Altium, apart from our own checks. A count is shown ONLY when the report was read in full (e.counts); a failed or partly read run
   says "unchecked", never "clean". The bold title is the answer, the Details expander holds what Altium said, message by message. */
const ERC_MAX_ROWS = 300;
/* N8 (C23): one plain meaning per ERC rule kind (Altium's own rule name, never a part or net name): real, cosmetic, or not classified. An unknown kind is
   never guessed at. The first matching entry wins. */
const ERC_MEANING = [
  [/only one pin/i, 'Real, unless the pin is not used: nothing else is on this net. Connect it, or mark the pin No ERC / NC.'],
  [/no driving source/i, 'Real: an input pin on this net has nothing driving it, so it floats. Connect a driver, or a pull-up or pull-down resistor to set its level.'],
  [/duplicate (component )?designator/i, 'Real: two parts share one designator, so the board and the BOM mix them up.'],
  [/^unconnected /i, 'Real: it is attached to nothing, so it connects nothing.'],
  [/^floating /i, 'Real: it touches no wire, so it connects nothing. Attach it or delete it.'],
  [/off[ -]grid/i, 'Mostly cosmetic: the object is off the grid. It can still miss a connection: check it if a wire does not connect.'],
  [/out of date/i, 'Cosmetic: the library part has a newer revision. It does not change the netlist.'],
];
const ercMeaning = r => { const k = String((r && (r.kind || r.message)) || ''); const m = ERC_MEANING.find(x => x[0].test(k)); return m ? m[1] : "Not classified here: read Altium's message."; };
onAct('erc-ask-fix', (el, d) => {
  if (typeof showChat === 'function') showChat();
  setView('chat');
  send(`Altium's ERC says: "${d.msg}"${d.where ? ` (${d.where})` : ''}. Say in one line whether it is real, then fix it in the schematic, or tell me exactly what to change.`, {ctx: null, generated: true});
});
function ercDetailsHTML(e) {
  const rows = (e.rows || []).slice(0, ERC_MAX_ROWS);
  const lead = [];
  if (e.error) lead.push(`<p>${esc(e.error)}</p>`);
  for (const w of e.warnings || []) if (!e.error || !String(e.error).includes(w)) lead.push(`<p>${esc(w)}</p>`);
  const tbl = rows.length ? `<div class="tbl-wrap"><table class="tbl dense"><thead><tr><th>Level</th><th>What Altium says</th><th>Where</th></tr></thead><tbody>` +
    rows.map(r => `<tr><td><span class="tag ${r.level === 'error' ? 'bad' : 'warn'}">${esc(r.level === 'error' ? 'Error' : 'Warning')}</span></td><td dir="auto">${esc(r.message)}<div class="muted">${esc(ercMeaning(r))}</div>${btn('Ask the agent to fix this', {kind: 'link', size: 'sm', act: 'erc-ask-fix', msg: String(r.message || '').slice(0, 200), where: [r.document, r.object].filter(Boolean).join(' · ')})}</td>` +
      `<td>${esc([r.document, r.object, r.location].filter(Boolean).join(' · '))}</td></tr>`).join('') + `</tbody></table></div>` : '';
  const more = (e.rows || []).length > ERC_MAX_ROWS ? `<p class="muted">${esc(`${(e.rows || []).length - ERC_MAX_ROWS} more are in Altium's report.`)}</p>` : '';
  const lv = e.levels_from === 'project' ? `<p class="muted">The levels are the ones set in the project's Electrical Rules Check options.</p>` : e.levels_from ? `<p class="muted">The project has no Electrical Rules Check options of its own: Altium's defaults were used.</p>` : '';
  return lead.join('') + tbl + more + lv;
}
/* The status row (one line of small chips, the drawing's own inset): each chip is a real button (aria-expanded) that opens its details under the
   row. Nothing takes a box while all is fine or only informational. A chip is {k, tone, label, title, panel} (panel = the HTML it opens) or {k, label, page}
   (a link to the page the note belongs to); pvStatusRow() draws them. Tone: only a real problem is amber/red; informational counts stay neutral. */
const pvChipId = naChipId;
const pvChipOpen = NA_OPEN;       // page -> the key of the chip whose details are open (kept across redraws)
const pvStatusRow = noticeArea;       // kit.js: ONE notice area for every page; the previews' status row is the same function
onAct('pv-chip', el => { pvStageSync(); naToggle(el); });       // kit.js: one panel at a time, a chip of the "more" list keeps the list open
function ercHTML() {       // the chip of Altium's own check
  if (!pvAltiumLinked()) return null;
  const e = S && S.erc;
  const from = '<span class="tag" title="Read from the report file Altium itself writes. It is not one of our own checks.">From Altium</span> ';
  if (!e) return {k: 'sch:erc', type: 'check', tone: '', label: 'ERC not run yet', title: "Altium's own electrical rules check has not run", panel: `<p>${from}Altium's own check of the schematic (Compile / ERC) has not run yet. <b>Check in Altium</b> shows what it says.</p>`};
  const when = e.ts && typeof outAgo === 'function' ? outAgo(/^\d+$/.test(String(e.ts)) ? new Date(Number(e.ts)).toISOString() : String(e.ts)) : '';
  let tone = '', title, label;
  if (!e.counts) { tone = 'bad'; title = "Electrical rules check could not be read: the schematic is not counted as checked"; label = 'ERC unreadable'; }
  else if (e.state === 'clean') { tone = 'ok'; title = "Electrical rules check: no violations"; label = 'ERC clean'; }
  else { tone = e.counts.errors ? 'bad' : ''; title = `Electrical rules check: ${plural(e.counts.errors, 'error')}, ${plural(e.counts.warnings, 'warning')}`; label = `ERC ${plural(e.counts.errors, 'error')} · ${plural(e.counts.warnings, 'warning')}`; }
  let tail = '';
  if (e.stale) { tone = tone === 'ok' ? 'warn' : tone; tail = ' The schematic changed since: check it again.'; label += ' (out of date)'; }
  else if (when) tail = ' ' + when + '.';
  const needs = !!(e.error || (e.warnings || []).length || (e.rows || []).length);
  return {k: 'sch:erc', fact: 'erc', type: 'check', tone, label, title, panel: `<p>${from}<b>${esc(title)}.</b>${esc(tail)}</p>${needs ? ercDetailsHTML(e) : ''}`};
}
onAct('ask-agent', (el, d) => {       // one click: the prefilled request goes to the agent through the chat's own send
  if (!d.ask) return;
  if (typeof showChat === 'function') showChat();
  setView('chat');
  send(d.ask, {ctx: null, generated: true});
});
/* an empty page is never a dead end: with an idea written, one click asks the agent for this page's work; with nothing written yet, it opens the chat to type in */
function startHereBtn(label, ask) {
  const idea = (typeof S !== 'undefined' && S && S.idea) || {};
  return (idea.goal || '').trim() || (idea.agreed || []).length ? btn(label, {kind: 'line', act: 'ask-agent', ask, title: 'Sends this to the agent in the chat'})
    : btn('Describe it in the chat', {kind: 'line', act: 'chat-describe', title: 'Opens the chat: say in a sentence what the board does'});
}
onAct('chat-describe', () => {
  if (typeof showChat === 'function') showChat();
  setView('chat');
  const box = document.getElementById('input');
  if (box) box.focus();
});
onAct('sch-ask-draw', () => {
  if (typeof showChat === 'function') showChat();
  setView('chat');
  send('Draw the schematic from the approved parts.', {ctx: null, generated: true});
});
const SCH_LIMITS = 'Not drawn automatically yet: a part whose library symbol is split into several separate blocks (for example a chip drawn as a power block and a signal block), and a circuit too big for one A4 sheet (it is refused with a plan to split it). Wires that run between two sheets are not drawn either. For these, draw that part by hand in Altium.';
const PCB_LIMITS = 'Not yet: the router is for small 2- and 4-layer boards (inner planes for ground and power), routes only the USB D+/D- pair coupled, and controls no impedance or other pairs.';
const pvRealSheets = () => sheetCounts().total;       // the server's count (stage_sheets): the plan's sheets, else Altium's; one number on every page
/* The tabs read the same way for every sheet ("Main · Power, USB and MCU", "02 · Sensors and storage"), the main sheet (no number) first, then the numbered ones in order. */
const pvSheetOrder = sheets => sheets.map((s, i) => [s, i]).sort((a, b) => {
  const na = pvSheetNum(a[0]), nb = pvSheetNum(b[0]);
  return (na ? 1 : 0) - (nb ? 1 : 0) || (na && nb ? Number(na) - Number(nb) : 0) || a[1] - b[1];
}).map(x => x[0]);
/* N5 (C20): with no netlist sheet Draw cannot run: it is disabled with the reason and the page's one step is the button that asks the agent.
   The same reasons, word for word, are what the agent is told (serve.py step_buttons). */
const PV_DRAW_NO_NETLIST = 'There is no netlist sheet yet: ask the agent to write the schematic first.';
const PV_PLACE_TARGETS = 'Pick the part of each constraint listed on the Layout page first';
function pvDrawActions() {
  if (pvNetlistSheets().length) return pvStepBtn('draw');
  return btn('Ask the agent to write the schematic', {kind: 'pri', act: 'sch-ask-draw', title: 'Sends this to the agent in the chat: it writes the schematic from the approved parts'}) +
    pvStepBtn('draw', {disabled: true, title: PV_DRAW_NO_NETLIST});
}
function schHTML(container) {
  const sheets = pvSheetOrder(S.sheets || []);
  if (!sheets.length) {
    // Parts approved: they ARE chosen, so the empty state names the one real next step (the agent draws the example sheets when asked,
    // runtime/AGENTS.md "Schematic:") and does it with the chat's own send. No parts yet is no reason to wait: the sheet and its parts come together.
    const parts = (S.bom || []).some(l => !l.dnp && !l.nobuy);
    const ask = parts ? btn('Ask the agent to draw the schematic', {kind: 'pri', act: 'sch-ask-draw', 'first-step': '1', title: 'Sends this to the agent in the chat: it draws the example sheets from the approved parts'}) : startHereBtn('Ask the agent to draw the schematic', 'Draw the schematic for the idea as it is now, and propose its parts with it.');
    return `<div class="pv">${viewHeader({title: 'Schematic'})}${emptyState('No schematic yet', parts ? 'The parts are chosen. Ask the agent to draw the example sheets from them.' : 'You can start here. Tell the agent what the circuit does: it writes the sheet and proposes the parts with it.', ask, SCH_LIMITS)}</div>`;
  }
  if (!sheetId || !sheets.find(s => s.id === sheetId)) pvSetSheet(sheets[0].id);
  const fresh = svgCache.text && svgCache.key.startsWith(sheetId + '|');
  const inner = fresh ? svgCache.text
    : pvSchErr ? `<div class="pv-note">${errorLine('draw the schematic', pvSchErr, btn('Try again', {size: 'sm', act: 'sch-retry'}))}</div>`
    : `<div class="pv-note">${loadingLine('Drawing the schematic')}</div>`;
  const tabs = sheets.length > 1 ? `<div class="pv-tabs" role="tablist" aria-label="Sheets">${sheets.map(s =>
    `<button type="button" role="tab" class="pv-tab" aria-selected="${s.id === sheetId}" tabindex="${s.id === sheetId ? 0 : -1}" data-act="sch-sheet" data-sheet="${esc(s.id)}" title="${esc(pvSheetLabel(s) + (s.altium ? ' (read from Altium)' : ' (plan)'))}">${esc(pvTabLabel(s, sheets))}</button>`).join('')}</div>` : '';
  return `<div class="pv" data-pv="sch">` +
    viewHeader({title: 'Schematic', meta: metaLine([{n: pvRealSheets(sheets), label: pvRealSheets(sheets) === 1 ? 'sheet' : 'sheets'}, ...(S.net_count ? [{n: S.net_count, label: (S.net_count === 1 ? 'net' : 'nets') + (S.net_has_nc ? ' (incl. NC)' : ''), title: S.net_has_nc ? 'One of the nets is the no-connect name NC' : ''}] : [])]), actions: pvDrawActions() + pvStepBtn('erc')}) +
    pvStatusRow('sch', [pvDraftNote(), pvRedrawNote(sheets), ercHTML(), mcpChecksHTML(), typeof outBlockNote === 'function' ? outBlockNote('sch') : null, typeof outNcChip === 'function' ? outNcChip() : null, pvResultChip('sch')], '× = no connect') + tabs +
    `<div class="pv-stage"><div class="pv-canvas sch-canvas" id="schwrap" tabindex="0" aria-label="Schematic sheet ${esc(sheetId)}, drawn from the netlist (a grey cross on a pin means no connect). Ctrl+scroll or the + and - buttons zoom, drag to pan.">${inner}</div>${pvZoomHTML('sch')}${pvBarHTML('sch')}</div></div>`;
}
/* Offline second-opinion schematic checks (S.mcp_checks, ported from altium-mcp: drafting, hierarchy, netlist diff).
   Information only, never blocking. A file that could not be read is listed as "not read" with the reason. */
const MCP_CHECK_LABELS = {schematic_check: 'Drafting', hierarchy_check: 'Hierarchy', netlist_diff: 'Netlist diff'};
function mcpChecksDetailsHTML(m) {
  const unreadRows = (m.not_read || []).map(u => ({
    check: u.check || 'Offline',
    message: `${u.file || 'file'}: not read (${u.reason || 'unreadable file'})`,
    evidence: u.file || '',
  }));
  const otherRows = (m.findings || []).filter(f => f.id !== 'mcp_not_read');
  const rows = unreadRows.length
    ? unreadRows.concat(otherRows).slice(0, Math.max(ERC_MAX_ROWS, unreadRows.length))
    : (m.findings || []).slice(0, ERC_MAX_ROWS);
  if (!rows.length) return '';
  const tbl = `<div class="tbl-wrap"><table class="tbl dense"><thead><tr><th>Check</th><th>Finding</th><th>Where</th></tr></thead><tbody>` +
    rows.map(f => `<tr><td><span class="tag">${esc(MCP_CHECK_LABELS[f.check] || f.check || 'Offline')}</span></td>` +
      `<td dir="auto">${esc(f.message)}</td><td>${esc(f.evidence || f.sheet || '')}</td></tr>`).join('') + `</tbody></table></div>`;
  const total = (m.counts && m.counts.total) || rows.length;
  const more = total > rows.length ? `<p class="muted">${esc(`${total - rows.length} more findings in the log.`)}</p>` : '';
  return tbl + more;
}
function mcpChecksHTML() {       // the chip of the offline check
  const m = S && S.mcp_checks;
  if (!m) return null;
  const c = m.counts || {};
  const total = c.total || (m.findings || []).length;
  const unread = c.not_read || (m.not_read || []).length;
  const title = !total && !unread
    ? `Schematic offline check: no drafting or hierarchy findings (${plural((m.checked_sheets || []).length, 'sheet')})`
    : `Schematic offline check: ${plural(total, 'finding')}${unread ? ` (${unread} not read)` : ''}`;
  const tail = ' Information only (never blocks).';
  const label = !total && !unread ? 'Offline check clean' : `Offline check ${total}${unread ? ` (${unread} not read)` : ''} (info)`;
  const tag = '<span class="tag" title="Independent offline check on the saved schematic files (information only, never blocking).">Offline check</span> ';
  return {k: 'sch:mcp', type: 'check', tone: unread ? 'warn' : !total ? 'ok' : '', label, title,
    panel: `<p>${tag}<b>${esc(title)}.</b>${esc(tail)}</p>${(total || unread) ? mcpChecksDetailsHTML(m) : ''}`};
}
// a drawn sheet that holds placeholder parts (a rectangle with the netlist's pins, no library symbol yet): one line, the same words as the stage's
const pvDraftNote = () => S && S.draft && S.draft.text ? {k: 'sch:draft', tone: 'warn', label: 'Placeholder parts', title: S.draft.text, panel: `<p>${esc(S.draft.text)}. Build the library, then draw again to replace them.</p>`} : null;
// a drawn sheet whose title note about pins no longer matches the data (store.redraw_needed)
function pvRedrawNote(sheets) {
  const old = sheets.filter(s => s.redraw_needed).map(s => s.id);
  const t = `${old.length === 1 ? 'Sheet' : 'Sheets'} ${old.join(', ')}: the pin note in the title block is out of date. It changes the next time the sheet is drawn; nothing needs redrawing for it.`;
  return old.length ? {k: 'sch:redraw', tone: '', label: 'Pin note out of date', title: t, panel: `<p>${esc(t)}</p>`} : null;
}
// S.rev changes with every file the picture is drawn from (the netlist, the BOM log, the proposals): an approved card redraws "pending approval" away
const pvSheetKey = () => sheetId + '|' + ((S && S.rev) || '') + '|' + JSON.stringify(lines().map(l => [l.key, l.mpn, l.value, l.dnp])) + JSON.stringify((S.sheets || []).map(s => Object.keys(s.parts || {}).length));
async function loadSheet(container) {
  if (!S || !S.sheets || !S.sheets.length) return;
  if (!sheetId || !S.sheets.find(s => s.id === sheetId)) pvSetSheet(S.sheets[0].id);
  const id = sheetId, key = pvSheetKey();
  if (svgCache.key === key && svgCache.text) { afterSheet(); return; }
  if (pvSchBusy === key) return;                            // one request per picture
  pvSchBusy = key;
  try {
    const r = await fetch('/api/sheet.svg?' + q({sheet: id}));
    if (!r.ok) throw new Error(r.status === 404 ? 'the sheet was not found' : 'the server answered ' + r.status);
    svgCache = {key, text: await r.text()};
    pvSchErr = '';
  } catch (err) {
    svgCache = {key: '', text: ''};
    pvSchErr = err.message || 'no answer';
  } finally { pvSchBusy = ''; }
  const w = $('#schwrap');
  if (!w || sheetId !== id) return;
  if (pvSchErr) w.innerHTML = `<div class="pv-note">${errorLine('draw the schematic', pvSchErr, btn('Try again', {size: 'sm', act: 'sch-retry'}))}</div>`;
  else { w.innerHTML = svgCache.text; afterSheet(); }
}
function afterSheet() {
  const wrap = $('#schwrap');
  if (!wrap) return;
  initZoomPan(wrap, schZoom);
  pvStageSync();
  pvBind(wrap, 'sch');
  const svg = wrap.querySelector('svg');
  if (!svg) return;
  for (const g of svg.querySelectorAll('g.part')) {
    if (!g.querySelector(':scope > rect.hlbox')) {         // the box that shows hover and selection around a part
      let b = null;
      try { b = g.getBBox(); } catch (e) { /* not displayed yet: the next call draws it */ }
      if (b && b.width) {
        const r = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
        r.setAttribute('x', b.x - 6); r.setAttribute('y', b.y - 6); r.setAttribute('width', b.width + 12); r.setAttribute('height', b.height + 12);
        r.setAttribute('rx', 6); r.setAttribute('class', 'hlbox'); g.insertBefore(r, g.firstChild);
      }
    }
    g.setAttribute('role', 'button'); g.setAttribute('tabindex', '0'); g.setAttribute('aria-label', pvLabel(g.dataset.ref));
  }
  // the netlist renderer draws a net name as plain text: tag it, so a net can be picked and highlighted there too
  svg.querySelectorAll('text.net, text.pwr, text.pwr3, text.gt').forEach(t => { if (!t.dataset.net) t.dataset.net = t.textContent.trim(); });
  svg.querySelectorAll('g.net-label, g.power-port, g.port').forEach(g => { g.setAttribute('role', 'button'); g.setAttribute('aria-label', 'Net ' + (g.dataset.net || g.textContent.trim())); });
  applyFocus();
  updateZoomTransform(wrap, schZoom);
  pvRunReveal('sch');
}

/* ---------- layout (PCB) ---------- */
const pcbKey = () => PROJECT + '|' + (ALTIUM_DATA?.linked?.project_file || '') + '|' + (ALTIUM_DATA?.linked?.pcb_file || '');
// the picture says the linked PcbDoc is not there: no board check can be run or trusted, so no page shows one as a result
const pcbFileGone = () => !!(pcbSvgCache && pcbSvgCache.text && pcbSvgCache.text.includes('data-missing-pcb='));
const pvNoPcb = text => typeof text === 'string' && (text.includes('Settings to view PCB') || text.includes('No Altium .PcbDoc linked'));
// The picture, once per project. The inspector asks for it too (the pads tell which parts touch a net).
function pcbText() {
  const key = pcbKey();
  if (pcbSvgCache.key === key && pcbSvgCache.text) return Promise.resolve(pcbSvgCache.text);
  if (pcbFetching && pcbFetching.key === key) return pcbFetching.p;
  const p = fetch('/api/preview/pcb.svg?' + q()).then(async r => {
    if (!r.ok) throw new Error(r.status === 404 ? 'not found' : 'the server answered ' + r.status);
    const text = await r.text();
    pcbSvgCache = {key, text};
    return text;
  }).finally(() => { if (pcbFetching && pcbFetching.p === p) pcbFetching = null; });
  pcbFetching = {key, p};
  return p;
}
function formatPcbPreview(raw) {
  if (!raw) return `<div class="pv-note">${loadingLine('Drawing the layout')}</div>`;
  if (pvNoPcb(raw)) {
    const linked = raw.match(/data-linked-project="([^"]*)"/);
    if (linked) {                    // linked, but the project has no PcbDoc yet: say that, not "not linked"
      const name = linked[1].replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&#x27;/g, "'");
      // the link points at files that are not on this computer (the project was made on another machine): the PcbDoc may well exist there
      if (ALTIUM_DATA && ALTIUM_DATA.linked && ALTIUM_DATA.linked.exists === false) {
        return `<div class="pcb-empty-state">${emptyState('The Altium files are not on this computer', `${name.split(/[\\/]/).pop()} is linked, but its files are not on this computer, so the layout cannot be shown here. Open the project on the computer that has it, or in Settings change the link to a project that is on this one.`, btn('Open Settings', {kind: 'line', page: 'settings'}), PCB_LIMITS)}</div>`;
      }
      // the link or the .PrjPcb names a PcbDoc and it is gone (moved, renamed, deleted): say where it was looked for, never "create a new board"
      const gone = raw.match(/data-missing-pcb="([^"]*)"/);
      if (gone) {
        const where = gone[1].replace(/&amp;/g, '&').replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&#x27;/g, "'");
        return `<div class="pcb-empty-state">${emptyState('The PCB file is not there', `${name} is linked, but its PCB file is missing. Looked for: ${where}. If you moved or renamed it, put it back under that name, or in Altium add it to the project (Project > Add Existing to Project), save, and come back here.`, btn('Open Settings', {kind: 'line', page: 'settings'}), PCB_LIMITS)}</div>`;
      }
      return `<div class="pcb-empty-state">${emptyState('No PCB file in the project yet', `${name} is linked but has no .PcbDoc. In Altium: File > New > PCB, save it in the project, then come back here.`, '', PCB_LIMITS)}</div>`;
    }
    return `<div class="pcb-empty-state">${emptyState('No PCB linked', 'Link an Altium project that has a PcbDoc to see the layout here.', btn('Link a project', {kind: 'pri', act: 'pv-link'}) + btn('Create an Altium project', {act: 'altium-create'}), PCB_LIMITS)}</div>`;
  }
  return raw;
}
// the placement plan, or null when it holds nothing
function pvPlan() {
  const p = S.placement_plan;
  if (!p || typeof p !== 'object') return null;
  const n = k => Array.isArray(p[k]) ? p[k].length : 0;
  return n('groups') || n('keep_outs') || n('critical_nets') ? p : null;
}
function pcbHasLayer(svgText, id) {
  if (!svgText) return false;
  const m = svgText.match(new RegExp(`<g id="pcb-layer-${id}"[^>]*>([\\s\\S]*?)</g>`));
  return m ? m[1].trim().length > 0 : false;
}
function pcbLayerList(svgText, plan) {
  const all = [
    {value: 'top-copper', label: 'Top copper'},
    {value: 'bottom-copper', label: 'Bottom copper'},
    {value: 'inner', label: 'Inner'},
    {value: 'vias', label: 'Vias'},
    {value: 'silk-top', label: 'Silkscreen top'},
    {value: 'silk-bottom', label: 'Silkscreen bottom'},
    {value: 'outline', label: 'Outline'},
  ];
  const active = svgText
    ? all.filter(l => pcbHasLayer(svgText, l.value))
    : all.filter(l => l.value !== 'inner' && l.value !== 'silk-bottom');
  if (plan) active.push({value: 'plan', label: 'Plan'});
  return active;
}
/* R06: which net is the plane on each inner layer of a 4 layer board. One select per layer ("Automatic" or a net, supply/ground first), saved
   at once through /api/board/planes; the router's "plane choice not used: reason" lines show in the same row. */
let pvPlanes = null, pvPlanesProject = '';
function planesHTML() {
  const b = S.board || {};
  if (Number(b.layers) !== 4) return '';
  const p = pvPlanes && pvPlanesProject === PROJECT ? pvPlanes : null;
  if (!p) return '<div class="pv-planes" aria-label="Inner layer planes"><span class="muted">Planes: not loaded</span></div>';
  const opt = (v, cur, label) => `<option value="${esc(v)}"${v === cur ? ' selected' : ''}>${esc(label || v)}</option>`;
  const sel = (lay, label) => {
    const cur = p && p.assigned ? (p.assigned[lay] || '') : '';
    const nets = p && Array.isArray(p.nets) ? p.nets : [];
    const list = cur && !nets.includes(cur) ? [cur].concat(nets) : nets;
    return `<label class="plane-pick">${esc(label)} <select class="in plane-select" data-layer="${lay}" aria-label="${esc(label)} plane net">${opt('', cur, 'Automatic')}${list.map(n => opt(n, cur)).join('')}</select></label>`;
  };
  const warn = p && Array.isArray(p.warnings) && p.warnings.length ? `<span class="plane-warn" role="status">${p.warnings.map(esc).join('; ')}</span>` : '';
  return `<div class="pv-planes" aria-label="Inner layer planes"><span class="muted">Planes</span>${sel('mid1', 'Mid-Layer 1')}${sel('mid2', 'Mid-Layer 2')}${warn}</div>`;
}
async function planesLoad() {
  const root = $('.pv[data-pv="pcb"]');
  if (!root || Number((S.board || {}).layers) !== 4) return;
  let r = null;
  try { r = await api('/api/board/planes', undefined, {soft: true}); } catch (e) { r = null; }
  pvPlanes = r && !r.error ? r : null;       // an error answer is not a setting: the row says "not loaded" instead of guessing Automatic
  pvPlanesProject = PROJECT;
  const old = root.querySelector('.pv-planes');
  if (old) old.outerHTML = planesHTML();
}
onChange(t => t.classList && t.classList.contains('plane-select'), async e => {
  const sel = e.target;
  const planes = {};
  planes[sel.dataset.layer] = sel.value;
  try {
    const r = await api('/api/board/planes', {planes});
    if (pvPlanes) { pvPlanes.assigned = r.plane_nets || {}; pvPlanes.warnings = []; }      // the next route says again whether the choice can be used
    toast(sel.value ? 'Plane set: ' + sel.value : 'Plane set to automatic');
  } catch (err) {
    if (err instanceof TypeError) {
      sel.value = (pvPlanes && pvPlanes.assigned && pvPlanes.assigned[sel.dataset.layer]) || '';       // nothing was stored: show what is
      toast("Couldn't reach the server");
      return;
    }
  }
  await planesLoad();       // refused: the selects show the saved choice again (api() showed the reason)
});
function pcbHTML(container) {
  const text = pcbSvgCache.text;
  const fix = (typeof constraintFixHTML === 'function' ? constraintFixHTML() : '') + (typeof constraintAltiumNoteHTML === 'function' ? constraintAltiumNoteHTML() : '');
  const fixNote = fix ? `<div class="pv-note">${fix}</div>` : '';
  if (pvNoPcb(text)) return `<div class="pv pv-empty" data-pv="pcb">${viewHeader({title: 'Layout', actions: pvStepBtn('place')})}${pvStepNote('pcb')}${fixNote}<div class="pv-stage" id="pcbwrap">${formatPcbPreview(text)}</div></div>`;
  const plan = pvPlan(), b = S.board || {}, cnt = k => plan && Array.isArray(plan[k]) ? plan[k].length : 0;
  const size = Array.isArray(b.size_mm) && b.size_mm.length === 2 ? b.size_mm.map(v => Math.round(v * 10) / 10).join(' × ') + ' mm' : '';
  const cu = text && text.match(/data-copper-layers="(\d+)"/), copper = cu ? +cu[1] : b.layers;
  const meta = metaLine([size, {n: copper, label: 'copper layers'}, {n: cnt('groups'), label: cnt('groups') === 1 ? 'zone' : 'zones'},
    {n: cnt('keep_outs'), label: cnt('keep_outs') === 1 ? 'keep-out' : 'keep-outs'}, {n: cnt('critical_nets'), label: cnt('critical_nets') === 1 ? 'critical net' : 'critical nets'}]);
  const layers = pcbLayerList(text, plan);
  const inner = pvPcbErr ? `<div class="pv-note">${errorLine('draw the layout', pvPcbErr, btn('Try again', {size: 'sm', act: 'pcb-retry'}))}</div>` : formatPcbPreview(text);
  const zoom = text || pvPcbErr ? pvZoomHTML('pcb') : '';
  return `<div class="pv" data-pv="pcb">` +
    viewHeader({title: 'Layout', meta, actions: pvStepBtn('place') + pvStepBtn('route') + pvStepBtn('drc') + pvBackMenu()}) + pcbStatusHTML() + planesHTML() +
    `<div class="pv-stage"><div class="pv-canvas pcb-canvas" id="pcbwrap" tabindex="0" aria-label="PCB layout. Ctrl+scroll or the + and - buttons zoom, drag to pan.">${inner}</div>${zoom}${pvBarHTML('pcb', pvLayersHTML(layers))}</div></div>`;
}
async function loadPcb(container) {
  if (!$('.pv[data-pv="pcb"]')) return;
  if (pcbSvgCache.key === pcbKey() && pcbSvgCache.text) { afterPcb(); return; }
  try { await pcbText(); pvPcbErr = ''; }
  catch (err) { pvPcbErr = err.message || 'no answer'; }
  const root = $('.pv[data-pv="pcb"]');
  if (!root) return;
  root.outerHTML = pcbHTML();                               // the empty state and the picture have different frames
  if (typeof ledgerVisit === 'function') ledgerVisit(container || $('#view'), 'pcb');       // the new frame may have no notice area: Findings still show
  afterPcb();
}
/* The idea's board size differs from the outline the PcbDoc holds (the placer reads the size only when there is no outline): Layout offers
   to set the board to the idea's size. The change backs the PcbDoc up first and names parts that would fall outside. */
let pcbOutline = null;
async function loadPcbOutline() {
  const root = $('.pv[data-pv="pcb"]');
  if (!root || !pvAltiumLinked()) { pcbOutline = null; return; }       // no stale outline of another project or an emptied board
  try { pcbOutline = await api('/api/altium/outline'); } catch (e) { pcbOutline = null; }
  const head = root.querySelector('header.vh');
  if (!head) return;
  root.querySelectorAll(':scope > .pv-status, :scope > .pv-status-panel, :scope > .pv-status-extra').forEach(el => el.remove());
  head.insertAdjacentHTML('afterend', pcbStatusHTML());       // the status row again, now with (or without) the board-size chip
}
async function pcbAfterResize() {       // a resize changes what the stages and the chips say (parts outside the board): read the state again at once, not at the next run
  delete pvNote.pcb;
  pcbSvgCache.key = '';
  try { await refresh(true); } catch (e) { /* the toast already said it */ }
  await loadPcb();
}
/* 20/12: while "Set board to W × H mm" runs (minutes in Altium), the card itself says what is happening, in place of its button: the stage the
   server's run record holds ("Resizing the board in Altium… (step 2 of 3: …)", step-status, the same record the step buttons read) and a clock.
   No second notice area: the line lives where the button was and goes when the answer is in. */
let pcbResizing = null, pcbResizeTimer = null;       // {text, at}: the resize running now
const PCB_RESIZE_FIRST = 'Resizing the board in Altium…';
const pcbResizeClock = () => pcbResizing ? pvClock(Date.now() - pcbResizing.at) : '';
const pcbResizeLineHTML = () => `<span class="loading pcb-resize-line"><span class="spin" aria-hidden="true"></span><span class="pcb-resize-txt" role="status">${esc(pcbResizing ? pcbResizing.text : '')}</span> <span class="pcb-resize-clock muted" aria-hidden="true">${pcbResizeClock()}</span></span>`;
const pcbResizeBtnOr = html => pcbResizing ? pcbResizeLineHTML() : html;       // a redraw mid-resize keeps the line, never the old button
function pcbResizeShow() {
  const t = pcbResizing ? pcbResizing.text : '', c = pcbResizeClock();       // the stage is announced when it changes; the clock is not read out
  document.querySelectorAll('.pcb-resize-txt').forEach(x => { if (x.textContent !== t) x.textContent = t; });
  document.querySelectorAll('.pcb-resize-clock').forEach(x => { if (x.textContent !== c) x.textContent = c; });
}
function pcbResizeBegin(el) {
  pcbResizing = {text: PCB_RESIZE_FIRST, at: Date.now()};
  if (el && el.isConnected) { el.hidden = true; el.insertAdjacentHTML('afterend', pcbResizeLineHTML()); }
  let busy = false;
  pcbResizeTimer = setInterval(async () => {
    pcbResizeShow();       // the clock moves every tick, the stage when the server says a new one
    if (busy || !pcbResizing) return;
    busy = true;
    let r = null;
    try { r = await api('/api/altium/step-status', undefined, {soft: true}); } catch (e) { r = null; } finally { busy = false; }
    if (pcbResizing && r && r.running && r.step === 'resize' && r.progress && r.progress.text) { pcbResizing.text = String(r.progress.text); pcbResizeShow(); }
  }, 1000);
}
function pcbResizeEnd(el) {
  if (pcbResizeTimer) clearInterval(pcbResizeTimer);
  pcbResizeTimer = null; pcbResizing = null;
  document.querySelectorAll('.pcb-resize-line').forEach(x => x.remove());
  if (el) el.hidden = false;
}
/* One resize path for both buttons. A board with routing that the new outline would cut refuses and changes nothing; the student gets ONE
   confirm, and the click resizes and places again (Replace) in one run with the progress row. */
async function pcbResize(el, w, h, setIdea) {
  if (pcbOutline && pcbOutline.parts > 0) {       // parts are placed: ONE confirm, the resize and the Place again in one run, or only the outline
    const ans = await askConfirm({title: 'Resize the board', text: 'The board already has placed parts. Place all parts again for the new size? Every part moves, also the ones you moved by hand, and the routing is removed. Or only change the outline: the parts stay where they are, and any that end up outside the new outline are listed afterwards.',
      confirm: 'Place all parts again (removes routing)', alt: 'Only change the outline'});
    if (!ans) return;
    if (ans === true) {
      await pvRunStep('place', true, false, false, {width: w, height: h, ...(setIdea ? {set_idea: true} : {})});
      return;
    }
  }
  let resized = false;
  const onlyOutline = !!(pcbOutline && pcbOutline.parts > 0);       // the student already chose "Only change the outline": never asked a second time
  el.disabled = true;
  pcbResizeBegin(el);
  try {
    let r;
    try { r = await api('/api/altium/outline-resize', {width: w, height: h, ...(setIdea ? {set_idea: true} : {})}, {soft: true}); } finally { pcbResizeEnd(el); }
    if (r.resize_needs_place) {
      el.disabled = false;
      if (onlyOutline) {
        toast('Copper would be outside the new outline, so only Place all parts again (removes routing) can do this');
      } else if (await askConfirm({title: 'Resize the board', text: 'Resizing takes up the routing and places the parts again. Place all parts again (removes routing)?', confirm: 'Place all parts again (removes routing)'})) {
        await pvRunStep('place', true, false, false, {width: w, height: h, ...(setIdea ? {set_idea: true} : {})});       // the run's own answer replaces the old notice and reads the state again
      }
    } else if (r.error) { if (!naFail(r.error)) toast(r.error, null, {bad: true}); el.disabled = false; }       // a refusal is always a failure toast: it stays until dismissed, never a success-looking notice
    else {
      toast(r.warnings && r.warnings.length ? 'Board resized. ' + r.warnings[0] : 'Board resized to ' + w + ' × ' + h + ' mm');
      await pcbAfterResize();
      resized = true;
    }
  } catch (err) { toast(err.message || 'The board could not be resized', null, {bad: true}); el.disabled = false; }
  await loadPcbOutline();
  if (resized && onlyOutline) pvBlockHint();
}
/* C30: after "Only change the outline" the parts stay where they were. When the block now sits off centre or leaves a large empty area, ONE hint in the notice
   area with the one action that fixes it. The server measures it (pcbOutline.parts_block, from the saved PcbDoc); nothing here knows a part or a board. */
function pvBlockHint() {
  const b = pcbOutline && pcbOutline.parts_block;
  if (!b || !b.hint || pvBusy) return;
  const why = b.off_centre && b.empty ? 'The parts block is off centre and leaves a large empty area' : b.off_centre ? 'The parts block is off centre on the new board' : 'The parts cover only a small part of the new board';
  pvNote.pcb = {kind: 'warn', text: why + '. Place all parts again to spread them over the new size (routing is removed, parts you moved by hand stay).', again: 'place', againLabel: 'Place all parts again', step: 'place', at: Date.now()};
  renderCenter(true);
}
onAct('pcb-size-set', async (el, d) => {       // the recommended size: the same resize path, and the idea takes the size too
  const w = Number(d.w), h = Number(d.h);
  if (!(w > 0 && h > 0)) return;
  await pcbResize(el, w, h, true);
});
onAct('pcb-outline-resize', async (el) => {
  const o = pcbOutline;
  if (!o || !o.idea) return;
  await pcbResize(el, o.idea[0], o.idea[1], false);
});
function afterPcb() {
  loadPcbOutline();
  planesLoad();
  const wrap = $('#pcbwrap');
  const svg = wrap && wrap.querySelector('svg');
  if (!svg) return;
  initZoomPan(wrap, pcbZoom);
  pvStageSync();
  pvBind(wrap, 'pcb');
  svg.classList.add('pcb-preview');
  applyPcbLayers();
  svg.querySelectorAll('g.pcb-comp').forEach(g => {
    const ref = g.dataset.ref || (g.id || '').replace(/^pcb-comp-/, '');
    g.setAttribute('role', 'button'); g.setAttribute('tabindex', '0'); g.setAttribute('aria-label', pvLabel(ref));
  });
  svg.querySelectorAll('g.plan-group').forEach(g => { g.setAttribute('role', 'button'); g.setAttribute('tabindex', '0'); g.setAttribute('aria-label', 'Zone ' + (g.dataset.group || '')); });
  applyFocus();
  updateZoomTransform(wrap, pcbZoom);
  pvRunReveal('pcb');
}
function applyPcbLayers() {
  const svg = $('#pcbwrap svg');
  if (!svg) return;
  for (const [k, on] of Object.entries(pcbLayers)) {
    svg.classList.toggle('hide-' + k, !on);
  }
  if ('top-copper' in pcbLayers) svg.classList.toggle('hide-top', !pcbLayers['top-copper']);
  if ('bottom-copper' in pcbLayers) svg.classList.toggle('hide-bottom', !pcbLayers['bottom-copper']);
}

/* ---------- keyboard: sheet tabs ---------- */
document.addEventListener('keydown', e => {
  const tabEl = e.target.closest && e.target.closest('.pv-tab');
  if (!tabEl || (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight' && e.key !== 'Home' && e.key !== 'End')) return;
  const tabs = [...tabEl.parentElement.querySelectorAll('.pv-tab')], i = tabs.indexOf(tabEl);
  const next = e.key === 'Home' ? tabs[0] : e.key === 'End' ? tabs[tabs.length - 1] : tabs[(i + (e.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length];
  e.preventDefault();
  if (next) next.click();
  setTimeout(() => { const on = $('.pv-tab[aria-selected="true"]'); if (on) on.focus(); }, 0);
});

/* ---------- action handlers (dispatched by the click delegate in core.js) ---------- */
onAct('sch-sheet', async (el, d, e) => {
  if (pvSetSheet(d.sheet)) render(true); return;
});
onAct('sch-retry', async (el, d, e) => {
  svgCache = {key: '', text: ''}; pvSchErr = ''; renderCenter(true); return;
});
onAct('pcb-retry', async (el, d, e) => {
  pcbSvgCache = {key: '', text: ''}; pvPcbErr = ''; renderCenter(true); return;
});
onAct('sch-zoom-in', async (el, d, e) => {
  applyZoom('schwrap', schZoom, 1.25); return;
});
onAct('sch-zoom-out', async (el, d, e) => {
  applyZoom('schwrap', schZoom, 0.8); return;
});
onAct('sch-zoom-fit', async (el, d, e) => {
  resetZoom('schwrap', schZoom); return;
});
onAct('pcb-zoom-in', async (el, d, e) => {
  applyZoom('pcbwrap', pcbZoom, 1.25); return;
});
onAct('pcb-zoom-out', async (el, d, e) => {
  applyZoom('pcbwrap', pcbZoom, 0.8); return;
});
onAct('pcb-zoom-fit', async (el, d, e) => {
  resetZoom('pcbwrap', pcbZoom); return;
});
onAct('toggle-layer', async (el, d, e) => {
  const layer = d.value || d.layer;
  if (!layer || !(layer in pcbLayers)) return;
  pcbLayers[layer] = !pcbLayers[layer];
  el.setAttribute('aria-pressed', String(pcbLayers[layer]));
  const box = el.closest('.pv-layers'), tag = box && box.querySelector('.pv-lhid');       // "2 hidden" on the closed button follows the clicks
  if (tag) {
    const n = box.querySelectorAll('button[aria-pressed="false"]').length;
    tag.textContent = n + ' hidden';
    tag.hidden = !n;
  }
  applyPcbLayers();
  return;
});
onAct('pv-run-toggle', async (el, d, e) => {
  pvRunOpen = !pvRunOpen;
  renderCenter(true);
  setTimeout(() => { const b = $('[data-act="pv-run-toggle"]'); if (b) b.focus(); }, 0);      // the redraw must not drop the keyboard
});
// the layers list closes with Escape (the focus returns to its button) and with a click outside it
document.addEventListener('keydown', e => {
  const box = e.key === 'Escape' && e.target.closest && e.target.closest('.pv-layers[open]');
  if (box) { box.open = false; const s = box.querySelector('summary'); if (s) s.focus(); }
});
document.addEventListener('click', e => {
  document.querySelectorAll('.pv-layers[open]').forEach(b => { if (!b.contains(e.target)) b.open = false; });
});
onAct('pv-link', async (el, d, e) => {
  go('settings'); return;
});

/* U4: the end message of a rejected route. Collapsed: a bold title, whether the board file was put back (read from the files by the server),
   and the cause as object pairs. Details: Altium's own text, word for word. Always at least one next step. */
function pvOutcomeHTML(page, n, acts) {
  const o = n.outcome;
  const pairs = (o.causes || []).slice(0, 3).map(r => r.words).join('; ') + ((o.causes || []).length > 3 ? ` and ${(o.causes || []).length - 3} more` : '');
  const next = (o.next || []).map(x => x.id === 'findings' ? btn(x.label, {size: 'sm', kind: 'pri', act: 'ledger-show', page})
    : x.id === 'partial' ? btn(x.label, {size: 'sm', kind: 'line', act: 'altium-step', step: 'route', partial: '1', disabled: pvBusy ? true : undefined})
    : btn('Route again', {size: 'sm', kind: 'line', act: 'altium-step', step: 'route', disabled: pvBusy ? true : undefined, title: x.label})).join('');
  const full = [n.raw, ...(n.warnings || [])].filter(Boolean);
  const more = `<details class="pv-more" data-pvk="${page}:o"${pvMoreOpen[page + ':o'] ? ' open' : ''}><summary>Details</summary><p>${esc(o.cause_text || '')}</p>${full.length ? `<ul>${full.map(w => pvWarnLi(w, n.fix)).join('')}</ul>` : ''}</details>`;
  const html = `<strong class="pv-title">${esc(o.title)}</strong><br>${esc(o.restored_text)}${pairs || o.cause_text ? `<br>${esc('Cause: ' + (pairs || o.cause_text))}` : ''}${more}`;
  return `<div class="pv-note" data-outcome="route-rejected">${banner({tone: o.restored ? 'warn' : 'bad', html, actions: next + btn('Dismiss', {size: 'sm', kind: 'link', act: 'altium-step-dismiss', page}), cls: 'note-stack'})}</div>`;
}
