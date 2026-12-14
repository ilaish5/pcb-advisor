"""F1: readiness counts lines without a supplier part number from the JLC csv table even when the model's lines are passed; the order zip
names a BOM/CPL with no lineage record as not fresh."""
import zipfile

import readiness


def test_f1_readiness_uses_csv_table_even_with_model_bom(empty, monkeypatch):
    from skills import export_bom
    monkeypatch.setattr(export_bom, "table", lambda p, f="generic": {"needs_lcsc": ["R7", "R9"]})
    model = [{"key": "R7", "refs": ["R7"]}, {"key": "R8", "refs": ["R8"]}, {"key": "R9", "refs": ["R9"], "nobuy": True},
             {"key": "R10", "refs": ["R10"], "dnp": True}]
    # the model has R8 empty too, but the csv does not list it; a nobuy line is still left out
    assert readiness.lines_without_supplier_pn(empty, model) == ["R7"]


def test_f1_readiness_falls_back_to_model_when_table_fails(empty, monkeypatch):
    from skills import export_bom

    def boom(*a, **k):
        raise RuntimeError("x")
    monkeypatch.setattr(export_bom, "table", boom)
    model = [{"key": "R7", "refs": ["R7"], "lcsc": ""}, {"key": "R8", "refs": ["R8"], "lcsc": "C1"}, {"key": "R9", "refs": ["R9"], "dnp": True}]
    assert readiness.lines_without_supplier_pn(empty, model) == ["R7"]


def test_f1_zip_marks_file_without_lineage_record_stale(empty, monkeypatch):
    import jlc_upload
    import lineage
    import workspace
    exports = workspace.project_dir(empty) / "exports"
    exports.mkdir(parents=True, exist_ok=True)
    name = workspace.safe_name(empty)
    with zipfile.ZipFile(exports / f"{name}_gerbers.zip", "w") as z:
        z.writestr("a.GTL", "G")
    (exports / f"{name}_BOM_jlc.csv").write_text("x\n", encoding="utf-8")
    (exports / f"{name}_cpl.csv").write_text("x\n", encoding="utf-8")
    monkeypatch.setattr(jlc_upload, "gerber_zip", lambda p: {"files": [{"name": "a.GTL"}], "missing": []})
    monkeypatch.setattr(lineage, "latest", lambda p: {})
    res = jlc_upload.order_package(empty)
    assert res["stale_assembly"] == ["BOM", "CPL"]
    assert any("BOM" in w and "older than the design" in w for w in res["warnings"])
