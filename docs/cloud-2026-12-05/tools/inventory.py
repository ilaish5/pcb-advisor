#!/usr/bin/env python3
"""Inventory of every text a user can see in pcb-advisor. Re-runnable, read-only on the product code.

    python3 docs/cloud-2026-12-05/tools/inventory.py            # writes texts.tsv, texts-excluded.tsv, inventory-stats.json
Only the standard library is used (Python >= 3.9). JS is read with our own tokenizer (jstok.py), Python with ast.
"""
import ast, collections, hashlib, html, json, os, re, sys
from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.join(HERE, '..')
sys.path.insert(0, HERE)
import jsextract, pyextract  # noqa: E402

SERVER_CORE = ['serve', 'store', 'stages', 'ledger', 'limits', 'turn_truth', 'readiness', 'turn_effects', 'pin_decisions']
FIELD_KEYS = {'error', 'message', 'note', 'why', 'detail', 'hint', 'title', 'label', 'reason', 'next', 'summary', 'text', 'warning',
              'say', 'tip', 'body', 'headline', 'advice', 'fix', 'cause', 'problem', 'description', 'empty', 'placeholder', 'caption',
              'question', 'answer', 'prompt', 'instruction', 'help', 'verdict', 'status_text', 'subtitle', 'explain', 'what', 'meaning'}
LETTER = re.compile(r'[^\W\d_]', re.U)
WORD = re.compile(r"[^\W\d_]{2,}", re.U)

# ------------------------------------------------------------------------------------------------------------------
def looks_technical(t):
    s = t.strip()
    if not s: return 'empty'
    if re.fullmatch(r'[{}\w .:/\\#@%\[\]()=<>*+~^$|,;"\'&?!-]*', s) and re.match(r'^(https?://|/api/|/ui/|\./|\.\./|/[a-z_]+(/|$)|[A-Za-z]:\\)', s): return 'url/path'
    if re.match(r'^[.#\[][\w\-\[\]="\'.#:> ,*()~+^$|]+$', s) or re.search(r'(^|\s)[.#][A-Za-z][\w-]*(\s|$|[.:\[>])', s) and ' ' not in s.strip('.#'): return 'css selector'
    if re.search(r'\b(data|aria)-[a-z]+', s) and not re.search(r'[A-Z][a-z]+ [a-z]+', s): return 'attribute/selector'
    if re.match(r'^[\w-]+\s*:\s*[^ ].*;\s*$', s) and ' ' not in s.split(':', 1)[0]: return 'css declaration'
    if re.search(r'\\[bdswBDSW(\[]|\(\?[:=!<]|\[\^|\\u[0-9a-f]{4}', s) or re.search(r'\)\|\(|\|\\b|\\b\|', s): return 'regex'
    if re.search(r'\b(SELECT|INSERT|CREATE TABLE)\b .* (FROM|INTO|\()', s): return 'sql'
    if re.match(r'^[\w.-]+\.(py|js|json|md|css|html|csv|tsv|zip|pdf|txt|log|sqlite3?|PcbDoc|SchDoc|PrjPcb)$', s): return 'file name'
    if re.match(r'^(Mozilla|Content-|application/|text/|image/|utf-?8|[A-Z][a-z]+-[A-Z][a-z]+$)', s): return 'protocol token'
    if re.fullmatch(r'[\w:.-]+', s) and re.search(r'[a-z][._:-][a-z]', s) and ' ' not in s: return 'identifier/event/key'
    if re.search(r'\d+(\.\d+)?(px|em|rem|%|vh|vw|ms|s)\b', s) and not re.search(r'[A-Za-z]{4,} [A-Za-z]{3,}', s): return 'css/number value'
    if re.fullmatch(r'[0-9a-fA-F]{6,}', s) or re.fullmatch(r'#[0-9a-fA-F]{3,8}', s): return 'hex/colour'
    if re.search(r'\bM-?\d[\d. ,-]*[LCHVZ]|^[MLCHVZ][\d. ,-]+', s) and not LETTER.search(re.sub(r'[MLCHVZmlchvzAaSsQqTt]', '', s)): return 'svg path'
    return None

