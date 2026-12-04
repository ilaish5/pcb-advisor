"""Static DelphiScript linter tests for scripts/altium/bridge/AdvisorBridge.pas (read-only).

Checks caught offline in pytest before Altium ever executes the script:
  1. IDispatch record reads (.Corner, .BoundingRectangle*) which crash Altium when
     accessed through an IDispatch variable instead of a typed interface (writes like
     .Corner := Point(...) are allowed).
  2. Known Altium-crashing API calls (GetState_DescriptionString, DM_PortObjects,
     DM_PartDesignator, .Tag).
  3. PreProcess / PostProcess balance (per routine and file-wide), preventing open
     undo groups that corrupt Altium's undo history.
  4. Pascal operator precedence traps: `not A = B` (parsed as `(not A) = B`) and
     unparenthesized comparisons next to `and`/`or`/`xor`.
  5. Defined-before-use: routines referenced before their definition in the file.

Ported in part from altium-mcp (MIT): server/sandbox.py (lines 489-608) and
server/tests/test_script_bundle.py (lines 19-26) (commit c0f86da).
"""
from dataclasses import dataclass
import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parent.parent
BRIDGE_PAS = REPO / "scripts" / "altium" / "bridge" / "AdvisorBridge.pas"

# Known pre-existing violations in AdvisorBridge.pas (read-only here; another task
# owns AdvisorBridge.pas). Keyed by (rule, routine, detail) with explicit reasons so
# pytest passes today and immediately flags any new violation.
KNOWN_VIOLATIONS: dict[tuple[str, str, str], str] = {
    ("idispatch_record_read", "PcbCheck", "O.BoundingRectangle"): (
        "Pre-existing IDispatch record read (O : IDispatch in PcbCheck); "
        "should type O as IPCB_BoardOutline and R as TCoordRect."
    ),
    ("idispatch_record_read", "PcbExtent", "C.BoundingRectangleNoNameComment"): (
        "Pre-existing IDispatch record read (C : IDispatch in PcbExtent); "
        "should type C as IPCB_Component and R as TCoordRect."
    ),
    ("typed_only_property", "StackLayerProps", "L.CopThickness"): (
        "Found by D3 in a routine nothing calls (A5); not fixed, the .pas is not touched this round. "
        "See docs/cloud-2026-12-04/reports/s6-altium-offline.md."
    ),
}


@dataclass(frozen=True)
class LintFinding:
    rule: str
    routine: str
    detail: str
    line: int
    message: str

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.rule, self.routine, self.detail)


_ROUTINE_RE = re.compile(r"^\s*(?:function|procedure)\s+([A-Za-z_]\w*)", re.IGNORECASE)
_ANY_DECL_RE = re.compile(
    r"([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*:\s*([A-Za-z_]\w*)\b", re.IGNORECASE
)
_IDISPATCH_DECL_RE = re.compile(
    r"([A-Za-z_]\w*(?:\s*,\s*[A-Za-z_]\w*)*)\s*:\s*IDispatch\b", re.IGNORECASE
)
_IDISPATCH_RESULT_RE = re.compile(r"(?:\)|^\s*)\s*:\s*IDispatch\s*;", re.IGNORECASE)
_PREC_TOKEN_RE = re.compile(
    r":=|<>|<=|>=|[=<>()\[\];,]|\b(?:and|or|xor|then|do|of|else|begin|end|until|if|while|repeat|case)\b",
    re.IGNORECASE,
)
_NOT_CMP_RE = re.compile(
    r"\bnot\s+(?!\()[A-Za-z_][\w.]*(?:\([^()]*\)|\[[^\]]*\])*\s*(?:<>|<=|>=|=|<|>)",
    re.IGNORECASE,
)

# API calls known to crash Altium without raising a catchable script error.
# Ported from altium-mcp (MIT): server/sandbox.py (KNOWN_CRASHES, commit c0f86da).
KNOWN_CRASHES: list[tuple[str, str, str]] = [
    ("GetState_DescriptionString", r"\bGetState_DescriptionString\b",
     "crashes when called on objects from a schematic iterator"),
    ("DM_PortObjects", r"\bDM_PortObjects\b", "crashes Altium"),
    ("DM_PartDesignator", r"\bDM_PartDesignator\b",
     "does not exist; use DM_LogicalPartDesignator"),
    (".Tag", r"\.Tag\b", "schematic objects have no Tag property"),
]


