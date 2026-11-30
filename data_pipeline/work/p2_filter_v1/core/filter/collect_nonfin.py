"""
비재무 원본 수집 v1 — nonfin_map(조윤호·이시욱 작성) 항목용. 재무 수집(collect_fs.py)과 따로 돌림.

받는 것 (회사당, 사업연도 1개)
  raw/company/{corp_code}.json            회사 정보 (collect_fs.py가 받은 것이 있으면 다시 안 받음)
  raw/list/{corp_code}_{연도}.json         공시 목록 → 그 연도 '사업보고서' 접수번호
  raw/emp/{corp_code}_{연도}.json          직원 현황 (empSttus.json)
  raw/document/{접수번호}/*.xml            사업보고서 원문 (document.xml, 1건 10~20초)

확인한 점 (2026-10-23)
  - list.json에 pblntf_detail_ty=A001(사업보고서)을 줘도 분기·반기보고서가 같이 옴 → 이름이 '사업보고서'이고
    '(연도.' 가 붙은 것만 고름 (대응표의 '연도별 1개' 규칙만으로는 반기보고서를 집을 수 있음)
  - 사업보고서는 다음 해에 제출 → 조회 기간을 '연도+1년 1월 1일 ~ 오늘'로 잡음. last_reprt_at=Y면 정정 시 최종본

사용
  export DART_API_KEY=발급키        # 또는 같은 폴더 .env
  python collect_nonfin.py --corp 미원화학 그린케미칼 --year 2025
  python collect_nonfin.py --all-listed --year 2025 --part 1/4     # 4명이 나눠 받기 (재무와 같은 방식)
  python collect_nonfin.py --corp 134380 --year 2025 --no-document  # 원문 빼고 (빠름)
"""
import argparse
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

BASE = "https://opendart.fss.or.kr/api"
RAW = Path("raw")
SLEEP = 0.15
LISTED = {"Y", "K", "N"}


def api_key():
    k = os.environ.get("DART_API_KEY")
    if not k and Path(".env").exists():
        for line in Path(".env").read_text().splitlines():
            if line.startswith("DART_API_KEY="):
                k = line.split("=", 1)[1].strip()
    if not k:
        sys.exit("DART_API_KEY를 환경변수나 .env에 넣어 주세요.")
    return k


def get(endpoint, params, timeout=120):
    q = urllib.parse.urlencode({"crtfc_key": api_key(), **params})
    for t in range(3):
        try:
            with urllib.request.urlopen(f"{BASE}/{endpoint}?{q}", timeout=timeout) as r:
                return r.read()
        except Exception as e:
            print(f"  재시도 {t + 1}: {endpoint} {type(e).__name__}")
            time.sleep(2 * (t + 1))
    raise SystemExit(f"{endpoint} 요청 실패")


def save_json(endpoint, params, path: Path):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    d = json.loads(get(endpoint, params))
    st = d.get("status")
    if st == "020":
        raise SystemExit("일일 요청 한도 초과 → 내일 같은 명령으로 이어서 실행")
    if st not in ("000", "013"):
        raise SystemExit(f"{endpoint} 오류 {st}: {d.get('message')} (키·IP 확인)")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    time.sleep(SLEEP)
    return d


def corp_list():
    xml = RAW / "CORPCODE.xml"
    if not xml.exists():
        z = zipfile.ZipFile(io.BytesIO(get("corpCode.xml", {}, timeout=300)))
        RAW.mkdir(exist_ok=True)
        xml.write_bytes(z.read(z.namelist()[0]))
    return [{c.tag: (c.text or "").strip() for c in el} for el in ET.parse(xml).getroot()]


def find_corp(q, corps):
    q = q.strip()
    if re.fullmatch(r"\d{8}", q):
        hit = [c for c in corps if c["corp_code"] == q]
    elif re.fullmatch(r"\d{6}", q):
        hit = [c for c in corps if c["stock_code"] == q]
    else:
        hit = sorted([c for c in corps if c["corp_name"] == q], key=lambda c: c["stock_code"] == "")
    if not hit:
        raise SystemExit(f"회사를 찾을 수 없음: {q}")
    return hit[0]


