"""저축은행 점수 v0.2 (savings-yunho-v0.2) 테스트.

기대값 출처
- 00_팀공유_핵심요약.md ②, 01_COMPICK_점수산식_통합설계보고서.md PART 3 (3-2.1, 3-7.3, 3-7.5, 3-7.6, 3-8.2, 3-10)
- 02_COMPICK_점수산식_통합산식및데이터정의.xlsx 저축_실제점수_검산 → fixtures/spec_2025_verification.json

실제 DB는 읽기 전용으로만 연다. DB 파일이 없으면 DB 의존 테스트는 건너뛴다.
"""
import json
import math
import statistics
from pathlib import Path

import pytest

import bank_mapping_v1 as bm
import bank_score_v0_2 as bs

HERE = Path(__file__).resolve().parent
DB_DIR = HERE.parent / "db"
FISIS_DB = DB_DIR / "compick_fsb_fisis_v1.duckdb"
FSB3Y_DB = DB_DIR / "compick_finance_fsb_3y.duckdb"
FIXTURE = HERE / "fixtures" / "spec_2025_verification.json"
MAPPING_JSON = HERE / "bank_mapping_v1.json"

needs_db = pytest.mark.skipif(not (FISIS_DB.exists() and FSB3Y_DB.exists()), reason="DB 파일 없음")


# ---------------------------------------------------------------- 순수 함수

def test_rule_version_and_weights():
    assert bs.RULE_VERSION == "savings-yunho-v0.2"
    w = bs.indicator_weights()
    assert math.isclose(sum(w.values()), 100.0)
    assert w["roa"] == 7.5 and w["exp_ratio"] == 7.5
    assert math.isclose(w["net_npl"], 40 / 3) and math.isclose(w["credit_cost"], 40 / 3)
    assert w["bis_gap"] == 15 and w["simple_cap"] == 15
    assert w["liq_q4avg"] == 7.5 and w["free_cash"] == 7.5


def test_midrank_higher_and_lower_with_ties():
    vals = {"a": 1.0, "b": 2.0, "c": 2.0, "d": 3.0}
    hi = bs.midrank_percentiles(vals, higher_better=True)
    assert hi == {"a": 12.5, "b": 50.0, "c": 50.0, "d": 87.5}
    lo = bs.midrank_percentiles(vals, higher_better=False)
    assert lo == {"a": 87.5, "b": 50.0, "c": 50.0, "d": 12.5}


def test_midrank_ignores_missing_and_does_not_fill():
    vals = {"a": 1.0, "b": None, "c": 3.0}
    p = bs.midrank_percentiles(vals, higher_better=True)
    assert p["b"] is None
    assert p == {"a": 25.0, "b": None, "c": 75.0}


def test_midrank_float_residue_does_not_break_tie():
    # 16.74 - 8 = 8.739999... 와 8.74 는 같은 값으로 본다(소수 10자리)
    vals = {"x": bs.round10(16.74 - 8), "y": bs.round10(8.74)}
    p = bs.midrank_percentiles(vals, higher_better=True)
    assert p["x"] == p["y"] == 50.0


def test_format_value_uses_triangle_for_negative():
    assert bs.format_value(-0.54, "%") == "△0.54%"
    assert bs.format_value(0.8, "%") == "0.80%"
    assert bs.format_value(11.39, "%p") == "11.39%p"
    assert bs.format_value(None, "%") is None


def _synthetic_bank(code, loan_ratio=80.0, **over):
    ind = {
        "roa": 1.0, "exp_ratio": 1.0, "net_npl": 3.0, "delinq": 4.0, "credit_cost": 2.0,
        "bis_gap": 8.0, "simple_cap": 12.0, "liq_q4avg": 150.0, "free_cash": 10.0,
    }
    ind.update({k: v for k, v in over.items() if k in ind})
    return {
        "bank_code": code, "bank_name": f"{code}저축은행", "short_name": code, "fiscal_year": 2025,
        "loan_ratio": loan_ratio, "indicators": ind,
        "indicator_reasons": {k: ("테스트 결측" if ind[k] is None else None) for k in ind},
    }