def blank_strings_and_comments(code: str) -> str:
    """Replace DelphiScript string literals and comments with spaces, keeping line count and offsets."""
    out = list(code)
    i, n = 0, len(code)
    while i < n:
        c = code[i]
        if c == "'":
            j = i + 1
            while j < n and code[j] != "\n":
                if code[j] == "'" and j + 1 < n and code[j + 1] == "'":
                    j += 2
                    continue
                if code[j] == "'":
                    break
                j += 1
            end = min(j + 1, n)
        elif code.startswith("//", i):
            j = code.find("\n", i)
            end = n if j < 0 else j
        elif c == "{" or code.startswith("(*", i):
            close = "}" if c == "{" else "*)"
            j = code.find(close, i + 1)
            end = n if j < 0 else j + len(close)
        else:
            i += 1
            continue
        for k in range(i, end):
            if out[k] != "\n":
                out[k] = " "
        i = end
    return "".join(out)


def _record_read_re(untyped: list[str]) -> re.Pattern:
    return re.compile(
        r"\b(" + "|".join(map(re.escape, untyped)) + r")\s*\.\s*(Corner|BoundingRectangle\w*)\b(?!\s*:=)",
        re.IGNORECASE,
    )


def _split_routines(clean_lines: list[str]) -> list[tuple[str, int, int]]:
    """Return [(routine_name, start_idx_0based, end_idx_exclusive)] for top-level routines."""
    starts = [i for i, ln in enumerate(clean_lines) if _ROUTINE_RE.match(ln)]
    out = []
    for idx, start in enumerate(starts):
        end = starts[idx + 1] if idx + 1 < len(starts) else len(clean_lines)
        m = _ROUTINE_RE.match(clean_lines[start])
        out.append((m.group(1) if m else "", start, end))
    return out


def _routine_at_line(routines: list[tuple[str, int, int]], line_1based: int) -> str:
    idx = line_1based - 1
    for name, start, end in routines:
        if start <= idx < end:
            return name
    return "<global>"


def check_idispatch_record_reads(clean: str) -> list[LintFinding]:
    """Flag reads of .Corner or .BoundingRectangle* through IDispatch variables."""
    clean_lines = clean.splitlines()
    routines = _split_routines(clean_lines)
    first_routine = routines[0][1] if routines else len(clean_lines)

    global_head = "\n".join(clean_lines[:first_routine])
    global_untyped = [
        x.strip() for g in _IDISPATCH_DECL_RE.findall(global_head) for x in g.split(",")
    ]

    findings: list[LintFinding] = []
    for rname, start, end in routines:
        rtext = "\n".join(clean_lines[start:end])
        m = _ROUTINE_RE.match(clean_lines[start])
        after_name = rtext[m.end() if m else 0 :]
        b = re.search(r"\bbegin\b", after_name, re.IGNORECASE)
        head = after_name[: b.start()] if b else after_name

        local_typed = {
            x.strip().lower()
            for g, typ in _ANY_DECL_RE.findall(head)
            if typ.lower() != "idispatch"
            for x in g.split(",")
        }
        local_untyped = [
            x.strip() for g in _IDISPATCH_DECL_RE.findall(head) for x in g.split(",")
        ]
        if _IDISPATCH_RESULT_RE.search(head):
            local_untyped.append("Result")
        effective_global = [g for g in global_untyped if g.lower() not in local_typed]
        untyped = list(dict.fromkeys(effective_global + local_untyped))
        if not untyped:
            continue

        rec_re = _record_read_re(untyped)
        for off, cln in enumerate(clean_lines[start:end]):
            for rm in rec_re.finditer(cln):
                expr = f"{rm.group(1)}.{rm.group(2)}"
                lineno = start + off + 1
                findings.append(
                    LintFinding(
                        rule="idispatch_record_read",
                        routine=rname,
                        detail=expr,
                        line=lineno,
                        message=(
                            f"line {lineno} ({rname}): reading .{rm.group(2)} through IDispatch "
                            f"variable ({rm.group(1)}) can crash Altium; declare with a typed interface"
                        ),
                    )
                )
    return findings


