"""Hand-written JavaScript tokenizer (strings, template literals with ${...}, comments, regex literals).

tokenize(src, line0=1) -> list of Tok. Template literals become one Tok(kind='tpl') whose .parts is a list of
str (literal text) and list[Tok] (the tokens of one ${...} expression). Comments are dropped.
"""
import re

class Tok:
    __slots__ = ('kind', 'val', 'line', 'parts', 'raw')
    def __init__(self, kind, val, line, parts=None, raw=''):
        self.kind, self.val, self.line, self.parts, self.raw = kind, val, line, parts, raw
    def __repr__(self):
        return f'Tok({self.kind},{self.val!r},{self.line})'

ID_START = re.compile(r'[A-Za-z_$\u0080-￿]')
ID_RE = re.compile(r'[A-Za-z0-9_$\u0080-￿]+')
NUM_RE = re.compile(r'0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d[\d_]*\.?\d*(?:[eE][+-]?\d+)?|\.\d+')
PUNCT = ['>>>=', '...', '===', '!==', '**=', '<<=', '>>=', '>>>', '&&=', '||=', '??=', '=>', '==', '!=', '<=', '>=', '&&', '||',
         '??', '?.', '++', '--', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '**', '<<', '>>']
# a '/' after one of these tokens is division; after anything else it starts a regex
KEYWORDS_BEFORE_REGEX = {'return', 'typeof', 'case', 'in', 'of', 'delete', 'void', 'throw', 'new', 'else', 'do', 'yield', 'await'}
ESC = {'n': '\n', 't': '\t', 'r': '\r', 'b': '\b', 'f': '\f', 'v': '\v', '0': '\0'}

def _unescape(src, i):
    """src[i] is the char after a backslash; return (text, new_i)."""
    c = src[i]
    if c in ESC and not (c == '0' and i + 1 < len(src) and src[i + 1].isdigit()):
        return ESC[c], i + 1
    if c == 'x' and re.match(r'[0-9a-fA-F]{2}', src[i + 1:i + 3]):
        return chr(int(src[i + 1:i + 3], 16)), i + 3
    if c == 'u':
        m = re.match(r'\{([0-9a-fA-F]+)\}', src[i + 1:])
        if m:
            return chr(int(m.group(1), 16)), i + 1 + m.end()
        if re.match(r'[0-9a-fA-F]{4}', src[i + 1:i + 5]):
            return chr(int(src[i + 1:i + 5], 16)), i + 5
    if c == '\n':
        return '', i + 1
    return c, i + 1

def tokenize(src, line0=1):
    toks, i, n, line = [], 0, len(src), line0
    def regex_allowed():
        if not toks:
            return True
        t = toks[-1]
        if t.kind in ('num', 'str', 'tpl', 'regex'):
            return False
        if t.kind == 'id':
            return t.val in KEYWORDS_BEFORE_REGEX
        return t.val not in (')', ']', '}')   # '}' is ambiguous; a regex right after a block is rare
    while i < n:
        c = src[i]
        if c == '\n':
            line += 1; i += 1; continue
        if c in ' \t\r\f\v ﻿':
            i += 1; continue
        if src.startswith('//', i):
            j = src.find('\n', i); i = n if j < 0 else j; continue
        if src.startswith('/*', i):
            j = src.find('*/', i + 2); j = n if j < 0 else j + 2
            line += src.count('\n', i, j); i = j; continue
        if c in '"\'':
            q, j, buf, l0 = c, i + 1, [], line
            while j < n and src[j] != q:
                if src[j] == '\\':
                    if src[j + 1:j + 2] == '\n': line += 1
                    s, j = _unescape(src, j + 1); buf.append(s)
                elif src[j] == '\n':
                    break
                else:
                    buf.append(src[j]); j += 1
            toks.append(Tok('str', ''.join(buf), l0)); i = j + 1; continue
        if c == '`':
            j, parts, buf, l0 = i + 1, [], [], line
            while j < n and src[j] != '`':
                if src[j] == '\\':
                    if src[j + 1:j + 2] == '\n': line += 1
                    s, j = _unescape(src, j + 1); buf.append(s)
                elif src.startswith('${', j):
                    parts.append(''.join(buf)); buf = []
                    depth, k, _ls = 1, j + 2, line
                    # find the matching close brace, skipping nested strings/templates/comments
                    while k < n and depth:
                        ch = src[k]
                        if ch == '{': depth += 1
                        elif ch == '}': depth -= 1
                        elif ch in '"\'':
                            k += 1
                            while k < n and src[k] != ch:
                                k += 2 if src[k] == '\\' else 1
                        elif ch == '`':
                            k = _skip_template(src, k) - 1
                        elif src.startswith('//', k):
                            k2 = src.find('\n', k); k = (n if k2 < 0 else k2) - 1
                        elif src.startswith('/*', k):
                            k2 = src.find('*/', k + 2); k = (n if k2 < 0 else k2 + 1)
                        k += 1
                    inner = src[j + 2:k - 1]
                    parts.append(tokenize(inner, line))
                    parts[-1].append(Tok('raw', inner, line, raw=inner))   # remember the source for naming
                    line += inner.count('\n'); j = k
                else:
                    if src[j] == '\n': line += 1
                    buf.append(src[j]); j += 1
            parts.append(''.join(buf))
            toks.append(Tok('tpl', '', l0, parts=parts)); i = j + 1; continue
        if c == '/' and regex_allowed():
            j, incls = i + 1, False
            while j < n and (src[j] != '/' or incls) and src[j] != '\n':
                if src[j] == '\\': j += 1
                elif src[j] == '[': incls = True
                elif src[j] == ']': incls = False
                j += 1
            j += 1
            while j < n and src[j].isalpha(): j += 1
            toks.append(Tok('regex', src[i:j], line)); i = j; continue
        m = NUM_RE.match(src, i) if (c.isdigit() or (c == '.' and src[i + 1:i + 2].isdigit())) else None
        if m:
            toks.append(Tok('num', m.group(), line)); i = m.end(); continue
        if ID_START.match(c):
            m = ID_RE.match(src, i); toks.append(Tok('id', m.group(), line)); i = m.end(); continue
        for p in PUNCT:
            if src.startswith(p, i):
                toks.append(Tok('p', p, line)); i += len(p); break
        else:
            toks.append(Tok('p', c, line)); i += 1
    return toks

def _skip_template(src, i):
    """src[i]=='`'; return the index just past the closing backtick."""
    j, n = i + 1, len(src)
    while j < n and src[j] != '`':
        if src[j] == '\\': j += 2; continue
        if src.startswith('${', j):
            depth, j = 1, j + 2
            while j < n and depth:
                ch = src[j]
                if ch == '{': depth += 1
                elif ch == '}': depth -= 1
                elif ch in '"\'':
                    j += 1
                    while j < n and src[j] != ch: j += 2 if src[j] == '\\' else 1
                elif ch == '`': j = _skip_template(src, j) - 1
                j += 1
            continue
        j += 1
    return j + 1
