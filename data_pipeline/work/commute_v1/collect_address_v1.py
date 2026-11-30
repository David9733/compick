"""DART 기업개황(company.json)에서 P2 34곳 본사 주소를 받아 길찾기용 근무지 주소 파일을 만든다.

키는 macOS 키체인 DART_API_KEY에서 읽어 메모리에서만 쓴다. 원응답은 raw/에 키 없이 저장한다.
주소 형식 검사(번지 두 번, 번지 없음)는 commute_v2.address_problem을 그대로 쓴다. 문제가 있으면
자동으로 좌표를 찾지 않고 화면에서 근무지 직접 입력을 요청한다.
"""
import datetime
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import duckdb

import commute_v2 as cm

HERE = Path(__file__).resolve().parent
RAW = HERE / 'raw'
OUT = HERE / 'company_address_v1.json'
URL = 'https://opendart.fss.or.kr/api/company.json'


def dart_key() -> str:
    r = subprocess.run(['security', 'find-generic-password', '-s', 'DART_API_KEY', '-w'],
                       capture_output=True, text=True, timeout=20)
    k = r.stdout.strip()
    if r.returncode or not k:
        raise SystemExit('keychain item DART_API_KEY missing')
    return k


def fetch(corp_code: str, key: str) -> dict:
    path = RAW / f'{corp_code}.json'
    if path.exists():
        return json.loads(path.read_text(encoding='utf-8'))
    url = URL + '?' + urllib.parse.urlencode({'crtfc_key': key, 'corp_code': corp_code})
    for attempt in range(3):
        try:
            blob = urllib.request.urlopen(url, timeout=30).read()
            break
        except OSError as e:  # 오류 메시지에 URL(키)을 넣지 않는다
            if attempt == 2:
                raise SystemExit(f'{corp_code}: DART 연결 실패 {type(e).__name__}')
            time.sleep(2)
    js = json.loads(blob.decode('utf-8'))
    if js.get('status') != '000':
        raise SystemExit(f"{corp_code}: DART status {js.get('status')} {js.get('message')}")
    RAW.mkdir(exist_ok=True)
    path.write_text(json.dumps(js, ensure_ascii=False, indent=1), encoding='utf-8')
    time.sleep(0.3)
    return js


def normalize(raw: str) -> str:
    """'수서동 715번지' 같은 지번 표기를 '수서동 715'로 (commute_v2.clean_address가 번지 숫자만 인식하므로)."""
    return re.sub(r'(\d)번지', r'\1', raw)


def main(db_path: str) -> None:
    con = duckdb.connect(db_path, read_only=True)
    corps = con.execute('select corp_code, name from companies order by corp_code').fetchall()
    con.close()
    key = dart_key()
    rows = []
    for cc, name in corps:
        js = fetch(cc, key)
        raw = js.get('adres') or ''
        addr = normalize(raw)
        problem = cm.address_problem(addr) if addr else '주소 없음'
        rows.append({'corp_code': cc, 'name': name, 'dart_name': js.get('corp_name'), 'address_raw': raw,
                     'address_clean': cm.clean_address(addr) if addr else None,
                     'address_status': 'needs_manual' if problem else 'auto',
                     'address_problem': problem or None,
                     'raw_sha256': hashlib.sha256((RAW / f'{cc}.json').read_bytes()).hexdigest()})
    OUT.write_text(json.dumps({'source': 'OpenDART 기업개황 company.json (본사 주소, 실제 근무지와 다를 수 있음)',
                               'fetched_at': datetime.datetime.now().isoformat(timespec='seconds'),
                               'companies': rows}, ensure_ascii=False, indent=1), encoding='utf-8')
    bad = [r for r in rows if r['address_status'] != 'auto']
    print(f'{len(rows)}곳, 직접 입력 필요 {len(bad)}곳')
    for r in bad:
        print(' ', r['name'], '|', r['address_raw'], '|', r['address_problem'])


if __name__ == '__main__':
    main(sys.argv[1])