def check_preprocess_balance(clean: str) -> list[LintFinding]:
    """Flag unbalanced .PreProcess / .PostProcess calls per routine and file-wide."""
    clean_lines = clean.splitlines()
    routines = _split_routines(clean_lines)
    findings: list[LintFinding] = []

    for rname, start, end in routines:
        rtext = "\n".join(clean_lines[start:end])
        pre = len(re.findall(r"\.PreProcess\b", rtext, re.IGNORECASE))
        post = len(re.findall(r"\.PostProcess\b", rtext, re.IGNORECASE))
        if pre != post:
            findings.append(
                LintFinding(
                    rule="preprocess_balance",
                    routine=rname,
                    detail=f"pre={pre},post={post}",
                    line=start + 1,
                    message=(
                        f"line {start + 1} ({rname}): {pre} PreProcess vs {post} PostProcess call(s); "
                        "an unclosed undo group corrupts Altium's undo history"
                    ),
                )
            )

    total_pre = len(re.findall(r"\.PreProcess\b", clean, re.IGNORECASE))
    total_post = len(re.findall(r"\.PostProcess\b", clean, re.IGNORECASE))
    if total_pre != total_post and not findings:
        findings.append(
            LintFinding(
                rule="preprocess_balance",
                routine="<file>",
                detail=f"pre={total_pre},post={total_post}",
                line=1,
                message=f"file-wide imbalance: {total_pre} PreProcess vs {total_post} PostProcess call(s)",
            )
        )
    return findings


def check_precedence(clean: str) -> list[LintFinding]:
    """Flag `not A = B` and unparenthesized comparisons next to `and`/`or`/`xor`."""
    clean_lines = clean.splitlines()
    routines = _split_routines(clean_lines)
    findings: list[LintFinding] = []

    # 1. `not A = B` (binds as `(not A) = B`)
    for lineno, text in enumerate(clean_lines, 1):
        for m in _NOT_CMP_RE.finditer(text):
            snippet = " ".join(m.group(0).split())
            rname = _routine_at_line(routines, lineno)
            findings.append(
                LintFinding(
                    rule="not_comparison_precedence",
                    routine=rname,
                    detail=snippet,
                    line=lineno,
                    message=(
                        f"line {lineno} ({rname}): '{snippet} ...' parses as '(not ...) = ...'; "
                        "write 'not (A = B)' or 'A <> B'"
                    ),
                )
            )

    # 2. Unparenthesized comparison next to and/or/xor
    frames: list[list] = [[False, None]]
    line = 1
    pos = 0

    def _emit_if_bad(frame):
        if frame[0] and frame[1] is not None:
            ln = frame[1]
            rname = _routine_at_line(routines, ln)
            findings.append(
                LintFinding(
                    rule="logic_comparison_precedence",
                    routine=rname,
                    detail=f"line:{ln}",
                    line=ln,
                    message=(
                        f"line {ln} ({rname}): comparison next to and/or/xor without parentheses; "
                        "write '(A = 1) and (B = 2)'"
                    ),
                )
            )

    for m in _PREC_TOKEN_RE.finditer(clean):
        line += clean.count("\n", pos, m.start())
        pos = m.start()
        tok = m.group(0).lower()
        if tok in "([":
            frames.append([False, None])
        elif tok in ")]":
            if len(frames) > 1:
                _emit_if_bad(frames.pop())
        elif tok in ("<>", "<=", ">=", "=", "<", ">"):
            frames[-1][0] = True
        elif tok in ("and", "or", "xor"):
            if frames[-1][1] is None:
                frames[-1][1] = line
        elif tok == ",":
            _emit_if_bad(frames[-1])
            frames[-1] = [False, None]
        else:
            for f in frames:
                _emit_if_bad(f)
            frames = [[False, None]]
    for f in frames:
        _emit_if_bad(f)

    return findings