def sentence_like(t):
    """two or more real words, at least one space: could be read by a person as a phrase."""
    w = WORD.findall(re.sub(r'\{[^{}]*\}', ' ', t))
    return len(w) >= 2 and ' ' in t.strip()

def capital_word(t):
    t = re.sub(r'\s+', ' ', re.sub(r'\{[^{}]*\}', '', t)).strip()
    return bool(re.fullmatch(r'[A-Z][a-z]{2,}(?:[ -][A-Za-z][a-z]*){0,3}[.…:]?', t.strip()))

KEY_NAMES = {'Escape', 'Enter', 'Tab', 'Home', 'End', 'Backspace', 'Delete', 'Shift', 'Control', 'Alt', 'Meta', 'Space', 'Spacebar',
             'ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'PageUp', 'PageDown', 'GET', 'POST', 'PUT', 'DELETE', 'Bold', 'Date', 'Array',
             'Object', 'String', 'Number', 'Infinity', 'Error', 'Promise', 'Math', 'JSON', 'Set', 'Map'}

def tidy(t):
    t = t.replace('\t', ' ').replace('\r', '')
    t = re.sub(r'[ \u00a0]+', ' ', t.replace('\n', '\\n'))
    return t.strip()

def has_text(t):
    return bool(LETTER.search(re.sub(r'\{[^{}]*\}', ' ', t)))

# ------------------------------------------------------------------------------------------------------------------
class HtmlText(HTMLParser):
    """pulls visible text, tooltips and placeholders out of an HTML fragment (which may be built by JS: {name} stays)."""
    VOID = {'br', 'hr', 'img', 'input', 'meta', 'link', 'path', 'circle', 'rect', 'line', 'polyline', 'polygon', 'use'}
    def __init__(self, base_line=1):
        super().__init__(convert_charrefs=True)
        self.out, self.stack, self.base = [], [], base_line
    def where(self):
        return self.base + self.getpos()[0] - 1
    def cls(self):
        return ' '.join(s['class'] for s in self.stack if s.get('class'))
    def handle_starttag(self, tag, attrs):
        a = dict((k, v if v is not None else '') for k, v in attrs)
        info = {'tag': tag, 'class': a.get('class', ''), 'id': a.get('id', ''), 'role': a.get('role', ''), 'type': a.get('type', ''),
                'hidden': 'hidden' in a}
        for k in ('title', 'data-tip', 'data-title', 'aria-label', 'placeholder', 'alt', 'data-hint'):
            if a.get(k) and has_text(re.sub(r'\s+', ' ', a[k])):
                kind = 'hint' if k in ('placeholder', 'data-hint') else 'tooltip'
                if k == 'aria-label': kind = 'tooltip'
                self.out.append((kind, tidy(re.sub(r'\s+', ' ', a[k])), self.where(), f'attribute {k} of <{tag}{("#" + info["id"]) if info["id"] else ""}>', info))
        if tag == 'input' and a.get('type') in ('button', 'submit') and a.get('value') and has_text(a['value']):
            self.out.append(('button', tidy(a['value']), self.where(), f'<input type={a["type"]}>', info))
        if tag not in self.VOID: self.stack.append(info)
    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]['tag'] == tag:
                del self.stack[i:]; break
    def handle_data(self, data):
        if any(s['tag'] in ('script', 'style') for s in self.stack): return
        t = tidy(re.sub(r'\s+', ' ', data))
        if not t or not has_text(t): return
        if any(s['tag'] == 'svg' for s in self.stack) and not any(s['tag'] == 'title' for s in self.stack) and not any(s['tag'] == 'text' for s in self.stack): return
        top = self.stack[-1] if self.stack else {'tag': '', 'class': '', 'id': '', 'role': '', 'type': '', 'hidden': False}
        self.out.append((self.kind_of(top, t), t, self.where(), self.describe(top), top))
    def describe(self, top):
        s = '<' + top['tag'] + (('#' + top['id']) if top['id'] else '') + (('.' + top['class'].split()[0]) if top['class'] else '') + '>'
        return 'text of ' + s
    def kind_of(self, top, t):
        tag, c = top['tag'], ' ' + self.cls() + ' '
        anc = [s['tag'] for s in self.stack]
        if tag == 'title' and 'svg' in anc: return 'tooltip'
        if 'button' in anc or top['role'] in ('button', 'menuitem', 'tab', 'option') or (tag == 'summary') or (tag == 'a' and 'btn' in c) or 'btn' in top['class'] or tag == 'label' and False: return 'button'
        if tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'legend', 'caption', 'th') or re.search(r'\b(h|title|ttl|head|heading|hd|sec-t|st)\b', top['class']): return 'heading'
        if re.search(r'empty|none-yet|nothing', c): return 'empty state'
        if re.search(r'\b(err|error|bad|fail|warn|warning|danger)\b', c) or re.search(r'-(err|bad|warn)\b', c): return 'error'
        if re.search(r'hint|muted|note|sub\b|help|why|desc|meta|small', c) or tag in ('small', 'em', 'p'): return 'hint'
        return 'label'

