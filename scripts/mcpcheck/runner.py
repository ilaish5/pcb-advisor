"""Offline MCP second-opinion runner and persistence for pcb-advisor.

Runs the ported offline altium-mcp verifiers (`schematic_check`,
`hierarchy_check`, `netlist_diff`) on saved `.SchDoc` / `.PrjPcb` files
after `draw-schematic` finishes — with no Altium process, no lock, and
no bridge changes.

Every finding produced here is information only (`severity == "info"`),
never blocking. Any file a check cannot read is reported explicitly as
"not read" with the reason, never silently skipped and never treated as clean.
"""
import datetime as dt
import pathlib
import sys
from pathlib import Path

_SCRIPTS = pathlib.Path(__file__).resolve().parent.parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

from mcpcheck import hierarchy_check, netlist_diff, schematic_check  # noqa: E402

LOG = "mcp-checks-log.jsonl"
SNAPSHOT_SUBDIR = "mcp-netlist-snapshots"
MAX_FINDINGS = 300


def _not_read_finding(check_name: str, file_label: str, reason: str, evidence: str = "") -> dict:
    why = str(reason or "unreadable file").strip()
    return {
        "id": "mcp_not_read",
        "source": "mcp_offline",
        "check": check_name,
        "severity": "info",
        "refs": [],
        "sheet": file_label,
        "message": f"{file_label}: not read ({why})",
        "evidence": evidence or f"{check_name}: {why}",
    }


def _schematic_finding(sheet_name: str, issue: dict) -> dict:
    kind = str(issue.get("type") or "drafting")
    des = issue.get("designator")
    refs = [str(des)] if des else []
    at = issue.get("at")
    where = f"{sheet_name} ({at[0]}, {at[1]})" if isinstance(at, (list, tuple)) and len(at) == 2 else sheet_name
    return {
        "id": f"mcp_{kind}",
        "source": "mcp_offline",
        "check": "schematic_check",
        "severity": "info",
        "refs": refs,
        "sheet": sheet_name,
        "message": str(issue.get("message") or kind),
        "evidence": where,
    }


def _hierarchy_finding(issue: dict) -> dict:
    kind = str(issue.get("type") or "hierarchy")
    sheet = str(issue.get("sheet") or "")
    sym = str(issue.get("sheet_symbol") or "")
    where = " · ".join(x for x in (sheet, sym) if x) or "project hierarchy"
    return {
        "id": f"mcp_hierarchy_{kind}",
        "source": "mcp_offline",
        "check": "hierarchy_check",
        "severity": "info",
        "original_severity": str(issue.get("severity") or "info"),
        "refs": [],
        "sheet": sheet,
        "message": str(issue.get("message") or kind),
        "evidence": where,
    }


