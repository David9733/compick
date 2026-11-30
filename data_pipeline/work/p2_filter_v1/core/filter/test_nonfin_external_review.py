"""Kimi 외부 검토 재현: 합성 원문만 사용하며 실제 49사 원문 검증을 뜻하지 않는다."""
import csv
import json
import sys
from pathlib import Path

import pytest

import build_nonfin as nf


HEAD = ["구분", "정규직", "계약직", "합계", "평균근속", "연간급여총액", "1인평균급여"]
TOTAL = ["합계", "8", "2", "10", "4", "1200", "120"]


def total_for(*metadata):
    return nf.doc_employee_total([("직원 현황", [*metadata, ("TABLE", [HEAD, TOTAL])])])


@pytest.mark.parametrize("block", ["P", "TABLE"])
@pytest.mark.parametrize("label,multiplier", [("원", 1), ("천원", 1000), ("백만원", 1000000),
                                              ("명, 천 원", 1000)])
def test_money_unit_in_paragraph_or_small_table(block, label, multiplier):
    declaration = f"(단위 : {label})"
    payload = declaration if block == "P" else [[declaration]]
    row = total_for((block, payload))
    assert row["직원수"] == 10
    assert row["평균근속"] == 4
    assert row["1인평균급여"] == 120 * multiplier
    assert row["연간급여총액"] == 1200 * multiplier
    assert row["단위배수"] == multiplier
    assert declaration in row["근거"]
    assert row["급여단위_상태"] == "확보"


@pytest.mark.parametrize("metadata,status", [([], "단위 미확인"),
    ([("P", "(단위: 명)")], "단위 미확인"),
    ([("P", "(단위: 억원)")], "단위 불명확"),
    ([("P", "(단위: 천원, 백만원)")], "단위 불명확"),
    ([("P", "(단위: 백만원)"), ("P", "(단위: 명)")], "단위 미확인")])
def test_missing_or_ambiguous_money_unit_holds_only_salary(metadata, status):
    row = total_for(*metadata)
    assert row["직원수"] == 10 and row["평균근속"] == 4
    assert row["1인평균급여"] is None and row["연간급여총액"] is None
    assert row["급여단위_상태"] == status


def write_emp(folder, corp="00000001", api_total=False):
    folder.mkdir(parents=True, exist_ok=True)
    row = {"fo_bbm": "합계" if api_total else "관리", "sexdstn": "" if api_total else "남",
           "sm": "10", "rgllbr_co": "8", "cnttk_co": "2", "avrg_cnwk_sdytrn": "5",
           "jan_salary_am": "200000"}
    (folder / f"{corp}_2025.json").write_text(json.dumps({"status": "000", "list": [row]}))


def test_unit_hold_is_preserved_in_employee_status(tmp_path):
    write_emp(tmp_path / "emp")
    rec = nf.employee_rows(tmp_path, 2025, {"00000001": total_for()})[0]
    assert rec["emp_total"] == 10
    assert rec["tenure_disclosed"] == 4 and rec["tenure_상태"] == "확보"
    assert rec["salary_disclosed"] is None and rec["salary_상태"] == "단위 미확인"
    assert rec["원문_급여단위_배수"] is None


@pytest.mark.parametrize("label,codec", [("UTF-8", "utf-8"), ("utf8", "utf-8"),
    ("EUC-KR", "euc-kr"), ("euc_kr", "euc-kr"), ("CP949", "cp949")])
def test_declared_encodings_are_strictly_decoded(tmp_path, label, codec):
    text = f"<?xml version='1.0' encoding = '{label}'?><P>급여 120</P>"
    path = tmp_path / "doc.xml"
    path.write_bytes(text.encode(codec))
    decoded, chosen = nf.read_doc(path, return_encoding=True)
    assert decoded == text and chosen == label.lower().replace("_", "-")


def test_utf8_bom_without_declaration(tmp_path):
    path = tmp_path / "doc.xml"
    path.write_bytes(b"\xef\xbb\xbf" + "<P>급여 120</P>".encode())
    assert nf.read_doc(path) == "<P>급여 120</P>"


