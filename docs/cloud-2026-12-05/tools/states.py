"""Role S capture script: every page in every state. Re-runnable.
Usage: .venv/bin/python docs/cloud-2026-12-05/tools/states.py matrix|dialogs|failures [BASE_URL]
Needs a server (default http://127.0.0.1:8931) on a clean PCB_ADVISOR_HOME. Never clicks cart/order.
Files: docs/cloud-2026-12-05/states/<project>-<page>-<state>-<width>.png/.txt  (full page, device scale 1)."""
import sys, os, re, pathlib
from playwright.sync_api import sync_playwright

OUT = pathlib.Path(__file__).resolve().parents[1] / 'states'
OUT.mkdir(parents=True, exist_ok=True)
SIZES = {1366: 768, 1024: 700}
PAGES = [('idea', 'idea'), ('bom', 'bom'), ('schematic', 'sch'), ('layout', 'pcb'), ('rules', 'rules'),
         ('outputs', 'outputs'), ('dfm', 'checks'), ('sources', 'sources'), ('settings', 'settings')]
BASE = sys.argv[2] if len(sys.argv) > 2 else 'http://127.0.0.1:8931'
EMPTY = 'Empty-Board'


def shot(pg, proj, page, state, w):
    name = f'{proj}-{page}-{state}-{w}'
    pg.wait_for_timeout(300)
    pg.screenshot(path=str(OUT / (name + '.png')), full_page=True)
    (OUT / (name + '.txt')).write_text(pg.evaluate('document.body.innerText'), encoding='utf-8')
    print('captured', name)
    return name


def new_page(b, w):
    ctx = b.new_context(viewport={'width': w, 'height': SIZES[w]}, device_scale_factor=1, accept_downloads=True)
    return ctx, ctx.new_page()


def load(pg, proj, page):
    pg.goto(f'{BASE}/?project={proj}&page={page}')
    pg.wait_for_selector('#nav .nitem', timeout=15000)
    pg.wait_for_timeout(2500)


def ensure_empty(b):
    ctx, pg = new_page(b, 1366)
    pg.goto(f'{BASE}/?project=demo'); pg.wait_for_selector('#nav .nitem'); pg.wait_for_timeout(1500)
    import json, urllib.request
    names = [p['name'] for p in json.load(urllib.request.urlopen(BASE + '/api/projects'))['projects']]
    if EMPTY not in names:
        pg.click('button[data-nav=proj]'); pg.click('[data-act=newproj]')
        pg.wait_for_selector('dialog[open] input[name=v]')
        shot(pg, 'any', 'newproject', 'dialog-open', 1366)
        pg.fill('dialog[open] input[name=v]', 'Empty Board')
        pg.click('dialog[open] button[type=submit], dialog[open] button:has-text("Create")')
        pg.wait_for_timeout(3000)
    ctx.close()


def matrix(b):
    ensure_empty(b)
    for proj in (EMPTY, 'led-chaser', 'final-e2e-4l'):
        for w in SIZES:
            ctx, pg = new_page(b, w)
            for page, q in PAGES:
                load(pg, proj, q)
                shot(pg, proj, page, 'default', w)
                if page in ('idea', 'bom', 'schematic'):           # chat collapsed
                    pg.keyboard.press('Control+j'); pg.wait_for_timeout(600)
                    shot(pg, proj, page, 'chat-collapsed', w)
                    pg.keyboard.press('Control+j'); pg.wait_for_timeout(400)
            load(pg, proj, 'bom')
            pg.click('button[data-nav=proj]'); pg.wait_for_timeout(400)
            shot(pg, proj, 'projectmenu', 'open', w)
            pg.keyboard.press('Escape')
            load(pg, proj, 'bom')
            pg.keyboard.press('Control+k'); pg.wait_for_timeout(600)
            shot(pg, proj, 'search', 'open', w)
            pg.keyboard.type('res'); pg.wait_for_timeout(700)
            shot(pg, proj, 'search', 'typed', w)
            ctx.close()


def click_text(pg, text, sel='button'):
    loc = pg.locator(sel, has_text=text).first
    loc.click(timeout=5000)


