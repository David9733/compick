"""
DART 재무제표 계정 필터 v15 — 같은 뜻 다른 이름(동의어)과 부호 표기 차이를 한 기준으로 맞춘다.

입력: fnlttSinglAcntAll.json 응답 1개 (회사 1곳 × 사업연도 1개 × 연결/별도 1개)
출력: 표준 계정(key)별 값 행 목록 — 당기·전기·전전기 3개 기간

순서
  1. 이름 정리   : 공백·번호(Ⅰ. 1. (1) 가.)·주석 표시·전각 괄호·쉼표 제거
  2. 찾기        : account_id(표준코드) → 동의어 목록 → 이름 패턴 순서. 제외 패턴은 항상 적용
  3. 위치        : '차입금'처럼 기간이 안 적힌 이름은 재무상태표에서 유동/비유동 구역으로 판단
  4. 합치기      : sum 항목은 여러 줄을 더하되, 다른 줄들의 합과 같은 '소계 줄'은 빼서 이중 계산을 막음
  5. 부호        : 부호규칙(손익·비용·유출·유입·잔액·부채양수_자산음수)에 맞춰 통일
  6. 검산        : 항등식의 부호 해석이 유일하고 다른 일치 식을 깨지 않을 때만 고침; 모호하면 격리
결측 원칙: 값을 못 찾으면 비워 두고 상태에 이유를 적는다. 0으로 채우지 않는다.
"""
import csv
import importlib.util
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from itertools import product
from pathlib import Path

MAP_PATH = Path(__file__).with_name("account_synonyms_v10.csv")
PERIODS = (("thstrm_amount", 0), ("frmtrm_amount", 1), ("bfefrmtrm_amount", 2))
SJ_ORDER = {"BS": ["BS"], "IS": ["IS", "CIS"], "CF": ["CF"], "SCE": ["SCE"]}
# 자본변동표 '총계 열' (코덱스 노트북 방식). 구성요소 열(이익잉여금 [구성요소] 등)을 더하면 이중 계산이 됨
SCE_TOTAL = re.compile(r"^((연결|별도|개별)?재무제표 \[member\]|자본(?: \[member\])?|-|)$")
NO_ID = "-표준계정코드 미사용-"
BORROW_KEYS = ("st_borrowings", "current_ltd", "lt_borrowings", "bonds", "combined_borrowings")

# ---------------------------------------------------------------- 1. 이름 정리
_LEAD = re.compile(r"^\s*(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩ]+|[IVX]+|\d+|[가-하])\s*[.)．]\s*|^\s*\(\s*(?:\d+|[가-하])\s*\)\s*")
_NOTE = re.compile(r"\(\s*주(?:석)?\s*[\d,\s]+\)")
_FW = str.maketrans("（）［］，．－", "()[],.-")


def norm_name(nm: str) -> str:
    s = unicodedata.normalize("NFKC", str(nm or "")).translate(_FW)
    s = re.sub(r"[\u200b-\u200f\u2060\ufeff]", "", s)
    for _ in range(2):  # "Ⅰ. 1. 매출액" 같은 이중 번호
        s = _LEAD.sub("", s)
    s = _NOTE.sub("", s)
    s = re.sub(r"[\s,·ㆍ]", "", s)
    s = re.sub(r"[.]+$", "", s)        # '전환사채.' 같은 끝 마침표
    s = re.sub(r"(?<=[가-힣)])\d+$", "", s)  # '단기차입금1' 같은 끝 번호
    return s