@pytest.mark.parametrize("raw", [b'<?xml version="1.0" encoding="UTF-8"?><P>1\xff00</P>',
    b'<?xml version="1.0" encoding="EUC-KR"?><P>1\x8100</P>',
    b'<?xml version="1.0" encoding="UTF-16"?><P>100</P>'])
def test_bad_bytes_and_unsupported_encodings_are_never_silently_removed(tmp_path, raw):
    path = tmp_path / "doc.xml"
    path.write_bytes(raw)
    with pytest.raises(nf.DocDecodeError):
        nf.read_doc(path)


@pytest.mark.parametrize("api_total", [False, True])
def test_doc_error_preserves_api_headcount_and_disclosed_values(tmp_path, api_total):
    write_emp(tmp_path / "emp", api_total=api_total)
    rec = nf.employee_rows(tmp_path, 2025, {"00000001": {
        "원문_상태": "원문 디코딩 오류", "원문_오류": "UTF-8, 바이트 위치 10"}})[0]
    assert rec["emp_total"] == 10
    assert rec["원문_상태"] == "원문 디코딩 오류"
    if api_total:
        assert rec["salary_disclosed"] is None
        assert rec["salary_disclosed_original_basis_v17"] == 200000
        assert rec["salary_annual_admissible_v17"] is False
        assert rec["tenure_disclosed"] == 5 and rec["tenure_상태"] == "확보"
    else:
        assert rec["salary_disclosed"] is None and rec["salary_상태"] == "원문 디코딩 오류"
        assert rec["tenure_disclosed"] is None and rec["tenure_상태"] == "원문 디코딩 오류"


def test_batch_continues_after_corrupt_document(tmp_path, monkeypatch):
    raw, out = tmp_path / "raw", tmp_path / "out"
    good_xml = "<TITLE>직원 현황</TITLE><P>(단위: 천원)</P><TABLE>" + "".join(
        "<TR>" + "".join(f"<TD>{cell}</TD>" for cell in row) + "</TR>" for row in [HEAD, TOTAL]) + "</TABLE>"
    for corp, receipt, contents in [("00000001", "20260000000001", b'<P>1\xff00</P>'),
                                     ("00000002", "20260000000002", good_xml.encode())]:
        for subdir in ("company", "list", "document/" + receipt):
            (raw / subdir).mkdir(parents=True, exist_ok=True)
        (raw / "company" / f"{corp}.json").write_text(json.dumps({"status": "000", "corp_code": corp}))
        (raw / "list" / f"{corp}_2025.json").write_text(json.dumps({"list": [{
            "report_nm": "사업보고서 (2025.12)", "rcept_no": receipt}]}))
        (raw / "document" / receipt / f"{receipt}.xml").write_bytes(contents)
        write_emp(raw / "emp", corp=corp)
    monkeypatch.setattr(nf, "load_map", lambda: [{"API": "document.xml", "key": "staff",
        "항목명": "직원", "범위_패턴": "직원", "키워드_패턴": "", "제외_패턴": ""}])
    monkeypatch.setattr(sys, "argv", ["build_nonfin.py", "--raw", str(raw), "--out", str(out), "--year", "2025"])
    nf.main()
    with (out / "nf_employee.csv").open(encoding="utf-8-sig") as f:
        employees = {r["corp_code"]: r for r in csv.DictReader(f)}
    assert employees["00000001"]["emp_total"] == "10.0"
    assert employees["00000001"]["salary_상태"] == "원문 디코딩 오류"
    assert employees["00000001"]["salary_disclosed"] == ""
    assert employees["00000002"]["salary_disclosed"] == "120000.0"
    assert employees["00000002"]["원문_인코딩"] == "utf-8"
    with (out / "nf_doc_items.csv").open(encoding="utf-8-sig") as f:
        items = {r["corp_code"]: r for r in csv.DictReader(f)}
    assert items["00000001"]["상태"] == "원문 디코딩 오류"
    assert items["00000002"]["찾음"] == "Y"
