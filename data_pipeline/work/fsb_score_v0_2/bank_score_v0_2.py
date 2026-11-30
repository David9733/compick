"""COMPICK 저축은행 점수 v0.2 (savings-yunho-v0.2).

설계 출처: 01_COMPICK_점수산식_통합설계보고서 PART 3, 02_..xlsx 저축_ 시트, 03_savings_bank_score_v0_2.py(참조 구현,
가져오거나 실행하지 않고 논리만 옮김). 팀 확정·사용자 승인 2026-10-29.

산식
  수익성 15      ROA(SE010·C) ↑, 총자산경비율(SE010·E) ↓
  자산건전성 40  순고정이하여신비율(SE019·B) ↓, 연체율(SE019·C) ↓,
                 대손비용률 = (SE006·B3G0 − A24D0)[b 누계] ÷ ((SE003·A33 전년말 + 당년말) ÷ 2) ↓
  자본적정성 30  BIS 여유폭 = SE018·A − (SE017·B ≥ 1조원이면 8, 아니면 7) ↑, 단순자기자본비율(SE018·B) ↑
  유동성 15      유동성비율(SE011·A 3·6·9·12월 평균) ↑, 자율 현금성 = (SE003·A1 − A135) ÷ SE004·A11 ↑
  영역 안 동일가중. 지표 백분위 = 같은 연도 점수 대상 안 중간순위 백분위(방향 맞춤).
  점수 = Σ 배점 × 백분위 ÷ 100 (0~100). 1조원 집단 분리 없음(팀 기본값).
상태
  scored    점수·순위 있음
  withheld  비교 보류: 대출금 ÷ 총자산 < 30% → 점수·순위 없이 원값만, 백분위 모집단에서도 제외
  held      부분 정보: 점수 지표가 하나라도 없음(또는 보류 판정 불가) → 점수·순위 비움. 0·평균 대입·재정규화 없음
DB는 read_only로만 연다. 표현은 상대 위치만 말하며 판정 단어(FORBIDDEN_WORDS)를 쓰지 않는다.
"""
from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path
from types import MappingProxyType
from typing import Any, Iterable, Iterator, Mapping

import duckdb

import bank_mapping_v1

RULE_VERSION = "savings-yunho-v0.2"  # 설계서·참조 코드 이름 (최종안)
YEARS = (2023, 2024, 2025)
FORBIDDEN_WORDS = ("위반", "위험")

AREAS = MappingProxyType({
    "profitability": ("수익성", 15.0, ("roa", "exp_ratio")),
    "asset_quality": ("자산건전성", 40.0, ("net_npl", "delinq", "credit_cost")),
    "capital": ("자본적정성", 30.0, ("bis_gap", "simple_cap")),
    "liquidity": ("유동성", 15.0, ("liq_q4avg", "free_cash")),
})

# key: (화면 이름, 높을수록 유리, 단위, 산식 설명)
INDICATORS = MappingProxyType({
    "roa": ("ROA", True, "%", "SE010·C 공시값"),
    "exp_ratio": ("총자산경비율", False, "%", "SE010·E 공시값"),
    "net_npl": ("순고정이하여신비율", False, "%", "SE019·B 공시값"),
    "delinq": ("연체율", False, "%", "SE019·C 공시값"),
    "credit_cost": ("대손비용률", False, "%", "(SE006·B3G0 − A24D0)[b 누계] ÷ 평균 대출금(SE003·A33 전년말·당년말)"),
    "bis_gap": ("BIS 여유폭", True, "%p", "SE018·A − 최저기준(SE017·B 1조원 이상 8, 미만 7)"),
    "simple_cap": ("단순자기자본비율", True, "%", "SE018·B 공시값"),
    "liq_q4avg": ("유동성비율(4분기 평균)", True, "%", "SE011·A 3·6·9·12월 평균"),
    "free_cash": ("자율 현금성 비율", True, "%", "(SE003·A1 − A135) ÷ SE004·A11"),
})