def _diff_findings(diff: dict) -> list[dict]:
    """Turn non-empty netlist_diff entries into concise informational findings."""
    out = []
    if diff.get("pins_moved"):
        items = diff["pins_moved"]
        sample = ", ".join(f"{m['pin']} ({m['from'] or 'NC'} -> {m['to'] or 'NC'})" for m in items[:6])
        more = f" (+{len(items) - 6} more)" if len(items) > 6 else ""
        refs = sorted({m["pin"].rsplit("-", 1)[0] for m in items if "-" in m.get("pin", "")})[:12]
        out.append({
            "id": "mcp_netlist_pins_moved",
            "source": "mcp_offline",
            "check": "netlist_diff",
            "severity": "info",
            "refs": refs,
            "sheet": "",
            "message": f"Netlist diff: {len(items)} pin(s) changed net since previous draw ({sample}{more}).",
            "evidence": f"{len(items)} moved pin(s)",
        })
    if diff.get("nets_added"):
        items = diff["nets_added"]
        out.append({
            "id": "mcp_netlist_nets_added",
            "source": "mcp_offline",
            "check": "netlist_diff",
            "severity": "info",
            "refs": [],
            "sheet": "",
            "message": f"Netlist diff: {len(items)} net(s) added ({', '.join(items[:8])}"
                       + (f" +{len(items) - 8} more" if len(items) > 8 else "") + ").",
            "evidence": f"{len(items)} net(s) added",
        })
    if diff.get("nets_removed"):
        items = diff["nets_removed"]
        out.append({
            "id": "mcp_netlist_nets_removed",
            "source": "mcp_offline",
            "check": "netlist_diff",
            "severity": "info",
            "refs": [],
            "sheet": "",
            "message": f"Netlist diff: {len(items)} net(s) removed ({', '.join(items[:8])}"
                       + (f" +{len(items) - 8} more" if len(items) > 8 else "") + ").",
            "evidence": f"{len(items)} net(s) removed",
        })
    if diff.get("nets_renamed"):
        items = diff["nets_renamed"]
        sample = ", ".join(f"{r['from']} -> {r['to']}" for r in items[:6])
        more = f" (+{len(items) - 6} more)" if len(items) > 6 else ""
        out.append({
            "id": "mcp_netlist_nets_renamed",
            "source": "mcp_offline",
            "check": "netlist_diff",
            "severity": "info",
            "refs": [],
            "sheet": "",
            "message": f"Netlist diff: {len(items)} net(s) renamed ({sample}{more}).",
            "evidence": f"{len(items)} net(s) renamed",
        })
    if diff.get("new_single_pin_nets"):
        items = diff["new_single_pin_nets"]
        out.append({
            "id": "mcp_netlist_single_pin",
            "source": "mcp_offline",
            "check": "netlist_diff",
            "severity": "info",
            "refs": [],
            "sheet": "",
            "message": f"Netlist diff: {len(items)} new single-pin net(s) ({', '.join(items[:8])}"
                       + (f" +{len(items) - 8} more" if len(items) > 8 else "") + ").",
            "evidence": f"{len(items)} new single-pin net(s)",
        })
    if diff.get("pins_added") or diff.get("pins_removed"):
        added = diff.get("pins_added") or []
        removed = diff.get("pins_removed") or []
        bits = []
        if added:
            bits.append(f"{len(added)} pin(s) added")
        if removed:
            bits.append(f"{len(removed)} pin(s) removed")
        out.append({
            "id": "mcp_netlist_pins_changed",
            "source": "mcp_offline",
            "check": "netlist_diff",
            "severity": "info",
            "refs": [],
            "sheet": "",
            "message": f"Netlist diff: {', '.join(bits)} since previous draw.",
            "evidence": ", ".join(bits),
        })
    return out


def run_offline_checks(sheets=(), prjpcb=None, snapshot_dir=None, project_key=None) -> dict:
    """Run all three offline MCP checks (`schematic_check`, `hierarchy_check`,
    `netlist_diff`) on saved files. Never raises and never calls Altium.

    Every finding has `severity == "info"`. Any file that cannot be read
    produces a finding saying "not read" with the reason.
    """
    findings: list[dict] = []
    not_read: list[dict] = []
    sch_count = 0
    hier_count = 0
    diff_count = 0
    diff_summary = None

    prj = Path(prjpcb) if prjpcb else None
    sheet_paths = [Path(s) for s in (sheets or ()) if s]

    # If no explicit sheets were passed but a PrjPcb was given, list its sheets
    if not sheet_paths and prj is not None:
        try:
            sheet_paths = schematic_check.project_sheets(prj)
        except Exception as exc:  # noqa: BLE001
            not_read.append({"check": "schematic_check", "file": prj.name, "reason": str(exc)})
            findings.append(_not_read_finding("schematic_check", prj.name, str(exc), str(prj)))

    # 1. Drafting checks on each saved SchDoc
    checked_sheets: list[str] = []
    for sp in sheet_paths:
        try:
            res = schematic_check.check_sheet(sp)
            checked_sheets.append(sp.name)
            for issue in res.get("issues") or []:
                findings.append(_schematic_finding(sp.name, issue))
                sch_count += 1
        except Exception as exc:  # noqa: BLE001
            not_read.append({"check": "schematic_check", "file": sp.name, "reason": str(exc)})
            findings.append(_not_read_finding("schematic_check", sp.name, str(exc), str(sp)))

    # 2. Hierarchy and harness checks when a PrjPcb is available
    if prj is not None:
        try:
            hres = hierarchy_check.check_hierarchy(prj)
            for u in hres.get("unreadable") or []:
                fname = str(u.get("sheet") or prj.name)
                reason = str(u.get("error") or "unreadable sheet")
                not_read.append({"check": "hierarchy_check", "file": fname, "reason": reason})
                findings.append(_not_read_finding("hierarchy_check", fname, reason))
            for issue in hres.get("issues") or []:
                findings.append(_hierarchy_finding(issue))
                hier_count += 1
        except Exception as exc:  # noqa: BLE001
            not_read.append({"check": "hierarchy_check", "file": prj.name, "reason": str(exc)})
            findings.append(_not_read_finding("hierarchy_check", prj.name, str(exc), str(prj)))

    # 3. Offline netlist snapshot and diff (against previous draw when snapshot_dir is set)
    if snapshot_dir is not None and (sheet_paths or (prj is not None and prj.is_file())):
        snap_root = Path(snapshot_dir)
        key = str(project_key or (prj if prj is not None else sheet_paths[0].parent))
        snap_file = netlist_diff.snapshot_path(snap_root, key, "last")
        nl_source = prj if (prj is not None and prj.is_file()) else sheet_paths
        current_nl = None
        try:
            current_nl = netlist_diff.from_schdoc(nl_source)
        except Exception as exc:  # noqa: BLE001
            exc_path = getattr(exc, "path", None) or getattr(exc, "filename", None)
            if exc_path:
                label = Path(exc_path).name or str(exc_path)
            else:
                label = prj.name if prj is not None else (sheet_paths[0].name if sheet_paths else "schematic")
            not_read.append({"check": "netlist_diff", "file": label, "reason": str(exc)})
            findings.append(_not_read_finding("netlist_diff", label, str(exc)))

        if current_nl is not None:
            prev = None
            try:
                prev = netlist_diff.load(snap_file, project_path=key)
            except (OSError, ValueError) as exc:
                not_read.append({"check": "netlist_diff", "file": snap_file.name, "reason": str(exc)})
                findings.append(_not_read_finding("netlist_diff", snap_file.name, str(exc)))
            if prev is not None:
                diff = netlist_diff.compare(prev["pins"], current_nl)
                diff_summary = netlist_diff.summary(diff)
                for df in _diff_findings(diff):
                    findings.append(df)
                    diff_count += 1
            try:
                when = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
                netlist_diff.save(snap_file, key, current_nl, when)
                netlist_diff.prune(snap_root, key)
            except OSError:
                pass

    # Keep `not read` entries ahead of drafting findings so truncation never drops them
    findings.sort(key=lambda f: 0 if f.get("id") == "mcp_not_read" else 1)

    return {
        "ok": True,
        "checked_sheets": checked_sheets,
        "project_file": prj.name if prj else "",
        "findings": findings,
        "not_read": not_read,
        "counts": {
            "total": len(findings),
            "schematic": sch_count,
            "hierarchy": hier_count,
            "netlist_diff": diff_count,
            "not_read": len(not_read),
        },
        "netlist_diff": diff_summary,
    }


