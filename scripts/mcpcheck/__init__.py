"""Offline schematic verifiers ported from coffeenmusic/altium-mcp (MIT).

Modules:
  schdoc_reader    Thin SchDoc record/stream reader reusing scripts/altium/ole.py
  schematic_check  Drafting checks on saved .SchDoc files
  hierarchy_check  Sheet-entry/port and harness checks across a .PrjPcb
  netlist_diff     Offline netlist snapshot and diff (reusing scripts/altium/schdoc.py)
  runner           Non-blocking post-draw runner and mcp-checks-log.jsonl store
"""
from mcpcheck.hierarchy_check import check_hierarchy
from mcpcheck.netlist_diff import compare as compare_netlists
from mcpcheck.runner import public, record_after_draw, run_offline_checks
from mcpcheck.schematic_check import check_sheet

__all__ = [
    "check_hierarchy",
    "check_sheet",
    "compare_netlists",
    "public",
    "record_after_draw",
    "run_offline_checks",
]
