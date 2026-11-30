"""FISIS 저축은행 코드 ↔ 저축은행중앙회 결산공시 코드(compick_finance_fsb_3y) 매핑 v1.

규칙(순서대로, 앞 단계에서 맞으면 멈춤)
1. exact_name            정규화 이름이 같다('저축은행'·'상호저축은행'·'(주)'·공백 제거, 소문자).
2. latin_transliteration 중앙회 이름의 로마자를 한글 자모 이름으로 읽으면 같다(SBI → 에스비아이).
3. reviewed_alias        사람이 검토한 별칭표(REVIEWED_ALIASES)에 있다. 이름이 다른 경우라 반드시 2차 신호로 확인.

2차 신호: 같은 연도 총자산(FISIS SE017·B 원 ÷ 1억 vs 중앙회 sb_total_assets 억원)의 상대 차이 2% 이내.
3개년 중 2개년 이상이 2% 이내이고 1:1이면 verified. 그 밖에는 review 목록에 남기고 짐작으로 붙이지 않는다.

실행: python3 bank_mapping_v1.py [fisis_db] [fsb3y_db] → bank_mapping_v1.json
DB는 read_only로만 연다.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import duckdb

MAPPING_VERSION = "fsb-bank-mapping-v1"
ASSET_TOLERANCE = 0.02
MIN_YEARS_WITHIN_TOLERANCE = 2
YEARS = (2023, 2024, 2025)
WON_PER_EOK = 1e8

LATIN_LETTER_KO = {
    "a": "에이", "b": "비", "c": "씨", "d": "디", "e": "이", "f": "에프", "g": "지", "h": "에이치",
    "i": "아이", "j": "제이", "k": "케이", "l": "엘", "m": "엠", "n": "엔", "o": "오", "p": "피",
    "q": "큐", "r": "알", "s": "에스", "t": "티", "u": "유", "v": "브이", "w": "더블유", "x": "엑스",
    "y": "와이", "z": "지",
}

# 정규화 후 중앙회 이름 → 정규화 후 FISIS 이름. 이름이 달라 1·2단계로 못 맞히는 경우만 둔다.
# 출처: 01_COMPICK_점수산식_통합설계보고서 3-8.1(‘라인’→‘더블’), 03_savings_bank_score_v0_2.py alias.
REVIEWED_ALIASES = {
    "키움yes": "키움예스",  # 영어 단어 YES를 소리대로 적음(자모 이름 읽기와 다름)
    "라인": "더블",        # 중앙회 공시명과 FISIS 회사명이 다름. 총자산으로 확인
}

_STRIP_PATTERNS = (r"\(주\)", r"㈜", r"주식회사", r"상호저축은행", r"저축은행")


def normalize_name(name: str) -> str:
    """회사명 비교용 정규화."""
    s = name
    for p in _STRIP_PATTERNS:
        s = re.sub(p, "", s)
    s = re.sub(r"\s+", "", s)
    return s.casefold()


def transliterate_latin(norm: str) -> str:
    """정규화된 이름 안의 로마자를 한글 자모 이름으로 바꾼다."""
    return "".join(LATIN_LETTER_KO.get(ch, ch) for ch in norm)


def _load_fisis(path: str) -> tuple[dict[str, str], dict[tuple[str, int], float]]:
    con = duckdb.connect(path, read_only=True)
    try:
        names = dict(con.execute("select finance_cd, finance_nm from fisis_companies").fetchall())
        rows = con.execute(
            "select finance_cd, cast(substr(base_month,1,4) as int), col_a_num from app_fisis_raw "
            "where list_no='SE017' and account_cd='B' and substr(base_month,5,2)='12' and term='Y'"
        ).fetchall()
    finally:
        con.close()
    assets = {(c, y): v / WON_PER_EOK for c, y, v in rows if v is not None}
    return names, assets


def _load_fsb(path: str) -> tuple[dict[str, str], dict[tuple[str, int], float]]:
    con = duckdb.connect(path, read_only=True)
    try:
        names = dict(con.execute("select corp_code, name from companies").fetchall())
        rows = con.execute(
            "select corp_code, fiscal_year, value from metrics where metric_key='sb_total_assets'"
        ).fetchall()
    finally:
        con.close()
    assets = {(c, y): v for c, y, v in rows if v is not None}
    return names, assets


def _name_candidates(fsb_name: str) -> list[tuple[str, str]]:
    norm = normalize_name(fsb_name)
    out = [("exact_name", norm)]
    tr = transliterate_latin(norm)
    if tr != norm:
        out.append(("latin_transliteration", tr))
    if norm in REVIEWED_ALIASES:
        out.append(("reviewed_alias", REVIEWED_ALIASES[norm]))
    return out


def _asset_check(fisis_code: str, fsb_code: str, fa: dict, sa: dict) -> list[dict[str, Any]]:
    checks = []
    for y in YEARS:
        f, s = fa.get((fisis_code, y)), sa.get((fsb_code, y))
        diff = None if f is None or s is None or f == 0 else abs(s - f) / f
        checks.append({
            "year": y, "fisis_total_assets_eok": None if f is None else round(f, 4),
            "fsb_total_assets_eok": s, "rel_diff": None if diff is None else round(diff, 6),
            "within_tolerance": diff is not None and diff <= ASSET_TOLERANCE,
        })
    return checks


def build_mapping(fisis_db: str, fsb3y_db: str) -> dict[str, Any]:
    """두 DB를 읽어 매핑 결과(pairs, review, counts)를 새 dict로 돌려준다."""
    f_names, f_assets = _load_fisis(fisis_db)
    s_names, s_assets = _load_fsb(fsb3y_db)
    f_by_norm: dict[str, list[str]] = {}
    for code, nm in f_names.items():
        f_by_norm.setdefault(normalize_name(nm), []).append(code)

    proposals = []
    review = []
    for s_code, s_nm in sorted(s_names.items()):
        hit = None
        for method, key in _name_candidates(s_nm):
            codes = f_by_norm.get(key, [])
            if len(codes) == 1:
                hit = (method, codes[0])
                break
            if len(codes) > 1:
                review.append({"fsb_corp_code": s_code, "fsb_name": s_nm, "issue": f"같은 이름 FISIS {len(codes)}곳",
                               "candidates": codes})
                break
        if hit is None:
            if not any(r["fsb_corp_code"] == s_code for r in review):
                review.append({"fsb_corp_code": s_code, "fsb_name": s_nm, "issue": "이름 규칙으로 찾지 못함",
                               "candidates": []})
            continue
        proposals.append((s_code, hit[0], hit[1]))

    fisis_use: dict[str, int] = {}
    for _, _, fc in proposals:
        fisis_use[fc] = fisis_use.get(fc, 0) + 1

    pairs = []
    for s_code, method, f_code in proposals:
        checks = _asset_check(f_code, s_code, f_assets, s_assets)
        n_ok = sum(c["within_tolerance"] for c in checks)
        one_to_one = fisis_use[f_code] == 1
        verified = one_to_one and n_ok >= MIN_YEARS_WITHIN_TOLERANCE
        pair = {
            "fisis_code": f_code, "fisis_name": f_names[f_code], "fsb_corp_code": s_code,
            "fsb_name": s_names[s_code], "match_method": method, "asset_years_within_2pct": n_ok,
            "asset_checks": checks, "one_to_one": one_to_one, "verified": verified,
        }
        pairs.append(pair)
        if not verified:
            review.append({"fsb_corp_code": s_code, "fsb_name": s_names[s_code], "fisis_code": f_code,
                           "issue": "1:1 아님" if not one_to_one else f"총자산 2% 이내 {n_ok}/3개년",
                           "candidates": [f_code]})

    matched_fisis = {p["fisis_code"] for p in pairs}
    for code in sorted(set(f_names) - matched_fisis):
        review.append({"fisis_code": code, "fisis_name": f_names[code], "issue": "중앙회 코드와 연결 안 됨",
                       "candidates": []})

    methods: dict[str, int] = {}
    for p in pairs:
        methods[p["match_method"]] = methods.get(p["match_method"], 0) + 1
    return {
        "mapping_version": MAPPING_VERSION,
        "rule": "정규화 이름 → 로마자 자모 읽기 → 검토 별칭표 순서. 같은 연도 총자산 2% 이내 3개년 중 2개년 이상 + 1:1이면 verified",
        "counts": {
            "total_fisis": len(f_names), "total_fsb": len(s_names), "pairs": len(pairs),
            "verified": sum(p["verified"] for p in pairs), "review": len(review),
            "by_method": dict(sorted(methods.items())),
            "asset_all_3_years_within_2pct": sum(p["asset_years_within_2pct"] == 3 for p in pairs),
        },
        "pairs": sorted(pairs, key=lambda p: p["fisis_code"]),
        "review": review,
    }


def verified_fisis_to_fsb(mapping: dict[str, Any]) -> dict[str, str]:
    return {p["fisis_code"]: p["fsb_corp_code"] for p in mapping["pairs"] if p["verified"]}


def main(argv: list[str]) -> int:
    here = Path(__file__).resolve().parent
    db = here.parent / "db"
    fisis = argv[1] if len(argv) > 1 else str(db / "compick_fsb_fisis_v1.duckdb")
    fsb = argv[2] if len(argv) > 2 else str(db / "compick_finance_fsb_3y.duckdb")
    m = build_mapping(fisis, fsb)
    out = here / "bank_mapping_v1.json"
    out.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.stdout.write(json.dumps(m["counts"], ensure_ascii=False) + "\n")
    for r in m["review"]:
        sys.stdout.write("REVIEW " + json.dumps(r, ensure_ascii=False) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