def check_defined_before_use(clean: str) -> list[LintFinding]:
    """Flag top-level routines referenced before their definition in the script."""
    clean_lines = clean.splitlines()
    routines = _split_routines(clean_lines)
    defs: dict[str, tuple[str, int]] = {}
    for m in re.finditer(r"^(?:function|procedure)\s+([A-Za-z_]\w*)", clean, re.MULTILINE | re.IGNORECASE):
        defs.setdefault(m.group(1).lower(), (m.group(1), m.start()))

    findings: list[LintFinding] = []
    for _low, (orig, pos) in defs.items():
        prefix = clean[:pos]
        # Exclude property/method accesses (Obj.Name)
        m = re.search(r"(?<!\.)\b" + re.escape(orig) + r"\b", prefix, re.IGNORECASE)
        if m:
            use_line = clean.count("\n", 0, m.start()) + 1
            def_line = clean.count("\n", 0, pos) + 1
            caller = _routine_at_line(routines, use_line)
            findings.append(
                LintFinding(
                    rule="defined_before_use",
                    routine=caller,
                    detail=orig,
                    line=use_line,
                    message=(
                        f"line {use_line} ({caller}): routine '{orig}' is used before its "
                        f"definition at line {def_line}"
                    ),
                )
            )
    return findings


def check_known_crashes(clean: str) -> list[LintFinding]:
    """Flag calls known to crash Altium without a catchable script exception."""
    clean_lines = clean.splitlines()
    routines = _split_routines(clean_lines)
    findings: list[LintFinding] = []
    for lineno, text in enumerate(clean_lines, 1):
        for label, pat, why in KNOWN_CRASHES:
            if re.search(pat, text, re.IGNORECASE):
                rname = _routine_at_line(routines, lineno)
                findings.append(
                    LintFinding(
                        rule="known_crash",
                        routine=rname,
                        detail=label,
                        line=lineno,
                        message=f"line {lineno} ({rname}): {label} {why}",
                    )
                )
    return findings


# Typed-interface-only properties: reading them through an IDispatch variable crashes or misbehaves (live: CopperThickness).
TYPED_ONLY_PROPS = ("CopperThickness", "CopThickness")

# try/except budget (ARCHITECTURE.md "Never rely on try/except"): the except blocks no check can replace, per routine.
EXCEPT_BUDGET: dict[str, int] = {
    "SaveRetry": 1, "LibFootprintsBatch": 2, "Run": 1,
    # real violation found by D2, not fixed here (the .pas is not touched this round): 7 try/except in a routine nothing calls.
    # See docs/cloud-2026-12-04/reports/s6-altium-offline.md (A5, D2).
    "StackLayerProps": 7,
}

_SCALARS = {"string", "integer", "boolean", "double", "extended", "single", "cardinal", "int64", "char", "byte",
            "word", "longint", "tcoord", "variant", "widestring"}


def check_global_nil_tests(clean: str) -> list[LintFinding]:
    """D1: a unit-level variable is not nil before it is assigned in DelphiScript (live: `Touched <> nil` was true on
    an unassigned global, so every run stopped on its first step). Flag any global object/interface variable tested
    against nil; make it in Run instead."""
    clean_lines = clean.splitlines()
    routines = _split_routines(clean_lines)
    first = routines[0][1] if routines else len(clean_lines)
    head = "\n".join(clean_lines[:first])
    names = [
        x.strip()
        for g, typ in _ANY_DECL_RE.findall(head)
        if typ.lower() not in _SCALARS
        for x in g.split(",")
    ]
    findings: list[LintFinding] = []
    for name in dict.fromkeys(names):
        pat = re.compile(r"\b" + re.escape(name) + r"\s*(?:=|<>)\s*nil\b|\bnil\s*(?:=|<>)\s*" + re.escape(name) + r"\b", re.IGNORECASE)
        for lineno, text in enumerate(clean_lines, 1):
            if lineno <= first:
                continue
            if pat.search(text):
                rname = _routine_at_line(routines, lineno)
                rstart = next((r[1] for r in routines if r[0] == rname), first)
                if rname != "<global>" and re.search(r"\b" + re.escape(name) + r"\s*:(?!=)", "\n".join(clean_lines[rstart:lineno])):
                    continue    # a local of the same name shadows the global
                findings.append(LintFinding(
                    rule="global_nil_test", routine=rname, detail=name, line=lineno,
                    message=f"line {lineno} ({rname}): unit-level variable {name} is tested against nil; an unassigned global is not nil in Altium, create it in Run",
                ))
    return findings


