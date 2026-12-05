"""Find every string (f-strings, % and .format, + chains, ' '.join) in a Python file, with its code context."""
import ast, re

def short(node, n=28):
    try: s = ast.unparse(node)
    except Exception: return 'expr'
    s = re.sub(r'\s+', ' ', s)
    m = re.match(r'^(?:self\.|str\()?([A-Za-z_][\w.]*)', s)
    if isinstance(node, ast.Name): return node.id
    if isinstance(node, ast.Attribute): return s[:n]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
        a = node.func.attr
        if a == 'join' and node.args: return ('list:' + short(node.args[0], n - 5))[:n]
        if a in ('strip', 'lstrip', 'rstrip', 'lower', 'upper', 'title', 'capitalize', 'replace', 'format', 'casefold', 'rstrip'): return short(node.func.value, n)
        if a == 'get' and node.args: return short(node.func.value, n - 8) + '.' + (node.args[0].value if isinstance(node.args[0], ast.Constant) else '?')
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ('str', 'repr', 'int', 'float', 'len', 'abs', 'round', 'sorted', 'list', 'set', 'max', 'min', 'sum') and node.args:
        return (node.func.id + ' ' + short(node.args[0], n - 4)) if node.func.id in ('len', 'sum', 'max', 'min') else short(node.args[0], n)
    if isinstance(node, ast.Call) and isinstance(node.func, (ast.Name, ast.Attribute)):
        f = ast.unparse(node.func); return (f.split('.')[-1] + '()')[:n]
    if isinstance(node, ast.Subscript): return s[:n]
    return s[:n]

