"""Find every string (or string built from parts) in a JavaScript file and the code context it sits in."""
import re
from jstok import tokenize, Tok

OPEN, CLOSE = {'(': ')', '[': ']', '{': '}'}, {')': '(', ']': '[', '}': '{'}
KW_DELIM = {'return', 'case', 'throw', 'else', 'yield', 'await', 'in', 'of', 'typeof', 'instanceof', 'void', 'delete', 'do', 'new'}
DELIM = {',', ';', ':', '?', '=', '==', '===', '!=', '!==', '=>', '&&', '||', '??', '<', '>', '<=', '>=', '-', '*', '/', '%', '!',
         '&', '|', '^', '~', '+=', '-=', '*=', '/=', '%=', '&&=', '||=', '??=', '...', '<<', '>>', '>>>', '**'}
ASSIGN = {'=', '+=', '-=', '||=', '??=', '&&='}
CMP = {'==', '===', '!=', '!=='}
NOT_FN_PAREN = {'if', 'for', 'while', 'switch', 'catch', 'with', 'return', 'typeof', 'await', 'in', 'of', 'else'}

def match_pairs(toks):
    """index of matching bracket for every bracket token."""
    st, m = [], {}
    for i, t in enumerate(toks):
        if t.kind != 'p':
            continue
        if t.val in OPEN:
            st.append(i)
        elif t.val in CLOSE:
            while st and toks[st[-1]].val != CLOSE[t.val]:
                st.pop()
            if st:
                j = st.pop(); m[j] = i; m[i] = j
    return m

def expr_name(toks):
    """short readable name of an expression, for {name} in a built string."""
    toks = [t for t in toks if t.kind != 'raw']
    toks = [t for t in toks if not (t.kind == 'p' and t.val in ('(', '!', '+', '-') and False)]
    while toks and toks[0].kind == 'p' and toks[0].val in ('(', '!', '+', '-'):
        toks = toks[1:]
    while toks and toks[0].kind == 'id' and toks[0].val in ('this', 'await', 'new'):
        toks = toks[1:]
        if toks and toks[0].kind == 'p' and toks[0].val == '.': toks = toks[1:]
    if not toks or toks[0].kind != 'id':
        return 'expr'
    if len(toks) > 2 and toks[0].val in ('esc', 'escapeHtml', 'String', 'Number', 'fmt', 'trunc', 'cap', 'plural', 'fmtN', 'attr', 'escAttr') and toks[1].val == '(':
        inner = expr_name(toks[2:-1] if toks[-1].val == ')' else toks[2:])
        if inner != 'expr': return inner
    parts, k = [toks[0].val], 1
    while k + 1 < len(toks) and toks[k].kind == 'p' and toks[k].val in ('.', '?.') and toks[k + 1].kind == 'id':
        parts.append(toks[k + 1].val); k += 2
    name = '.'.join(parts)
    if k < len(toks):
        name += '()' if toks[k].val == '(' else ''
    return name[:28]

def render_tpl(t):
    """template literal -> text with {name}; nested strings inside ${} are separate chains (found by walk)."""
    out = []
    for p in t.parts:
        if isinstance(p, str): out.append(p)
        else: out.append('{' + expr_name(p) + '}')
    return ''.join(out)