def annual_report(cc, year):
    """그 연도 사업보고서 (최종본) 1건 → (접수번호, 보고서명) 또는 (None, 사유)"""
    end = min(f"{year + 2}0630", date.today().strftime("%Y%m%d"))
    d = save_json("list.json", {"corp_code": cc, "bgn_de": f"{year + 1}0101", "end_de": end,
                                "pblntf_ty": "A", "pblntf_detail_ty": "A001", "last_reprt_at": "Y",
                                "page_count": "100"}, RAW / "list" / f"{cc}_{year}.json")
    cands = [it for it in d.get("list") or []
             if "사업보고서" in (it.get("report_nm") or "") and f"({year}." in (it.get("report_nm") or "")
             and "철" not in (it.get("rm") or "")]
    if not cands:
        return None, "사업보고서 없음"
    cands.sort(key=lambda it: it["rcept_no"], reverse=True)  # 정정이 있으면 가장 최근
    return cands[0]["rcept_no"], cands[0]["report_nm"]


def document(rcept):
    d = RAW / "document" / rcept
    if d.exists() and any(d.iterdir()):
        return "있음"
    b = get("document.xml", {"rcept_no": rcept}, timeout=300)
    d.mkdir(parents=True, exist_ok=True)
    if b[:2] != b"PK":  # 오류 응답(XML) → 근거로 저장
        (d / "_error.xml").write_bytes(b)
        m = re.search(rb"<status>(\d{3})</status>", b)
        if m and m.group(1) == b"020":
            raise SystemExit("일일 요청 한도 초과 → 내일 같은 명령으로 이어서 실행")
        return "오류"
    zipfile.ZipFile(io.BytesIO(b)).extractall(d)
    time.sleep(SLEEP)
    return "받음"


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--corp", nargs="+", help="회사명·종목코드·고유번호")
    g.add_argument("--all-listed", action="store_true", help="현재 상장사 전체")
    ap.add_argument("--year", type=int, default=2025, help="사업연도 (사업보고서 1개)")
    ap.add_argument("--part", default="1/1", help="나눠 받기: '2/4' = 4명 중 2번째 몫")
    ap.add_argument("--no-document", action="store_true", help="원문(document.xml) 빼고 받기")
    ap.add_argument("--workers", type=int, default=3, help="원문 동시 다운로드 수")
    a = ap.parse_args()

    corps = corp_list()
    targets = [find_corp(q, corps) for q in a.corp] if a.corp else [c for c in corps if c["stock_code"]]
    k, n = (int(x) for x in a.part.split("/"))
    targets = [c for i, c in enumerate(sorted(targets, key=lambda c: c["corp_code"])) if i % n == k - 1]
    print(f"내 몫 {k}/{n}: 대상 후보 {len(targets)}곳 · {a.year} 사업연도")
    docs, skipped, t0 = [], [], time.time()
    for i, c in enumerate(targets, 1):
        cc = c["corp_code"]
        info = save_json("company.json", {"corp_code": cc}, RAW / "company" / f"{cc}.json")
        if info.get("corp_cls") not in LISTED:
            skipped.append((c["corp_name"], "상장 아님 " + str(info.get("corp_cls"))))
            continue
        if info.get("acc_mt") != "12":  # 대응표: 12월 결산만 대상
            skipped.append((c["corp_name"], f"결산월 {info.get('acc_mt')}"))
            continue
        save_json("empSttus.json", {"corp_code": cc, "bsns_year": a.year, "reprt_code": "11011"},
                  RAW / "emp" / f"{cc}_{a.year}.json")
        rcept, nm = annual_report(cc, a.year)
        if rcept and not a.no_document:
            docs.append(rcept)
        left = (time.time() - t0) / i * (len(targets) - i)
        print(f"  [{i}/{len(targets)}] {c['corp_name']} · {nm} · 남은 시간 약 {left / 60:.0f}분", flush=True)
    if docs:
        print(f"원문 {len(docs)}건 받기 (동시 {a.workers}개, 1건 10~20초)")
        with ThreadPoolExecutor(a.workers) as ex:
            res = list(ex.map(document, docs))
        print("  원문:", {s: res.count(s) for s in set(res)})
    if skipped:
        print(f"건너뜀 {len(skipped)}곳: {skipped[:10]}{' …' if len(skipped) > 10 else ''}")


if __name__ == "__main__":
    main()