def test_hold_rule_withholds_low_loan_ratio_and_excludes_from_pool():
    banks = [_synthetic_bank("A", roa=1.0), _synthetic_bank("B", roa=2.0),
             _synthetic_bank("C", loan_ratio=10.0, roa=-30.0)]
    out = {r["bank_code"]: r for r in bs.score_year(banks)}
    assert out["C"]["status"] == "withheld"
    assert out["C"]["score"] is None and out["C"]["rank"] is None
    assert "30% 미만" in out["C"]["status_reason"]
    assert all(out["C"]["percentiles"][k] is None for k in bs.indicator_weights())
    # C의 극단값이 A·B 백분위에 영향을 주지 않는다(모집단 2곳)
    assert out["A"]["percentiles"]["roa"] == 25.0
    assert out["B"]["percentiles"]["roa"] == 75.0
    assert out["A"]["n_pool"] == 2
    # 원값은 그대로 남는다
    assert out["C"]["indicators"]["roa"] == -30.0


def test_missing_indicator_blanks_score_without_filling():
    banks = [_synthetic_bank("A"), _synthetic_bank("B", free_cash=None), _synthetic_bank("C", roa=3.0)]
    out = {r["bank_code"]: r for r in bs.score_year(banks)}
    b = out["B"]
    assert b["status"] == "held"
    assert b["score"] is None and b["rank"] is None
    assert b["indicators"]["free_cash"] is None  # 0·평균으로 채우지 않음
    assert b["percentiles"]["free_cash"] is None
    assert b["areas"]["liquidity"] is None  # 영역 재정규화 없음
    assert "자율 현금성" in b["status_reason"]
    # 다른 지표의 백분위는 계산된다(부분 정보 표시용)
    assert b["percentiles"]["roa"] is not None
    # free_cash 모집단은 값이 있는 2곳
    assert out["A"]["percentiles"]["free_cash"] == 50.0
    # 순위는 점수 있는 회사만
    assert {out["A"]["rank"], out["C"]["rank"]} == {1, 2}


def test_unknown_loan_ratio_is_held_not_scored():
    banks = [_synthetic_bank("A"), _synthetic_bank("B", loan_ratio=None)]
    out = {r["bank_code"]: r for r in bs.score_year(banks)}
    assert out["B"]["status"] == "held"
    assert out["B"]["score"] is None
    assert "대출금÷총자산" in out["B"]["status_reason"]


def test_forbidden_words_absent_from_rule_texts():
    texts = bs.all_static_texts()
    assert texts
    for t in texts:
        for w in bs.FORBIDDEN_WORDS:
            assert w not in t, (w, t)


# ---------------------------------------------------------------- 실제 DB

@pytest.fixture(scope="module")
def results():
    return {y: bs.compute(str(FISIS_DB), str(FSB3Y_DB), y) for y in (2023, 2024, 2025)}


@pytest.fixture(scope="module")
def spec2025():
    return {b["name"]: b for b in json.loads(FIXTURE.read_text(encoding="utf-8"))["banks"]}


def _by_name(rows):
    return {r["short_name"]: r for r in rows}


@needs_db
def test_2025_summary_matches_spec(results):
    rows = results[2025]
    assert len(rows) == 79
    scored = [r for r in rows if r["status"] == "scored"]
    withheld = sorted(r["short_name"] for r in rows if r["status"] == "withheld")
    held = [r for r in rows if r["status"] == "held"]
    assert len(scored) == 77
    assert withheld == ["대아", "대원"]
    assert held == []
    scores = [r["score"] for r in scored]
    assert round(statistics.mean(scores), 1) == 50.0
    assert round(statistics.stdev(scores), 1) == 15.7
    assert round(min(scores), 1) == 15.7 and round(max(scores), 1) == 94.1
    top = min(scored, key=lambda r: r["rank"])
    assert top["short_name"] == "남양" and round(top["score"], 1) == 94.1 and top["rank"] == 1
    sbi = _by_name(rows)["에스비아이"]
    assert round(sbi["score"], 1) == 59.6 and sbi["rank"] == 20
    last = max(scored, key=lambda r: r["rank"])
    assert last["short_name"] == "라온" and round(last["score"], 1) == 15.7 and last["rank"] == 77