def check_typed_only_properties(clean: str) -> list[LintFinding]:
    """D3: properties that exist only on a typed interface, read or written through an IDispatch variable."""
    clean_lines = clean.splitlines()
    routines = _split_routines(clean_lines)
    first = routines[0][1] if routines else len(clean_lines)
    global_untyped = [x.strip() for g in _IDISPATCH_DECL_RE.findall("\n".join(clean_lines[:first])) for x in g.split(",")]
    props = "|".join(TYPED_ONLY_PROPS)
    findings: list[LintFinding] = []
    for rname, start, end in routines:
        rtext = "\n".join(clean_lines[start:end])
        m = _ROUTINE_RE.match(clean_lines[start])
        after = rtext[m.end() if m else 0:]
        b = re.search(r"\bbegin\b", after, re.IGNORECASE)
        head = after[: b.start()] if b else after
        typed = {x.strip().lower() for g, typ in _ANY_DECL_RE.findall(head) if typ.lower() != "idispatch" for x in g.split(",")}
        untyped = [x.strip() for g in _IDISPATCH_DECL_RE.findall(head) for x in g.split(",")]
        if _IDISPATCH_RESULT_RE.search(head):
            untyped.append("Result")
        untyped = list(dict.fromkeys([g for g in global_untyped if g.lower() not in typed] + untyped))
        if not untyped:
            continue
        rec = re.compile(r"\b(" + "|".join(map(re.escape, untyped)) + r")\s*\.\s*(" + props + r")\b", re.IGNORECASE)
        for off, cln in enumerate(clean_lines[start:end]):
            for rm in rec.finditer(cln):
                lineno = start + off + 1
                findings.append(LintFinding(
                    rule="typed_only_property", routine=rname, detail=f"{rm.group(1)}.{rm.group(2)}", line=lineno,
                    message=f"line {lineno} ({rname}): {rm.group(2)} is a typed-interface property; {rm.group(1)} is an IDispatch variable",
                ))
    return findings


def check_except_budget(clean: str) -> list[LintFinding]:
    """D2: try/except is allowed only where no check can replace it (EXCEPT_BUDGET, per routine); try/finally is free."""
    clean_lines = clean.splitlines()
    routines = _split_routines(clean_lines)
    counts: dict[str, int] = {}
    first_line: dict[str, int] = {}
    for m in re.finditer(r"\bexcept\b", clean, re.IGNORECASE):
        ln = clean.count("\n", 0, m.start()) + 1
        r = _routine_at_line(routines, ln)
        counts[r] = counts.get(r, 0) + 1
        first_line.setdefault(r, ln)
    findings: list[LintFinding] = []
    for r, n in counts.items():
        allowed = EXCEPT_BUDGET.get(r, 0)
        if n > allowed:
            findings.append(LintFinding(
                rule="except_budget", routine=r, detail=f"except={n},allowed={allowed}", line=first_line[r],
                message=f"line {first_line[r]} ({r}): {n} try/except block(s), {allowed} allowed; check first (nil, count, kind) and Say('ERR ...') instead",
            ))
    return findings


def lint_delphiscript(source: str) -> list[LintFinding]:
    """Run all static DelphiScript checks on source text."""
    clean = blank_strings_and_comments(source.replace("\r\n", "\n"))
    return (
        check_idispatch_record_reads(clean)
        + check_known_crashes(clean)
        + check_preprocess_balance(clean)
        + check_precedence(clean)
        + check_defined_before_use(clean)
        + check_global_nil_tests(clean)
        + check_typed_only_properties(clean)
        + check_except_budget(clean)
    )


# ------------------------------------------------------------------ unit tests for the linter itself


