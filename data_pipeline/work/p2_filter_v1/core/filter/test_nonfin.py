"""비재무 추출 규칙 테스트 — 표 모양은 실제 사업보고서(미원화학·그린케미칼)에서 본 그대로, 숫자는 단순화"""
import json
import tempfile
import unittest
from pathlib import Path

from build_nonfin import (blocks, doc_employee_total, employee_rows, sections, tenure, welfare_rows)


def tr(*cells):
    return "<TR>" + "".join(f"<TD>{c}</TD>" for c in cells) + "</TR>"


def table(*rows):
    return "<TABLE>" + "".join(tr(*r) for r in rows) + "</TABLE>"


EMP_HEAD = [("직원", "소속 외근로자", "비고"),
            ("사업부문", "성별", "직 원 수", "평 균근속연수", "연간급여총 액", "1인평균급여액", "남", "여", "계"),
            ("기간의 정함이없는 근로자", "기간제근로자", "합 계"),
            ("전체", "(단시간근로자)", "전체", "(단시간근로자)")]


def doc(*parts, title="1. 임원 및 직원 등의 현황"):
    return f"<TITLE>{title}</TITLE>" + "".join(parts)


class Tenure(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(tenure("10.5"), 10.5)
        self.assertEqual(tenure("10년 6개월"), 10.5)
        self.assertEqual(tenure("10년6월"), 10.5)
        self.assertEqual(tenure("10.5년"), 10.5)
        self.assertIsNone(tenure("-"))
        self.assertAlmostEqual(tenure("16-07"), 16 + 7 / 12)  # 년-개월 표기


class DocEmployeeTotal(unittest.TestCase):
    def test_mion_2025_total_row(self):
        x = doc(table(("(기준일 :", "2025.12.31", ")", "(단위 : 백만원)")),
                table(*EMP_HEAD, ("관리", "남", "42", "0", "0", "0", "42", "7.3", "3,860", "91", "-"),
                      ("합 계", "235", "0", "0", "0", "235", "9.0", "18,147", "82", "-")))
        t = doc_employee_total(sections(blocks(x)))
        self.assertEqual((t["직원수"], t["평균근속"], t["1인평균급여"]), (235, 9.0, 82_000_000))

    def test_green_2023_total_includes_fixed_term(self):
        # 정규 193 + 기간제 3 = 196 (시트의 193은 정규직만)
        x = doc(table(("(단위 : 백만원)",)),
                table(*EMP_HEAD, ("합 계", "193", "-", "3", "1", "196", "7.5", "14,130", "80", "-")))
        t = doc_employee_total(sections(blocks(x)))
        self.assertEqual((t["직원수"], t["평균근속"], t["1인평균급여"]), (196, 7.5, 80_000_000))

    def test_gender_split_total_is_not_company_total(self):
        x = doc(table(*EMP_HEAD, ("합 계", "남", "100", "0", "0", "0", "100", "9.0", "8,000", "80", "-")))
        self.assertIsNone(doc_employee_total(sections(blocks(x))))


class EmployeeFallback(unittest.TestCase):
    def _emp(self, rows, total):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "emp"
            p.mkdir()
            (p / "00000001_2025.json").write_text(json.dumps({"status": "000", "list": rows}), encoding="utf-8")
            return employee_rows(Path(d), 2025, {"00000001": total} if total else {})[0]

    ROWS = [dict(fo_bbm="관리", sexdstn="남", rgllbr_co="42", cnttk_co="0", sm="42", avrg_cnwk_sdytrn="7.3",
                 fyer_salary_totamt="3,860,000,000", jan_salary_am="91,000,000"),
            dict(fo_bbm="생산", sexdstn="여", rgllbr_co="58", cnttk_co="0", sm="58", avrg_cnwk_sdytrn="10.0",
                 fyer_salary_totamt="4,000,000,000", jan_salary_am="68,000,000")]

    def test_doc_total_used_when_api_has_no_total_row(self):
        r = self._emp(self.ROWS, {"직원수": 100, "평균근속": 8.9, "1인평균급여": 79e6, "근거": "x"})
        self.assertEqual(r["emp_total"], 100)
        self.assertEqual(r["emp_total_근거"], "부문합산")
        self.assertEqual((r["tenure_disclosed"], r["salary_disclosed"], r["disclosed_출처"]), (8.9, 79e6, "원문_합계행"))
        self.assertNotIn("tenure_calc", r)  # 계산값은 만들지 않음 (받은 값 그대로만)

    def test_doc_total_rejected_when_headcount_differs(self):
        r = self._emp(self.ROWS, {"직원수": 120, "평균근속": 8.9, "1인평균급여": 79e6, "근거": "x"})
        self.assertIsNone(r["tenure_disclosed"])
        self.assertEqual(r["원문_직원수_일치"], "N")
        self.assertEqual(r["tenure_상태"], "확인 안 됨")
        self.assertNotIn("salary_calc", r)

    def test_section_named_all_with_gender_rows_is_detail(self):
        # 젬백스 2024 모양: 부문 '전체' + 남/여 두 줄만 있음 → 둘을 더해야 함 (v1은 둘 다 합계로 보고 버려 빈 칸)
        rows = [dict(fo_bbm="전체", sexdstn="남", rgllbr_co="119", cnttk_co="-", sm="143", avrg_cnwk_sdytrn="5.0",
                     fyer_salary_totamt="1,000", jan_salary_am="7"),
                dict(fo_bbm="전체", sexdstn="여", rgllbr_co="53", cnttk_co="-", sm="56", avrg_cnwk_sdytrn="4.0",
                     fyer_salary_totamt="300", jan_salary_am="5")]
        r = self._emp(rows, {"직원수": 199, "평균근속": 4.7, "1인평균급여": 6e6, "근거": "x"})
        self.assertEqual((r["emp_total"], r["emp_male"], r["emp_female"]), (199, 143, 56))
        self.assertEqual((r["원문_직원수_일치"], r["disclosed_출처"]), ("Y", "원문_합계행"))

    def test_company_left_total_blank_is_not_computed(self):
        r = self._emp(self.ROWS, {"직원수": 100, "평균근속": None, "평균근속_원문값": "-", "1인평균급여": 79e6, "근거": "x"})
        self.assertIsNone(r["tenure_disclosed"])
        self.assertEqual(r["tenure_상태"], "회사가 합계를 공시 안 함")
        self.assertEqual(r["salary_상태"], "확보")

    def test_api_total_row_wins(self):
        rows = self.ROWS + [dict(fo_bbm="합계", sexdstn="", rgllbr_co="100", cnttk_co="0", sm="100",
                                 avrg_cnwk_sdytrn="9.1", fyer_salary_totamt="7,860,000,000", jan_salary_am="78,600,000")]
        r = self._emp(rows, {"직원수": 100, "평균근속": 8.9, "1인평균급여": 79e6, "근거": "x"})
        self.assertEqual((r["emp_total"], r["emp_total_근거"]), (100, "공시합계"))
        self.assertEqual((r["tenure_disclosed"], r["disclosed_출처"]), (9.1, "api_합계행"))


class Welfare(unittest.TestCase):
    def test_mion_layout(self):
        x = doc(table(("구분", "당기(15기)", "전기(14기)", "전전기(13기)"),
                      ("육아휴직 사용자수(남)", "1", "4", "1"), ("육아휴직 사용률(전체)", "38.1%", "41.2%", "33.3%")),
                table(("구분", "당기(15기)", "전기(14기)", "전전기(13기)"),
                      ("유연근무제 활용 여부", "○", "○", "○"), ("선택근무제 사용자 수", "8", "9", "6")))
        rows = {r["지표"]: r for r in welfare_rows(sections(blocks(x)), "c", 2025)}
        self.assertEqual(rows["육아휴직 사용률(전체)"]["당기_숫자"], 38.1)
        self.assertEqual(rows["유연근무제 활용 여부"]["당기_여부"], "Y")

    def test_green_layout_gender_column_and_yes_no_words(self):
        x = doc(table(("구분", "당기(제23기)", "전기(제22기)", "전전기(제21기)"),
                      ("육아휴직사용자수", "남", "-", "-", "-"), ("여", "1", "-", "1"), ("전체", "1", "-", "1")),
                table(("구분", "당기(제23기)", "전기(제22기)", "전전기(제21기)"),
                      ("유연근무제활용 여부", "부", "부", "부")))
        rows = {r["지표"]: r for r in welfare_rows(sections(blocks(x)), "c", 2025)}
        self.assertEqual(rows["육아휴직사용자수(여)"]["당기"], "1")
        self.assertEqual(rows["육아휴직사용자수(전체)"]["전전기"], "1")
        self.assertEqual(rows["유연근무제활용 여부"]["당기_여부"], "N")  # '부' = 아니오, '여'(여성)와 헷갈리지 않음

    def test_metric_key_ignores_spacing(self):
        x = doc(table(("구분", "당기", "전기", "전전기"), ("육아휴직 사용자수(남)", "1", "1", "1")),
                table(("구분", "당기", "전기", "전전기"), ("육아휴직사용자수(남)", "1", "1", "1")))
        keys = {r["지표키"] for r in welfare_rows(sections(blocks(x)), "c", 2025)}
        self.assertEqual(keys, {"육아휴직사용자수(남)"})


if __name__ == "__main__":
    unittest.main()