def _linked_prj(project: str) -> str:
    try:
        import project as project_mod
        return str(project_mod.altium_link(project).get("project_file") or "")
    except Exception:  # noqa: BLE001
        return ""


def record_after_draw(project: str, sheets=None) -> dict:
    """Run offline MCP checks after `draw-schematic` finishes and append the
    result to `projects/<project>/mcp-checks-log.jsonl`. Never raises."""
    import store

    prj = _linked_prj(project)
    snap_dir = store.pdir(project) / SNAPSHOT_SUBDIR
    report = run_offline_checks(
        sheets=list(sheets or []),
        prjpcb=prj or None,
        snapshot_dir=snap_dir,
        project_key=prj or project,
    )
    try:
        rec = {
            "ts": store.now_ms(),
            "op": "mcp_offline",
            "checked_sheets": report["checked_sheets"],
            "project_file": report["project_file"],
            "counts": report["counts"],
            "not_read": report["not_read"][:50],
            "findings": report["findings"][:MAX_FINDINGS],
            "netlist_diff": report["netlist_diff"],
        }
        store.append(project, LOG, rec)
    except Exception:  # noqa: BLE001 - logging failure must never fail a draw
        pass
    return report


def records(project: str) -> list[dict]:
    try:
        import store
        return store.read_jsonl(store.pdir(project) / LOG)
    except Exception:  # noqa: BLE001
        return []


def public(project: str) -> "dict | None":
    """Latest offline MCP check report for `model.build` / UI, or None if never run."""
    recs = records(project)
    if not recs:
        return None
    rec = recs[-1]
    return {
        "ts": rec.get("ts"),
        "seq": len(recs) - 1,
        "checked_sheets": list(rec.get("checked_sheets") or []),
        "project_file": str(rec.get("project_file") or ""),
        "counts": dict(rec.get("counts") or {}),
        "not_read": list(rec.get("not_read") or []),
        "findings": list(rec.get("findings") or [])[:MAX_FINDINGS],
        "netlist_diff": rec.get("netlist_diff"),
    }