class Ext(ast.NodeVisitor):
    def __init__(self, path, tree):
        self.path, self.rows, self.consumed = path, [], set()
        self.parents = {}
        for p in ast.walk(tree):
            for c in ast.iter_child_nodes(p): self.parents[c] = p
        self.tree = tree
        self.docstrings = set()
        for n in ast.walk(tree):
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body \
               and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant) and isinstance(n.body[0].value.value, str):
                self.docstrings.add(n.body[0].value)
        self.visit(tree)

    # ---- rendering ------------------------------------------------------------------------------------------
    def render(self, n):
        """text of a string-valued expression, or None if it is not (or does not contain) a literal string."""
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            self.consumed.add(n); return n.value
        if isinstance(n, ast.JoinedStr):
            self.consumed.add(n); out = []
            for v in n.values:
                if isinstance(v, ast.Constant): out.append(str(v.value)); self.consumed.add(v)
                elif isinstance(v, ast.FormattedValue):
                    out.append('{' + short(v.value) + '}'); self.consumed.add(v)
                    if v.format_spec is not None:
                        for x in ast.walk(v.format_spec): self.consumed.add(x)
                    self.visit(v.value)
            return ''.join(out)
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            l, r = self.render(n.left), self.render(n.right)
            if l is None and r is None: return None
            self.consumed.add(n)
            return (l if l is not None else '{' + short(n.left) + '}') + (r if r is not None else '{' + short(n.right) + '}')
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod):
            l = self.render(n.left)
            if l is None: return None
            self.consumed.add(n)
            args = list(n.right.elts) if isinstance(n.right, ast.Tuple) else [n.right]
            it = iter(args)
            def sub(m):
                if m.group(1): return '{' + m.group(1) + '}'
                try: return '{' + short(next(it)) + '}'
                except StopIteration: return '{}'
            return re.sub(r'%(?:\((\w+)\))?[-#0 +]*\d*(?:\.\d+)?[sdrfxXgi]', sub, l)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'format':
            l = self.render(n.func.value)
            if l is None: return None
            self.consumed.add(n)
            pos = iter(n.args); kw = {k.arg for k in n.keywords}
            def sub(m):
                f = m.group(1).split(':')[0].split('!')[0]
                if f == '': 
                    try: return '{' + short(next(pos)) + '}'
                    except StopIteration: return '{}'
                if f.isdigit() and int(f) < len(n.args): return '{' + short(n.args[int(f)]) + '}'
                return '{' + f + '}'
            return re.sub(r'\{([^{}]*)\}', sub, l)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'join' and n.args:
            sep = self.render(n.func.value)
            if sep is None: return None
            a = n.args[0]
            if isinstance(a, (ast.List, ast.Tuple)):
                parts = []
                for e in a.elts:
                    t = self.render(e); parts.append(t if t is not None else '{' + short(e) + '}')
                self.consumed.add(n); return sep.join(parts)
            if isinstance(a, ast.GeneratorExp) or isinstance(a, ast.ListComp):
                t = self.render(a.elt)
                self.consumed.add(n); return sep.join([t if t is not None else '{' + short(a.elt) + '}', '…']) if t is not None else None
            return None
        if isinstance(n, ast.IfExp):
            return None
        return None

    # ---- context ---------------------------------------------------------------------------------------------
    def fn_stack(self, n):
        out = []
        while n in self.parents:
            n = self.parents[n]
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)): out.append(n.name)
            elif isinstance(n, ast.ClassDef): out.append(n.name)
        return list(reversed(out))

    def ctx(self, n):
        """climb to the first parent that says what the string is used for."""
        cur = n
        while cur in self.parents:
            p = self.parents[cur]
            if isinstance(p, ast.Dict):
                if any(k is cur for k in p.keys): return ('dictkey',)
                for k, v in zip(p.keys, p.values):
                    if v is cur: return ('key', k.value if isinstance(k, ast.Constant) else None)
                return ('dict',)
            if isinstance(p, ast.keyword): 
                call = self.parents.get(p)
                return ('kw', p.arg, self.callee(call))
            if isinstance(p, ast.Call):
                if cur is p.func or (isinstance(p.func, ast.Attribute) and cur is p.func.value):
                    return ('recv', p.func.attr if isinstance(p.func, ast.Attribute) else '')
                idx = p.args.index(cur) if cur in p.args else -1
                return ('call', self.callee(p), idx)
            if isinstance(p, ast.Raise): return ('raise',)
            if isinstance(p, ast.Compare): return ('cmp',)
            if isinstance(p, ast.Subscript): return ('index',)
            if isinstance(p, ast.Assert): return ('assert',)
            if isinstance(p, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                t = p.targets[0] if isinstance(p, ast.Assign) else p.target
                return ('assign', ast.unparse(t)[:40])
            if isinstance(p, ast.Return): return ('return',)
            if isinstance(p, ast.Expr): return ('stmt',)
            if isinstance(p, ast.comprehension) or isinstance(p, ast.arguments): return ('other',)
            if isinstance(p, ast.stmt): return ('other',)
            cur = p
        return ('top',)

    def callee(self, call):
        if call is None or not isinstance(call, ast.Call): return ''
        try: return ast.unparse(call.func)
        except Exception: return ''

    def raise_name(self, n):
        cur = n
        while cur in self.parents:
            p = self.parents[cur]
            if isinstance(p, ast.Call): return self.callee(p)
            if isinstance(p, ast.Raise): return ''
            cur = p
        return ''

    # ---- visiting --------------------------------------------------------------------------------------------
    def generic_visit(self, node):
        if node in self.consumed: return
        if isinstance(node, (ast.Constant, ast.JoinedStr, ast.BinOp, ast.Call, ast.IfExp)):
            t = self.render(node) if not isinstance(node, ast.IfExp) else None
            if t is not None:
                doc = isinstance(node, ast.Constant) and node in self.docstrings
                c = ('docstring',) if doc else self.ctx(node)
                if c[0] == 'raise' or (c[0] == 'call' and False): pass
                self.rows.append({'file': self.path, 'line': node.lineno, 'text': t, 'ctx': c,
                                  'fn': self.fn_stack(node), 'callee': self.raise_name(node) if c[0] == 'raise' else ''})
                # visit non-string children (nested expressions inside f-string braces, call args)
                for ch in ast.iter_child_nodes(node):
                    if ch not in self.consumed: self.visit(ch)
                return
        super().generic_visit(node)

def scan(path):
    src = open(path, encoding='utf8').read()
    return Ext(path, ast.parse(src)).rows