def test_lint_flags_idispatch_record_reads_but_allows_typed_and_writes():
    code = (
        "var\n"
        "    G : IDispatch;\n"
        "function Bad(P : IDispatch) : IDispatch;\n"
        "var\n"
        "    L : IDispatch;\n"
        "    Typed : IPCB_Component;\n"
        "begin\n"
        "    I := G.Corner.X;\n"
        "    I := P.BoundingRectangle.Left;\n"
        "    I := L.BoundingRectangleNoNameComment.Top;\n"
        "    I := Result.Corner.Y;\n"
        "    I := Typed.BoundingRectangle.Left;\n"
        "    P.Corner := Point(0, 0);\n"
        "    // P.BoundingRectangle in comment\n"
        "    S := 'L.Corner';\n"
        "end;\n"
    )
    hits = [f for f in lint_delphiscript(code) if f.rule == "idispatch_record_read"]
    assert [(f.routine, f.detail) for f in hits] == [
        ("Bad", "G.Corner"),
        ("Bad", "P.BoundingRectangle"),
        ("Bad", "L.BoundingRectangleNoNameComment"),
        ("Bad", "Result.Corner"),
    ]


def test_lint_flags_preprocess_postprocess_imbalance():
    bad = (
        "procedure Unclosed;\n"
        "begin\n"
        "    PCBServer.PreProcess;\n"
        "    X := 1;\n"
        "end;\n"
        "procedure Balanced;\n"
        "begin\n"
        "    SchServer.ProcessControl.PreProcess(Doc, '');\n"
        "    SchServer.ProcessControl.PostProcess(Doc, '');\n"
        "end;\n"
    )
    hits = [f for f in lint_delphiscript(bad) if f.rule == "preprocess_balance"]
    assert [(f.routine, f.detail) for f in hits] == [("Unclosed", "pre=1,post=0")]


def test_lint_flags_not_a_eq_b_and_unparenthesized_comparisons():
    code = (
        "procedure P;\n"
        "begin\n"
        "    if not A = B then Exit;\n"
        "    if not Obj.Kind <> 0 then Exit;\n"
        "    if A = 1 and B = 2 then Exit;\n"
        "    if not (A = B) then Exit;\n"
        "    if (A = 1) and (B = 2) then Exit;\n"
        "    // if not A = B then\n"
        "    S := 'not A = B';\n"
        "end;\n"
    )
    hits = lint_delphiscript(code)
    not_hits = [f for f in hits if f.rule == "not_comparison_precedence"]
    logic_hits = [f for f in hits if f.rule == "logic_comparison_precedence"]
    assert [f.line for f in not_hits] == [3, 4]
    assert [f.line for f in logic_hits] == [5]


def test_lint_flags_defined_before_use():
    code = (
        "procedure Caller;\n"
        "begin\n"
        "    Helper(1);\n"
        "    Obj.LaterProp := 2;\n"
        "    // LaterComment\n"
        "end;\n"
        "procedure Helper(X: Integer);\n"
        "begin\n"
        "    if X > 0 then Helper(X - 1);\n"
        "end;\n"
        "procedure LaterProp;\n"
        "begin\n"
        "end;\n"
        "procedure LaterComment;\n"
        "begin\n"
        "end;\n"
    )
    hits = [f for f in lint_delphiscript(code) if f.rule == "defined_before_use"]
    assert [(f.routine, f.detail) for f in hits] == [("Caller", "Helper")]


def test_lint_flags_known_crashes_and_typed_shadowing():
    code = (
        "var\n"
        "    G : IDispatch;\n"
        "procedure Shadowed;\n"
        "var\n"
        "    G : IPCB_Component;\n"
        "begin\n"
        "    I := G.BoundingRectangle.Left;\n"
        "    S := Obj.GetState_DescriptionString;\n"
        "    S := Obj.DM_PartDesignator;\n"
        "    I := Obj.Tag;\n"
        "    // Obj.DM_PortObjects in comment\n"
        "    S := 'Obj.Tag';\n"
        "end;\n"
    )
    hits = lint_delphiscript(code)
    assert [f for f in hits if f.rule == "idispatch_record_read"] == []
    crashes = [f for f in hits if f.rule == "known_crash"]
    assert [(f.routine, f.detail) for f in crashes] == [
        ("Shadowed", "GetState_DescriptionString"),
        ("Shadowed", "DM_PartDesignator"),
        ("Shadowed", ".Tag"),
    ]