# 점수 밖 표시 지표. 원래 감독 공시명에 판정 단어가 들어간 항목은 화면 이름을 바꾸고 계정 코드를 함께 적는다.
DISPLAY_ONLY = MappingProxyType({
    "npl": ("고정이하여신비율(참고)", "%", "SE008·A4 공시값"),
    "coverage": ("충당금÷고정이하(참고)", "%", "SE008·A9 공시값"),
    "loss_weighted": ("손실가중 여신비율(참고, SE019·A)", "%", "SE019·A 공시값. 분모 자기자본 때문에 자본적정성과 겹쳐 점수 제외"),
    "spread": ("운용·조달 금리차(계산값)", "%p", "SE006·A13[b] ÷ 평균 대출금 − SE006·B11[b] ÷ 평균 예수금(SE004·A111)"),
    "risk_adj_spread": ("대손비용 차감 금리차(계산값)", "%p", "운용·조달 금리차 − 대손비용률"),
})

REG_MARGIN = MappingProxyType({
    "bis_margin": ("BIS 여유", "%p", "공시 BIS − 최저기준(1조원 이상 8%, 미만 7%)"),
    "liq_margin": ("유동성비율 여유", "%p", "같은 해 분기 최저 유동성비율 − 100"),
    "ldr_margin": ("예대율 여유", "%p", "100 − 공시 예대율(저축은행중앙회 결산공시, 회사 입력값). 대출 1,000억원 이상 적용 기준"),
})

RULES = MappingProxyType({
    "bis_floor_threshold_won": 1e12,
    "bis_floor_large": 8.0,
    "bis_floor_small": 7.0,
    "min_loan_ratio_pct": 30.0,
    "liq_floor_pct": 100.0,
    "ldr_floor_pct": 100.0,
    "group_split_1t": False,
    "round_digits_before_rank": 10,
})

ACCOUNTS = (
    ("SE003", "A1"), ("SE003", "A135"), ("SE003", "A33"), ("SE004", "A11"), ("SE004", "A111"),
    ("SE006", "A13"), ("SE006", "B11"), ("SE006", "B3G0"), ("SE006", "A24D0"),
    ("SE008", "A4"), ("SE008", "A9"), ("SE010", "C"), ("SE010", "E"), ("SE017", "B"),
    ("SE018", "A"), ("SE018", "B"), ("SE019", "A"), ("SE019", "B"), ("SE019", "C"), ("SE011", "A"),
)
COL_B_ACCOUNTS = frozenset({("SE006", "A13"), ("SE006", "B11"), ("SE006", "B3G0"), ("SE006", "A24D0")})
QUARTERS = (3, 6, 9, 12)

STATUS_TEXT = MappingProxyType({
    "scored": "같은 해 점수 대상 안 상대 위치",
    "withheld": "비교 보류",
    "held": "부분 정보(점수 비움)",
})
DEFICIT_TEXT = "적자"


# ---------------------------------------------------------------- 순수 함수

def indicator_weights() -> dict[str, float]:
    return {k: w / len(ks) for _, w, ks in AREAS.values() for k in ks}


def round10(x: float | None) -> float | None:
    return None if x is None else round(x, RULES["round_digits_before_rank"])


def midrank_percentiles(values: Mapping[str, float | None], higher_better: bool) -> dict[str, float | None]:
    """P = 100 × (자신보다 불리한 수 + 0.5 × 자신 포함 동점 수) ÷ 값 있는 회사 수. 값 없는 회사는 None."""
    present = [v for v in values.values() if v is not None]
    n = len(present)
    out: dict[str, float | None] = {}
    for key, v in values.items():
        if v is None or n == 0:
            out[key] = None
            continue
        worse = sum(1 for x in present if (x < v if higher_better else x > v))
        ties = sum(1 for x in present if x == v)
        out[key] = 100.0 * (worse + 0.5 * ties) / n
    return out


def format_value(value: float | None, unit: str, digits: int = 2) -> str | None:
    """화면 문자열. 음수는 △로 적는다."""
    if value is None:
        return None
    body = f"{abs(value):,.{digits}f}{unit}"
    return f"△{body}" if value < 0 else body


def _div(a: float | None, b: float | None) -> float | None:
    if a is None or b is None or b == 0:
        return None
    return a / b