def html_fragment_rows(text, line):
    p = HtmlText(line)
    try:
        p.feed(text); p.close()
    except Exception:
        pass
    return p.out

def is_html(t):
    return bool(re.search(r'<[A-Za-z][\w-]*(\s[^<>]*)?/?>', t))

# ------------------------------------------------------------------------------------------------------------------
JS_SINK_CALLS = {'toast', 'btn', 'tag', 'emptyState', 'errorLine', 'loadingLine', 'inspSec', 'kv', 'section', 'setRow', 'setSel', 'row',
                 'pl', 'esc', 'escapeHtml', 'confirm', 'alert', 'prompt', 'say', 'sysLine', 'note', 'hint', 'banner', 'chip', 'pill', 'tab'}
JS_SINK_RE = re.compile(r'(btn|button|line|note|tip|label|row|hint|msg|toast|empty|say|sys|banner|title|heading|card|chip|pill|badge|status|dialog|modal|text)$', re.I)
JS_DEAD_CALLS_RE = re.compile(r'(^|\.)(\$|\$\$|qs|qsa|querySelector(All)?|closest|matches|getElementById|getAttribute|hasAttribute|removeAttribute|'
    r'addEventListener|removeEventListener|createElement(NS)?|classList\.\w+|add|remove|toggle|contains|includes|startsWith|endsWith|indexOf|lastIndexOf|'
    r'split|join|test|exec|match(All)?|search|RegExp|Set|Map|has|get|api|ideaPost|fetch|go|icon|getIconSvg|base|onAct|act|String|Number|parseInt|parseFloat|'
    r'localStorage\.\w+|sessionStorage\.\w+|dispatchEvent|CustomEvent|Event|emit|on|off|once|postMessage|import|require|padStart|padEnd|repeat|'
    r'Object\.\w+|JSON\.\w+|Array\.\w+|setProperty|getPropertyValue|dataset|focus|scrollIntoView|matchMedia|now|log|warn|info|debug|console\.\w+|'
    r'toFixed|toLocaleString|toLocaleDateString|toLocaleTimeString|Intl\.\w+|Date|URL|URLSearchParams|encodeURIComponent|decodeURIComponent|'
    r'setTimeout|setInterval|requestAnimationFrame|\w*Observer|sort|localeCompare|push|unshift|delete|attr|css|cls|style|key|id|role|'
    r'ledger\w*|track|svg|el|h|node|make|create\w*|appendChild|append|prepend|insertAdjacent\w*|setAttribute|setAttributeNS)$')
