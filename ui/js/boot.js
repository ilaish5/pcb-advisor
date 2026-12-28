/* PCB Advisor UI - boot: runs last. Immediate top-level code that needs every other file already loaded. */

initLayout();
const LAST_PROJECT_KEY = 'pcb-last-project';

// The first sheet: ?page= names a page or a stage, ?tab= a stage; with neither, an empty project opens on the idea.
function initialMain() {
  const p = URLQ.get('page'), t = URLQ.get('tab');
  if (p && PAGE_MOVED[p]) return stageItem(PAGE_MOVED[p]);      // ?page=library: the Library is part of the BOM now
  if (p && PAGE_TITLES[p]) return pageItem(p);
  if (p && STAGE_TITLES[p]) return stageItem(p);
  if (t && STAGE_TITLES[t]) return stageItem(t);
  const saved = savedMain();
  if (saved) return saved;
  return defaultMain();
}
function defaultMain() {
  // U06: nothing saved: the stage the server says the work goes on in (S.stages[].primary), else the idea until it is confirmed, else the BOM
  const prim = Array.isArray(S.stages) ? S.stages.find(x => x && x.primary && STAGE_TITLES[x.id]) : null;
  if (prim) return stageItem(prim.id);
  return stageItem(!S.idea.confirmed && !S.bom.length ? 'idea' : 'bom');
}

/* ---------- the project could not be opened ---------- */
// The server answers a file it cannot read with the file's name and what to do; show that, with a way out, never a blank page.
function bootFailed(err) {
  const others = (PROJECTS || []).filter(x => x.name !== PROJECT).slice(0, 8)
    .map(x => '<a href="/?project=' + encodeURIComponent(x.name) + '" style="margin-right:12px">' + esc(x.title || x.name) + '</a>').join('');
  document.body.innerHTML = '<main dir="auto" role="alert" style="max-width:640px;margin:48px auto;padding:0 20px;font:15px/1.5 system-ui,sans-serif">'
    + '<h1 style="font-size:20px;margin:0 0 12px">This project could not be opened</h1>'
    + '<p style="margin:0 0 12px;overflow-wrap:anywhere">' + esc(err && err.message ? err.message : String(err)) + '</p>'
    + '<p style="margin:0 0 16px">Nothing was deleted or changed.</p>'
    + '<p><button type="button" onclick="location.reload()" style="padding:6px 14px;font:inherit;cursor:pointer">Reload</button></p>'
    + (others ? '<p style="margin-top:20px">Open another project: ' + others + '</p>' : '')
    + '</main>';
}

/* ---------- no project yet ---------- */
// No project exists (a new install, or every project archived or deleted) and the address names none: the start is "Create a project", never a
// project the student did not make and never an error about a missing one. An archived project can be restored from here too.
function bootNoProject() {
  const arch = (PROJECTS_ARCHIVED || []).slice(0, 8).map(x => btn('Restore ' + (x.title || x.name), {kind: 'line', size: 'sm', act: 'unarchive-project', name: x.name})).join(' ');
  document.body.innerHTML = '<main class="boot-start">' + emptyState('No project yet', 'Create a project to start: give it a name and pick 2 or 4 copper layers. Then you describe your idea.',
    btn('Create a project', {kind: 'pri', act: 'newproj'})) + (arch ? '<p class="boot-arch">Or restore an archived project: ' + arch + '</p>' : '') + '</main>';
}

/* ---------- start ---------- */
(async function start() {
  try {
    const p = await (await fetch('/api/projects')).json();
    PROJECTS = p.projects || [];
    PROJECTS_ARCHIVED = p.archive || [];
    if (p.name_rule) NAME_RULE = p.name_rule;
    if (p.name_pattern) NAME_PATTERN = p.name_pattern;
    // U06: no ?project= -> the project the student last worked in (if it still exists), then the server's default; the stage is restored by savedMain()
    if (!PROJECT) { const last = lsGet(LAST_PROJECT_KEY); if (last && PROJECTS.some(x => x.name === last)) PROJECT = last; }
    // with no project at all, the start is "Create a project": the server's default name is not made into a project the student never asked for
    if (!PROJECT) PROJECT = PROJECTS.length ? (PROJECTS.some(x => x.name === p.default) ? p.default : PROJECTS[0].name) : '';
    if (!PROJECT) { bootNoProject(); return; }
    const st = await api('/api/state'); setState(st);
    const [sk, cfg] = await Promise.all([api('/api/skills', undefined, {soft: true}), api('/api/config', undefined, {soft: true})]);
    SKILLS = sk.skills || []; CONFIG = cfg;
    lsSet(LAST_PROJECT_KEY, PROJECT);
    initMain(initialMain());
    restoreSide();
    if (URLQ.get('sel')) sel = URLQ.get('sel');
    if (URLQ.get('sheet')) sheetId = URLQ.get('sheet');
    if (URLQ.get('convs')) convsOpen = true;
    try { render(true); } catch (e) {
      // NEW-1: a page that cannot be drawn never locks the project out: forget the remembered page and open the default one
      console.error('render failed on', mainItem && mainItem.id, e);
      lsDel(MAIN_KEY + PROJECT);
      const dflt = defaultMain();
      if (mainItem && itemKey(mainItem) !== itemKey(dflt)) { initMain(dflt); render(true); } else throw e;
    }
    altiumProbe().then(() => { if (altiumDown()) render(true); });       // after the page is drawn, never in its way: Altium-only controls wait for it only when it says no
    updLoad(false);                // the server checked GitHub at its start: offer Update when this install is behind
    try { const nn = sessionStorage.getItem('pcb-new-note'); if (nn) { sessionStorage.removeItem('pcb-new-note'); toast(nn); } } catch (e) { /* no note */ }
    chatResume();                  // a reply the server is still writing (page reloaded mid-turn): show it as working
    readyLoad();                   // what is not ready (engine, Altium, link): one banner, nothing when all is well
  } catch (err) { bootFailed(err); return; }
  setInterval(() => { if (!pending && !document.hidden && !PROJECT_GONE) refresh(); }, 4000);
})();