def _sub(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def _missing_reason(raw: Mapping[str, float | None], keys: Iterable[str]) -> str | None:
    miss = [k.replace("_", "·") for k in keys if raw.get(k) is None]
    return None if not miss else f"원자료 없음: {', '.join(miss)}"


def compute_indicators(cur: Mapping[str, float | None], prev: Mapping[str, float | None],
                       quarters: Mapping[int, float | None]) -> dict[str, Any]:
    """한 회사·한 연도의 지표·표시값·패널 원값을 새 dict로 계산한다. 결측은 None + 이유."""
    loan, loan_prev = cur.get("SE003_A33"), prev.get("SE003_A33")
    avg_loan = None if loan is None or loan_prev is None else (loan + loan_prev) / 2
    dep, dep_prev = cur.get("SE004_A111"), prev.get("SE004_A111")
    avg_dep = None if dep is None or dep_prev is None else (dep + dep_prev) / 2
    total_assets = cur.get("SE017_B")
    bis = cur.get("SE018_A")
    if total_assets is None:
        bis_floor = None
    elif total_assets >= RULES["bis_floor_threshold_won"]:
        bis_floor = RULES["bis_floor_large"]
    else:
        bis_floor = RULES["bis_floor_small"]
    q_vals = [quarters.get(m) for m in QUARTERS]
    q_complete = all(v is not None for v in q_vals)
    credit_cost_num = _sub(cur.get("SE006_B3G0"), cur.get("SE006_A24D0"))
    credit_cost = None if _div(credit_cost_num, avg_loan) is None else credit_cost_num / avg_loan * 100
    free_cash_num = _sub(cur.get("SE003_A1"), cur.get("SE003_A135"))
    free_cash_ratio = _div(free_cash_num, cur.get("SE004_A11"))

    ind = {
        "roa": cur.get("SE010_C"),
        "exp_ratio": cur.get("SE010_E"),
        "net_npl": cur.get("SE019_B"),
        "delinq": cur.get("SE019_C"),
        "credit_cost": credit_cost,
        "bis_gap": _sub(bis, bis_floor),
        "simple_cap": cur.get("SE018_B"),
        "liq_q4avg": sum(q_vals) / 4 if q_complete else None,
        "free_cash": None if free_cash_ratio is None else free_cash_ratio * 100,
    }
    ind = {k: round10(v) for k, v in ind.items()}
    prev_named = {"SE003_A33_prev": loan_prev, "SE004_A111_prev": dep_prev}
    reasons = {
        "roa": _missing_reason(cur, ["SE010_C"]),
        "exp_ratio": _missing_reason(cur, ["SE010_E"]),
        "net_npl": _missing_reason(cur, ["SE019_B"]),
        "delinq": _missing_reason(cur, ["SE019_C"]),
        "credit_cost": _missing_reason({**cur, **prev_named}, ["SE006_B3G0", "SE006_A24D0", "SE003_A33",
                                                                "SE003_A33_prev"]) if credit_cost is None else None,
        "bis_gap": _missing_reason(cur, ["SE018_A", "SE017_B"]),
        "simple_cap": _missing_reason(cur, ["SE018_B"]),
        "liq_q4avg": None if q_complete else "원자료 없음: SE011·A 분기 값 " + ", ".join(
            f"{m}월" for m, v in zip(QUARTERS, q_vals) if v is None),
        "free_cash": _missing_reason(cur, ["SE003_A1", "SE003_A135", "SE004_A11"])
        if ind["free_cash"] is None else None,
    }
    for k in ("credit_cost", "free_cash"):
        if ind[k] is None and reasons[k] is None:
            reasons[k] = "분모가 0"

    spread = None
    if avg_loan and avg_dep and cur.get("SE006_A13") is not None and cur.get("SE006_B11") is not None:
        spread = cur["SE006_A13"] / avg_loan * 100 - cur["SE006_B11"] / avg_dep * 100
    display = {
        "npl": cur.get("SE008_A4"),
        "coverage": cur.get("SE008_A9"),
        "loss_weighted": cur.get("SE019_A"),
        "spread": spread,
        "risk_adj_spread": _sub(spread, credit_cost),
    }
    liq_q_min = min(q_vals) if q_complete else None
    loan_ratio = None if _div(loan, total_assets) is None else loan / total_assets * 100
    return {
        "indicators": ind, "indicator_reasons": reasons, "display": display,
        "total_assets": total_assets, "loan": loan, "loan_ratio": loan_ratio, "bis": bis, "bis_floor": bis_floor,
        "liq_quarters": dict(zip(QUARTERS, q_vals)), "liq_q_min": liq_q_min,
    }


def _status(bank: Mapping[str, Any]) -> tuple[str, str]:
    lr = bank.get("loan_ratio")
    if lr is None:
        return "held", "대출금÷총자산을 계산할 원자료 없음 — 비교 보류 판정 불가, 점수·순위 비움"
    if lr < RULES["min_loan_ratio_pct"]:
        return "withheld", (f"비교 보류: 대출금÷총자산 {lr:.1f}% ({RULES['min_loan_ratio_pct']:.0f}% 미만) — "
                            "여신 비율 비교가 어려워 점수·순위 없이 원값만 표시")
    missing = [INDICATORS[k][0] for k, v in bank["indicators"].items() if v is None]
    if missing:
        return "held", (f"부분 정보: {', '.join(missing)} 값 없음 — 점수·순위 비움"
                        "(0·평균 대입 없음, 비중 재정규화 없음)")
    return "scored", ""


def score_year(banks: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """같은 연도 회사 목록 → 상태·백분위·영역·점수·순위를 붙인 새 dict 목록."""
    base = [dict(b) for b in banks]
    statuses = [_status(b) for b in base]
    pool_idx = [i for i, (s, _) in enumerate(statuses) if s != "withheld" and base[i].get("loan_ratio") is not None]
    weights = indicator_weights()
    pct: dict[int, dict[str, float | None]] = {i: {k: None for k in weights} for i in range(len(base))}
    for k in weights:
        vals = {str(i): base[i]["indicators"][k] for i in pool_idx}
        for si, p in midrank_percentiles(vals, INDICATORS[k][1]).items():
            pct[int(si)][k] = p
    n_pool = len(pool_idx)

    rows = []
    for i, b in enumerate(base):
        status, reason = statuses[i]
        p = pct[i]
        areas = {}
        for a, (_, _, ks) in AREAS.items():
            vs = [p[k] for k in ks]
            areas[a] = None if any(v is None for v in vs) else sum(vs) / len(vs)
        score = sum(p[k] * w for k, w in weights.items()) / 100 if status == "scored" else None
        rows.append({**b, "status": status, "status_reason": reason, "percentiles": dict(p), "areas": areas,
                     "score": score, "n_pool": n_pool if status != "withheld" else None})
    scored = sorted((r["score"] for r in rows if r["score"] is not None), reverse=True)
    out = []
    for r in rows:
        rank = None if r["score"] is None else 1 + sum(1 for s in scored if s > r["score"])
        out.append({**r, "rank": rank, "n_scored": len(scored)})
    return out


def _display_texts(row: Mapping[str, Any]) -> dict[str, str | None]:
    texts = {k: format_value(row["indicators"][k], INDICATORS[k][2]) for k in INDICATORS}
    texts.update({k: format_value(row["display"][k], DISPLAY_ONLY[k][1]) for k in DISPLAY_ONLY})
    texts.update({k: format_value(row["reg_margin"][k], REG_MARGIN[k][1]) for k in REG_MARGIN})
    texts["score"] = None if row["score"] is None else f"{row['score']:.1f}점"
    texts["rank"] = None if row["rank"] is None else f"같은 해 저축은행 {row['n_scored']}곳 중 {row['rank']}위"
    return texts


def iter_texts(row: Mapping[str, Any]) -> Iterator[str]:
    """한 결과 행 안의 모든 문자열(금지어 검사용)."""
    def walk(x: Any) -> Iterator[str]:
        if isinstance(x, str):
            yield x
        elif isinstance(x, Mapping):
            for v in x.values():
                yield from walk(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                yield from walk(v)
    yield from walk(row)


def all_static_texts() -> list[str]:
    out = [STATUS_TEXT[k] for k in STATUS_TEXT] + [DEFICIT_TEXT]
    for table in (INDICATORS, DISPLAY_ONLY, REG_MARGIN):
        for v in table.values():
            out.extend(s for s in v if isinstance(s, str))
    out.extend(a[0] for a in AREAS.values())
    return out


# ---------------------------------------------------------------- DB 읽기

def load_fisis(fisis_db: str) -> tuple[dict[str, str], dict[tuple[str, int], dict[str, float]],
                                        dict[tuple[str, int], dict[int, float]]]:
    """app_fisis_raw → (이름, 연말 계정값, SE011 분기값). 손익 SE006은 b칸(누계)."""
    keys = ",".join(f"('{l}','{a}')" for l, a in ACCOUNTS)
    con = duckdb.connect(fisis_db, read_only=True)
    try:
        names = dict(con.execute("select finance_cd, finance_nm from fisis_companies").fetchall())
        rows = con.execute(
            f"select finance_cd, list_no, account_cd, term, base_month, col_a_num, col_b_num from app_fisis_raw "
            f"where (list_no, account_cd) in ({keys})").fetchall()
    finally:
        con.close()
    annual: dict[tuple[str, int], dict[str, float]] = {}
    quarterly: dict[tuple[str, int], dict[int, float]] = {}
    for code, lst, acc, term, bm, a, b in rows:
        year, month = int(bm[:4]), int(bm[4:6])
        if lst == "SE011":
            if term == "Q" and a is not None:
                quarterly.setdefault((code, year), {})[month] = a
            continue
        if term != "Y" or month != 12:
            continue
        val = b if (lst, acc) in COL_B_ACCOUNTS else a
        if val is not None:
            annual.setdefault((code, year), {})[f"{lst}_{acc}"] = val
    return names, annual, quarterly


def load_ldr(fsb3y_db: str) -> dict[tuple[str, int], tuple[float | None, str | None]]:
    con = duckdb.connect(fsb3y_db, read_only=True)
    try:
        rows = con.execute("select corp_code, fiscal_year, value, status_reason from metrics "
                           "where metric_key='sb_loan_deposit_ratio'").fetchall()
    finally:
        con.close()
    return {(c, y): (v, r) for c, y, v, r in rows}


def short_name(finance_nm: str) -> str:
    return finance_nm.replace("상호저축은행", "").replace("저축은행", "")


def _reg_margin(ind_row: Mapping[str, Any], ldr: float | None, ldr_reason: str | None) -> dict[str, Any]:
    liq_min = ind_row["liq_q_min"]
    return {
        "bis_margin": ind_row["indicators"]["bis_gap"],
        "bis": ind_row["bis"], "bis_floor": ind_row["bis_floor"],
        "liq_q_min": liq_min,
        "liq_margin": None if liq_min is None else liq_min - RULES["liq_floor_pct"],
        "ldr": ldr,
        "ldr_margin": None if ldr is None else RULES["ldr_floor_pct"] - ldr,
        "ldr_reason": ldr_reason,
    }


def compute(fisis_db_path: str, fsb3y_db_path: str, year: int) -> list[dict[str, Any]]:
    """한 연도 79개사 결과 행 목록."""
    if year not in YEARS:
        raise ValueError(f"지원 연도는 {YEARS}: {year}")
    names, annual, quarterly = load_fisis(fisis_db_path)
    mapping = bank_mapping_v1.build_mapping(fisis_db_path, fsb3y_db_path)
    to_fsb = bank_mapping_v1.verified_fisis_to_fsb(mapping)
    ldr_tab = load_ldr(fsb3y_db_path)

    banks = []
    for code in sorted(names):
        ind = compute_indicators(annual.get((code, year), {}), annual.get((code, year - 1), {}),
                                 quarterly.get((code, year), {}))
        fsb_code = to_fsb.get(code)
        if fsb_code is None:
            ldr, ldr_reason = None, "중앙회 코드 매핑 확인 안 됨"
        else:
            ldr, why = ldr_tab.get((fsb_code, year), (None, "중앙회 공시 행 없음"))
            ldr_reason = None if ldr is not None else (why or "중앙회 공시 값 없음")
        banks.append({
            "rule_version": RULE_VERSION, "bank_code": code, "bank_name": names[code],
            "short_name": short_name(names[code]), "fsb_corp_code": fsb_code, "fiscal_year": year,
            **ind, "reg_margin": _reg_margin(ind, ldr, ldr_reason),
        })
    out = []
    for r in score_year(banks):
        roa = r["indicators"]["roa"]
        deficit = roa is not None and roa < 0
        row = {**r, "deficit": deficit, "deficit_label": DEFICIT_TEXT if deficit else None,
               "status_text": STATUS_TEXT[r["status"]]}
        out.append({**row, "display_text": _display_texts(row)})
    return out


def compute_all(fisis_db_path: str, fsb3y_db_path: str) -> list[dict[str, Any]]:
    return [r for y in YEARS for r in compute(fisis_db_path, fsb3y_db_path, y)]


# ---------------------------------------------------------------- 3NF 테이블

def rules_rows() -> list[dict[str, Any]]:
    w = indicator_weights()
    rows = []
    for a, (a_label, a_w, ks) in AREAS.items():
        for k in ks:
            label, hi, unit, formula = INDICATORS[k]
            rows.append({"rule_version": RULE_VERSION, "component": k, "kind": "scored", "area": a,
                         "area_label": a_label, "area_weight": a_w, "weight": w[k], "label": label,
                         "higher_is_better": hi, "unit": unit, "formula": formula})
    for k, (label, unit, formula) in DISPLAY_ONLY.items():
        rows.append({"rule_version": RULE_VERSION, "component": k, "kind": "display_only", "area": None,
                     "area_label": None, "area_weight": None, "weight": None, "label": label,
                     "higher_is_better": None, "unit": unit, "formula": formula})
    for k, (label, unit, formula) in REG_MARGIN.items():
        rows.append({"rule_version": RULE_VERSION, "component": k, "kind": "reg_margin", "area": None,
                     "area_label": None, "area_weight": None, "weight": None, "label": label,
                     "higher_is_better": None, "unit": unit, "formula": formula})
    return rows


def to_tables(rows: Iterable[Mapping[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    scores, comps, margins = [], [], []
    for r in rows:
        key = {"bank_code": r["bank_code"], "fiscal_year": r["fiscal_year"]}
        scores.append({**key, "rule_version": r["rule_version"], "fsb_corp_code": r["fsb_corp_code"],
                       "status": r["status"], "status_reason": r["status_reason"] or None, "score": r["score"],
                       "rank": r["rank"], "n_scored": r["n_scored"], "deficit": r["deficit"],
                       "area_profitability": r["areas"]["profitability"],
                       "area_asset_quality": r["areas"]["asset_quality"], "area_capital": r["areas"]["capital"],
                       "area_liquidity": r["areas"]["liquidity"], "total_assets_won": r["total_assets"],
                       "loan_won": r["loan"], "loan_ratio": r["loan_ratio"], "bis_floor": r["bis_floor"]})
        for k in INDICATORS:
            comps.append({**key, "component": k, "kind": "scored", "value": r["indicators"][k],
                          "percentile": r["percentiles"][k], "display_text": r["display_text"][k],
                          "missing_reason": r["indicator_reasons"][k]})
        for k in DISPLAY_ONLY:
            comps.append({**key, "component": k, "kind": "display_only", "value": r["display"][k],
                          "percentile": None, "display_text": r["display_text"][k],
                          "missing_reason": None if r["display"][k] is not None else "원자료 없음"})
        m = r["reg_margin"]
        basis = {"bis_margin": ("bis", m["bis"], m["bis_floor"]),
                 "liq_margin": ("liq_q_min", m["liq_q_min"], RULES["liq_floor_pct"]),
                 "ldr_margin": ("ldr", m["ldr"], RULES["ldr_floor_pct"])}
        for k, (bname, bval, floor) in basis.items():
            margins.append({**key, "item": k, "value": m[k], "basis_item": bname, "basis_value": bval,
                            "floor": floor, "display_text": r["display_text"][k],
                            "missing_reason": m["ldr_reason"] if k == "ldr_margin" else
                            (None if m[k] is not None else "원자료 없음")})
    return {"bank_score_rules": rules_rows(), "bank_scores": scores,
            "bank_score_components": comps, "bank_reg_margin": margins}


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(argv: list[str]) -> int:
    here = Path(__file__).resolve().parent
    db = here.parent / "db"
    fisis = argv[1] if len(argv) > 1 else str(db / "compick_fsb_fisis_v1.duckdb")
    fsb = argv[2] if len(argv) > 2 else str(db / "compick_finance_fsb_3y.duckdb")
    rows = compute_all(fisis, fsb)
    out_dir = here / "out"
    out_dir.mkdir(exist_ok=True)
    for name, t in to_tables(rows).items():
        _write_csv(out_dir / f"{name}.csv", t)
    summary = {}
    for y in YEARS:
        sc = [r["score"] for r in rows if r["fiscal_year"] == y and r["score"] is not None]
        summary[y] = {"scored": len(sc), "withheld": sum(r["status"] == "withheld" for r in rows if r["fiscal_year"] == y),
                      "held": sum(r["status"] == "held" for r in rows if r["fiscal_year"] == y),
                      "mean": round(statistics.mean(sc), 2), "stdev": round(statistics.stdev(sc), 2),
                      "min": round(min(sc), 2), "max": round(max(sc), 2)}
    (out_dir / "summary.json").write_text(json.dumps({"rule_version": RULE_VERSION, "years": summary},
                                                     ensure_ascii=False, indent=1), encoding="utf-8")
    sys.stdout.write(json.dumps(summary, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
