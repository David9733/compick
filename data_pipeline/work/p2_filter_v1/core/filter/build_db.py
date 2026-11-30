"""
raw/fs/*.json → 필터 적용 → out/ CSV + DuckDB(또는 SQLite)

사용:
  python build_db.py --raw raw/fs --out out  # v18: 추출만, DB 생성은 차단
  DB 생성은 run_filter.py의 현재 코드 테스트·원문 무결성·완전성 검사를 모두 통과하기 전에는 금지

만드는 표
  fs_long          회사×보고서연도×값연도×연결/별도×표준계정 — 값, 상태, 원계정명, 원값, 부호처리
  fs_wide          회사×값연도×연결/별도 한 줄, 표준계정이 열 (--value-source로 최신/최초 선택)
  fs_wide_pref     앱 기본: 회사×값연도 한 줄 — 연결 우선, 없으면 별도 (--prefer로 변경), fs_div_used 표시
  fs_checks        검산 결과 (재무상태표 균형, 매출총이익, 영업이익, 순이익)
  fs_coverage      표준계정별 확보율과 결측 이유 분포
  fs_unmatched     못 찾은 계정의 후보 이름 → 동의어 추가용
  fs_report_status 회사×연도×연결/별도 보고서 응답 상태 (013 = DART에 데이터 없음)
"""
import argparse
import csv
import re
import json
import hashlib
import sqlite3
from decimal import Decimal, InvalidOperation
from collections import Counter, defaultdict
from pathlib import Path

from account_filter import filter_statement, load_map, unmatched_candidates
from recover_debt_v18 import recover as recover_debt

TEXT_COLS = {"corp_code", "rcept_no", "fs_div", "fs_div_used", "status", "원값", "원계정명", "account_id", "정규계정명", "숫자해석", "원계정코드", "부호기준출처", "부호검증근거", "합계구성검증근거", "계정범위", "원문합계검증상태", "복합계정참조"}
LONG_COLS = ["corp_code", "보고서연도", "값연도", "fs_div", "key", "표준계정명", "우선순위", "값", "상태",
             "매칭방식", "원계정명", "원값", "행수", "부호처리", "rcept_no", "추출부분합", "미확인행수",
             "정규계정명", "숫자해석", "부호기준미확인", "원계정코드", "부호기준출처", "부호검증근거", "부호검증전값", "합계구성검증근거", "계정범위", "원문합계검증상태", "복합계정참조", "복합계정값", "원문상태_v18", "원문계산검증근거_v18", "값종류_v18"]