@needs_db
def test_2025_every_bank_matches_excel_sheet(results, spec2025):
    rows = _by_name(results[2025])
    assert set(rows) == set(spec2025)
    keys = list(bs.indicator_weights())
    for name, exp in spec2025.items():
        got = rows[name]
        if exp["status"] == "비교 보류":
            assert got["status"] == "withheld", name
            assert got["score"] is None
        else:
            assert got["status"] == "scored", name
            assert got["score"] == pytest.approx(exp["score"], abs=1e-9), name
            assert got["rank"] == exp["rank"], name
            for k in keys:
                assert got["percentiles"][k] == pytest.approx(exp["p_" + k], abs=1e-9), (name, k)
            for a, col in (("profitability", "area_profitability"), ("asset_quality", "area_asset_quality"),
                           ("capital", "area_capital"), ("liquidity", "area_liquidity")):
                assert got["areas"][a] == pytest.approx(exp[col], abs=1e-9), (name, a)
        for k in keys:
            assert got["indicators"][k] == pytest.approx(exp[k], abs=1e-9), (name, k)
        assert got["loan_ratio"] == pytest.approx(exp["loan_ratio"], abs=1e-9), name
        assert got["bis_floor"] == exp["bis_floor"], name


@needs_db
def test_sbi_2025_check_set(results):
    s = _by_name(results[2025])["에스비아이"]
    ind, disp, panel = s["indicators"], s["display"], s["reg_margin"]
    # 설계서 검산 세트(SBI 6개)
    assert ind["roa"] == pytest.approx(0.80)
    assert disp["npl"] == pytest.approx(6.13)
    assert ind["delinq"] == pytest.approx(4.29)
    assert round(disp["coverage"], 1) == 82.2
    assert s["bis"] == pytest.approx(19.39)
    assert ind["simple_cap"] == pytest.approx(15.40)
    # 계산값 4개
    assert round(disp["spread"], 2) == 6.83
    assert round(ind["credit_cost"], 2) == 6.43
    assert round(ind["free_cash"], 2) == 10.61
    assert round(ind["liq_q4avg"], 1) == 142.5
    # 3-7.3 백분위
    exp_p = {"roa": 59.1, "exp_ratio": 64.3, "net_npl": 90.3, "delinq": 89.0, "credit_cost": 3.2,
             "bis_gap": 70.8, "simple_cap": 72.1, "liq_q4avg": 13.6, "free_cash": 47.4}
    for k, v in exp_p.items():
        assert round(s["percentiles"][k], 1) == v, k
    assert ind["bis_gap"] == pytest.approx(11.39)
    # 3-8.2 영역 점수, 패널, 표시 지표
    assert [round(s["areas"][a], 1) for a in ("profitability", "asset_quality", "capital", "liquidity")] \
        == [61.7, 60.8, 71.4, 30.5]
    assert round(panel["bis_margin"], 2) == 11.39
    assert round(panel["liq_margin"], 2) == 5.43
    assert round(panel["ldr_margin"], 2) == 14.61
    assert round(panel["ldr"], 2) == 85.39
    assert round(disp["loss_weighted"], 2) == 14.36
    assert round(disp["risk_adj_spread"], 2) == 0.39


@needs_db
def test_hold_rule_all_years_and_deficit_counts(results):
    deficits = {2023: 39, 2024: 37, 2025: 15}
    for y, rows in results.items():
        withheld = sorted(r["short_name"] for r in rows if r["status"] == "withheld")
        assert withheld == ["대아", "대원"], y
        assert sum(r["status"] == "scored" for r in rows) == 77, y
        n_def = sum(1 for r in rows if r["indicators"]["roa"] is not None and r["indicators"]["roa"] < 0
                    and r["status"] == "scored")
        assert n_def == deficits[y], y
        ranks = sorted(r["rank"] for r in rows if r["status"] == "scored")
        assert ranks[0] == 1 and len(ranks) == 77


@needs_db
def test_negative_credit_cost_count_2025(results):
    n = sum(1 for r in results[2025] if r["status"] == "scored" and r["indicators"]["credit_cost"] < 0)
    assert n == 11


@needs_db
def test_reg_margin_panel_matches_spec(results):
    # 3-7.5: BIS 음수 0건, 분기 최저 유동성 100% 미만 청주 2024·참 2025, 예대율 2024 스타·한국투자·대신
    for y, rows in results.items():
        assert all(r["reg_margin"]["bis_margin"] >= 0 for r in rows), y
    liq_neg = sorted((y, r["short_name"], round(r["reg_margin"]["liq_q_min"], 2))
                     for y, rows in results.items() for r in rows if r["reg_margin"]["liq_margin"] < 0)
    assert liq_neg == [(2024, "청주", 96.25), (2025, "참", 97.57)]
    r24 = _by_name(results[2024])
    assert round(r24["스타"]["reg_margin"]["ldr"], 2) == 104.68
    assert round(r24["한국투자"]["reg_margin"]["ldr"], 2) == 101.56
    assert round(r24["대신"]["reg_margin"]["ldr"], 2) == 100.62
    assert r24["스타"]["reg_margin"]["ldr_margin"] < 0