JS_ASSIGN_DEAD = re.compile(r'(\.(className|id|href|src|type|name|value|dataset\.\w+|style\.\w+|scrollTop|scrollLeft|hidden|disabled|checked|htmlFor)|^(srcFilter|sel|mode|view|tab|filter|page))$')
JS_ASSIGN_SINK = re.compile(r'(textContent|innerText|innerHTML|outerHTML|\.title|placeholder|ariaLabel|\.label|\.text|\.msg|\.why|\.head|\.more|\.note|\.hint|\.error|\.say|^(text|html|head|more|why|msg|note|hint|title|label|say|error|tip|body|desc|empty))$')
JS_KEY_DEAD = {'act', 'kind', 'size', 'tone', 'icon', 'id', 'cls', 'stroke', 'fill', 'key', 'type', 'k', 'page', 'role', 'width', 'height', 'color',
               'class', 'className', 'href', 'src', 'url', 'path', 'method', 'selector', 'sel', 'event', 'ev', 'name_', 'mode', 'view', 'tab', 'side',
               'align', 'dir', 'variant', 'status', 'state', 'cat', 'group', 'target', 'fn', 'op', 'tag', 'format', 'fmt', 'mime', 'accept', 'rx', 'pattern',
               'stage', 'step', 'flag', 'scope', 'sort', 'order', 'dock', 'pos', 'place', 'shape', 'cursor', 'display', 'weight', 'font', 'unit', 'prop', 'field', 'col',
               'cols', 'rows', 'x', 'y', 'd', 'viewBox', 'transform', 'title_'}
JS_KEY_SINK = {'title', 'label', 'text', 'msg', 'message', 'error', 'hint', 'why', 'note', 'detail', 'next', 'placeholder', 'say', 'tip', 'summary',
               'body', 'desc', 'description', 'head', 'more', 'empty', 'name', 'value', 'html', 'caption', 'subtitle', 'reason', 'question', 'help',
               'warning', 'sub', 'heading', 'ok', 'cancel', 'yes', 'no', 'action', 'cta', 'then', 'what', 'fix'}

def js_decide(r):
    """-> (include?, kind, via, reason)"""
    t, ctx, fn = r['text'], r['ctx'], r['fn']
    c0 = ctx[0]
    if not has_text(t): return (False, '', '', 'no letters')
    if c0 in ('cmp', 'keyof', 'case', 'index'): return (False, '', '', {'cmp': 'compared with', 'keyof': 'object key', 'case': 'switch case', 'index': 'property/index name'}[c0])
    if t in KEY_NAMES and c0 not in ('call',): return (False, '', '', 'keyboard/JS name')
    via, strong, kind = '', False, None
    if c0 == 'call':
        callee, arg = ctx[1], ctx[2]
        last = callee.split('.')[-1]
        if last in ('setAttribute', 'setAttributeNS') and arg >= 1 and ctx[3] in ('title', 'placeholder', 'aria-label', 'alt'):
            return (True, 'tooltip' if ctx[3] != 'placeholder' else 'hint', f'setAttribute {ctx[3]}', '')
        if last in ('replace', 'replaceAll') and arg >= 1: strong, via = False, f'replacement text of {callee}'
        elif last in ('push', 'unshift', 'append', 'appendChild') and callee in ('parts.push', 'rows.push', 'out.push', 'h.push', 'html.push', 'lines.push', 'items.push', 'cols.push', 'acts.push', 'list.push') or callee.endswith('parts.push'):
            via = f'{callee}'
        elif last in ('Error', 'TypeError'): return (True, 'error', 'new Error(...) message', '')
        elif last in JS_SINK_CALLS or JS_SINK_RE.search(last): strong, via = True, f'argument {arg} of {callee}()'
        elif JS_DEAD_CALLS_RE.search(callee) or last in ('then', 'catch', 'forEach', 'map', 'filter', 'find', 'some', 'every', 'reduce'):
            if not (sentence_like(t) and last in ('push', 'then', 'setItem')): return (False, '', '', f'argument of {callee}()')
        else: via = f'argument {arg} of {callee}()'
        if last == 'toast': kind = 'error' if r['extra'].get('bad') or re.match(r"(error|failed|couldn.t|could not|can.t|cannot)\b", t, re.I) else 'toast'
        elif last in ('confirm', 'alert', 'prompt'): kind = 'dialog'
        elif last == 'btn': kind = 'button'
        elif last == 'emptyState': kind = 'empty state'
        elif last == 'errorLine': kind = 'error'
        elif last == 'loadingLine': kind = 'status'
        elif last in ('inspSec', 'section'): kind = 'heading'
        elif last in ('tag', 'pl', 'chip', 'pill'): kind = 'label'
    elif c0 == 'key':
        k = ctx[1]; ec = ctx[2] if len(ctx) > 2 else ''
        if k in JS_KEY_DEAD and k not in JS_KEY_SINK: return (False, '', '', f'value of key "{k}"')
        if k in JS_KEY_SINK: strong, via = True, f'key "{k}"' + (f' of {ec}()' if ec else '')
        else: via = f'key "{k}"' + (f' of {ec}()' if ec else '')
        if re.match(r'(ask[A-Z]\w*|\w*[dD]ialog|\w*[mM]odal|\w*Dlg)$', ec.split('.')[-1] if ec else ''): kind = 'dialog'
        elif ec.split('.')[-1] == 'btn' and k in ('title',): kind = 'tooltip'
        elif ec.split('.')[-1] == 'toast': kind = 'toast'
        if kind: pass
        else: kind = {'title': 'tooltip', 'label': 'button', 'error': 'error', 'placeholder': 'hint', 'message': 'toast', 'msg': 'toast', 'head': 'heading', 'heading': 'heading', 'empty': 'empty state'}.get(k)
    elif c0 == 'assign':
        tg = ctx[1]
        if JS_ASSIGN_DEAD.search(tg): return (False, '', '', f'assigned to {tg}')
        if JS_ASSIGN_SINK.search(tg): strong, via = True, f'assigned to {tg}'
        else: via = f'assigned to {tg}'
        if re.search(r'placeholder', tg): kind = 'hint'
        elif re.search(r'\.title$|ariaLabel', tg): kind = 'tooltip'
    elif c0 == 'throw': strong, via, kind = True, 'throw', 'error'
    elif c0 in ('return', 'arrow', 'top', 'stmt', 'block'): via = {'return': 'returned', 'arrow': 'arrow result', 'top': 'module level', 'stmt': 'statement', 'block': 'block'}[c0]
    else: via = c0
    tech = looks_technical(t)
    if is_html(t):
        return ('html', kind, via, '')
    if tech: return (False, '', '', 'technical: ' + tech)
    if not strong:
        if not (sentence_like(t) or capital_word(t) or (len(t.strip()) > 1 and c0 == 'key' and ctx[1] in JS_KEY_SINK)):
            return (False, '', '', 'single word / fragment in a non-text position')
    if not kind: kind = guess_kind(t)
    return (True, kind, via, '')

