"""
재무제표 원본 수집 v7 (필터 입력용) — raw/fs/{corp_code}_{연도}_{CFS|OFS}.json

합친 것
  - 코덱스 노트북: 회사명·종목코드·고유번호 어느 것으로도 회사 찾기, 연결/별도 둘 다 받기
  - Claude 검증: corpCode.xml의 종목코드에는 상장폐지 회사도 남아 있음
                 → company.json의 corp_cls(Y 유가·K 코스닥·N 코넥스)로 현재 상장사만 수집 (표본 92곳 중 28곳이 폐지·SPAC)

사용
  export DART_API_KEY=발급키          # 또는 같은 폴더 .env 에 DART_API_KEY=...  (코드·노트북에 키를 적지 말 것)
  python collect_fs.py --corp 미원화학 그린케미칼 --years 2023 2024 2025
  python collect_fs.py --corp 134380 083420                # 종목코드도 됨
  python collect_fs.py --all-listed --years 2025           # 현재 상장사 전체 (요청 수: 회사당 1 + 연도×2)
  python collect_fs.py --all-listed --part 2/4             # 4명이 나눠 받기: 각자 1/4 · 2/4 · 3/4 · 4/4
  이어서: python build_db.py --raw raw/fs --out out  # v18: 추출만, DB 생성은 차단

원칙: 이미 받은 파일은 다시 요청하지 않음. 013(데이터 없음)도 그대로 저장 → '없음'이 확인된 것과 안 받은 것을 구분.
      020(일일 한도 초과)이면 멈춤 → 다음 날 같은 명령으로 이어서.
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


def get(endpoint, params, timeout=60):
    q = urllib.parse.urlencode({"crtfc_key": api_key(), **params})
    for t in range(3):
        try:
            with urllib.request.urlopen(f"{BASE}/{endpoint}?{q}", timeout=timeout) as r:
                return r.read()
        except Exception as e:  # 네트워크 일시 오류만 재시도
            # HTTP 예외 문자열에는 인증키가 포함된 요청 URL이 들어갈 수 있다.
            print(f"  재시도 {t + 1}: {type(e).__name__}")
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
    """회사명 / 종목코드 6자리 / 고유번호 8자리 → 회사 1곳 (동명이면 종목코드 있는 쪽 우선)"""
    q = q.strip()
    if re.fullmatch(r"\d{8}", q):
        hit = [c for c in corps if c["corp_code"] == q]
    elif re.fullmatch(r"\d{6}", q):
        hit = [c for c in corps if c["stock_code"] == q]
    else:
        hit = [c for c in corps if c["corp_name"] == q]
        hit.sort(key=lambda c: c["stock_code"] == "")
    if not hit:
        raise SystemExit(f"회사를 찾을 수 없음: {q}")
    return hit[0]


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--corp", nargs="+", help="회사명·종목코드·고유번호")
    g.add_argument("--all-listed", action="store_true", help="현재 상장사 전체")
    # 사업보고서 1개에 당기·전기·전전기 3개년 값이 다 들어 있음 (2025 보고서 → 2025·2024·2023) → 기본은 최신 1개
    ap.add_argument("--years", nargs="+", type=int, default=[2025])
    ap.add_argument("--fs", nargs="+", default=["CFS", "OFS"], choices=["CFS", "OFS"])
    ap.add_argument("--part", default="1/1",
                    help="나눠 받기: '2/4' = 4명 중 2번째 몫. 고유번호 순서로 번갈아 나눠 몫마다 회사 수가 비슷함")
    a = ap.parse_args()

    corps = corp_list()
    targets = [find_corp(q, corps) for q in a.corp] if a.corp else [c for c in corps if c["stock_code"]]
    k, n = (int(x) for x in a.part.split("/"))
    if not 1 <= k <= n:
        raise SystemExit("--part 형식: 1/4, 2/4 …")
    targets = [c for i, c in enumerate(sorted(targets, key=lambda c: c["corp_code"])) if i % n == k - 1]
    per = 1 + len(a.years) * len(a.fs)
    print(f"내 몫 {k}/{n}: 대상 후보 {len(targets)}곳 · 최대 요청 {len(targets) * per:,}건 (상장폐지 회사는 1건만 쓰고 건너뜀)")
    skipped = []
    t0 = time.time()
    for i, c in enumerate(targets, 1):
        cc = c["corp_code"]
        info = save_json("company.json", {"corp_code": cc}, RAW / "company" / f"{cc}.json")
        if info.get("corp_cls") not in LISTED:
            skipped.append((c["corp_name"], info.get("corp_cls")))
            continue
        for y in a.years:
            for fs in a.fs:
                save_json("fnlttSinglAcntAll.json",
                          {"corp_code": cc, "bsns_year": y, "reprt_code": "11011", "fs_div": fs},
                          RAW / "fs" / f"{cc}_{y}_{fs}.json")
        left = (time.time() - t0) / i * (len(targets) - i)
        print(f"  [{i}/{len(targets)}] 완료 {c['corp_name']} ({c['stock_code']}) · 남은 시간 약 {left / 60:.0f}분", flush=True)
    if skipped:
        print(f"현재 상장사가 아니라 건너뜀 {len(skipped)}곳: {skipped[:10]}{' …' if len(skipped) > 10 else ''}")


if __name__ == "__main__":
    main()
