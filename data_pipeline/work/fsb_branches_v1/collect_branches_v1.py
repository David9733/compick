"""저축은행중앙회 「저축은행 찾기」 점포 목록 수집 (키 없음, 2026-10-31).

출처: https://www.fsb.or.kr/sabfindquic_0100.act (화면이 쓰는 sabfindquic_0100.jct 요청을 그대로 보낸다)
결과: raw/fsb_branches_<날짜>.json + .meta.json(sha256, 요청 조건). 원자료는 고치지 않는다.
fin_v2/fsb_history_v1.py와 같은 요청 방식(세션 쿠키 + _JSON_ 폼)이다.
"""
import datetime
import hashlib
import http.cookiejar
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent / 'raw'
PAGE = 'https://www.fsb.or.kr/sabfindquic_0100.act'
ENDPOINT = 'https://www.fsb.or.kr/sabfindquic_0100.jct'
# 화면의 빠른검색(조건 없음)과 같은 요청. 한 번에 전체를 받도록 END_NUM만 넉넉히 준다.
QUERY = {'AREA': '', 'IBANK': '', 'MBANK': '', 'PLOAN': '', 'N_FUNDS': '', 'CD': '', 'CDP': '', 'ATM': '',
         'START_NUM': '1', 'END_NUM': '1000', 'STR_SORT': 'SEQ DESC', 'ADDR': '', 'SEARCHTEXT': '', 'SEARCHVAL': ''}


def fetch():
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    opener.addheaders = [('User-Agent', 'Mozilla/5.0 (research; student project)')]
    opener.open(PAGE, timeout=30).read()   # 세션 쿠키
    body = urllib.parse.urlencode({'_JSON_': urllib.parse.quote(json.dumps(QUERY))}).encode()
    for attempt in range(3):
        try:
            return opener.open(ENDPOINT, body, timeout=30).read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2)


def main():
    raw = fetch()
    data = json.loads(raw.decode())
    rec = data.get('REC') or []
    total = int(str(data.get('TOTAL_CNT', '0')).strip() or 0)
    if not rec or len(rec) != total:
        raise SystemExit(f'점포 수가 맞지 않아요: 받은 {len(rec)} / 전체 {total}. 저장하지 않았어요.')
    OUT.mkdir(parents=True, exist_ok=True)
    now = datetime.datetime.now().astimezone()
    path = OUT / f'fsb_branches_{now:%Y%m%d}.json'
    path.write_bytes(raw)
    meta = {'file': path.name, 'url': PAGE, 'endpoint': ENDPOINT, 'method': 'POST _JSON_=<urlencoded JSON>, 세션 쿠키',
            'query': QUERY, 'fetched_at': now.isoformat(timespec='seconds'), 'records': len(rec), 'total_cnt': total,
            'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
    path.with_suffix('.json.meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{path.name}: 점포 {len(rec)}개, 본점 표시 {sum("본점" in (r.get("BRANCH_NAME") or "") for r in rec)}개')


if __name__ == '__main__':
    main()