@needs_db
def test_spec_deficit_examples_2025(results):
    r = _by_name(results[2025])
    assert r["민국"]["rank"] == 34 and round(r["민국"]["score"], 1) == 54.0
    assert r["민국"]["deficit"] is True and r["민국"]["display_text"]["roa"] == "△0.54%"
    assert r["대아"]["display_text"]["roa"] == "△18.47%"
    assert r["대원"]["display_text"]["roa"] == "△24.49%"
    assert r["에스비아이"]["deficit"] is False


@needs_db
def test_no_zero_or_average_fill_in_real_data(results):
    # 실제 2023~2025 점수 지표 결측 0건(설계서 3-2.1) → 모든 값이 원자료에서 왔는지 확인
    for rows in results.values():
        for r in rows:
            for k, v in r["indicators"].items():
                assert v is not None, (r["short_name"], k)
                assert r["indicator_reasons"][k] is None


@needs_db
def test_forbidden_words_absent_from_all_output_text(results):
    for rows in results.values():
        for r in rows:
            for t in bs.iter_texts(r):
                for w in bs.FORBIDDEN_WORDS:
                    assert w not in t, (r["short_name"], t)


@needs_db
def test_to_tables_3nf_shapes(results):
    t = bs.to_tables([r for rows in results.values() for r in rows])
    assert set(t) == {"bank_score_rules", "bank_scores", "bank_score_components", "bank_reg_margin"}
    assert len(t["bank_scores"]) == 79 * 3
    keys = {(r["bank_code"], r["fiscal_year"]) for r in t["bank_scores"]}
    assert len(keys) == 79 * 3
    comp_keys = {(r["bank_code"], r["fiscal_year"], r["component"]) for r in t["bank_score_components"]}
    assert len(comp_keys) == len(t["bank_score_components"])
    margin_keys = {(r["bank_code"], r["fiscal_year"], r["item"]) for r in t["bank_reg_margin"]}
    assert len(margin_keys) == len(t["bank_reg_margin"])
    assert all(r["rule_version"] == bs.RULE_VERSION for r in t["bank_scores"])


# ---------------------------------------------------------------- 매핑

def test_normalize_name():
    assert bm.normalize_name("대명상호저축은행") == "대명"
    assert bm.normalize_name("(주) SBI 저축은행") == "sbi"
    assert bm.normalize_name("CK저축은행") == "ck"


def test_latin_letters_transliterated():
    assert bm.transliterate_latin("sbi") == "에스비아이"
    assert bm.transliterate_latin("jt친애") == "제이티친애"
    assert bm.transliterate_latin("osb") == "오에스비"


@needs_db
def test_mapping_is_one_to_one_and_verified():
    m = bm.build_mapping(str(FISIS_DB), str(FSB3Y_DB))
    pairs = m["pairs"]
    assert len(pairs) == 79
    assert len({p["fisis_code"] for p in pairs}) == 79
    assert len({p["fsb_corp_code"] for p in pairs}) == 79
    assert m["review"] == []
    assert all(p["verified"] for p in pairs)
    assert m["counts"]["total_fisis"] == 79 and m["counts"]["total_fsb"] == 79
    sbi = next(p for p in pairs if p["fisis_name"] == "에스비아이저축은행")
    assert sbi["fsb_corp_code"] == "fb159" and sbi["match_method"] == "latin_transliteration"


@needs_db
def test_mapping_json_matches_fresh_build():
    assert MAPPING_JSON.exists()
    saved = json.loads(MAPPING_JSON.read_text(encoding="utf-8"))
    fresh = bm.build_mapping(str(FISIS_DB), str(FSB3Y_DB))
    assert {(p["fisis_code"], p["fsb_corp_code"]) for p in saved["pairs"]} == \
        {(p["fisis_code"], p["fsb_corp_code"]) for p in fresh["pairs"]}