def dialogs(b):
    """New project (empty, filled, duplicate), Confirm pins (opened, cancelled), Export menu and its action."""
    for w in SIZES:
        ctx, pg = new_page(b, w)
        load(pg, 'led-chaser', 'bom')
        pg.click('button[data-nav=proj]'); pg.click('[data-act=newproj]')
        pg.wait_for_selector('dialog[open] input[name=v]')
        shot(pg, 'led-chaser', 'newproject', 'dialog-empty', w)
        pg.fill('dialog[open] input[name=v]', 'LED chaser')                   # a name that is taken
        shot(pg, 'led-chaser', 'newproject', 'dialog-filled-duplicate-name', w)
        pg.click('dialog[open] button:has-text("Create")'); pg.wait_for_timeout(1500)
        shot(pg, 'led-chaser', 'newproject', 'duplicate-name-answer', w)       # the "Project exists" dialog
        pg.keyboard.press('Escape'); pg.wait_for_timeout(500)
        load(pg, 'led-chaser', 'bom')
        pg.click('[data-act=accept-all-pins]'); pg.wait_for_selector('dialog[open]')
        shot(pg, 'led-chaser', 'confirmpins', 'dialog-open', w)
        pg.keyboard.press('Escape'); pg.wait_for_timeout(500)                  # cancelled: nothing is confirmed
        load(pg, 'led-chaser', 'bom')
        pg.locator('button:has-text("Export")').first.click(); pg.wait_for_timeout(500)
        shot(pg, 'led-chaser', 'export', 'menu-open', w)
        pg.locator('[data-act=export][data-fmt=jlc]').first.click()
        pg.wait_for_timeout(3000)
        shot(pg, 'led-chaser', 'export', 'after-bom-jlc', w)
        ctx.close()


REPO = pathlib.Path(__file__).resolve().parents[3]


def failure_engine(b):
    """Server on 8932 whose home has agent.providers.claude_code.command = no-such-engine. Sends ONE chat message (it never reaches an engine)."""
    for w in SIZES:
        ctx, pg = new_page(b, w)
        load(pg, 'demo', 'idea')
        shot(pg, 'demo', 'chat', 'engine-missing-before-send', w)
        if not pg.locator('#input').is_visible():           # at 1024 the chat is a drawer: open it first
            pg.keyboard.press('Control+j'); pg.wait_for_timeout(700)
        pg.fill('#input', 'Hello, can you help me start a small LED board?')
        pg.click('#sendbtn')
        pg.wait_for_timeout(9000)
        shot(pg, 'demo', 'chat', 'engine-missing-after-send', w)
        pg.reload(); pg.wait_for_timeout(2500)
        shot(pg, 'demo', 'chat', 'engine-missing-after-reload', w)
        ctx.close()


def failure_supplier(b):
    """Server whose process has HTTPS_PROXY/HTTP_PROXY pointing at a dead local port: the stock check cannot reach JLC."""
    for w in SIZES:
        ctx, pg = new_page(b, w)
        load(pg, 'led-chaser', 'bom')
        pg.click('[data-act=check-all]')
        for i in (2, 15):
            pg.wait_for_timeout(i * 1000)
            shot(pg, 'led-chaser', 'bom', f'supplier-unreachable-after-{i}s', w)
        pg.wait_for_timeout(20000)
        shot(pg, 'led-chaser', 'bom', 'supplier-unreachable-after-37s', w)
        det = pg.locator('.toast-details summary')
        if det.count() and det.first.is_visible():
            det.first.click(); pg.wait_for_timeout(400)
            shot(pg, 'led-chaser', 'toast', 'details-open', w)
        ctx.close()


def failure_duplicate(b):
    """A name that is exactly an existing project folder: the 'Project exists' dialog (the earlier 'LED chaser' title made a new folder LED-chaser)."""
    for w in SIZES:
        ctx, pg = new_page(b, w)
        load(pg, 'led-chaser', 'bom')
        pg.click('button[data-nav=proj]'); pg.click('[data-act=newproj]')
        pg.wait_for_selector('dialog[open] input[name=v]')
        pg.fill('dialog[open] input[name=v]', 'led-chaser')
        pg.click('dialog[open] button:has-text("Create")'); pg.wait_for_timeout(1500)
        shot(pg, 'led-chaser', 'newproject', 'exact-duplicate-exists-dialog', w)
        pg.keyboard.press('Escape'); pg.wait_for_timeout(500)
        ctx.close()


def failure_altium_outputs(b, proj_by_w):
    """On a project with a linked .PrjPcb and an OutJob: 'Generate outputs in Altium' on a computer that is not Windows."""
    for w, proj in proj_by_w.items():
        ctx, pg = new_page(b, w)
        load(pg, proj, 'outputs')
        pg.locator("[data-act=altium-step][data-step=outputs]").first.click(timeout=8000, force=True)
        for t in (3, 8):
            pg.wait_for_timeout(t * 1000)
            shot(pg, proj, 'outputs', f'generate-in-altium-clicked-after-{t}s', w)
        det = pg.locator('.toast-details summary')
        if det.count() and det.first.is_visible():
            det.first.click(); pg.wait_for_timeout(300); shot(pg, proj, 'outputs', 'altium-toast-details-open', w)
        ctx.close()