def guess_kind(t):
    s = t.strip()
    if re.match(r"(error|failed|couldn.t|could not|can.t|cannot|something went wrong|not available|unable)\b", s, re.I): return 'error'
    if re.match(r'(no |nothing |there (is|are) no |none )', s, re.I): return 'empty state'
    if re.match(r'(loading|reading|checking|saving|working|waiting|running|opening|searching|sending|building|generating)\b', s, re.I) or s.endswith('…') or s.endswith('...'): return 'status'
    return 'hint' if (len(s) > 28 or s.endswith(('.', '!', '?'))) else 'label'

# ------------------------------------------------------------------------------------------------------------------
PY_DEAD_CALLS_RE = re.compile(r'(^|\.)(get|pop|setdefault|getenv|startswith|endswith|split|rsplit|splitlines|strip|lstrip|rstrip|find|index|count|encode|decode|'
    r'compile|sub|subn|search|match|fullmatch|findall|finditer|escape|open|Path|joinpath|exists|mkdir|glob|rglob|join|isinstance|issubclass|getattr|hasattr|setattr|'
    r'delattr|add_argument|add_parser|add_subparsers|set_defaults|sorted|sort|set|frozenset|dict|list|tuple|str|int|float|bool|repr|len|max|min|json\.\w+|'
    r'environ\.\w+|send_header|send_response|end_headers|run|Popen|call|check_output|check_call|which|import_module|__import__|replace|removeprefix|removesuffix|'
    r'lower|upper|casefold|title|capitalize|center|ljust|rjust|zfill|format_map|index|rindex|partition|rpartition|isdigit|isalpha|translate|maketrans|'
    r'time\.\w+|dt\.\w+|datetime\.\w+|strftime|strptime|fromisoformat|mimetypes\.\w+|quote|unquote|parse_qs|urlparse|urljoin|'
    r'getLogger|basicConfig|register|connect|execute|executemany|executescript|cursor|fetchone|fetchall|create_function|pragma|'
    r'append_event|event|runlog\.\w+|log|log_message|debug|info|warning|warn|exception|critical|print|write|flush|'
    r'_event|_log|_trace|_audit|span|metric|counter|tick|stat)$')
