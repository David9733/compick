"""
비재무 추출 v1 — raw/ 원본 → nonfin_map 항목 → out/ CSV + 기존 DB에 표 추가 (재무 표는 건드리지 않음)

만드는 표
  nf_company     회사 정보: corp_code·회사명·종목코드·업종코드·상장구분·결산월·본사 주소 + 사업보고서 접수번호
  nf_employee    직원: 직원 수(공시합계/부문합산)·정규직·계약직·남·여·평균근속(공시/계산)·1인 평균급여(공시/계산)
                 공시값 출처: api_합계행 → 없으면 원문_합계행(원문 'VIII-1 직원 현황' 표의 '합 계' 줄, API 직원 수와 같을 때만)
  nf_welfare     육아지원·유연근무 표 (2024 사업연도부터 정형 양식): 지표 × 당기·전기·전전기 (원문 표기 그대로 + 숫자)
  nf_doc_items   원문 항목 7개(주요 제품·주요 고객·차입금 만기·사용제한 현금·담보·육아지원·유연근무) 찾음 여부·표/문단 수·출처 목차
  nf_doc_text    원문 항목 텍스트 (앱 설명·LLM 요약용, 원문 대조 근거)

결측 원칙: 못 찾으면 비우고 이유를 남김. 0으로 채우지 않음.

사용
  python build_nonfin.py --raw raw --out out --year 2025  # v18: 추출만, DB 생성은 차단
"""
import argparse
import csv
import hashlib
import json
import math
import re
import sqlite3
from pathlib import Path
from employee_validation_v12 import validate_employee_record
from employee_recovery_v18 import apply_recovery

MAP_PATH = Path(__file__).with_name("nonfin_map_v2.csv")
CLS = {"Y": "유가증권", "K": "코스닥", "N": "코넥스", "E": "기타"}
TOTAL = re.compile(r"^(합\s*계|총\s*계|계|소\s*계|전\s*체|총\s*합\s*계)$")
COMPANY_TOTAL = re.compile(r"^(합\s*계|총\s*계|계|전\s*체|총\s*합\s*계)$")