def parse_num(v):
    """Parse a reported amount without binary-float precision loss; preserve sign evidence.

    Multiple negative markers mean a negative notation, never a double-negative
    multiplication. Explicit plus combined with a negative wrapper is ambiguous.
    """
    raw = "" if v is None else str(v)
    s = unicodedata.normalize("NFKC", raw).translate(str.maketrans("−﹣–—", "----"))
    s = re.sub(r"[\s\u200b-\u200f\u2060\ufeff]", "", s)
    info = {"raw": raw, "normalized": s, "status": "valid", "negative_markers": 0}
    if s in ("", "-"):
        info["status"] = "missing"
        return None, info
    wrapped = s.startswith("(") and s.endswith(")")
    if wrapped:
        info["negative_markers"] += 1
        s = s[1:-1]
    while s[:1] in ("△", "▲", "Δ"):
        info["negative_markers"] += 1
        s = s[1:]
    if s.startswith("-"):
        info["negative_markers"] += 1
        s = s[1:]
    elif s.startswith("+"):
        if info["negative_markers"]:
            info["status"] = "ambiguous_sign"
            return None, info
        s = s[1:]
    if "," in s:
        if not re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]*)?", s):
            info["status"] = "invalid_grouping"
            return None, info
        s = s.replace(",", "")
    if not re.fullmatch(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", s):
        info["status"] = "invalid"
        return None, info
    try:
        x = Decimal(s)
    except InvalidOperation:
        info["status"] = "invalid"
        return None, info
    if info["negative_markers"]:
        x = -x
    return (int(x) if x == x.to_integral_value() else float(x)), info


def to_num(v):
    return parse_num(v)[0]


# ---------------------------------------------------------------- 매핑표
def load_map(path=MAP_PATH):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    for m in rows:
        m["_ids"] = {x.strip() for x in m["account_id_후보"].split(";") if x.strip()}
        m["_syn"] = {norm_name(x) for x in m["동의어"].split("|") if x.strip()}
        m["_pat"] = re.compile(m["계정명_패턴"]) if m["계정명_패턴"] else None
        m["_exc"] = re.compile(m["제외_패턴"]) if m["제외_패턴"] else None
        # 표준코드가 붙어 있어도 이름에 이 말이 없으면 버림 (회사가 코드를 잘못 붙인 경우 방지)
        m["_must"] = re.compile(m["이름필수"]) if m.get("이름필수") else None
    return rows


# ---------------------------------------------------------------- 3. 재무상태표 구역
def bs_sections(rows):
    """재무상태표 각 줄이 유동/비유동 중 어디에 있는지 (총계 줄이 머리에 오는 DART 순서 기준)"""
    sec, out = None, {}
    for r in sorted(rows, key=lambda r: int(r.get("ord") or 0)):
        n = r["_n"]
        if n in ("유동자산",):
            sec = "유동"
        elif n in ("비유동자산",):
            sec = "비유동"
        elif n in ("유동부채",):
            sec = "유동"
        elif n in ("비유동부채",):
            sec = "비유동"
        elif n in ("자본총계", "자본") or n.startswith("자본금"):
            sec = "자본"
        out[id(r)] = sec
    return out


def _ok(r, m):
    if m["_exc"] and m["_exc"].search(r["_n"]):
        return False
    return not (m.get("_must") and not m["_must"].search(r["_n"]))


def find_rows(rows, m, sections=None, used=None, col=None):
    """한 표준 계정에 해당하는 줄 찾기 → (줄 목록, 방법)"""
    used = used or set()
    for sj in SJ_ORDER[m["표"]]:
        cand = [r for r in rows if r.get("sj_div") == sj and id(r) not in used and _ok(r, m)]
        if sj == "SCE":
            # 총계 열이 없는 회사는 비워 둠 (코덱스 원본은 이때 전체 열을 더해 이중 계산 위험)
            cand = [r for r in cand if SCE_TOTAL.match((r.get("account_detail") or "").strip())]
            # 회사가 직접 적은 '합계' 줄이 있으면 그것만 (구성 줄 부호가 뒤섞인 회사 있음: 00860332 2023)
            tot = [r for r in cand if "합계" in r["_n"] and m["_pat"] and m["_pat"].search(r["_n"])]
            if tot:
                cand = tot
        if col is not None:
            cand = [r for r in cand if to_num(r.get(col)) is not None]
        if not cand:
            continue
        loc = m.get("위치") or ""
        def in_loc(r):
            # [수정본 반영] 기간이 없는 이름('차입금'·'사채')은 위치가 확인돼야 단기/장기로 분류.
            # 위치를 모르면 combined_borrowings(남은 차입줄)로 보존 → 총차입금에서는 빠지지 않음
            if loc and r["_n"] in ("차입금", "사채"):
                return sections is not None and sections.get(id(r)) == loc
            return not loc or sections is None or sections.get(id(r)) in (loc, None)
        by_id = [r for r in cand if r.get("account_id") in m["_ids"] and in_loc(r)]
        by_syn = [r for r in cand if r["_n"] in m["_syn"] and in_loc(r)]
        by_pat = [r for r in cand if m["_pat"] and m["_pat"].search(r["_n"]) and in_loc(r)]
        if m["여러줄처리"] == "sum":
            # 합산 항목은 세 방법으로 찾은 줄을 모두 모음 (표준코드 줄 하나만 잡고 멈추면 나머지 줄을 놓침)
            seen, hit, hows = set(), [], []
            for how, grp in (("표준코드", by_id), ("동의어", by_syn), ("패턴", by_pat)):
                for r in grp:
                    if id(r) not in seen:
                        seen.add(id(r)); hit.append(r)
                        if how not in hows:
                            hows.append(how)
            if hit:
                if loc and any(r["_n"] in ("차입금", "사채") for r in hit):
                    hows.append("위치")
                return hit, "+".join(hows)
            continue
        for how, grp in (("표준코드", by_id), ("동의어", by_syn), ("패턴", by_pat)):
            if grp:
                return grp, how
    return [], ""


def _current_bond_disjoint_proofs(rows):
    """Prove specific current bond rows disjoint from a complete BS identity.

    Proof is local to a period/receipt/company and never grants a global alias.
    Unknown values, duplicate rows, currency or metadata conflicts disable it.
    """
    result = {}
    if not rows:
        return result
    required = {'corp_code': r'[0-9]{8}', 'bsns_year': r'[0-9]{4}',
                'rcept_no': r'[0-9]{14}', 'reprt_code': r'11011', 'currency': r'KRW'}
    for field, pattern in required.items():
        values = {str(r.get(field, '')) for r in rows}
        if len(values) != 1 or not re.fullmatch(pattern, next(iter(values))):
            return result
    # If supplied, scope must also agree; the legacy DART full-account response
    # does not itself contain fs_div, so scope is never fabricated here.
    scopes = {r.get('fs_div') for r in rows if r.get('fs_div') is not None}
    if len(scopes) > 1 or (scopes and next(iter(scopes)) not in ('OFS', 'CFS')):
        return result
    try:
        ordered = sorted(rows, key=lambda r: int(r['ord']))
        ords = [int(r['ord']) for r in ordered]
    except (KeyError, ValueError, TypeError):
        return result
    if len(set(ords)) != len(ords):
        return result
    headers = [i for i, r in enumerate(ordered) if r.get('account_id') == 'ifrs-full_CurrentLiabilities']
    if len(headers) != 1:
        return result
    start = headers[0]
    boundaries = {'ifrs-full_NoncurrentLiabilities', 'ifrs-full_Liabilities',
        'ifrs-full_Equity', 'ifrs-full_EquityAndLiabilities', 'ifrs-full_Assets',
        'ifrs-full_CurrentAssets', 'ifrs-full_NoncurrentAssets'}
    end = next((i for i in range(start+1,len(ordered)) if ordered[i].get('account_id') in boundaries), None)
    if end is None:
        return result
    body = ordered[start+1:end]
    codes = [r.get('account_id') for r in body]
    if not body or any(not c or c == NO_ID for c in codes) or len(set(codes)) != len(codes):
        return result
    ids = {'dart_CurrentPortionOfBonds', 'dart_CurrentPortionOfConvertibleBonds'}
    candidates = [r for r in body if r.get('account_id') in ids]
    if len(candidates) != 2 or {r['account_id'] for r in candidates} != ids:
        return result
    for col, lag in PERIODS:
        amounts = [to_num(r.get(col)) for r in body]
        total = to_num(ordered[start].get(col))
        candidate_values = [to_num(r.get(col)) for r in candidates]
        if total is None or any(v is None or v < 0 for v in amounts) or any(v is None or v <= 1 for v in candidate_values):
            continue
        amount_sum = sum(amounts)
        if abs(total-amount_sum) > 1 or any(abs(total-(amount_sum-v)) <= 1 for v in candidate_values):
            continue
        proof = {'method': 'complete_current_liabilities_identity_proves_disjoint_specific_bonds',
            'period_column': col, 'period_lag': lag, 'corp_code': rows[0]['corp_code'],
            'receipt': rows[0]['rcept_no'], 'reporting_year': rows[0]['bsns_year'],
            'currency': 'KRW', 'current_liabilities': total, 'sum_all_components': amount_sum,
            'component_ord': [r['ord'] for r in body],
            'candidate_account_ids': [r['account_id'] for r in candidates],
            'candidate_values': candidate_values}
        result[col] = [{'pair': frozenset(id(r) for r in candidates), 'proof': proof}]
    return result


def _debt_parts(r, sections):
    """[수정본 반영] 이름·구역으로 알 수 있는 차입 종류(loan/bond)와 만기(short/current/long)."""
    n = r["_n"]
    section = (sections or {}).get(id(r))
    maturities = set()
    if "단기" in n or n.startswith("유동차입"):
        maturities.add("short")
    current = "유동성" in n.replace("비유동성", "") or "유동성대체" in n or n.startswith("유동사채")
    if current:
        maturities.add("current")
    if ("장기" in n or "비유동" in n) and not current:
        maturities.add("long")
    if not maturities:
        maturities = ({"short", "current"} if section == "유동" else
                      ({"long"} if section == "비유동" else {"short", "current", "long"}))
    kinds = set()
    if "차입" in n:
        kinds.add("loan")
    # '(사채 제외)'는 사채를 포함한다는 뜻이 아니다. 해당 수식어를
    # 종류 판정에서만 지워, 별도 사채 행과의 가짜 합계·구성 관계를 막는다.
    # 원계정명·원값과 미확인 금액 처리는 그대로 보존한다.
    if "사채" in re.sub(r"사채(?:를)?제외", "", n):
        kinds.add("bond")
    return {(kind, maturity) for kind in kinds for maturity in maturities}


def _covers(parent, child, key, sections, col=None):
    """parent가 child를 포함하는 합계 줄인지 — 이름으로 판단 (숫자가 우연히 같은 별개 계정은 제외)"""
    p, c = parent["_n"], child["_n"]
    if p == c:
        return False
    # [Kimi B-3] '단기차입금' 아래 '단기차입금(A은행)'처럼 부모 이름 + 괄호 = 그 부모의 세부 줄
    if c.startswith(p + "("):
        return True
    if key in BORROW_KEYS or key == "total_borrowings":
        if col and sections:
            pair = frozenset((id(parent), id(child)))
            if any(item["pair"] == pair for item in sections.get("_disjoint_debt_pairs", {}).get(col, [])):
                return False
        # 차감계정은 총액의 구성 원금이 아니라 장부금액을 구하는 차감 항이다.
        if re.search(r"(전환권|교환권|신주인수권)조정|사채할인발행차금", c):
            return False
        ps, cs = _debt_parts(parent, sections), _debt_parts(child, sections)
        if p not in ("차입금", "사채", "회사채", "유동차입금", "비유동차입금") and not re.search(r"및|포함", p):
            return False
        # 구역이 다른 차입금은 서로의 구성행이 아님
        if sections and sections.get(id(parent)) and sections.get(id(child)) and sections[id(parent)] != sections[id(child)]:
            return False
        return bool(cs) and (cs < ps or (cs == ps and p in ("차입금", "사채", "회사채")))
    if key == "capital_stock":
        return p == "자본금" and bool(re.fullmatch(r"(보통주|우선주)자본금", c))
    if key in ("receivables", "payables"):
        base = "매출채권" if key == "receivables" else "매입채무"
        return p.startswith(base + "및") and c == base
    if key in ("capex", "ppe_disposal"):
        p, c = p.replace("의", ""), c.replace("의", "")
        action = "취득" if key == "capex" else "처분"
        if p == "유형자산" + action:
            return c != p and action in c
        return c.startswith(p + "(")
    if key == "lease_liab":
        # 유동부채 칸의 '유동성리스부채'와 비유동부채 칸의 '리스부채'는 별개 금액 (새 표본 11건 오탐 → v5)
        if sections and sections.get(id(parent)) and sections.get(id(child)) and sections[id(parent)] != sections[id(child)]:
            return False
        return p == "리스부채" and c != p and "리스부채" in c
    if key == "net_db_liab":
        # 미원화학 2025: 확정급여부채 97.5억 = 확정급여채무 98.1억 − 사외적립자산 0.56억 (내역이 순액과 함께 공시됨)
        return (bool(re.fullmatch(r"(순|비유동순?)?확정급여부채|퇴직급여(충당)?부채", p))
                and bool(re.search(r"확정급여채무|사외적립자산|퇴직연금운용자산", c)))
    return False


def _could_be_part(parent, child, col):
    """경고용: 내역 금액이 합계보다 크면 그 합계의 내역일 수 없음 (건설중인자산 취득 64억 vs 유형자산 취득 22억 → v5)"""
    pv, cv = to_num(parent.get(col)), to_num(child.get(col))
    # 명시 0인 구성행은 어느 포함관계여도 합계를 늘리지 않는다.
    # '-'·빈칸은 to_num에서 None이므로 이 예외에 들어가지 않는다.
    return pv is not None and cv is not None and pv != 0 and cv != 0 and abs(cv) <= abs(pv)


def drop_subtotals(rows, col, rule="잔액", key="", sections=None):
    """[수정본 반영] 이름으로 확인한 합계/구성 관계에서, 부호를 맞춘 구성 합이 합계와 같을 때만 합계 줄을 뺌.
    맞지 않으면 별도 금액일 수 있어 둘 다 보존(+검토필요 표시). 작은 소계부터 처리해 중첩 합계도 한 번만.
    (v1~v3는 '다른 줄의 합과 숫자가 같으면 소계'로 봐서, 우연히 같은 별개 줄을 지울 위험이 있었음)"""
    covers = {id(r): [c for c in rows if c is not r and _covers(r, c, key, sections, col)] for r in rows}
    active = {id(r) for r in rows}
    amounts = {id(r): apply_sign(rule, r, to_num(r.get(col)), key)[0] for r in rows}
    for parent in sorted(rows, key=lambda r: len(covers[id(r)])):
        pid = id(parent)
        amount = amounts[pid]
        if pid not in active or amount is None or amount == 0:
            continue
        children = [c for c in covers[pid] if id(c) in active and amounts[id(c)] is not None]
        if not children:
            continue
        if abs(amount - sum(amounts[id(c)] for c in children)) < 1:
            active.remove(pid)
    return [r for r in rows if id(r) in active]


# ---------------------------------------------------------------- 5. 부호
def _first_word(n, words):
    pos = [(n.find(w), w) for w in words if w in n]
    return min(pos)[1] if pos else None


def apply_sign(rule, r, v, key=""):
    """→ (값, 처리설명)"""
    if v is None:
        return None, ""
    n = r["_n"]
    # Labels such as "영업손실" may accompany a signed ProfitLoss concept.
    # Only a verified label-basis annotation authorizes a literal sign reversal.
    label_opposite = (rule == "손익" and bool(re.search(r"손실|결손", n))
                      and not re.search(r"이익|손익", n))
    label_opposite |= (rule == "비용" and "수익" in n and not re.search(r"비용|원가", n))
    if label_opposite:
        basis = r.get("sign_basis") or r.get("_sign_basis")
        source = r.get("sign_basis_source") or r.get("_sign_basis_source")
        if basis == "label" and isinstance(source, str) and source.strip():
            return -v, "확인된 계정명 기준 → 반대 부호(음수 손실·수익은 환입)"
        if basis == "canonical" and isinstance(source, str) and source.strip():
            return v, "확인된 표준 의미 기준 → 원부호 유지"
        canonical_ids = {"ifrs-full_RetainedEarnings", "ifrs-full_GrossProfit",
            "dart_OperatingIncomeLoss", "ifrs-full_ProfitLossFromOperatingActivities",
            "ifrs-full_ProfitLossBeforeTax", "ifrs-full_ProfitLossFromContinuingOperationsBeforeTax",
            "ifrs-full_ProfitLossFromDiscontinuedOperations", "ifrs-full_ProfitLoss",
            "ifrs-full_IncomeTaxExpenseContinuingOperations"}
        if r.get("account_id") in canonical_ids:
            return v, "손실·수익 이름과 공용 표준코드 → 표준코드 기준 원부호, 항등식 확인 대상"
        return v, "부호기준 미확인 → 항등식으로 유일하게 확인되지 않으면 격리"
    if rule == "손익":
        return v, "복합 손익명 → 공시의 수치 부호 유지" if re.search(r"손실|결손", n) else ""
    if rule == "비용":
        if v < 0 and key != "income_tax":
            return v, "음수 비용(검산 대상 아님) → 원값 유지, 검토 필요"
        return v, ""
    if rule == "유출" or rule == "유입":
        # '상환·취득·지급·발행·처분'처럼 행동이 분명한 이름은 크기만 쓰면 됨.
        verb = n.replace("차입금", "").replace("차입부채", "")  # '차입금'의 '차입'을 행동으로 착각하지 않게
        if v < 0 and re.search(r"(증가|감소)", n) and not re.search(r"(상환|취득|지급|발행|차입|처분|회수)", verb):
            # 자산 '증가'(취득 칸) 또는 부채 '감소'(상환 칸)는 방향이 분명 → 크기만 씀
            if (key in ("st_fin_acq", "capex") and "증가" in n) or (key == "borrow_out" and "감소" in n):
                return abs(v), "증가·감소 표기 음수 → 칸의 방향이 분명해 절댓값"
            # 차입금 '증가'에 음수 = 순감소 → 조달액에 섞으면 의미가 깨지므로 합산에서 뺌
            return None, "순증감(반대 방향) 줄 → 합산에서 제외, 검토 필요"
        return abs(v), ("음수 표기 → 절댓값" if v < 0 else "")
    if re.search(r"(전환권|교환권|신주인수권)조정|사채할인발행차금", n):
        return -abs(v), "사채 차감 계정 → 음수"
    if rule == "자본감소":  # 배당처럼 항상 자본을 줄이는 항목: 공시 부호가 섞여도 음수 크기로
        return -abs(v), ("양수 표기 → 음수(자본 감소)" if v > 0 else "")
    if rule == "부채양수_자산음수":
        if "자산" in n:
            return -abs(v), "확정급여'자산' → 음수"
        return abs(v), ""
    return v, ""


# ---------------------------------------------------------------- 6. 검산
CHECKS = [
    # (이름, 결과, [(항목, 계수)...])  결과 ≈ Σ 계수×항목
    ("재무상태표 균형", "assets", [("liabilities", 1), ("equity", 1)]),
    ("매출총이익", "gross_profit", [("revenue", 1), ("cogs", -1)]),
    ("영업이익", "op_income", [("gross_profit", 1), ("sga", -1)]),
    ("순이익", "net_income", [("pretax_income", 1), ("income_tax", -1), ("discontinued", 1)]),
]
FLIPPABLE = {"gross_profit", "op_income", "pretax_income", "net_income", "income_tax", "discontinued"}


def _close(a, b):
    # 0.1% 이내면 같은 값으로 봄 (단수 차이). 둘 다 0 근처일 때를 위해 최소 1원
    return abs(a - b) <= max(1.0, max(abs(a), abs(b)) * 0.001)


def _available_equations(vals):
    for name, tgt, parts in CHECKS:
        need = [(k, c) for k, c in parts if not
                (k == "discontinued" and (k not in vals or vals[k][0] is None))]
        if (any(k == "discontinued" for k, _ in parts) and "discontinued" in vals
                and vals["discontinued"][0] is None
                and vals["discontinued"][1].get("상태") != "해당없음(중단영업 없음)"):
            continue
        if vals.get(tgt, (None,))[0] is not None and all(vals.get(k, (None,))[0] is not None for k, _ in need):
            yield name, tgt, need


def check_and_fix(vals):
    """Resolve sign hypotheses only with a unique supported accounting assignment.

    Every applied flip records the equation and before/after values. More than
    one single-flip solution is quarantined rather than choosing the first key.
    """
    results = []
    ambiguous = [k for k, (v, info) in vals.items() if v is not None and info.get("부호기준미확인")]
    equations = list(_available_equations(vals))
    if ambiguous:
        related = [e for e in equations if {e[1], *(k for k, _ in e[2])} & set(ambiguous)]
        original = {k: vals[k][0] for k in ambiguous}
        solutions = []
        if related and len(ambiguous) <= 8:
            for signs in product((1, -1), repeat=len(ambiguous)):
                values = {k: v for k, (v, _) in vals.items()}
                values.update({k: original[k] * sign for k, sign in zip(ambiguous, signs)})
                if all(_close(values[t], sum(c * values[k] for k, c in parts)) for _, t, parts in related):
                    solutions.append(values)
        for k in ambiguous:
            v, info = vals[k]
            choices = {sol[k] for sol in solutions}
            if len(choices) == 1:
                fixed = choices.pop()
                vals[k] = (fixed, info)
                info["부호처리"] += " | 항등식의 유일한 부호 해석으로 확인"
                info["부호검증근거"] = "; ".join(e[0] for e in related if k == e[1] or any(k == x for x, _ in e[2]))
                info["부호검증전값"] = v
                info["부호기준미확인"] = False
            else:
                vals[k] = (None, info)
                info["상태"] = "검토필요(부호기준 미확인)"
                info["부호처리"] += " | 확인 가능한 유일 해 없음: 값 격리"
    for name, tgt, need in _available_equations(vals):
        calc = lambda: sum(c * vals[k][0] for k, c in need)
        if _close(vals[tgt][0], calc()):
            results.append((name, "일치", ""))
            continue
        # A flip must also preserve every currently satisfied equation.
        satisfied = [e for e in _available_equations(vals)
                     if _close(vals[e[1]][0], sum(c * vals[k][0] for k, c in e[2]))]
        candidates = []
        for k in dict.fromkeys([tgt] + [k for k, _ in need]):
            if k not in FLIPPABLE or vals[k][0] == 0:
                continue
            v, info = vals[k]
            vals[k] = (-v, info)
            if (_close(vals[tgt][0], calc()) and all(
                    _close(vals[t][0], sum(c * vals[x][0] for x, c in parts)) for _, t, parts in satisfied)):
                candidates.append(k)
            vals[k] = (v, info)
        if len(candidates) == 1:
            k = candidates[0]
            v, info = vals[k]
            vals[k] = (-v, info)
            info["부호처리"] = (info.get("부호처리", "") + " | 검산으로 부호 반전").strip(" |")
            info["부호검증근거"] = name
            info["부호검증전값"] = v
            results.append((name, "부호보정", k))
        elif len(candidates) > 1:
            for k in candidates:
                v, info = vals[k]
                info["추출부분합"] = v
                info["상태"] = "검토필요(부호 후보 충돌)"
                info["부호검증근거"] = name + ": " + "/".join(candidates)
                vals[k] = (None, info)
            results.append((name, "부호모호(격리)", "/".join(candidates)))
        else:
            results.append((name, "불일치(참고)" if name == "영업이익" else "불일치", ""))
    return results


# ---------------------------------------------------------------- 전체 실행
def filter_statement(d, amap=None, *, primary_document=None, fs_div=None):
    """d: API 응답 dict → (값 행 목록, 검산 행 목록)"""
    amap = amap or load_map()
    rows = [dict(r) for r in (d.get("list") or [])]
    for r in rows:
        r["_n"] = norm_name(r.get("account_nm"))
    sections = bs_sections([r for r in rows if r.get("sj_div") == "BS"])
    sections["_disjoint_debt_pairs"] = _current_bond_disjoint_proofs([r for r in rows if r.get("sj_div") == "BS"])
    primary_proof_status = None
    if primary_document is not None:
        spec = importlib.util.spec_from_file_location("primary_balance_proof_v17", Path(__file__).with_name("primary_balance_proof_v17.py"))
        proof_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(proof_module)
        verified = proof_module.verify_noncurrent_sibling_proofs(rows, primary_document, fs_div, to_num, norm_name)
        primary_proof_status = {"status": verified["status"], "reason": verified["reason"]}
        for item in verified["proofs"]:
            sections["_disjoint_debt_pairs"].setdefault(item["period_column"], []).append(item)
    fin_rows = [r for r in rows if r.get("sj_div") in ("IS", "CIS") and re.fullmatch(
        r"(순)?(이자수익|수수료수익|보험수익|보험영업수익|순이자이익|순수수료이익)", r["_n"])]
    found, used = {}, set()
    # 차입금 4종은 같은 줄을 두 번 쓰지 않도록 차례로 찾음
    for m in amap:
        if m["여러줄처리"] == "계산":
            continue
        u = used if m["key"] in BORROW_KEYS else set()
        hit, how = find_rows(rows, m, sections, u)
        if m["key"] in BORROW_KEYS:
            used |= {id(r) for r in hit}
        found[m["key"]] = (m, hit, how)

    # 어느 차입 칸에도 안 들어간 차입·사채 줄 → 묶인 줄 칸에 최종 합산 (총차입금 과소 방지)
    left = [r for r in rows if r.get("sj_div") == "BS" and id(r) not in used
            and re.search(r"차입|사채", r["_n"])
            and not re.search(r"리스|이자|공사|파생|상환|손익|미지급|충당|발행비|분담|선수|예수|보증|조정|할인|할증", r["_n"])
            and sections.get(id(r)) != "자본" and "자산" not in r["_n"]]
    # 사채 차감 계정(전환권·교환권·신주인수권 조정, 사채할인발행차금): 사채 장부금액을 줄임 → 음수로 사채 칸에
    # (v3까지는 '남은 차입줄'로 더해져 오히려 부풀었음: 00145473 2025 교환사채전환권조정 1.96억)
    left = [r for r in left if not re.search(r"(전환권|교환권|신주인수권)조정|사채할인발행차금", r["_n"])]
    contra = [r for r in rows if r.get("sj_div") == "BS" and id(r) not in used
              and re.search(r"(전환권|교환권|신주인수권)조정|사채할인발행차금", r["_n"])]
    if contra:
        m, hit, how = found["bonds"]
        found["bonds"] = (m, hit + contra, (how + "+" if how else "") + "차감계정")
        used |= {id(r) for r in contra}
    if left:
        m, hit, how = found["combined_borrowings"]
        found["combined_borrowings"] = (m, hit + left, (how + "+" if how else "") + "남은 차입줄")

    # 매칭은 기간별로 수행: IS 당기 행이 있어도 전기 공란이면 CIS 전기 값을 찾는다.
    out, checks = [], []
    rcept = rows[0].get("rcept_no") if rows else ""
    for col, lag in PERIODS:
        per = {}
        # [수정본 반영] 합계 줄과 구성 줄이 서로 다른 차입 칸에 들어가도 한꺼번에 중복 판정
        borrow_rows = [r for k in BORROW_KEYS for r in found[k][1]]
        borrow_kept = {id(r) for r in drop_subtotals(borrow_rows, col, key="total_borrowings", sections=sections)}
        borrow_review = set()
        for parent in borrow_rows:
            for child in borrow_rows:
                if (id(parent) in borrow_kept and id(child) in borrow_kept
                        and _covers(parent, child, "total_borrowings", sections, col)
                        and _could_be_part(parent, child, col)):
                    borrow_review.update((id(parent), id(child)))
        for key, (m, hit, how) in found.items():
            info = {"key": key, "표준계정명": m["표준계정명"], "우선순위": m["우선순위"], "기간차": lag,
                    "매칭방식": how, "rcept_no": rcept}
            rows_k = hit
            if m["여러줄처리"] == "first":
                period_hit, period_how = find_rows(rows, m, sections, col=col)
                if period_hit:
                    rows_k = period_hit
                    info["매칭방식"] = period_how
            if key in BORROW_KEYS:
                rows_k = [r for r in hit if id(r) in borrow_kept]
            first_conflict = False
            if m["여러줄처리"] == "first" and rows_k:
                candidate_values = {apply_sign(m["부호규칙"], r, to_num(r.get(col)), key)[0] for r in rows_k}
                candidate_values.discard(None)
                first_conflict = len(candidate_values) > 1
                if not first_conflict:
                    rows_k = sorted(rows_k, key=lambda r: int(r.get("ord") or 0))[:1]
            elif rows_k:
                rows_k = drop_subtotals(rows_k, col, m["부호규칙"], key, sections)
            nums = []
            notes = []
            missing = 0
            for r in rows_k:
                raw_value = to_num(r.get(col))
                v, note = apply_sign(m["부호규칙"], r, raw_value, key)
                if v is not None:
                    nums.append(v)
                elif raw_value is None:
                    missing += 1  # 숫자를 읽었지만 의도적으로 방향 제외한 행은 미확인이 아님
                if note:
                    notes.append(note)
            info["정규계정명"] = " / ".join(r["_n"] for r in rows_k)
            info["숫자해석"] = " / ".join(parse_num(r.get(col))[1]["status"] for r in rows_k)
            info["부호기준미확인"] = any("부호기준 미확인" in n for n in notes)
            info["원계정코드"] = " / ".join(r.get("account_id", "") for r in rows_k)
            info["부호기준출처"] = " / ".join(str(r.get("sign_basis_source") or r.get("_sign_basis_source") or "") for r in rows_k)
            info["원계정명"] = " / ".join(r.get("account_nm", "") for r in rows_k)
            info["원값"] = " / ".join(str(r.get(col)) if r.get(col) is not None else "" for r in rows_k)
            info["행수"] = len(rows_k)
            info["부호처리"] = "; ".join(sorted(set(notes)))
            info["추출부분합"] = sum(nums) if nums else None
            info["미확인행수"] = missing
            if len(rows_k) < len(hit) and m["여러줄처리"] == "sum":
                info["매칭방식"] += "+합계·구성 중복제거"
            if key in BORROW_KEYS:
                review = any(id(r) in borrow_review for r in rows_k)
            else:
                review = any(_covers(p_, c_, key, sections, col) and _could_be_part(p_, c_, col)
                             for p_ in rows_k for c_ in rows_k)
            if review:  # 합계와 구성 합이 안 맞아 둘 다 남긴 경우
                info["매칭방식"] += "+합계·구성 불일치(검토필요)"
            if not hit:
                info["상태"] = "계정없음"
                val = None
            elif not rows_k:
                info["상태"] = "합계·구성 중복제외"
                val = None
            elif not nums:
                info["상태"] = "숫자없음"
                val = None
            elif first_conflict:
                val = None
                info["상태"] = "검토필요(동순위 후보 충돌)"
                info["매칭방식"] += "+후보금액 충돌"
            elif missing or review:
                # 일부 금액만 있는 합/중첩이 불명확한 합은 확정값으로 공개하지 않는다.
                # 원문과 부분합은 보존해 사람의 재검토로 복구할 수 있게 한다.
                val = None
                info["상태"] = "검토필요(합계·구성 불일치)" if review else "부분확보(금액 미확인)"
            else:
                val = sum(nums)
                info["상태"] = "확보(합산)" if len(nums) > 1 else "확보"
            if key in BORROW_KEYS:
                if primary_proof_status is not None:
                    info["원문합계검증상태"] = primary_proof_status
                proofs = [item["proof"] for item in sections.get("_disjoint_debt_pairs", {}).get(col, [])
                          if item["pair"] & {id(r) for r in rows_k}]
                if proofs:
                    info["합계구성검증근거"] = proofs
            per[key] = (val, info)
        # 총차입금 = 단기+유동성장기+장기+사채+묶인 줄 (각 줄은 한 번만 쓰임)
        parts = [per[k][0] for k in BORROW_KEYS if per.get(k) and per[k][0] is not None]
        bm = next(m for m in amap if m["key"] == "total_borrowings")
        any_line = any(found[k][1] for k in BORROW_KEYS)
        incomplete_debt = [k for k in BORROW_KEYS if found[k][1]
                           and per[k][1]["상태"] not in ("합계·구성 중복제외", "확보", "확보(합산)")]
        borrow_partial = [per[k][1].get("추출부분합") for k in BORROW_KEYS]
        borrow_partial = [v for v in borrow_partial if v is not None]
        per["total_borrowings"] = (sum(parts) if parts and not incomplete_debt else None, {
            "key": "total_borrowings", "표준계정명": bm["표준계정명"], "우선순위": bm["우선순위"], "기간차": lag,
            "매칭방식": "계산", "rcept_no": rcept, "원계정명": "+".join(k for k in BORROW_KEYS if per[k][0] is not None),
            "원값": "", "행수": len(parts), "부호처리": "",
            "추출부분합": sum(borrow_partial) if borrow_partial else None, "미확인행수": len(incomplete_debt),
            # 줄은 있는데 금액이 전부 공란 = 전년엔 있었고 올해는 잔액이 없는 경우가 대부분 (표본 3건 확인)
            "상태": ("부분확보(차입금 미확인)" if parts and incomplete_debt else
                     "확보(계산)" if parts else
                     "검토필요(차입금 합산 불확실)" if any(per[k][1]["상태"].startswith(("검토", "부분")) for k in BORROW_KEYS) else
                     "금액 공란(0 가능성)" if any_line else "차입금 줄 없음")})
        debt_proofs = [item["proof"] for item in sections.get("_disjoint_debt_pairs", {}).get(col, [])]
        if debt_proofs:
            per["total_borrowings"][1]["합계구성검증근거"] = debt_proofs
        # 판관비가 판매비·관리비로 나뉜 회사 — IS에 값이 있으면 IS만, 없으면 CIS (둘 다 더하면 이중 계산: 수정본 반영)
        if per["sga"][0] is None:
            sub = []
            for sj in SJ_ORDER["IS"]:
                cands = [r for r in rows if r.get("sj_div") == sj and r["_n"] in
                         ("판매비", "관리비", "일반관리비", "판매비용", "관리비용")]
                if any(to_num(r.get(col)) is not None for r in cands):
                    sub = cands
                    break
            signed = [apply_sign("비용", r, to_num(r.get(col)), "sga") for r in sub]
            vs = [v for v, _ in signed if v is not None]
            if vs:
                complete = len(vs) == len(sub)
                per["sga"] = (sum(vs) if complete else None, {**per["sga"][1],
                                        "상태": "확보(합산)" if complete else "부분확보(금액 미확인)",
                                        "추출부분합": sum(vs), "미확인행수": len(sub) - len(vs), "매칭방식": "판매비+관리비",
                                        "원계정명": " / ".join(r["account_nm"] for r in sub),
                                        "원값": " / ".join(str(r.get(col)) if r.get(col) is not None else "" for r in sub), "행수": len(vs),
                                        "부호처리": "; ".join(sorted({n for _, n in signed if n}))})
        # 손익계산서에 매출 줄이 하나도 없음 (영업비용·금융수익만 있는 SPAC 등, 표본 1건 확인)
        if per["revenue"][0] is None and not any(
                r.get("sj_div") in ("IS", "CIS") and re.search(r"매출|영업수익|^수익", r["_n"]) for r in rows):
            for k in ("revenue", "gross_profit"):
                if per[k][0] is None:
                    per[k][1]["상태"] = "해당없음(매출 공시 없음)"
        # 해당없음 판정: 영업비용 방식 회사의 매출원가·매출총이익
        if per["cogs"][0] is None and per.get("operating_expense", (None,))[0] is not None:
            for k in ("cogs", "gross_profit", "sga"):  # sga 포함 (Kimi B-2: 35건이 '계정없음'으로 남던 문제)
                if per[k][0] is None:
                    per[k][1]["상태"] = "해당없음(영업비용 방식)"
        # Kimi B-6: '중단' 줄이 아예 없을 때만 해당없음. 있는데 못 잡았으면 숨기지 않고 표시
        if per["discontinued"][0] is None and per["discontinued"][1]["상태"] == "계정없음":
            disc_like = any(r.get("sj_div") in ("IS", "CIS") and "중단" in r["_n"] for r in rows)
            per["discontinued"][1]["상태"] = ("계정없음(중단 관련 줄 있음·검토)" if disc_like
                                              else "해당없음(중단영업 없음)")
        # 금융업 양식(은행·보험·증권·금융지주): 유동/비유동 구분, 매출·매출원가·재고·매출채권이 원래 없음
        fin = bool(fin_rows) and per["revenue"][0] is None
        if fin:
            for k in ("revenue", "cogs", "gross_profit", "sga", "inventories", "receivables", "payables",
                      "current_assets", "current_liab"):
                if per[k][0] is None:
                    per[k][1]["상태"] = "해당없음(금융업 양식)"
        # Trade-only and trade-plus-other disclosures are different scopes.
        # Never turn a broader aggregate into a pure trade figure or add both.
        for pure, combined in (("receivables", "trade_and_other_receivables"),
                               ("payables", "trade_and_other_payables")):
            if pure in per:
                per[pure][1]["계정범위"] = "trade_only_current"
            if combined in per:
                per[combined][1]["계정범위"] = "trade_and_other_current"
                if pure in per and per[pure][0] is None and per[combined][0] is not None:
                    per[pure][1]["상태"] = "범위불일치(복합계정만 공시·순수내역 미확인)"
                    per[pure][1]["복합계정참조"] = combined
                    per[pure][1]["복합계정값"] = per[combined][0]
        for name, res, k in check_and_fix(per):
            checks.append({"기간차": lag, "검산": name, "결과": res, "부호를뒤집은항목": k})
        for key, (val, info) in per.items():
            info["값"] = val
            out.append(info)
    return out, checks


def unmatched_candidates(d, out, amap=None):
    """못 찾은 계정 옆에 '이 이름이 혹시 그것?' 후보를 남김 → 사람이 보고 동의어에 추가
    [수정본 반영] 이미 다른 칸에 쓰인 줄·제외 대상 줄은 후보에서 뺌 / [Kimi B-8] 단독 호출해도 동작"""
    amap = amap or load_map()
    hints = {"st_borrowings": "차입|사채", "current_ltd": "유동성|차입", "lt_borrowings": "차입",
             "bonds": "사채", "revenue": "매출|수익", "cogs": "원가", "sga": "판매|관리",
             "receivables": "채권|외상", "payables": "채무|외상", "cash": "현금", "inventories": "재고",
             "capex": "취득", "dividends_paid": "배당", "net_db_liab": "급여", "lease_liab": "리스",
             "discontinued": "중단"}
    m_of = {m["key"]: m for m in amap}
    cur_out = [o for o in out if o["기간차"] == 0]
    miss = {o["key"] for o in cur_out if o["상태"].startswith("계정없음")}
    used_names = {nm.strip() for o in cur_out if o["key"] != "total_borrowings" and o.get("원계정명")
                  for nm in o["원계정명"].split(" / ") if nm.strip()}
    res = []
    for k in sorted(miss & set(hints)):
        m = m_of[k]
        for r in d.get("list") or []:
            n = r.get("_n") or norm_name(r.get("account_nm"))
            if r.get("sj_div") not in SJ_ORDER[m["표"]] or (r.get("account_nm") or "").strip() in used_names:
                continue
            if m["_exc"] and m["_exc"].search(n):
                continue
            if k in BORROW_KEYS and re.search(
                    r"리스|이자|공사|파생|상환|손익|미지급|충당|발행비|분담|선수|예수|보증|조정|할인|할증|자산", n):
                continue
            if re.search(hints[k], n):
                res.append({"key": k, "후보계정명": r.get("account_nm"), "account_id": r.get("account_id"),
                            "당기값": r.get("thstrm_amount")})
    return res