PY_ERR_CALL_RE = re.compile(r'(Error|Exception|Refused|Denied|Rejected|Failure|Failed|Invalid|Missing|NotFound|Abort)$|(^|\.)(fail|_fail|err|_err|error|_error|bad|_bad|refuse|reject|deny|abort|_abort|reply_error|send_error|_send_error|http_error)$')
PY_LOG_CALL_RE = re.compile(r'(^|\.)(print|log|logger\.\w+|logging\.\w+|_log|log_message|debug|info|warning|warn|exception|critical|write|flush|runlog\.\w+|_event|event|_trace|append_event|stderr\.write|sys\.stderr\.write)$')

def py_decide(r, path):
    t, ctx = r['text'], r['ctx']
    c0 = ctx[0]
    base = os.path.basename(path)[:-3]
    if c0 == 'docstring': return (False, '', '', 'docstring')
    if not has_text(t): return (False, '', '', 'no letters')
    if c0 in ('dictkey', 'index', 'cmp', 'assert'): return (False, '', '', {'dictkey': 'dict key', 'index': 'subscript key', 'cmp': 'compared with', 'assert': 'assert'}[c0])
    via, strong, kind = '', False, None
    if c0 == 'raise':
        strong, via, kind = True, 'raise ' + (r.get('callee') or ''), 'error'
    elif c0 == 'key':
        k = ctx[1]
        if k in FIELD_KEYS: strong, via = True, f"reply field '{k}'"
        else: via = f"dict value '{k}'"
        kind = {'error': 'error', 'message': 'toast', 'note': 'hint', 'why': 'hint', 'detail': 'hint', 'hint': 'hint', 'title': 'heading', 'label': 'button',
                'placeholder': 'hint', 'reason': 'hint', 'next': 'hint', 'tip': 'tooltip', 'warning': 'error', 'say': 'chat system line'}.get(k)
    elif c0 == 'kw':
        k, callee = ctx[1], ctx[2]
        if k in FIELD_KEYS: strong, via = True, f"keyword '{k}' of {callee}()"
        elif k is None: via = f'**kwargs of {callee}()'
        else: return (False, '', '', f"keyword '{k}' of {callee}()")
        kind = 'error' if k in ('error', 'warning') else ('toast' if k == 'message' else None)
        if PY_LOG_CALL_RE.search(callee): return (False, '', '', f'log call {callee}()')
    elif c0 == 'call':
        callee, arg = ctx[1], ctx[2]
        if PY_LOG_CALL_RE.search(callee): return (False, '', '', f'log/print call {callee}()')
        if PY_ERR_CALL_RE.search(callee): strong, via, kind = True, f'argument of {callee}()', 'error'
        elif PY_DEAD_CALLS_RE.search(callee):
            if not (callee.split('.')[-1] in ('get', 'replace', 'setdefault') and arg >= 1 and sentence_like(t)):
                return (False, '', '', f'argument of {callee}()')
            via = f'argument of {callee}()'
        else: via = f'argument of {callee}()'
    elif c0 == 'recv': return (False, '', '', f'literal receiver of .{ctx[1]}()')
    elif c0 == 'assign': via = f'assigned to {ctx[1]}'
    elif c0 == 'return': via = 'returned'
    elif c0 in ('other', 'top', 'stmt', 'dict'): via = c0
    tech = looks_technical(t)
    if tech: return (False, '', '', 'technical: ' + tech)
    if not strong and not sentence_like(t):
        if not (len(t.strip()) > 2 and capital_word(t) and c0 in ('key', 'return', 'assign') and ctx[-1] != '' ):
            return (False, '', '', 'single word / fragment in a non-text position')
    if not strong and re.search(r'[\u0590-\u05ff]', t):
        return (False, '', '', 'Hebrew keyword vocabulary (intent matching)')
    if not kind:
        kind = 'chat system line' if base in ('turn_truth', 'turn_effects') else guess_kind(t)
    return (True, kind, via, '')

