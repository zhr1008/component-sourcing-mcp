"""Check batch passive identity reconciliation with a saved, synthetic index."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys


SCRIPT = (Path(__file__).resolve().parents[1] / "skills/component-sourcing"
          / "scripts/query_passive_index.py")


def write(path, payload):
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return path


def test_code_only_and_conflicting_rows_are_not_exact_reuse(tmp_path):
    part = {"mpn": "TEST-01", "brand": "Test", "package": "0603"}
    rows = [{**part, "code": "C123"}, {**part, "lcsc_id": "c123", "mpn": "TEST-02"},
            {"code": "C456"}, {**part, "code": "C789"}]
    inputs = write(tmp_path / "query.json", [{"lcsc_code": c} for c in ("C123", "C456", "C789")])
    for records in (rows, rows[::-1]):
        index = write(tmp_path / "index.json", records)
        result = subprocess.run([sys.executable, "-X", "utf8", "-B", str(SCRIPT), str(index),
                                 "--reconcile", str(inputs)], capture_output=True, encoding="utf-8", check=True)
        assert [r["status"] for r in json.loads(result.stdout)["rows"]] == [
            "identity_conflict", "needs_identity", "exact_code"]


def test_standard_symbol_conflict_and_duplicate_electrical_values(tmp_path):
    part = {"mpn": "TEST-01", "brand": "Test", "package": "0603", "code": "C123", "symbol": "TEST-01_C123"}
    request = write(tmp_path / "request.json", [{"lcsc_code": "C123"}])
    def check(rows, status):
        index = write(tmp_path / "parts.json", rows)
        report = subprocess.check_output([sys.executable, "-B", "-X", "utf8", str(SCRIPT), str(index),
                                          "--reconcile", str(request)], encoding="utf8")
        assert json.loads(report)["rows"][0]["status"] == status
    check([{**part, "symbol": "TEST-01_C987"}], "identity_conflict")
    check([part, {**part, "symbol": "TEST-01_C987"}], "identity_conflict")
    for field, first, second in (("功率", "50mW", "2W"), ("工作电压", "25V", "8V")):
        check([{**part, "parameters": {field: value}} for value in (first, second)], "identity_conflict")
    check([{**part, "symbol": "TEST-02_C123"}], "identity_conflict")
    for value, status in (("10MΩ", "identity_conflict"), ("0.01Ω", "exact_code")):
        check([{**part, "parameters": {"阻值": x}} for x in ("10mΩ", value)], status)
    check([{**part, "symbol": "GENERAL_NAME"}], "exact_code")


def test_batch_reconciles_alternate_listings_without_replacing_requested_code(tmp_path):
    part = {"mpn": "TEST-01-TR", "brand": "Test", "package": "0603"}
    index = write(tmp_path / "index.json", [
        {**part, "lcsc_id": "C900000001", "stock": 42},
        {**part, "code": "C900000002"},
        {**part, "code": "C900000003", "brand": "Other"},
        {**part, "code": "C900000004", "package": "0402"},
        {**part, "code": "C900000005", "mpn": "TEST-01-BULK"},
        {**part, "code": "C900000010", "lcsc_id": "C900000011"},
    ])
    original_input = write(tmp_path / "rows.json", {"rows": [
        {**part, "designator": "R1", "lcsc_code": "C900000001"},
        {"designator": "R2", "lcsc_code": "C900000009", "source": part},
        {"designator": "R3", "lcsc_code": "C900000009", "mpn": part["mpn"]},
        {**part, "designator": "R4", "lcsc_code": "C900000005"},
        {**part, "designator": "R5", "lcsc_code": "C900000009", "mpn": "OTHER"},
        {**part, "designator": "R6", "lcsc_code": "C900000009", "source": {"lcsc_code": "C900000001"}},
        {**part, "designator": "R7", "lcsc_code": "C900000010"},
        {**part, "designator": "R8"},
    ]})
    index_bytes, input_bytes = index.read_bytes(), original_input.read_bytes()
    result = subprocess.run(
        [sys.executable, "-X", "utf8", "-B", str(SCRIPT), str(index), "--reconcile", str(original_input)],
        capture_output=True, encoding="utf-8", timeout=15, check=True,
    )
    report = json.loads(result.stdout)
    assert report["index_sha256"] == hashlib.sha256(index_bytes).hexdigest()
    assert report["input_sha256"] == hashlib.sha256(input_bytes).hexdigest()
    assert [row["status"] for row in report["rows"]] == [
        "exact_code", "same_mpn_other_listing", "needs_identity", "identity_conflict",
        "not_in_index", "identity_conflict", "identity_conflict", "same_mpn",
    ]
    alternate = report["rows"][1]
    assert alternate["requested_code"] == "C900000009"
    valid = [row for row in alternate["candidates"] if not row["mismatches"] and not row["missing_identity"]]
    assert [row.get("lcsc_id") or row["code"] for row in valid] == ["C900000001", "C900000002"]
    assert all("stock" not in row for row in alternate["candidates"])
    assert index.read_bytes() == index_bytes and original_input.read_bytes() == input_bytes