def write_csv(path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows([{k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v for k, v in row.items()} for row in rows])


def validate_report_metadata(rows, cc, year, fsd, name, strict=False):
    if strict:
        if not rows:
            raise ValueError(f"보고서 메타데이터 불일치: {name}: 정상 응답에 재무 행이 없습니다")
        formats = {"corp_code": r"[0-9]{8}", "bsns_year": r"[0-9]{4}",
                   "reprt_code": r"11011", "currency": r"KRW", "rcept_no": r"[0-9]{14}"}
        for row in rows:
            for field, pattern in formats.items():
                if not re.fullmatch(pattern, str(row.get(field, ""))):
                    raise ValueError(f"보고서 메타데이터 불일치: {name}: 필수 {field} 누락 또는 형식 오류")
    receipts = {str(item.get("rcept_no")).strip() for item in rows if item.get("rcept_no") not in (None, "")}
    if len(receipts) > 1:
        raise ValueError(f"보고서 메타데이터 불일치: {name}: 접수번호가 여러 개입니다")
    if receipts and any(item.get("rcept_no") in (None, "") for item in rows):
        raise ValueError(f"보고서 메타데이터 불일치: {name}: 일부 행의 접수번호가 없습니다")
    expected = {"corp_code": cc, "bsns_year": str(year), "reprt_code": "11011", "fs_div": fsd, "currency": "KRW"}
    for item in rows:
        for field, target in expected.items():
            if item.get(field) not in (None, "", target):
                raise ValueError(f"보고서 메타데이터 불일치: {name}: {field}={item[field]!r}, 기대={target!r}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", nargs="+", default=["raw/fs"], help="여러 폴더 가능 (조원들이 나눠 받은 raw/fs를 그대로)")
    ap.add_argument("--out", default="out")
    ap.add_argument("--db", default=None)
    ap.add_argument("--quarantine-invalid-reports", action="store_true",
                    help="메타데이터가 부적격한 보고서는 fs_report_status에 사유를 남기고 계산에서 제외(기본은 오류 종료)")
    ap.add_argument("--value-source", choices=["latest", "first"], default="latest",
                    help="같은 연도 값이 여러 보고서에 있을 때 최신 보고서(latest) / 최초 공시(first)")
    ap.add_argument("--prefer", choices=["CFS", "OFS"], default="CFS",
                    help="fs_wide_pref 표에서 우선 쓸 재무제표 (없으면 다른 쪽)")
    ap.add_argument("--borrow-zero", action="store_true",
                    help="사용 금지: 미확인 차입금의 0 대체는 지원하지 않음")
    ap.add_argument("--strict-prefer", action="store_true", help="요청한 기준이 없으면 다른 연결/별도 기준으로 fallback하지 않음")
    ap.add_argument("--strict-source-metadata", action="store_true", help="정상 응답의 회사·사업연도·보고서·통화·접수번호 필수 검증")
    a = ap.parse_args()
    if a.db:
        ap.error('DB_CREATION_BLOCKED: raw extraction cannot bypass the v18 source/completeness harness')
    if a.borrow_zero:
        ap.error("--borrow-zero is disabled: missing or blank borrowing values must not be imputed as zero")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    amap = load_map()

    long_rows, checks, unmatched, status = [], [], [], []
    files = {}
    for folder in a.raw:  # 같은 파일 이름(같은 회사·연도·연결/별도)은 하나만
        for p in Path(folder).glob("*.json"):
            if p.name.endswith(".request.json"):
                continue  # v15 immutable HTTP request provenance, not a financial response
            sidecar = p.with_suffix(".request.json")
            if sidecar.exists():
                proof = json.loads(sidecar.read_text(encoding="utf-8"))
                req = proof.get("request", {})
                params = req.get("params", {})
                expected_name = f"{params.get('corp_code')}_{params.get('bsns_year')}_{params.get('fs_div')}.json"
                if (proof.get("sha256") != hashlib.sha256(p.read_bytes()).hexdigest()
                        or req.get("endpoint") != "fnlttSinglAcntAll.json"
                        or params.get("reprt_code") != "11011" or p.name != expected_name):
                    raise ValueError(f"수집 요청 출처 불일치: {p.name}")
            if p.name in files and p.read_bytes() != files[p.name].read_bytes():
                raise ValueError(f"같은 보고서 파일의 내용이 다릅니다: {files[p.name]} / {p}")
            files.setdefault(p.name, p)
    for p in sorted(files.values(), key=lambda p: p.name):
        cc, year, fsd = p.stem.split("_")[:3]
        year = int(year)
        if fsd not in ("OFS", "CFS"):
            raise ValueError(f"재무제표 구분 오류: {p.name}")
        d = json.loads(p.read_text(encoding="utf-8"))
        # 파일명과 실제 응답이 어긋나면 다른 회사·연도 값을 잘못 붙이지 않는다.
        try:
            validate_report_metadata(d.get("list") or [], cc, year, fsd, p.name, strict=a.strict_source_metadata and d.get("status")=="000")
        except ValueError as err:
            if not a.quarantine_invalid_reports:
                raise
            status.append({"corp_code": cc, "보고서연도": year, "fs_div": fsd,
                           "status": "metadata_rejected", "message": str(err)})
            continue
        status.append({"corp_code": cc, "보고서연도": year, "fs_div": fsd, "status": d.get("status"),
                       "message": d.get("message")})
        if d.get("status") != "000":
            continue
        receipt = str((d.get("list") or [{}])[0].get("rcept_no", ""))
        source_root = p.parent.parent
        primary = source_root/"document"/receipt/(receipt+".xml")
        if not primary.is_file():
            primary = Path(__file__).resolve().parent.parent/"evidence/v16/primary"/(receipt+".xml")
        vals, chk = filter_statement(d, amap, primary_document=primary if primary.is_file() else None, fs_div=fsd)
        vals, chk = recover_debt(d, vals, chk, primary if primary.is_file() else None, fsd, amap)
        for v in vals:
            v.update(corp_code=cc, 보고서연도=year, 값연도=year - v["기간차"], fs_div=fsd)
            long_rows.append(v)
        for c in chk:
            c.update(corp_code=cc, 보고서연도=year, 값연도=year - c["기간차"], fs_div=fsd)
            checks.append(c)
        for u in unmatched_candidates(d, vals, amap):
            u.update(corp_code=cc, 보고서연도=year, fs_div=fsd)
            unmatched.append(u)

    # 앱용 wide: 같은 (회사, 값연도, fs_div) 값이 여러 보고서에 있으면
    #   --value-source latest(기본): 가장 최근 보고서 값 (재작성 반영)
    #   --value-source first       : 그 연도 보고서에 처음 공시된 값 (공유 시트 방식)
    wide = {}
    order = sorted(long_rows, key=lambda r: r["보고서연도"], reverse=(a.value_source == "first"))
    for r in order:
        k = (r["corp_code"], r["값연도"], r["fs_div"])
        row = wide.setdefault(k, {"corp_code": k[0], "값연도": k[1], "fs_div": k[2]})
        if r["값"] is not None:
            row[r["key"]] = r["값"]
            row[r["key"] + "_출처보고서"] = r["보고서연도"]
            row[r["key"] + "_출처접수번호"] = r["rcept_no"]
            row[r["key"] + "_상태"] = r["상태"]
        else:
            row.setdefault(r["key"], None)
            if row[r["key"]] is None:
                row[r["key"] + "_상태"] = r["상태"]
                # 값이 없어도 선택한 결측 상태의 보고서와 접수번호는 남긴다.
                row[r["key"] + "_출처보고서"] = r["보고서연도"]
                row[r["key"] + "_출처접수번호"] = r["rcept_no"]
    keys = [m["key"] for m in amap]
    src_cols = [k + "_출처보고서" for k in keys]  # 값이 몇 년 보고서에서 왔는지 (최신/최초 확인용)
    provenance_cols = [c for k in keys for c in (k + "_출처접수번호", k + "_상태")]
    wide_cols = ["corp_code", "값연도", "fs_div"] + keys + src_cols + provenance_cols

    # 앱 기본 표: 회사×값연도 한 줄, --prefer(기본 CFS) 우선·없으면 다른 쪽 (코덱스 노트북의 자동 재시도 방식)
    other = "OFS" if a.prefer == "CFS" else "CFS"
    pref = {}
    for (cc, y, fsd), row in wide.items():
        if fsd == a.prefer or (not a.strict_prefer and (cc, y, a.prefer) not in wide):
            pref[(cc, y)] = {**row, "fs_div_used": fsd}
    pref_cols = ["corp_code", "값연도", "fs_div_used"] + keys + src_cols + provenance_cols

    # 확보율 (당기 기준, 보고서 응답이 있는 것만)
    cov = defaultdict(Counter)
    for r in long_rows:
        if r["기간차"] == 0:
            cov[(r["fs_div"], r["key"])][r["상태"]] += 1
    cov_rows = []
    for (fsd, k), c in sorted(cov.items()):
        n = sum(c.values())
        got = sum(v for s, v in c.items() if s.startswith("확보"))
        na = sum(v for s, v in c.items() if s.startswith("해당없음"))
        cov_rows.append({"fs_div": fsd, "key": k, "전체": n, "확보": got, "해당없음": na,
                         "확보율(%)": round(100 * got / n, 1),
                         "확보+해당없음(%)": round(100 * (got + na) / n, 1),
                         "상태분포": "; ".join(f"{s} {v}" for s, v in c.most_common())})

    write_csv(out / "fs_long.csv", long_rows, LONG_COLS)
    write_csv(out / "fs_wide.csv", list(wide.values()), wide_cols)
    write_csv(out / "fs_wide_pref.csv", list(pref.values()), pref_cols)
    write_csv(out / "fs_checks.csv", checks, ["corp_code", "보고서연도", "값연도", "fs_div", "검산", "결과", "부호를뒤집은항목"])
    write_csv(out / "fs_coverage.csv", cov_rows, list(cov_rows[0]) if cov_rows else ["key"])
    write_csv(out / "fs_unmatched.csv", unmatched, ["corp_code", "보고서연도", "fs_div", "key", "후보계정명", "account_id", "당기값"])
    write_csv(out / "fs_report_status.csv", status, ["corp_code", "보고서연도", "fs_div", "status", "message"])
    print(f"fs_long {len(long_rows)}행, fs_wide {len(wide)}행, 검산 {len(checks)}건, 후보 {len(unmatched)}건")

    metadata = [{"value_source": a.value_source, "prefer": a.prefer, "borrow_zero": str(a.borrow_zero).lower(), "strict_prefer": str(a.strict_prefer).lower(),
                 "archive_verified": "false", "temporal_provenance": "report_year_only_current_download",
                 "note": "first는 가장 이른 보고서연도의 비결측값. 최초 접수 당시 원공시·정정 이전 값은 인증하지 않음"}]
    write_csv(out / "fs_build_metadata.csv", metadata, list(metadata[0]))
    if a.db:
        tables = {n: out / f"{n}.csv" for n in
                  ("fs_long", "fs_wide", "fs_wide_pref", "fs_checks", "fs_coverage", "fs_unmatched", "fs_report_status", "fs_build_metadata")}
        from storage_v16 import write_csv_tables
        numeric_columns = set(keys) | {"값", "추출부분합", "부호검증전값", "복합계정값"}
        write_csv_tables(a.db, tables, text_columns=TEXT_COLS, numeric_columns=numeric_columns, replace_database=True)
        print("DB 저장:", a.db)


if __name__ == "__main__":
    main()