# ------------------------------------------------------------------------------------------------------------------
def rel(p): return os.path.relpath(p, ROOT).replace(os.sep, '/')

def short_id_prefix(path):
    p = rel(path)
    if p.startswith('ui/js/views/'): return 'ui-' + os.path.basename(p)[:-3]
    if p.startswith('ui/js/'): return 'ui-' + os.path.basename(p)[:-3]
    if p.startswith('ui/'): return 'ui-' + os.path.splitext(os.path.basename(p))[0]
    if p.startswith('scripts/'): return 'srv-' + os.path.splitext(p[8:].replace('/', '_'))[0]
    return os.path.splitext(os.path.basename(p))[0]

def fn_trigger(fns):
    f = [x for x in fns if x]
    return ' > '.join(f[-2:]) if f else 'module level'

def js_rows(path, rows_out, excl):
    for r in jsextract.scan(path):
        dec = js_decide(r)
        inc, kind, via, why = dec
        loc = f"{rel(path)}:{r['line']}"
        trig_fn = fn_trigger(r['fn'])
        if inc == 'html':
            got = html_fragment_rows(r['text'], r['line'])
            if not got: excl.append((loc, 'html string', 'no visible text', r['text'])); continue
            for k2, t2, ln, how, info in got:
                if looks_technical(t2): excl.append((f'{rel(path)}:{ln}', 'text node', 'technical: ' + looks_technical(t2), t2)); continue
                if not (sentence_like(t2) or capital_word(t2) or k2 in ('tooltip', 'button', 'hint', 'heading', 'error', 'empty state') or len(t2) > 2):
                    excl.append((f'{rel(path)}:{ln}', 'text node', 'single short fragment', t2)); continue
                if re.fullmatch(r'[{}\w.()\s]*', t2) and re.fullmatch(r'(\{[^{}]*\}\s*)+', t2): continue
                trig = f"{how}; built by {trig_fn}"
                if any(re.match(r'(ask[A-Z]\w*|\w*[dD]ialog\w*|\w*[mM]odal\w*|\w*Dlg\w*|\w*dlg\w*)$', x or '') for x in r['fn']):
                    trig += ' (inside a dialog)'
                    if k2 in ('label', 'hint'): k2 = 'dialog'
                if info.get('hidden'): trig += ' (element starts hidden)'
                rows_out.append((loc.split(':')[0] + ':' + str(ln), k2 if k2 else 'label', trig, t2, path))
        elif inc:
            rows_out.append((loc, kind, f"{via}; in {trig_fn}", tidy(r['text']), path))
        else:
            excl.append((loc, 'js string', why, r['text']))

def py_rows(path, rows_out, excl, only_strong=False):
    for r in pyextract.scan(path):
        inc, kind, via, why = py_decide(r, path)
        loc = f"{rel(path)}:{r['line']}"
        if not inc:
            excl.append((loc, 'py string', why, r['text'])); continue
        pre = '[outside core list] ' if only_strong else ''
        rows_out.append((loc, kind, pre + (f"{via}; in {fn_trigger(r['fn'])}()" if r['fn'] else f'{via}; module level'), tidy(r['text']), path))

def index_html(path, rows_out, excl):
    src = open(path, encoding='utf8').read()
    for k2, t2, ln, how, info in html_fragment_rows(src, 1):
        if looks_technical(t2): excl.append((f'{rel(path)}:{ln}', 'text node', 'technical', t2)); continue
        trig = how + ('; element starts hidden' if info.get('hidden') else '')
        rows_out.append((f'{rel(path)}:{ln}', k2, trig, t2, path))

