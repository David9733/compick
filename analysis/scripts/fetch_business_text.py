"""질문 11 검증용: OpenDART 공시서류원본파일(document.xml)에서 사업보고서 'II. 사업의 내용' 본문을 가져온다.

- 접수번호(rcept_no)는 분석 DB의 app_company_card에서 읽는다(DB는 읽기 전용).
- 키는 프로젝트 루트 .env의 DART_API_KEY. 키를 출력하거나 파일에 쓰지 않는다.
- 결과 본문은 outputs/business_text/{corp_code}.txt (git 제외 폴더).

사용법:
    python compick_analysis_1_11/scripts/fetch_business_text.py            # 기본 샘플 6곳
    python compick_analysis_1_11/scripts/fetch_business_text.py --all      # 34곳 전체
"""
import argparse
import html
import io
import json
import re
import sys
import time
import zipfile
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

import duckdb

from analysis_common import ANALYSIS_DIR, default_root

ROOT = ANALYSIS_DIR.parent  # .env 위치
DB = default_root() / 'db' / 'compick_general_p2_fy2025.duckdb'
OUT = ANALYSIS_DIR / 'outputs' / 'business_text'
API = 'https://opendart.fss.or.kr/api/document.xml'
# 성격을 이미 아는 세 묶음에서 2곳씩: 텍스트 유사도가 이 묶음을 다시 찾아내는지 보려는 것
SAMPLE = ['KG이니시스', 'NHN KCP', '나이스정보통신', '한국정보통신', '고려신용정보', '서울평가정보']


def dart_key():
    for line in (ROOT / '.env').read_text(encoding='utf-8').splitlines():
        if line.strip().startswith('DART_API_KEY='):
            key = line.split('=', 1)[1].strip().strip('"').strip("'")
            if key:
                return key
    sys.exit('.env에 DART_API_KEY가 없습니다.')


def download(key, rcept_no):
    with urlopen(API + '?' + urlencode({'crtfc_key': key, 'rcept_no': rcept_no}), timeout=60) as r:
        body = r.read()
    if not body.startswith(b'PK'):
        # 오류는 zip 대신 XML/JSON으로 온다 (예: status 010 등록되지 않은 키, 013 조회 데이터 없음)
        msg = re.search(rb'<message>(.*?)</message>', body)
        raise RuntimeError(msg.group(1).decode('utf-8', 'replace') if msg else body[:200].decode('utf-8', 'replace'))
    return zipfile.ZipFile(io.BytesIO(body))


def decode(raw):
    for enc in ('utf-8', 'cp949'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', 'replace')


def plain(markup):
    text = re.sub(r'<[^>]+>', ' ', markup)
    return re.sub(r'\s+', ' ', html.unescape(text)).strip()


def business_section(archive):
    """zip 안 XML 중 본문(가장 큰 파일)에서 TITLE이 '사업의 내용'인 SECTION-1 블록을 찾는다."""
    name = max(archive.namelist(), key=lambda n: archive.getinfo(n).file_size)
    doc = decode(archive.read(name))
    for block in re.findall(r'<SECTION-1\b.*?</SECTION-1>', doc, flags=re.S):
        title = re.search(r'<TITLE\b[^>]*>(.*?)</TITLE>', block, flags=re.S)
        if title and '사업의 내용' in plain(title.group(1)):
            subtitles = [plain(t) for t in re.findall(r'<SECTION-2\b[^>]*>\s*<TITLE\b[^>]*>(.*?)</TITLE>', block, flags=re.S)]
            return plain(block), subtitles
    return None, []


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--all', action='store_true')
    args = parser.parse_args()
    key = dart_key()
    with duckdb.connect(str(DB), read_only=True) as con:
        rows = con.execute('SELECT corp_code, name, industry_name, rcept_no FROM app_company_card ORDER BY name').fetchall()
    if not args.all:
        rows = [r for r in rows if r[1] in SAMPLE]
    OUT.mkdir(parents=True, exist_ok=True)
    summary = []
    for corp_code, name, industry, rcept_no in rows:
        item = {'corp_code': corp_code, 'name': name, 'industry': industry, 'rcept_no': rcept_no}
        try:
            text, subtitles = business_section(download(key, rcept_no))
            if text is None:
                item['error'] = "'사업의 내용' 장을 찾지 못함"
            else:
                (OUT / f'{corp_code}.txt').write_text(text, encoding='utf-8')
                item.update(chars=len(text), subtitles=subtitles, preview=text[:200])
        except Exception as exc:
            item['error'] = str(exc)[:200]
        summary.append(item)
        print(json.dumps({k: v for k, v in item.items() if k != 'preview'}, ensure_ascii=False))
        time.sleep(0.5)
    (OUT / '_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