# ---------------------------------------------------------------- 공통
def num(v):
    if v is None:
        return None
    s = str(v).strip().replace(",", "").replace(" ", "")
    if s in ("", "-", "－", "—"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        x = float(s)
    except ValueError:
        return None
    return (-x if neg else x) if math.isfinite(x) else None


def tenure(v):
    """'10.5' / '10년 6개월' / '10년6월' / '10.5년' → 연 단위"""
    if v is None:
        return None
    s = str(v).strip()
    m = re.match(r"^(\d+)\s*-\s*(\d{1,2})$", s)  # '16-07' = 16년 7개월 (삼영전자공업 2024)
    if m and int(m.group(2)) < 12:
        return int(m.group(1)) + int(m.group(2)) / 12
    n = num(s.replace("년", "").strip())
    if n is not None:
        return n
    m = re.match(r"^(\d+)\s*년\s*(?:(\d+)\s*(?:개월|월))?$", s)
    if m:
        return int(m.group(1)) + int(m.group(2) or 0) / 12
    return None


def company_total_signature(row):
    return (num(row.get("sm")),tenure(row.get("avrg_cnwk_sdytrn")),num(row.get("jan_salary_am")),num(row.get("fyer_salary_totamt")))


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def load_map(path=MAP_PATH):
    return list(csv.DictReader(open(path, encoding="utf-8-sig")))


# ---------------------------------------------------------------- 1. 회사 정보
def company_rows(raw: Path, year):
    out = []
    for p in sorted((raw / "company").glob("*.json")):
        d = load(p)
        if d.get("status") != "000":
            continue
        cc = d.get("corp_code")
        rcept, report = "", ""
        lp = raw / "list" / f"{cc}_{year}.json"
        if not lp.exists():
            continue  # 비재무 수집 대상이 아니었던 회사 (재무 수집 때 받아 둔 company.json만 있음 · 상장폐지 등)
        if True:
            cands = [it for it in load(lp).get("list") or []
                     if "사업보고서" in (it.get("report_nm") or "") and f"({year}." in (it.get("report_nm") or "")
                     and "철" not in (it.get("rm") or "")]
            if cands:
                it = max(cands, key=lambda x: x["rcept_no"])
                rcept, report = it["rcept_no"], it["report_nm"]
        out.append({"corp_code": cc, "corp_name": d.get("corp_name"), "stock_name": d.get("stock_name"),
                    "stock_code": d.get("stock_code"), "induty_code": d.get("induty_code"),
                    "corp_cls": CLS.get(d.get("corp_cls"), d.get("corp_cls")), "acc_mt": d.get("acc_mt"),
                    "adres": d.get("adres"), "사업연도": year, "rcept_no": rcept, "report_nm": report,
                    "rcept_상태": "확보" if rcept else "사업보고서 없음"})
    return out


# ---------------------------------------------------------------- 2. 원문 읽기
TAG = re.compile(r"<(TITLE|TABLE|P)\b[^>]*>(.*?)</\1>", re.S | re.I)


def clean(s):
    s = re.sub(r"<[^>]+>", " ", s)
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return re.sub(r"\s+", " ", s).strip()


def main_xml(folder: Path):
    xs = [x for x in folder.glob("*.xml") if not x.name.startswith("_")]
    exact = [x for x in xs if x.stem == folder.name]  # 본문 = 접수번호와 같은 이름 (감사보고서 첨부는 _00760 등)
    return exact[0] if exact else (max(xs, key=lambda p: p.stat().st_size) if xs else None)


class DocDecodeError(ValueError):
    """원문 숫자를 변형하지 않고 문서 단위로 검증을 보류한다."""


def read_doc(path: Path, *, return_encoding=False):
    raw = path.read_bytes()
    declaration = re.match(br"\s*<\?xml\b[^?]*\?>", raw.removeprefix(b"\xef\xbb\xbf"), re.I)
    match = re.search(br"\bencoding\s*=\s*(['\"])([^'\"]+)\1", declaration[0], re.I) if declaration else None
    label = match[2].decode("ascii", errors="replace").lower().replace("_", "-") if match else "utf-8"
    enc = {"utf-8": "utf-8-sig", "utf8": "utf-8-sig", "euc-kr": "euc-kr",
           "euckr": "euc-kr", "cp949": "cp949", "ms949": "cp949", "windows-949": "cp949"}.get(label)
    if enc is None:
        raise DocDecodeError(f"지원하지 않는 원문 인코딩: {label}")
    try:
        text = raw.decode(enc, errors="strict")
    except UnicodeDecodeError as exc:
        raise DocDecodeError(f"원문 디코딩 오류: {label}, 바이트 위치 {exc.start}") from exc
    return (text, label) if return_encoding else text


def table_rows(t):
    rows = []
    for tr in re.findall(r"<TR\b[^>]*>(.*?)</TR>", t, re.S | re.I):
        cells = [clean(c[1]) for c in re.findall(r"<(TD|TH|TU|TE)\b[^>]*>(.*?)</\1>", tr, re.S | re.I)]
        if any(cells):
            rows.append(cells)
    return rows


def blocks(xml):
    """문서 순서대로 [('TITLE', 텍스트) | ('P', 텍스트) | ('TABLE', [[셀]])]"""
    out = []
    for m in TAG.finditer(xml):
        tag, body = m.group(1).upper(), m.group(2)
        if tag == "TABLE":
            rows = table_rows(body)
            if rows:
                out.append(("TABLE", rows))
        else:
            t = clean(body)
            if t:
                out.append((tag, t))
    return out


def sections(bl):
    """TITLE 기준 구간 → [(제목, [블록..])]"""
    secs, cur = [], ("(앞부분)", [])
    for b in bl:
        if b[0] == "TITLE":
            secs.append(cur)
            cur = (b[1], [])
        else:
            cur[1].append(b)
    secs.append(cur)
    return secs


def btext(b):
    return b[1] if b[0] != "TABLE" else " ".join(" ".join(r) for r in b[1][:3])


def pick(bl, find, after=2):
    """키워드가 든 블록 + 그 뒤 after개 블록 (find가 없으면 범위 전체)"""
    if not find:
        return list(bl)
    rx, out, keep = re.compile(find), [], 0
    for b in bl:
        if rx.search(btext(b)):
            out.append(b)
            keep = after
        elif keep:
            out.append(b)
            keep -= 1
    return out


# ---------------------------------------------------------------- 3. 원문 '직원 현황' 표의 합계 줄
def doc_employee_total(secs):
    """→ dict(직원수, 평균근속, 연간급여총액, 1인평균급여, 단위배수, 근거) 또는 None
    표준 양식: 사업부문 | 성별 | 직원수(기간정함없음 전체·단시간, 기간제 전체·단시간, 합계) | 평균근속연수 | 연간급여총액 | 1인평균급여액 | 소속외근로자…"""
    candidates=[]
    for title, bl in secs:
        if not re.search(r"직원\s*등?\s*(의\s*)?현황|임원\s*및\s*직원", title):
            continue
        unit, unit_text, unit_status = None, "", "단위 미확인"
        for block_index, b in enumerate(bl):
            u = b[1] if b[0] != "TABLE" else " ".join(" ".join(r) for r in b[1][:4])
            # 문단 및 작은 단위 표 모두 확인. 기본 백만원이나 이전의 모호한 선언을 추정하지 않는다.
            if re.search(r"단위\s*[:：]", u) and (b[0] != "TABLE" or len(b[1]) <= 2):
                unit_text = u
                labels = re.findall(r"단위\s*[:：]\s*([^()（）]+)", u)
                monetary = re.findall(r"(?:백\s*만|천|억|만)?\s*원", " ".join(labels))
                normalized = {re.sub(r"\s", "", token) for token in monetary}
                known = {"원": 1, "천원": 1_000, "백만원": 1_000_000}
                unit = known.get(next(iter(normalized))) if len(normalized) == 1 else None
                unit_status = "확보" if unit is not None else ("단위 불명확" if normalized else "단위 미확인")
            if b[0] != "TABLE":
                continue
            head = re.sub(r"\s", "", " ".join(" ".join(r) for r in b[1][:4]))
            if not ("평균근속" in head and "1인평균급여" in head):
                continue
            n_cnt = 5 if "단시간" in head else 3   # 2018년 양식 이후: 직원 수 5칸 / 그 이전: 정규·계약·합계 3칸
            for r in b[1]:
                lab = re.sub(r"\s", "", r[0]) if r else ""
                if not COMPANY_TOTAL.match(lab):
                    continue
                rest = r[1:]
                if rest and re.sub(r"\s", "", rest[0]) in ("남", "여"):
                    continue  # '합계 남/여'처럼 성별로 나뉜 합계 줄은 회사 전체가 아님
                if rest and re.sub(r"\s", "", rest[0]) in ("계", "합계", "-", ""):
                    rest = rest[1:]
                vals = rest[:n_cnt + 3]
                if len(vals) < n_cnt + 3:
                    continue
                def salary(value):
                    parsed = num(value)
                    amount = parsed * unit if parsed is not None and unit is not None else None
                    return amount if amount is not None and math.isfinite(amount) else None
                adjacent_notes=[]
                for following in bl[block_index+1:]:
                    if following[0] == "TABLE":break
                    if following[0] != "P":continue
                    if re.match(r"^[가-하][.．]",following[1]) and not re.search(r"주\s*[0-9]|평균급여|급여총액",following[1]):break
                    adjacent_notes.append(following[1])
                date_match=re.search(r"기준일\s*[:：]\s*(\d{4})[년./-]\s*(\d{1,2})[월./-]\s*(\d{1,2})",unit_text)
                base_date="-".join([date_match[1],date_match[2].zfill(2),date_match[3].zfill(2)]) if date_match else ""
                candidate={"직원표_기준일_v17":base_date,
                        "급여_인접주석": "\n".join(adjacent_notes),
                        "직원표_원문행": " | ".join(r),
                        "평균근속_원문값": vals[n_cnt],
                        "급여총액_원문값": vals[n_cnt + 1], "평균급여_원문값": vals[n_cnt + 2],
                        "직원수": num(vals[n_cnt - 1]), "평균근속": tenure(vals[n_cnt]),
                        "연간급여총액": salary(vals[n_cnt + 1]), "1인평균급여": salary(vals[n_cnt + 2]),
                        "단위배수": unit, "급여단위_원문": unit_text, "급여단위_상태": unit_status,
                        "근거": f"{title} · '{r[0]}' 줄 · 단위 {unit:,}원 · 원문 {unit_text}" if unit is not None
                        else f"{title} · '{r[0]}' 줄 · {unit_status} · 원문 {unit_text or '(없음)'}"}
                candidates.append(candidate)
    if not candidates:return None
    fields=("직원수","평균근속","연간급여총액","1인평균급여","단위배수","직원표_기준일_v17")
    distinct={tuple(c.get(k) for k in fields) for c in candidates}
    result=dict(candidates[0])
    result["직원표_회사합계후보수_v17"]=len(candidates)
    result["직원표_회사합계후보원문_v17"]=json.dumps(candidates,ensure_ascii=False)
    result["직원표_회사합계검증_v17"]="unique_total" if len(candidates)==1 else "identical_multiple_totals" if len(distinct)==1 else "conflicting_multiple_totals"
    if len(distinct)>1:
        for key in ("직원수","평균근속","연간급여총액","1인평균급여"):result[key]=None
        result["원문_상태"]="원문 회사전체 합계 후보 충돌"
        result["원문_오류"]="동일 직원 표 범위에 서로 다른 회사전체 합계가 있어 첫 값을 채택하지 않음"
    return result


def employee_salary_semantics(document):
    """Interpret only employee-table adjacent notes; calculations validate, never replace.

    A payroll/year-end headcount quotient is valid only where the source explicitly
    states that denominator. Annual sums of monthly means are not monthly pay.
    """
    doc=document or {}
    notes=str(doc.get("급여_인접주석", ""))
    compact=re.sub(r"[\s\u200b\ufeff]", "",notes)
    average=r"(?:1인(?:당)?평균급여(?:액)?|1인당급여액)"
    result={"salary_semantics_basis_v17":"annual_table_average_no_conflicting_period_note",
            "salary_semantics_action_v17":"keep_disclosed_no_replacement",
            "salary_semantics_note_v17":notes,
            "salary_formula_validation_v17":"not_explicit_current_headcount_formula",
            "salary_formula_expected_v17":None,
            "salary_formula_tolerance_v17":None}
    # Restrict monthly detection to salary-specific text, not any 월 in the report.
    monthly=re.search(average+r".{0,60}매월평균급여액",compact)
    monthly_formula=re.search(r"매월평균급여액.{0,100}해당월(?:의)?급여총액.{0,50}해당월(?:의)?(?:근무|재직)?인원",compact)
    annual_monthly_sum=re.search(r"매월평균급여액.{0,140}(?:의합|합계|합산|12개월합)",compact)
    if monthly and monthly_formula and not annual_monthly_sum:
        result.update(salary_semantics_basis_v17="monthly_average_disclosed",
                      salary_semantics_action_v17="quarantine_monthly_no_annualization")
        return result
    if annual_monthly_sum:
        result["salary_semantics_basis_v17"]="annual_sum_of_monthly_average_pay"
        return result
    formula=re.search(average+r".{0,50}(?:연간급여총액|연간보수총액|보수총액).{0,160}(?:직원수|인원수|인원).{0,40}(?:나눈|나누|산정|계산)",compact)
    if formula:
        body=formula.group(0)
        if re.search(r"(?:월평균|연평균|평균직원|평균인원)",body):
            result["salary_semantics_basis_v17"]="annual_payroll_divided_average_headcount"
            return result
        current=bool(re.search(r"(?:기준일현재|기말|연말|현재재직)",body) or
                     re.search(r"직원수.{0,40}기준일현재",compact))
        if current:
            result["salary_semantics_basis_v17"]="annual_payroll_divided_explicit_current_headcount"
            count,payroll,reported,unit=(doc.get(k) for k in ["직원수","연간급여총액","1인평균급여","단위배수"])
            if all(v is not None and math.isfinite(float(v)) for v in [count,payroll,reported,unit]) and count>0 and unit>0:
                expected=payroll/count
                # Allow a full displayed monetary unit for truncation/rounding of
                # the total and average. This is not a percentage tolerance.
                tolerance=unit*(1+1/count)
                result["salary_formula_expected_v17"]=expected
                result["salary_formula_tolerance_v17"]=tolerance
                conflict=abs(reported-expected)>tolerance
                result["salary_formula_validation_v17"]="conflict" if conflict else "within_display_unit_rounding"
                if conflict:result["salary_semantics_action_v17"]="quarantine_explicit_formula_conflict_no_replacement"
            else:result["salary_formula_validation_v17"]="unavailable_formula_inputs_or_unit"
    return result


def apply_employee_salary_semantics(record,document):
    """Attach evidence before CSV/DB write; preserve original reported amounts."""
    row=dict(record);doc=document or {}
    for source,target in [("평균근속_원문값","tenure_doc_raw_value_v17"),
                          ("평균급여_원문값","salary_doc_raw_value_v17"),
                          ("급여총액_원문값","payroll_doc_raw_value_v17"),
                          ("연간급여총액","salary_doc_annual_payroll_krw_v17"),
                          ("직원수","salary_doc_headcount_v17"),
                          ("1인평균급여","salary_doc_average_krw_v17"),
                          ("단위배수","salary_doc_unit_multiplier_v17"),
                          ("급여_인접주석","salary_doc_footnotes_v17"),
                          ("직원표_회사합계검증_v17","employee_doc_company_total_validation_v17"),
                          ("직원표_회사합계후보원문_v17","employee_doc_company_total_candidates_v17"),
                          ("직원표_기준일_v17","salary_doc_base_date_v17"),
                          ("원문_법인코드_v17","salary_doc_corp_code_v17"),
                          ("rcept_no","salary_doc_receipt_v17"),
                          ("원문_sha256","salary_doc_sha256_v17")]:
        if source in doc:row[target]=doc[source]
    row["salary_doc_unit_text_v17"]=doc.get("급여단위_원문","")
    row["salary_doc_sha256_v17"]=doc.get("원문_sha256","")
    semantics=employee_salary_semantics(doc)
    row.update(semantics)
    original=row.get("salary_disclosed")
    row.setdefault("salary_disclosed_original_basis_v17",original)
    row.setdefault("salary_disclosed_original_basis_v16",original)
    receipt_ok=not row.get("api_rcept_no_v15") or not doc.get("rcept_no") or row["api_rcept_no_v15"]==doc["rcept_no"]
    row["salary_basis_v16"]=semantics["salary_semantics_basis_v17"]
    row["salary_annual_admissible_v16"]=original is not None
    row["salary_basis_evidence_v16"]=json.dumps({"footnotes":semantics["salary_semantics_note_v17"],
          "formula_validation":semantics["salary_formula_validation_v17"],
          "document_receipt":doc.get("rcept_no", ""),"document_sha256":doc.get("원문_sha256", "")},ensure_ascii=False)
    if not doc or "1인평균급여" not in doc:
        row["salary_basis_v16"]="period_unverified_without_matching_primary"
        row["salary_semantics_basis_v17"]="period_unverified_without_matching_primary"
        row["salary_annual_admissible_v16"]=False
        if original is not None:
            row["salary_disclosed"]=None
            row["salary_상태"]="기간근거 미확인(직원 원문 미수집 또는 평균급여 표 미확인)"
            row["salary_semantics_action_v17"]="quarantine_period_basis_without_primary_no_replacement"
    if not receipt_ok or str(row.get("employee_provenance_validation_v15","")).startswith("quarantined_"):
        row["salary_annual_admissible_v16"]=False
    elif semantics["salary_semantics_action_v17"].startswith("quarantine_"):
        row["salary_disclosed"]=None
        row["salary_annual_admissible_v16"]=False
        row["salary_상태"]="격리(월평균 급여: 연평균 급여 비교 제외)" if semantics["salary_semantics_basis_v17"]=="monthly_average_disclosed" else "격리(원문 평균급여와 명시된 계산식 불일치)"
    row["salary_annual_admissible_v17"]=row["salary_annual_admissible_v16"]
    return row


# ---------------------------------------------------------------- 4. 직원 (API + 원문 합계 줄)
def employee_provenance(path, payload, rows, cc, year, document):
    """Validate supplied source metadata; metadata-free legacy fixtures stay labelled unverified."""
    issues = []
    if not isinstance(payload, dict) or payload.get("status") != "000":
        issues.append("API 응답 상태 미확인")
    if any(not isinstance(r, dict) for r in rows):
        return ["직원 행 형식 오류"], ""
    expected = {"corp_code": cc, "stlm_dt": f"{year}-12-31", "bsns_year": str(year), "reprt_code": "11011"}
    for field, value in expected.items():
        if any(field in r for r in rows) and any(str(r.get(field, "")) != value for r in rows):
            issues.append(f"API {field} 불일치 또는 일부 누락")
    receipts = {str(r.get("rcept_no", "")) for r in rows}
    receipt = next(iter(receipts)) if len(receipts) == 1 else ""
    genuine = any(any(k in r for k in ("corp_code", "stlm_dt", "rcept_no")) for r in rows)
    if genuine and any(any(r.get(k) in (None, "") for k in ("corp_code", "stlm_dt", "rcept_no")) for r in rows):
        issues.append("직원 API 필수 출처 메타데이터 일부 누락")
    if genuine and (len(receipts) != 1 or not re.fullmatch(r"[0-9]{14}", receipt)):
        issues.append("API 접수번호 혼합 또는 누락")
    keys = [(r.get("fo_bbm"), r.get("sexdstn")) for r in rows]
    if genuine and len(keys) != len(set(keys)):
        repeated={key for key in keys if keys.count(key)>1}
        for key in repeated:
            matches=[r for r in rows if (r.get("fo_bbm"),r.get("sexdstn"))==key]
            total=bool(COMPANY_TOTAL.match((str(key[0] or "")).strip())) and str(key[1] or "").strip() in ("","계","합계")
            if not total or len({company_total_signature(r) for r in matches})>1:
                issues.append("API 부문/성별 행 중복");break
    sidecar = path.with_suffix(".request.json")
    if sidecar.exists():
        try:
            proof = load(sidecar); request = proof["request"]; params = request["params"]
            if request.get("endpoint") != "empSttus.json" or any(str(params.get(k, "")) != v for k,v in {"corp_code":cc,"bsns_year":str(year),"reprt_code":"11011"}.items()):
                issues.append("API 요청 명세 불일치")
            if proof.get("sha256") != hashlib.sha256(path.read_bytes()).hexdigest():
                issues.append("API 원본 SHA256 불일치")
        except (ValueError, KeyError, TypeError):
            issues.append("API 요청 증빙 형식 오류")
    if document:
        if document.get("직원표_회사합계검증_v17")=="conflicting_multiple_totals":
            issues.append("원문 회사전체 합계 후보 충돌")
        dr = str(document.get("rcept_no", ""))
        if dr and receipt and dr != receipt:
            issues.append("직원 API와 원문 접수번호 불일치")
        if dr and genuine and not receipt:
            issues.append("원문 대조용 API 접수번호 없음")
        if document.get("직원표_기준일_v17") and document["직원표_기준일_v17"] != f"{year}-12-31":
            issues.append("직원표 원문 기준일 불일치")
        if document.get("원문_법인코드_v17") and document["원문_법인코드_v17"] != cc:
            issues.append("원문 본문 법인코드 불일치")
        if document.get("corp_code") and document["corp_code"] != cc:
            issues.append("원문 회사 불일치")
        if document.get("사업연도") is not None and str(document["사업연도"]) != str(year):
            issues.append("원문 사업연도 불일치")
    return issues, receipt if re.fullmatch(r"[0-9]{14}", receipt) else ""

def employee_rows(raw: Path, year, docs_by_corp):
    out = []
    for p in sorted((raw / "emp").glob(f"*_{year}.json")):
        cc = p.stem.split("_")[0]
        d = load(p)
        rec = {"corp_code": cc, "사업연도": year, "api_status": d.get("status")}
        rows = d.get("list") or []
        if not isinstance(rows, list): rows = []
        malformed_rows = any(not isinstance(r, dict) for r in rows)
        issues, api_receipt = employee_provenance(p, d, rows, cc, year, docs_by_corp.get(cc))
        if malformed_rows: rows = []
        rec["api_rcept_no_v15"] = api_receipt
        rec["employee_raw_sha256_v15"] = hashlib.sha256(p.read_bytes()).hexdigest()
        rec["employee_provenance_validation_v15"] = "quarantined_source_mismatch" if issues else ("metadata_checked" if api_receipt else "legacy_metadata_unverified")
        rec["employee_provenance_issues_v15"] = "; ".join(issues)
        if rows:
            # '전체·남' / '전체·여'는 성별 내역(부문 이름이 '전체'일 뿐) → 합계로 보지 않음
            is_tot = lambda r: bool(TOTAL.match((r.get("sexdstn") or "").strip())) or (
                bool(TOTAL.match((r.get("fo_bbm") or "").strip())) and (r.get("sexdstn") or "").strip() in ("", "계", "합계"))
            det = [r for r in rows if not is_tot(r)]
            total_candidates=[r for r in rows if COMPANY_TOTAL.match((r.get("fo_bbm") or "").strip())
                       and (r.get("sexdstn") or "").strip() in ("", "계", "합계")]
            ct=total_candidates[0] if total_candidates else None
            signatures={company_total_signature(r) for r in total_candidates}
            rec["api_company_total_candidate_count_v17"]=len(total_candidates)
            rec["api_company_total_validation_v17"]="no_disclosed_total" if not total_candidates else "unique_total" if len(total_candidates)==1 else "identical_multiple_totals" if len(signatures)==1 else "conflicting_multiple_totals"
            if len(signatures)>1:
                issues.append("API 회사전체 합계 후보 충돌")
                rec["employee_provenance_validation_v15"]="quarantined_source_mismatch"
                rec["employee_provenance_issues_v15"]="; ".join(issues)
            rec["api_company_total_candidates_v17"]=json.dumps(total_candidates,ensure_ascii=False)
            rec["emp_total_row"] = "있음" if ct else "없음"
            sm = [num(r.get("sm")) for r in det]
            sm_ok = [x for x in sm if x is not None]
            rec["emp_total"] = num(ct.get("sm")) if ct else (sum(sm_ok) if sm_ok and len(sm_ok) == len(sm) else None)
            if rec.get("api_company_total_validation_v17")=="conflicting_multiple_totals":
                rec["emp_total_conflicting_original_v17"]=rec["emp_total"]
                rec["emp_total"]=None
            rec["emp_total_부분합"] = sum(sm_ok) if sm_ok else None
            rec["emp_total_상태"] = "확보" if rec["emp_total"] is not None else "확인 안 됨"
            rec["emp_total_근거"] = "공시합계" if ct else ("부문합산" if rec["emp_total"] is not None else "부문 일부 미확인")
            for key, field in (("emp_regular", "rgllbr_co"), ("emp_contract", "cnttk_co")):
                values = [num(r.get(field)) for r in det]
                v = [x for x in values if x is not None]
                rec[key] = sum(v) if v and len(v) == len(values) else None
            for key, g in (("emp_male", "남"), ("emp_female", "여")):
                values = [num(r.get("sm")) for r in det if (r.get("sexdstn") or "").strip() == g]
                v = [x for x in values if x is not None]
                rec[key] = sum(v) if v and len(v) == len(values) else None
            rec["tenure_disclosed"] = tenure(ct.get("avrg_cnwk_sdytrn")) if ct else None
            rec["salary_disclosed"] = num(ct.get("jan_salary_am")) if ct else None
            rec["disclosed_출처"] = "api_합계행" if ct else ""
        # 원문 합계 줄: API에 회사 합계 행이 없을 때 공시값 채움 (직원 수가 API와 같을 때만)
        dt = docs_by_corp.get(cc)
        if dt:
            rec["원문_rcept_no_v15"] = dt.get("rcept_no", "")
            rec["원문_sha256_v15"] = dt.get("원문_sha256", "")
            rec["원문_상태"] = dt.get("원문_상태", "확보")
            rec["원문_오류"] = dt.get("원문_오류", "")
            rec["원문_인코딩"] = dt.get("원문_인코딩", "")
        if dt and "직원수" in dt:
            rec["원문_직원수"], rec["원문_평균근속"], rec["원문_1인평균급여"] = dt["직원수"], dt["평균근속"], dt["1인평균급여"]
            rec["원문_근거"] = dt["근거"]
            rec["원문_급여단위"] = dt.get("급여단위_원문", "")
            rec["원문_급여단위_배수"] = dt.get("단위배수")
            rec["원문_급여단위_상태"] = dt.get("급여단위_상태", "")
            same = rec.get("emp_total") is not None and dt["직원수"] is not None and abs(rec["emp_total"] - dt["직원수"]) < 0.5
            rec["원문_직원수_일치"] = "Y" if same else "N"
            # An explicitly reported company total is independent evidence even
            # when an API detail row is blank. Do not turn that blank into zero.
            # A conflicting complete API total remains quarantined for review.
            observed_partial=rec.get("emp_total_부분합")
            direct_doc_total=(rec.get("emp_total") is None and observed_partial is not None
                and dt["직원수"] is not None and dt["직원수"]>=observed_partial
                and api_receipt and api_receipt==dt.get("rcept_no") and not issues)
            rec["원문_집계대조_v17"]="exact_complete_API_total" if same else "direct_document_total_API_detail_incomplete" if direct_doc_total else "complete_API_document_total_conflict" if rec.get("emp_total") is not None else "insufficient_independent_total_evidence"
            if not rec.get("disclosed_출처") and (same or direct_doc_total):
                rec["tenure_disclosed"], rec["salary_disclosed"] = dt["평균근속"], dt["1인평균급여"]
                rec["disclosed_출처"] = "원문_합계행" if same else "원문_합계행(동일접수 원문직접확인; API내역 일부 공란)"
        # 받은 값 그대로만 씀 — 부문별 값을 가중평균한 계산값은 만들지 않음 (이시욱 10/23 의견, 대응표 v3)
        for k, dk in (("tenure", "원문_평균근속"), ("salary", "원문_1인평균급여")):
            if rec.get(f"{k}_disclosed") is not None:
                rec[f"{k}_상태"] = "확보"
            elif dt and dt.get("원문_오류"):
                rec[f"{k}_상태"] = dt["원문_상태"]
            elif k == "salary" and dt and rec.get("원문_직원수_일치") == "Y" and dt.get("급여단위_상태") in ("단위 미확인", "단위 불명확"):
                rec[f"{k}_상태"] = dt["급여단위_상태"]
            elif dt and rec.get("원문_직원수_일치") == "Y" and dt.get(dk.replace("원문_", "")) is None:
                raw_key="평균근속_원문값" if k=="tenure" else "평균급여_원문값"
                literal=dt.get(raw_key)
                rec[f"{k}_상태"] = "회사가 합계를 공시 안 함" if raw_key in dt and str(literal).strip() in ("","-","－","—") else "원문 숫자 해석 미확인"
            else:
                rec[f"{k}_상태"] = "확인 안 됨"
        checked = validate_employee_record(rec, det if rows else [], year)
        if issues:
            for metric in ("salary", "tenure"):
                checked[f"{metric}_disclosed_original_v15"] = checked.get(f"{metric}_disclosed")
                checked[f"{metric}_disclosed"] = None
                checked[f"{metric}_상태"] = "출처 검증 실패: " + "; ".join(issues)
            checked["tenure_validation_v12"] = "quarantined_source_provenance_v15"
            checked["disclosed_출처"] = "출처 불일치 격리(원값 별도 보존)"
        checked = apply_employee_salary_semantics(checked, dt)
        checked = apply_recovery(checked)
        out.append(checked)
    return out


# ---------------------------------------------------------------- 5. 육아지원·유연근무 표 (정형)
WELFARE = {"childcare": r"육아\s*(휴직|지원|기)|배우자\s*출산", "flexwork": r"유연\s*근무|시차\s*출퇴근|선택\s*근무|재택|원격\s*근무"}


def welfare_rows(secs, cc, year):
    out = []
    for title, bl in secs:
        if not re.search(r"직원\s*등?\s*(의\s*)?현황|임원\s*및\s*직원", title):
            continue
        for b in bl:
            if b[0] != "TABLE" or len(b[1]) < 2:  # 머리 + 1줄짜리 표도 있음 (유연근무 활용 여부만 적은 회사)
                continue
            head = b[1][0]
            if not (head and re.sub(r"\s", "", head[0]) == "구분" and any("당기" in c for c in head)):
                continue
            labels = " ".join(r[0] for r in b[1][1:])
            kind = next((k for k, rx in WELFARE.items() if re.search(rx, labels)), None)
            if not kind:
                continue
            base = ""
            for r in b[1][1:]:
                if len(r) < 2:
                    continue
                c0, c1 = re.sub(r"\s", "", r[0]), re.sub(r"\s", "", r[1])
                if c1 in GENDER:          # '육아휴직사용자수 | 남 | …' (성별이 따로 한 칸) — 그린케미칼 2025
                    base, label, vals = r[0], f"{r[0]}({c1})", r[2:]
                elif c0 in GENDER and base:  # 위 줄과 묶인(행 병합) '여 | …', '전체 | …'
                    label, vals = f"{base}({c0})", r[1:]
                else:
                    base, label, vals = "", r[0], r[1:]
                vals = (vals + ["", "", ""])[:3]
                is_flag = "여부" in re.sub(r"\s", "", label)
                yn = (lambda v: "Y" if re.sub(r"\s", "", v) in YES else ("N" if re.sub(r"\s", "", v) in NO else "")) if is_flag else None
                out.append({"corp_code": cc, "사업연도": year, "구분": kind, "지표": label,
                            "지표키": re.sub(r"[\s·ㆍ]", "", label),  # 회사마다 띄어쓰기가 달라서 비교용
                            "당기": vals[0], "전기": vals[1], "전전기": vals[2],
                            "당기_숫자": None if is_flag else num(vals[0].replace("%", "")),
                            "당기_여부": yn(vals[0]) if is_flag else "",
                            "유형": "여부" if is_flag else ("비율(%)" if "%" in "".join(vals) else "인원")})
    return out


GENDER = {"남", "여", "전체", "계", "합계"}
YES, NO = {"○", "O", "여", "Y", "예", "유", "시행"}, {"X", "×", "부", "N", "아니오", "무", "미시행", "-"}


# ---------------------------------------------------------------- 6. 원문 항목 (대응표의 document.xml 행)
def doc_items(secs, nm, rule, cc, year, rcept):
    scope = rule["범위_패턴"]
    find = rule["키워드_패턴"] or None
    exc = rule["제외_패턴"]
    if scope in ("", "(문서 전체)"):
        sel = secs
    else:
        sel = [s for s in secs if re.search(scope, s[0])]
    if exc and exc.endswith("주석"):  # '연결 주석' 제외 = 범위 패턴이 이미 연결 제외
        pass
    got = []
    for title, bl in sel:
        for b in pick(bl, find):
            got.append((title, b))
    n_tab = sum(1 for _, b in got if b[0] == "TABLE")
    lines, ti = [], 0
    for title, b in got:
        if b[0] == "TABLE":
            ti += 1
            lines.append(f"[표 {ti}] ({title})")
            lines += [" | ".join(r) for r in b[1]]
        else:
            lines.append(b[1])
    text = "\n".join(lines)
    item = {"corp_code": cc, "사업연도": year, "rcept_no": rcept, "key": nm, "항목명": rule["항목명"],
            "찾음": "Y" if got else "N", "표개수": n_tab, "문단개수": len(got) - n_tab, "글자수": len(text),
            "출처목차": " / ".join(sorted({t for t, _ in got}))[:300],
            "상태": "확보" if got else ("범위 목차 없음" if not sel else "키워드 없음")}
    return item, text


# ---------------------------------------------------------------- 실행
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="raw")
    ap.add_argument("--out", default="out")
    ap.add_argument("--year", type=int, default=2025)
    ap.add_argument("--db", default=None, help="v18에서 사용 금지: DB 생성·수정은 현재 차단")
    a = ap.parse_args()
    if a.db:
        ap.error('DB_CREATION_BLOCKED: employee extraction cannot bypass the v18 readiness harness')
    raw, out = Path(a.raw), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    nfmap = load_map()
    doc_rules = [m for m in nfmap if m["API"] == "document.xml"]

    comp = company_rows(raw, a.year)
    # Employee evidence must use the employee API's exact receipt, which can
    # precede a later corrected financial filing in the list endpoint.
    receipt_by_corp={c["corp_code"]:c["rcept_no"] for c in comp if c["rcept_no"]}
    for api_file in sorted((raw/"emp").glob(f"*_{a.year}.json")):
        api=load(api_file);api_rows=api.get("list") or []
        if api.get("status")!="000" or not isinstance(api_rows,list):continue
        receipts={str(r.get("rcept_no", "")) for r in api_rows if isinstance(r,dict)}
        if len(receipts)==1 and re.fullmatch(r"[0-9]{14}",next(iter(receipts))):
            receipt_by_corp[api_file.stem.split("_")[0]]=next(iter(receipts))
    by_rcept={receipt:cc for cc,receipt in receipt_by_corp.items()}
    items, texts, welfare, totals = [], [], [], {}
    for rcept, cc in sorted(by_rcept.items()):
        folder = raw / "document" / rcept
        x = main_xml(folder) if folder.exists() else None
        if x is None:
            for m in doc_rules:
                items.append({"corp_code": cc, "사업연도": a.year, "rcept_no": rcept, "key": m["key"],
                              "항목명": m["항목명"], "찾음": "", "상태": "원문 미수집"})
            continue
        try:
            xml, encoding = read_doc(x, return_encoding=True)
        except (DocDecodeError, OSError) as exc:
            status = "원문 디코딩 오류" if isinstance(exc, DocDecodeError) else "원문 읽기 오류"
            totals[cc] = {"원문_상태": status, "원문_오류": str(exc), "rcept_no": rcept, "corp_code":cc, "사업연도":a.year}
            for m in doc_rules:
                items.append({"corp_code": cc, "사업연도": a.year, "rcept_no": rcept, "key": m["key"],
                              "항목명": m["항목명"], "찾음": "", "상태": status, "오류": str(exc)})
            continue
        secs = sections(blocks(xml))
        t = doc_employee_total(secs)
        if t:
            t["원문_인코딩"] = encoding
            identity=re.search(r'<COMPANY-NAME\b[^>]*AREGCIK=["\']([0-9]{8})["\']',xml,re.I)
            t["원문_법인코드_v17"]=identity.group(1) if identity else ""
            t.update(rcept_no=rcept, corp_code=cc)
            t["사업연도"] = a.year
            t["원문_sha256"] = hashlib.sha256(x.read_bytes()).hexdigest()
            totals[cc] = t
        welfare += welfare_rows(secs, cc, a.year)
        for m in doc_rules:
            it, text = doc_items(secs, m["key"], m, cc, a.year, rcept)
            items.append(it)
            if text:
                texts.append({"corp_code": cc, "사업연도": a.year, "key": m["key"], "텍스트": text})
    emp = employee_rows(raw, a.year, totals)

    empty_schemas = {
        'nf_company': ['corp_code','corp_name','stock_name','stock_code','induty_code','corp_cls','acc_mt','adres','사업연도','rcept_no','report_nm','rcept_상태'],
        'nf_employee': ['corp_code','사업연도','api_status','emp_total','emp_regular','emp_contract','tenure_disclosed','salary_disclosed','salary_상태','tenure_상태'],
        'nf_welfare': ['corp_code','사업연도','구분','지표','지표키','당기','전기','전전기','당기_숫자','당기_여부','유형'],
        'nf_doc_items': ['corp_code','사업연도','rcept_no','key','항목명','찾음','표개수','문단개수','글자수','출처목차','상태'],
        'nf_doc_text': ['corp_code','사업연도','key','텍스트'],
    }
    def write(name, rows, cols=None):
        cols = cols or (list(dict.fromkeys(k for r in rows for k in r)) if rows else empty_schemas[name])
        with open(out / f"{name}.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        return cols

    tables = {"nf_company": comp, "nf_employee": emp, "nf_welfare": welfare, "nf_doc_items": items,
              "nf_doc_text": texts}
    for n, rows in tables.items():
        write(n, rows)
    print(f"회사 {len(comp)} · 직원 {len(emp)} · 육아/유연 {len(welfare)}줄 · 원문 항목 {len(items)} · 텍스트 {len(texts)}")

    if a.db:
        TEXT = {"corp_code", "rcept_no", "stock_code", "induty_code", "acc_mt", "텍스트", "당기", "전기", "전전기"}
        from storage_v16 import write_csv_tables
        write_csv_tables(a.db, {n: out/(n+'.csv') for n in tables}, text_columns=TEXT)
        print("DB에 nf_ 표 추가:", a.db)


if __name__ == "__main__":
    main()