def import_closure(start):
    sd = os.path.join(ROOT, 'scripts')
    seen, todo = set(), [start]
    while todo:
        n = todo.pop()
        for cand in (os.path.join(sd, n + '.py'), os.path.join(sd, n, '__init__.py')):
            if os.path.exists(cand) and n not in seen:
                seen.add(n)
                try: tree = ast.parse(open(cand, encoding='utf8').read())
                except Exception: continue
                for x in ast.walk(tree):
                    if isinstance(x, ast.Import):
                        todo += [a.name.split('.')[0] for a in x.names]
                    elif isinstance(x, ast.ImportFrom) and x.module and x.level == 0:
                        todo.append(x.module.split('.')[0])
                        for a in x.names: todo.append(x.module.split('.')[0] + '/' + a.name) if False else None
    return seen

def main():
    rows, excl = [], []
    index_html(os.path.join(ROOT, 'ui', 'index.html'), rows, excl)
    uifiles = []
    for d, _, fs in os.walk(os.path.join(ROOT, 'ui', 'js')):
        uifiles += [os.path.join(d, f) for f in fs if f.endswith('.js')]
    uifiles.append(os.path.join(ROOT, 'ui', 'diagram.js'))
    for f in sorted(uifiles): js_rows(f, rows, excl)
    core = [os.path.join(ROOT, 'scripts', n + '.py') for n in SERVER_CORE]
    for f in core: py_rows(f, rows, excl)
    # Every other server module, packages included (skills/, gateway/, checks/, altium/...): the import closure from
    # serve.py missed packages and lazy imports, and the orchestrator's coverage check found page texts from them.
    # Not read: bench/ (test material), __pycache__.
    sd = os.path.join(ROOT, 'scripts')
    extra = []
    for d, dirs, fs in os.walk(sd):
        dirs[:] = sorted(x for x in dirs if x not in ('__pycache__', 'bench'))
        for f in sorted(fs):
            if f.endswith('.py'):
                r = os.path.relpath(os.path.join(d, f), sd)[:-3]
                if r not in SERVER_CORE: extra.append(r)
    for n in extra: py_rows(os.path.join(sd, n + '.py'), rows, excl, only_strong=True)
    # ids
    rows.sort(key=lambda x: (x[4], int(x[0].rsplit(':', 1)[1]), x[3]))
    used, seen_text, out = {}, collections.Counter(), []
    byfile_hashes = collections.defaultdict(dict)
    for loc, kind, trig, text, path in rows:
        key = (path, text)
        seen_text[key] += 1
        n = 4
        while True:
            h = hashlib.sha1((rel(path) + '\0' + text).encode()).hexdigest()[:n]
            prev = byfile_hashes[path].get(h)
            if prev is None or prev == text: byfile_hashes[path][h] = text; break
            n += 1
        i = f'{short_id_prefix(path)}-{h}' + ('' if seen_text[key] == 1 else f'-{seen_text[key]}')
        out.append((i, loc, kind, trig, text))
    with open(os.path.join(OUT, 'texts.tsv'), 'w', encoding='utf8', newline='') as f:
        f.write('id\tfile:line\tkind\ttrigger\ttext\n')
        for r in out: f.write('\t'.join(x.replace('\t', ' ') for x in r) + '\n')
    with open(os.path.join(OUT, 'texts-excluded.tsv'), 'w', encoding='utf8', newline='') as f:
        f.write('file:line\tsource\treason\ttext\n')
        for loc, src, why, t in sorted(excl):
            f.write('\t'.join([loc, src, why, tidy(t)[:200]]) + '\n')
    stats = {'rows': len(out), 'excluded': len(excl), 'by_kind': collections.Counter(r[2] for r in out),
             'by_file': collections.Counter(r[1].rsplit(':', 1)[0] for r in out),
             'excluded_by_reason': collections.Counter(re.sub(r'(argument of |keyword ).*|technical: .*|value of key.*|assigned to .*', r'\1…', e[2]) for e in excl),
             'closure_files_added': extra}
    json.dump(stats, open(os.path.join(HERE, 'inventory-stats.json'), 'w'), indent=1, ensure_ascii=False)
    print(json.dumps(stats, indent=1, ensure_ascii=False))

if __name__ == '__main__':
    main()
