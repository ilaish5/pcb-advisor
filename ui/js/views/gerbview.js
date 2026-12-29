/* PCB Advisor UI - a small in-app Gerber (RS-274X) viewer: one layer file in, one SVG out. Own parser, no network.
   Supported: FS/MO (mm or inch), AD (circle, rectangle, obround, polygon as its bounding circle; macros are drawn as a dot at the flash point),
   D01/D02/D03, G01/G02/G03 (arcs, single and multi-quadrant), G36/G37 regions, LP dark/clear, G75.
   NOT supported (said in the viewer): aperture macros (AM) shapes, step-and-repeat (SR), block apertures (AB), attributes are ignored.
   gerberParse(text) -> {unit, shapes: [{t: 'line'|'arc'|'flash'|'region', ...}], bounds, unsupported: [..]}; gerberSvg(text) -> {svg, unsupported}. */
function gerberParse(text) {
  const st = {unit: 'mm', xi: 2, xd: 4, yi: 2, yd: 4, trailing: false};
  const aps = {}, shapes = [], unsupported = new Set();
  let cur = null, x = 0, y = 0, interp = 'G01', multi = false, dark = true, region = null;
  const b = {x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity};
  const grow = (px, py, r) => { b.x0 = Math.min(b.x0, px - r); b.y0 = Math.min(b.y0, py - r); b.x1 = Math.max(b.x1, px + r); b.y1 = Math.max(b.y1, py + r); };
  const num = (s, ints, decs, trailing) => {
    if (s === undefined || s === '') return null;
    let sign = 1; if (s[0] === '-' || s[0] === '+') { if (s[0] === '-') sign = -1; s = s.slice(1); }
    if (s.includes('.')) return sign * parseFloat(s);
    const w = ints + decs;
    s = trailing ? s.padEnd(w, '0') : s.padStart(w, '0');
    return sign * parseInt(s, 10) / Math.pow(10, decs);
  };
  const body = String(text || '').replace(/\r/g, '');
  const re = /%([^%]*)%|([^*%]*)\*/g;
  let m;
  const words = [];
  while ((m = re.exec(body))) {
    if (m[1] !== undefined) { for (const w of m[1].split('*')) if (w.trim()) words.push({ext: true, s: w.trim()}); }
    else if (m[2].trim()) words.push({ext: false, s: m[2].replace(/\n/g, '').trim()});
  }
  const pushSeg = (x0, y0, x1, y1, ap, arc) => {
    if (region) { region.pts.push(arc ? {x: x1, y: y1, arc} : {x: x1, y: y1}); return; }
    const w = ap && ap.w ? ap.w : 0;
    shapes.push(arc ? {t: 'arc', x0, y0, x1, y1, w, dark, ...arc} : {t: 'line', x0, y0, x1, y1, w, dark});
    grow(x0, y0, w / 2); grow(x1, y1, w / 2);
  };
  for (const wd of words) {
    const s = wd.s;
    if (wd.ext) {
      let mm;
      if ((mm = /^FSL?([LT]?)A?X(\d)(\d)Y(\d)(\d)/.exec(s))) { st.xi = +mm[2]; st.xd = +mm[3]; st.yi = +mm[4]; st.yd = +mm[5]; st.trailing = mm[1] === 'T'; }
      else if ((mm = /^MO(MM|IN)/.exec(s))) st.unit = mm[1] === 'MM' ? 'mm' : 'in';
      else if ((mm = /^ADD(\d+)([A-Za-z_][\w.$]*),?(.*)$/.exec(s))) {
        const k = mm[2], v = (mm[3] || '').split('X').map(parseFloat);
        if (k === 'C') aps[mm[1]] = {k: 'C', w: v[0] || 0, hole: v[1]};
        else if (k === 'R') aps[mm[1]] = {k: 'R', w: v[0] || 0, h: v[1] || v[0] || 0};
        else if (k === 'O') aps[mm[1]] = {k: 'O', w: v[0] || 0, h: v[1] || v[0] || 0};
        else if (k === 'P') aps[mm[1]] = {k: 'C', w: v[0] || 0};
        else { aps[mm[1]] = {k: 'C', w: 0, macro: k}; unsupported.add('aperture macro ' + k); }
      } else if (/^AM/.test(s)) unsupported.add('aperture macros');
      else if (/^SR/.test(s) && s.length > 2) unsupported.add('step and repeat');
      else if (/^AB/.test(s)) unsupported.add('block apertures');
      else if (/^LP([DC])/.test(s)) dark = s[2] === 'D';
      continue;
    }
    // a data block: [G..][X..][Y..][I..][J..][D..]; several G codes may precede
    const g = /G(\d+)/g; let gm, rest = s;
    while ((gm = g.exec(s))) {
      const c = +gm[1];
      if (c === 1 || c === 2 || c === 3) interp = 'G0' + c;
      else if (c === 74) multi = false;
      else if (c === 75) multi = true;
      else if (c === 36) region = {pts: [{x, y, move: true}], dark};
      else if (c === 37) {
        if (region && region.pts.length > 2) { shapes.push({t: 'region', pts: region.pts, dark: region.dark}); region.pts.forEach(p => grow(p.x, p.y, 0)); }
        region = null;
      }
    }
    rest = s.replace(/G\d+/g, '');
    if (!rest) continue;
    const mm = /^(?:X([+-]?[\d.]+))?(?:Y([+-]?[\d.]+))?(?:I([+-]?[\d.]+))?(?:J([+-]?[\d.]+))?(?:D0?(\d+))?$/.exec(rest);
    if (!mm) { const d = /^D(\d+)$/.exec(rest); if (d && +d[1] >= 10) cur = aps[d[1]] || null; continue; }
    if (mm[1] === undefined && mm[2] === undefined && mm[3] === undefined && mm[4] === undefined && mm[5] !== undefined && +mm[5] >= 10) { cur = aps[mm[5]] || null; continue; }
    const nx = mm[1] !== undefined ? num(mm[1], st.xi, st.xd, st.trailing) : x;
    const ny = mm[2] !== undefined ? num(mm[2], st.yi, st.yd, st.trailing) : y;
    const i = mm[3] !== undefined ? num(mm[3], st.xi, st.xd, st.trailing) : 0, j = mm[4] !== undefined ? num(mm[4], st.yi, st.yd, st.trailing) : 0;
    const d = mm[5] === undefined ? 1 : +mm[5];
    if (d === 2) { if (region) region.pts.push({x: nx, y: ny, move: true}); }
    else if (d === 3) {
      if (cur && !region) {
        shapes.push({t: 'flash', x: nx, y: ny, ap: cur, dark});
        grow(nx, ny, Math.max(cur.w, cur.h || 0) / 2);
      }
    } else if (d === 1) {
      if (interp === 'G01') pushSeg(x, y, nx, ny, cur);
      else {
        const cw = interp === 'G02';
        let cx, cy;
        if (multi) { cx = x + i; cy = y + j; }
        else {       // single quadrant: unsigned offsets; pick the centre that gives a quarter-or-less arc
          let best = null;
          for (const sx of [1, -1]) for (const sy of [1, -1]) {
            const px = x + sx * Math.abs(i), py = y + sy * Math.abs(j);
            const r0 = Math.hypot(x - px, y - py), r1 = Math.hypot(nx - px, ny - py);
            const err = Math.abs(r0 - r1);
            if (!best || err < best.err) best = {px, py, err};
          }
          cx = best.px; cy = best.py;
        }
        const r = Math.hypot(x - cx, y - cy);
        let a0 = Math.atan2(y - cy, x - cx), a1 = Math.atan2(ny - cy, nx - cx);
        if (cw && a1 >= a0) a1 -= 2 * Math.PI;
        if (!cw && a1 <= a0) a1 += 2 * Math.PI;
        if (x === nx && y === ny) a1 = cw ? a0 - 2 * Math.PI : a0 + 2 * Math.PI;      // full circle
        pushSeg(x, y, nx, ny, cur, {r, cx, cy, cw, large: Math.abs(a1 - a0) > Math.PI});
        grow(cx, cy, r + ((cur && cur.w) || 0) / 2);
      }
    }
    x = nx; y = ny;
  }
  if (!isFinite(b.x0)) { b.x0 = 0; b.y0 = 0; b.x1 = 1; b.y1 = 1; }
  return {unit: st.unit, shapes, bounds: b, unsupported: [...unsupported]};
}
function gerberSvg(text, opts) {
  const o = opts || {};
  const p = gerberParse(text), b = p.bounds, pad = Math.max(b.x1 - b.x0, b.y1 - b.y0) * 0.03 + 0.2;
  const W = b.x1 - b.x0 + 2 * pad, H = b.y1 - b.y0 + 2 * pad;
  const fx = v => (v - b.x0 + pad).toFixed(4), fy = v => (b.y1 - v + pad).toFixed(4);       // Gerber y points up
  const col = d => d ? (o.color || '#c8a050') : (o.bg || '#101418');
  const out = [];
  for (const s of p.shapes) {
    const c = col(s.dark);
    if (s.t === 'line') out.push(`<line x1="${fx(s.x0)}" y1="${fy(s.y0)}" x2="${fx(s.x1)}" y2="${fy(s.y1)}" stroke="${c}" stroke-width="${s.w || 0.02}" stroke-linecap="round"/>`);
    else if (s.t === 'arc') out.push(`<path d="M${fx(s.x0)} ${fy(s.y0)} A${s.r.toFixed(4)} ${s.r.toFixed(4)} 0 ${s.large ? 1 : 0} ${s.cw ? 1 : 0} ${fx(s.x1)} ${fy(s.y1)}" fill="none" stroke="${c}" stroke-width="${s.w || 0.02}" stroke-linecap="round"/>`);
    else if (s.t === 'region') out.push(`<path d="${s.pts.map((q, k) => (q.move || k === 0 ? 'M' + fx(q.x) + ' ' + fy(q.y) : q.arc ? 'A' + q.arc.r.toFixed(4) + ' ' + q.arc.r.toFixed(4) + ' 0 ' + (q.arc.large ? 1 : 0) + ' ' + (q.arc.cw ? 1 : 0) + ' ' + fx(q.x) + ' ' + fy(q.y) : 'L' + fx(q.x) + ' ' + fy(q.y))).join(' ')}Z" fill="${c}"/>`);
    else if (s.t === 'flash') {
      const a = s.ap;
      if (a.k === 'C') out.push(`<circle cx="${fx(s.x)}" cy="${fy(s.y)}" r="${(a.w / 2) || 0.02}" fill="${c}"/>`);
      else if (a.k === 'R') out.push(`<rect x="${fx(s.x - a.w / 2)}" y="${fy(s.y + a.h / 2)}" width="${a.w}" height="${a.h}" fill="${c}"/>`);
      else if (a.k === 'O') out.push(`<rect x="${fx(s.x - a.w / 2)}" y="${fy(s.y + a.h / 2)}" width="${a.w}" height="${a.h}" rx="${Math.min(a.w, a.h) / 2}" fill="${c}"/>`);
    }
  }
  const svg = `<svg class="gerb-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${W.toFixed(3)} ${H.toFixed(3)}" role="img" aria-label="Gerber layer preview (${p.unit})"><rect width="100%" height="100%" fill="${o.bg || '#101418'}"/>${out.join('')}</svg>`;
  return {svg, unsupported: p.unsupported, unit: p.unit, width: b.x1 - b.x0, height: b.y1 - b.y0, shapes: p.shapes.length};
}
const GERBER_FILE = /\.(gbr|gbl|gtl|gbo|gto|gbs|gts|gbp|gtp|gko|gml|gm\d+|g\d+|gp\d+)$/i;
async function gerberOpen(name, folder) {
  let txt = '';
  const url = folder ? `/api/altium/outputs/file?${q()}&folder=${encodeURIComponent(folder)}&name=${encodeURIComponent(name)}` : '/api/export/' + encodeURIComponent(name) + '?' + q();
  try { txt = await (await fetch(url)).text(); } catch (e) { toast("Couldn't read " + name, null, {bad: true}); return; }
  const r = gerberSvg(txt);
  const dlg = document.createElement('dialog');
  dlg.className = 'dlg gerb-dlg';
  dlg.setAttribute('aria-label', 'Gerber preview ' + name);
  const note = r.unsupported.length ? `<p class="muted">Not drawn by this viewer: ${esc(r.unsupported.join(', '))}. Open the file in a full Gerber viewer to check those.</p>` : '';
  dlg.innerHTML = `<form method="dialog"><h2>${esc(name)}</h2>${r.shapes ? r.svg : '<p>Nothing to draw in this file.</p>'}` +
    `<p class="muted">${r.shapes ? `${r.width.toFixed(2)} × ${r.height.toFixed(2)} ${r.unit}. ` : ''}Basic viewer: copper, outline and silkscreen shapes only.</p>${note}` +
    `<div class="acts"><button type="submit" class="btn pri" value="ok">Close</button></div></form>`;
  dlg.addEventListener('close', () => dlg.remove());
  document.body.appendChild(dlg);
  dlg.showModal();
  chatDock(dlg, {read: () => ({title: 'Gerber preview ' + name, text: [...dlg.querySelectorAll('form p')].map(p => p.innerText).join('\n')})});
}
onAct('gerber-view', (el, d) => gerberOpen(d.name, d.folder));
if (typeof module !== 'undefined') module.exports = {gerberParse, gerberSvg, GERBER_FILE};