class FileScan:
    def __init__(self, path, src):
        self.path, self.rows = path, []
        self.walk(tokenize(src), [])

    # ---- structure ---------------------------------------------------------------------------------------------
    def fn_labels(self, toks, m):
        """for every token index, the stack of function labels around it."""
        stack, out, lab = [], [], {}
        for i, t in enumerate(toks):
            if t.kind == 'p' and t.val == '{':
                lab[i] = self.brace_label(toks, m, i)
        closes = {}
        for i, t in enumerate(toks):
            if t.kind == 'p' and t.val == '{' and i in m: closes[m[i]] = i
        cur = []
        for i, t in enumerate(toks):
            if t.kind == 'p' and t.val == '}' and i in closes:
                if lab.get(closes[i]): cur.pop()
            out.append(tuple(cur))
            if t.kind == 'p' and t.val == '{' and i in m and lab.get(i):
                cur.append(lab[i])
        # entries pushed at '{' are visible from the next token on, which is what we want
        return out

    def brace_label(self, toks, m, i):
        p = toks[i - 1] if i else None
        if p is None: return None
        if p.kind == 'p' and p.val == ')' and (i - 1) in m:
            o = m[i - 1]; q = toks[o - 1] if o else None
            if q is not None and q.kind == 'id' and q.val not in NOT_FN_PAREN:
                return q.val
            if q is not None and q.kind == 'id': return None
            return self.anon_label(toks, m, o)
        if p.kind == 'p' and p.val == '=>':
            j = i - 2
            if j >= 0 and toks[j].kind == 'p' and toks[j].val == ')' and j in m: j = m[j]
            return self.anon_label(toks, m, j)
        return None

    def anon_label(self, toks, m, j):
        """label for a function that has no name: from the assignment target or the call it is passed to."""
        k = j - 1
        if k >= 0 and toks[k].kind == 'id' and toks[k].val == 'function': k -= 1
        if k >= 0 and toks[k].kind == 'id' and toks[k].val == 'async': k -= 1
        if k >= 0 and toks[k].kind == 'p' and toks[k].val in ASSIGN:
            tgt = []
            k -= 1
            while k >= 0 and (toks[k].kind == 'id' or (toks[k].kind == 'p' and toks[k].val in ('.', '?.'))) and toks[k].val not in ('const', 'let', 'var'):
                tgt.append(toks[k].val); k -= 1
            return ''.join(reversed(tgt)) + '=' if tgt else 'anon'
        if k >= 0 and toks[k].kind == 'p' and toks[k].val in (',', '('):
            ctx = self.back_ctx(toks, m, j)
            if ctx[0] == 'call':
                first = ctx[3]
                return ctx[1] + ('(' + first + ')' if first else '')
        if k >= 0 and toks[k].kind == 'p' and toks[k].val == ':' and k >= 1 and toks[k - 1].kind in ('id', 'str'):
            return toks[k - 1].val
        return 'anon'

    # ---- context of a chain -------------------------------------------------------------------------------------
    def callee_at(self, toks, o):
        """name chain of the callee for the '(' at index o; None if it is a grouping paren."""
        k = o - 1
        if k < 0: return None
        t = toks[k]
        if t.kind == 'id' and t.val in KW_DELIM | NOT_FN_PAREN: return None
        if t.kind == 'id':
            parts = [t.val]; k -= 1
            while k >= 1 and toks[k].kind == 'p' and toks[k].val in ('.', '?.') and toks[k - 1].kind == 'id':
                parts.append(toks[k - 1].val); k -= 2
            return '.'.join(reversed(parts))
        if t.kind == 'p' and t.val in (')', ']'): return '(call)'
        return None

    def back_ctx(self, toks, m, s):
        """what encloses the expression that starts at token s. returns a tuple (kind, ...)."""
        k, arg = s - 1, 0
        while k >= 0:
            t = toks[k]
            if t.kind == 'p':
                v = t.val
                if v in CLOSE:
                    k = m.get(k, k) - 1; continue
                if v == ',': arg += 1; k -= 1; continue
                if v == '(':
                    c = self.callee_at(toks, k)
                    if c is None: arg = 0; k -= 1; continue
                    first = ''
                    if k + 1 < len(toks) and toks[k + 1].kind == 'str': first = toks[k + 1].val
                    return ('call', c, arg, first, k)
                if v == '[':
                    p = toks[k - 1] if k else None
                    if p is not None and (p.kind in ('id', 'str') or (p.kind == 'p' and p.val in (')', ']'))) and not (p.kind == 'id' and p.val in KW_DELIM):
                        return ('index',)
                    arg = 0; k -= 1; continue
                if v == '{':
                    return ('block',)
                if v == ':':
                    if k >= 2 and toks[k - 1].kind in ('id', 'str') and toks[k - 2].kind == 'p' and toks[k - 2].val in ('{', ','):
                        return ('key', toks[k - 1].val, self.enclosing_call(toks, m, k - 1))
                    k -= 1; continue
                if v in ASSIGN:
                    tgt, j = [], k - 1
                    while j >= 0:
                        x = toks[j]
                        if x.kind == 'id' and x.val not in ('const', 'let', 'var', 'if', 'else', 'for', 'while', 'return', 'do', 'try', 'catch', 'finally'): tgt.append(x.val)
                        elif x.kind == 'p' and x.val in ('.', '?.'): tgt.append('.')
                        elif x.kind == 'p' and x.val == ']' and j in m:
                            tgt.append('[]'); j = m[j]
                        else: break
                        j -= 1
                    return ('assign', ''.join(reversed(tgt)))
                if v in CMP:
                    if k == s - 1: return ('cmp',)
                    k -= 1; continue
                if v == '=>': return ('arrow',)
                if v == ';': return ('stmt',)
                k -= 1; continue
            if t.kind == 'id':
                if t.val == 'return': return ('return',)
                if t.val == 'case': return ('case',)
                if t.val == 'throw': return ('throw',)
                if t.val in ('in', 'of', 'typeof', 'instanceof'):
                    if k == s - 1: return ('cmp',)
            k -= 1
        return ('top',)

    def enclosing_call(self, toks, m, j):
        """callee of the call whose argument list holds the object literal that contains token j ('' if none)."""
        k = j - 1
        while k >= 0:
            t = toks[k]
            if t.kind == 'p':
                if t.val in CLOSE and k in m: k = m[k] - 1; continue
                if t.val == '(':
                    return self.callee_at(toks, k) or ''
                if t.val in ('{', '[', ',', ':', '?'): k -= 1; continue
                if t.val in (';', '=') or t.val in ASSIGN: return ''
            k -= 1
        return ''

    def chain_bounds(self, toks, m, i):
        """(start, end) of the '+' chain that contains string token i."""
        def operand_start(j):          # j = index of the last token of an operand; return the first
            while j >= 0:
                t = toks[j]
                if t.kind == 'p' and t.val in CLOSE and j in m: j = m[j] - 1; continue
                if (t.kind == 'p' and (t.val in DELIM or t.val in OPEN or t.val in ('+', ';', '}'))) or (t.kind == 'id' and t.val in KW_DELIM):
                    return j + 1
                j -= 1
            return 0
        s = i
        while s >= 1 and toks[s - 1].kind == 'p' and toks[s - 1].val == '+':
            s = operand_start(s - 2)
        # forward
        ops, k = [], s
        while True:
            a = k
            while k < len(toks):
                t = toks[k]
                if t.kind == 'p' and t.val in OPEN and k in m: k = m[k] + 1; continue
                if (t.kind == 'p' and (t.val in DELIM or t.val in CLOSE or t.val in ('+', ';'))) or (t.kind == 'id' and t.val in KW_DELIM): break
                k += 1
            ops.append((a, k))
            if k < len(toks) and toks[k].kind == 'p' and toks[k].val == '+': k += 1; continue
            break
        return s, k, ops

    def walk(self, toks, outer_fns):
        m = match_pairs(toks)
        fns = self.fn_labels(toks, m)
        done = set()
        for i, t in enumerate(toks):
            if t.kind == 'tpl':
                for p in t.parts:
                    if not isinstance(p, str):
                        self.walk([x for x in p], list(outer_fns) + list(fns[i]))
            if t.kind not in ('str', 'tpl'): continue
            s, e, ops = self.chain_bounds(toks, m, i)
            if s in done: continue
            done.add(s)
            text, has_str = [], False
            for a, b in ops:
                seg = toks[a:b]
                if len(seg) == 1 and seg[0].kind == 'str': text.append(seg[0].val); has_str = True
                elif len(seg) == 1 and seg[0].kind == 'tpl': text.append(render_tpl(seg[0])); has_str = True
                else: text.append('{' + expr_name(seg) + '}')
            if not has_str: continue
            first = toks[s]
            nxt = toks[e] if e < len(toks) else None
            fwd = None
            if nxt is not None and nxt.kind == 'p' and nxt.val == ':' and s >= 1 and toks[s - 1].kind == 'p' and toks[s - 1].val in ('{', ','):
                fwd = ('keyof',)
            elif nxt is not None and nxt.kind == 'p' and nxt.val in CMP: fwd = ('cmp',)
            elif nxt is not None and nxt.kind == 'p' and nxt.val == '.' and e + 1 < len(toks):
                fwd = ('method', toks[e + 1].val)
            ctx = fwd or self.back_ctx(toks, m, s)
            extra = {}
            if ctx[0] == 'call':
                o = ctx[4]; cl = m.get(o, o)
                body = toks[o:cl]
                extra['bad'] = any(body[x].kind == 'id' and body[x].val == 'bad' and body[x + 1].val == ':' and body[x + 2].val == 'true'
                                   for x in range(len(body) - 2))
            self.rows.append({'file': self.path, 'line': first.line, 'text': ''.join(text), 'ctx': ctx,
                              'fn': list(outer_fns) + list(fns[i]), 'extra': extra})

def scan(path):
    with open(path, encoding='utf8') as f: src = f.read()
    return FileScan(path, src).rows