def failure_altium_import(b, prj_dir):
    """A project with a linked (fake) .PrjPcb whose BOM file is garbage: Import preview/apply; then Altium steps that cannot run on Linux."""
    proj = os.environ.get('STATES_PROJ', 'Import-Test')      # one project per width: the import fills the BOM
    for w in [int(x) for x in os.environ.get('STATES_W', '1366,1024').split(',')]:
        ctx, pg = new_page(b, w)
        load(pg, proj, 'settings')
        shot(pg, proj, 'settings', 'altium-not-linked', w)
        pg.locator('button:has-text("Create an Altium project")').first.click(); pg.wait_for_timeout(4000)
        shot(pg, proj, 'settings', 'create-altium-project-clicked', w)
        pg.keyboard.press('Escape')
        if True:
            pg.get_by_text('Link a project', exact=True).first.click(); pg.wait_for_timeout(400)
            shot(pg, proj, 'settings', 'link-menu-open', w)          # at 1024 the red toast covers 'Browse path...'
            if pg.locator('.toast-x').is_visible():
                pg.keyboard.press('Escape'); pg.locator('.toast-x').click(); pg.wait_for_timeout(300)
                pg.get_by_text('Link a project', exact=True).first.click(); pg.wait_for_timeout(300)
            pg.locator('[data-act=altium-browse]').first.click()
            pg.wait_for_selector('dialog[open] input[name=v]')
            pg.fill('dialog[open] input[name=v]', str(prj_dir).replace('Broken', 'Invalid')); shot(pg, proj, 'settings', 'link-dialog', w)
            pg.click('dialog[open] button:has-text("Link")'); pg.wait_for_timeout(3000)
            shot(pg, proj, 'settings', 'link-invalid-prjpcb-answer', w)      # an empty .PrjPcb: refused
            if pg.locator('.toast-x').is_visible():
                pg.locator('.toast-x').click(); pg.wait_for_timeout(300)
            pg.get_by_text('Link a project', exact=True).first.click(); pg.wait_for_timeout(300)
            pg.locator('[data-act=altium-browse]').first.click()
            pg.wait_for_selector('dialog[open] input[name=v]')
            pg.fill('dialog[open] input[name=v]', str(prj_dir))
            pg.click('dialog[open] button:has-text("Link")'); pg.wait_for_timeout(3000)
        load(pg, proj, 'settings'); shot(pg, proj, 'settings', 'altium-linked', w)
        load(pg, proj, 'bom'); shot(pg, proj, 'bom', 'empty-altium-linked', w)
        pg.locator('button:has-text("Import from Altium")').first.click(); pg.wait_for_timeout(2500)
        shot(pg, proj, 'bom', 'import-drawer', w)
        pg.locator('[data-act=imp-preview]').first.click(); pg.wait_for_timeout(3500)
        shot(pg, proj, 'bom', 'import-preview-ragged-csv', w)
        pg.locator('[data-act=imp-apply]').first.click(); pg.wait_for_timeout(3500)
        shot(pg, proj, 'bom', 'import-apply-ragged-csv', w)
        for page, q, label in (('outputs', 'outputs', 'Generate OutJob'), ('schematic', 'sch', None), ('layout', 'pcb', None), ('rules', 'rules', None), ('dfm', 'checks', None)):
            load(pg, proj, q); shot(pg, proj, page, 'altium-linked', w)
            if label:
                try:
                    pg.locator('button:has-text("%s")' % label).first.click(timeout=4000); pg.wait_for_timeout(6000)
                    shot(pg, proj, page, 'altium-step-clicked-on-linux', w)
                except Exception as e:
                    print('no click', page, e)
        ctx.close()


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'matrix'
    with sync_playwright() as p:
        b = p.chromium.launch()
        {'matrix': matrix, 'dialogs': dialogs, 'engine': failure_engine, 'supplier': failure_supplier, 'duplicate': failure_duplicate, 'altium_outputs': lambda b: failure_altium_outputs(b, {1366: 'Import-Test', 1024: 'Import-Test-1024'})}.get(mode, lambda b: failure_altium_import(b, sys.argv[3]))(b)
        b.close()