def test_allowlist_passes_known_and_catches_new():
    code = (
        "procedure PcbCheck;\n"
        "var\n"
        "    O : IDispatch;\n"
        "begin\n"
        "    R := O.BoundingRectangle;\n"
        "end;\n"
        "procedure BrandNew;\n"
        "var\n"
        "    X : IDispatch;\n"
        "begin\n"
        "    R := X.Corner;\n"
        "end;\n"
    )
    findings = lint_delphiscript(code)
    unexpected = [f for f in findings if f.key not in KNOWN_VIOLATIONS]
    assert [(f.rule, f.routine, f.detail) for f in unexpected] == [
        ("idispatch_record_read", "BrandNew", "X.Corner")
    ]


def test_lint_d1_global_object_tested_against_nil():
    code = (
        "var\n    Touched : TStringList;\n    Name : String;\n"
        "procedure Bad;\nbegin\n    if (Touched = nil) then Touched := TStringList.Create;\n    if Touched <> nil then Exit;\nend;\n"
        "procedure Good;\nvar\n    Touched : TStringList;\nbegin\n    if (Touched = nil) then Exit;\nend;\n"
        "procedure Fine;\nbegin\n    Touched := TStringList.Create;\n    // Touched = nil\nend;\n"
    )
    hits = [f for f in lint_delphiscript(code) if f.rule == "global_nil_test"]
    assert [(f.routine, f.line) for f in hits] == [("Bad", 6), ("Bad", 7)]


def test_lint_d2_except_outside_the_budget():
    code = (
        "procedure SaveRetry;\nbegin\n    try X; except Y; end;\nend;\n"
        "procedure Sneaky;\nbegin\n    try X; except Y; end;\n    try X; finally Z; end;\nend;\n"
        "procedure SaveRetry2;\nbegin\n    // except in a comment\n    S := 'except';\nend;\n"
    )
    hits = [f for f in lint_delphiscript(code) if f.rule == "except_budget"]
    assert [(f.routine, f.detail) for f in hits] == [("Sneaky", "except=1,allowed=0")]
    two = "procedure SaveRetry;\nbegin\n    try X; except Y; end;\n    try X; except Y; end;\nend;\n"
    assert [f.detail for f in lint_delphiscript(two) if f.rule == "except_budget"] == ["except=2,allowed=1"]


def test_lint_d3_typed_only_property_through_idispatch():
    code = (
        "procedure P(L : IDispatch);\nvar\n    T : IPCB_LayerObject;\nbegin\n"
        "    X := L.CopperThickness;\n    L.CopThickness := 5;\n    X := T.CopperThickness;\n"
        "    // L.CopperThickness\nend;\n"
    )
    hits = [f for f in lint_delphiscript(code) if f.rule == "typed_only_property"]
    assert [(f.line, f.detail) for f in hits] == [(5, "L.CopperThickness"), (6, "L.CopThickness")]


# ------------------------------------------------------------------ real AdvisorBridge.pas lint test


def test_advisor_bridge_pas_passes_delphiscript_lint():
    if not BRIDGE_PAS.is_file():
        pytest.fail(f"AdvisorBridge.pas not read: missing at {BRIDGE_PAS}")
    try:
        source = BRIDGE_PAS.read_text(encoding="latin-1")
    except OSError as exc:
        pytest.fail(f"AdvisorBridge.pas not read: {exc}")
    for key, reason in KNOWN_VIOLATIONS.items():
        assert reason.strip(), f"allow-list entry {key} must carry a reason"

    findings = lint_delphiscript(source)
    unexpected = [f for f in findings if f.key not in KNOWN_VIOLATIONS]
    assert not unexpected, "Unexpected DelphiScript lint violations in AdvisorBridge.pas:\n" + "\n".join(
        f"  - [{f.rule}] {f.message}" for f in unexpected
    )
