"""COMPICK 출퇴근 v2 — 출발지(동·역 이름) → 회사 근무지까지 대중교통 편도 시간(분) → 출퇴근 점수

쓰는 API (카카오 REST API 키 하나, 2026-10-24 공식 문서 확인)
  1) 주소로 좌표 변환  GET https://dapi.kakao.com/v2/local/search/address.json   (무료 하루 100,000건)
     키워드로 장소 검색 GET https://dapi.kakao.com/v2/local/search/keyword.json   (출발지 역 이름용)
  2) 대중교통 경로 조회 GET https://dapi.kakao.com/v2/routing/publictraffic      (무료 하루 1,000건)
     routes[].properties.totalTime(초) 중 가장 짧은 값을 편도 시간으로 쓴다.

v1 → v2 (독립 검토 11건 반영, 10/24)
  - 개인정보: 출발지와 경로 결과는 파일에 저장하지 않고 호출한 쪽의 세션(dict)에만 둔다. 파일에는 회사 주소 좌표(공시 정보)만.
  - 출발지는 동·역 이름만: 허용 목록 방식 — '…역 / …동·읍·면·리·가 / …시·군·구'와 'N호선'만 통과, 그 밖의 숫자·아파트·단지 등은
    카카오로 보내기 전에 거절(2차 검토: 금지어 방식은 '역삼동823', '금호어울림 101동' 등을 못 막았음). 검색 결과도 행정구역·역이 아니면 거절.
  - 사용자가 고친 근무지 주소의 좌표는 파일에 저장하지 않고 세션에만 둔다(파일에는 DART 공시 주소의 좌표만).
  - 회사 주소: analyze_type=exact, 도로명·지번 주소(ROAD_ADDR·REGION_ADDR) 결과만 인정. 구·동 중심 좌표로 대충 맞추지 않음.
    DART 주소에 번지가 두 번 나오는 등 형식이 이상하면 자동으로 찾지 않고 '근무지 직접 입력'을 요청
    (예: 오리엔트정공 '수출대로 9-1 26-5' — 카카오맵상 실제는 '수출대로9길 26-5').
  - 캐시: 출발지(이름 검색 허용)와 회사(주소 검색만)를 다른 칸에 둠. 경로 실패 중 매번 같은 결과(경로 없음 등)는 세션 안에서 재사용.
    회사 좌표 파일은 임시 파일에 쓴 뒤 바꿔 끼움(동시에 써도 깨지지 않게).
  - 한 번에 계산하는 회사 수 상한 MAX_COMPANIES(기본 5) — 하루 무료 1,000건 보호. 출퇴근은 사용자가 보거나 비교하는 회사만 계산.
  - 연결 끊김(ConnectionResetError 등)·JSON이 아닌 응답도 오류로 돌려줌(앱이 멈추지 않게).

키: 이 폴더의 .env 파일에  KAKAO_REST_API_KEY=발급받은키  한 줄. 코드·채팅·노트북에 키를 적지 말 것.

한계 (설계서 v3 4.2)
  - 출발 시각을 정하는 파라미터가 없다. 결과가 어느 시각 기준인지 공식 문서에 없음(미확인).
  - 응답의 경로 종류는 BUS·SUBWAY·BUS_AND_SUBWAY. 세부 차량 종류에 '시외'·'ITX청춘'은 있으나 KTX·SRT는 없다
    → 시외버스·ITX 포함 여부는 실호출로 확인, KTX 통근은 '직접 입력' 안내.
"""
import argparse
import json
import math
import os
import re
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import net_tls

BASE = 'https://dapi.kakao.com'
HERE = Path(__file__).resolve().parents[1]  # 앱 루트: .env와 좌표 캐시 위치
CORP_CACHE_PATH = HERE / 'company_geo_cache_v2.json'   # 회사 주소 → 좌표만 (공시 정보, 개인정보 아님)
MAX_COMPANIES = 5


class CommuteError(Exception):
    pass


# ---------------------------------------------------------------- 키·HTTP
def load_key(env_path=HERE / '.env'):
    key = os.environ.get('KAKAO_REST_API_KEY', '').strip()
    if not key and Path(env_path).exists():
        for line in Path(env_path).read_text(encoding='utf-8-sig', errors='replace').splitlines():  # 메모장 저장본(BOM·ANSI)도 키 줄은 읽는다
            if line.strip().startswith('KAKAO_REST_API_KEY='):
                key = line.split('=', 1)[1].strip().strip('"').strip("'")
    if not key:
        raise CommuteError('카카오 REST API 키가 없음: 이 폴더 .env에 KAKAO_REST_API_KEY=키 한 줄을 넣으세요')
    return key


def http_get(path, params, key, timeout=10):
    """카카오 API GET → (HTTP 코드, JSON). 연결 실패는 0, JSON이 아니면 -1. 오류 메시지에 키를 넣지 않는다."""
    base = 'https://apis-navi.kakaomobility.com' if path in ('/v1/directions','/v1/future/directions') else BASE
    url = base + path + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'Authorization': f'KakaoAK {key}'})
    try:
        with net_tls.urlopen(req, timeout) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read().decode('utf-8'))
        except Exception:
            return e.code, {}
    except (OSError, TimeoutError) as e:          # URLError·ConnectionResetError·socket.timeout 모두 OSError
        cause = getattr(e, 'reason', e)
        text = CERT_FAILURE if isinstance(cause, ssl.SSLError) else ''
        return 0, {'message': f'연결 실패: {type(cause).__name__}', 'reason': text}
    try:
        return status, json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return -1, {}


CERT_FAILURE = '보안 인증서 확인 실패: 파이썬 인증서 설치나 회사·학교 네트워크를 확인해 주세요'
HTTP_REASON = {401: '키가 틀렸거나 카카오맵 사용 설정(ON)이 안 됨', 403: '권한 없음(앱의 카카오맵 활성화 확인)',
               429: '하루 무료 한도 초과', 400: '요청 오류', 0: '인터넷 연결 실패', -1: '응답을 읽지 못함'}


def reason(code, body=None):
    return (body or {}).get('reason') or HTTP_REASON.get(code, f'HTTP {code}')


# ---------------------------------------------------------------- 주소 정리
def _strip(adres):
    s = (adres or '').replace('&nbsp;', ' ').replace('&nbsp', ' ')
    s = re.sub(r'\([^)]*\)?', ' ', s)          # (양평동3가, …) 괄호 내용
    s = re.sub(r'\s+-\s*$', '', s.strip())     # 끝의 ' -'
    return re.sub(r'\s+', ' ', s).strip()


NUM = r'\d+(-\d+)?'


def clean_address(adres):
    """DART 본사 주소 → 지오코딩용 주소. 층·호·괄호·&nbsp·끝의 ' -'를 떼고 '도로명(또는 동·리·가) + 번지'까지만."""
    s = _strip(adres)
    toks = s.split(' ')
    for i in range(len(toks) - 1):
        if re.search(r'(로|길|동|리|가)$', toks[i]) and re.fullmatch(NUM, toks[i + 1].rstrip(',')):
            return ' '.join(toks[:i + 1] + [toks[i + 1].rstrip(',')])
    return s


def address_problem(adres):
    """자동으로 찾으면 틀릴 수 있는 주소 형식 → 이유 문자열, 괜찮으면 ''.
    - 도로명 뒤에 번지 모양 숫자가 두 번 연달아 나옴 (예: '수출대로 9-1 26-5' — 실제는 '수출대로9길 26-5')
    - 번지가 없음 (구·동 중심 좌표로 잘못 잡힘)"""
    toks = _strip(adres).split(' ')
    for i in range(len(toks) - 2):
        if (re.search(r'(로|길)$', toks[i]) and re.fullmatch(NUM, toks[i + 1].rstrip(','))
                and re.fullmatch(NUM, toks[i + 2].rstrip(','))):
            return f"번지가 두 번 나옴('{toks[i]} {toks[i + 1]} {toks[i + 2]}')"
    if not re.search(r'(로|길|동|리|가)\s' + NUM, clean_address(adres)):
        return '번지가 없음'
    return ''


# ---------------------------------------------------------------- 출발지 검사
# 2026-10-29 팀 피드백(승연 전달): 출발지는 집 주소나 주변 건물·랜드마크로 잡는 경우가 많아 상세 주소도 받는다.
# 받은 주소는 세션에서만 쓰고 디스크에 쓰지 않는다(commute_cache는 역·동 이름 출발지만 저장, 회원 DB home_area는 역·동만).
ORIGIN_CHARS = re.compile(r'^[가-힣A-Za-z0-9 \-.,·()/#]+$')
LINK_LIKE = re.compile(r'https?:|www\.|@', re.I)


# 2026-10-30 승연: 상세 주소(동·호수·층)까지 넣어도 찾게 한다. 길찾기는 건물 위치면 충분하므로 동·호수·층은 떼고 검색하고,
# 떼어 낸 부분은 어디에도 저장하지 않는다.
UNIT = re.compile(r'\s*(?:[A-Za-z가-힣]?\d+\s*동\s*)?\d+\s*호(?:실)?\b|\s*(?:지하\s*)?\d+\s*층\b|\s*\d+\s*-\s*\d+\s*호\b')


def search_text(text):
    """검색에 쓸 주소: 동·호수·층과 괄호 속 설명을 뗀다. 예) '월드컵북로 396 101동 1203호' -> '월드컵북로 396'."""
    t = re.sub(r'\([^)]*\)', ' ', text or '')
    t = UNIT.sub(' ', t)
    t = re.sub(r'[,\s]+$', '', re.sub(r'\s{2,}', ' ', t)).strip()
    return t or (text or '').strip()


def origin_problem(text):
    """출발지 입력이 검색할 수 없는 모양이면 이유 문자열 (카카오로 보내기 전에 거름).
    허용: 2~100자 주소·장소 이름(도로명·지번 주소, 아파트·건물 이름, 역·동 이름). 링크·이메일·특수문자는 거절."""
    t = (text or '').strip()
    if not t:
        return '출발지를 입력하세요 (예: 서울 마포구 월드컵북로 396, 서교동, 강남역)'
    if len(t) < 2 or len(t) > 100 or LINK_LIKE.search(t) or not ORIGIN_CHARS.match(t):
        return '주소나 장소 이름으로 입력해 주세요 (예: 서울 마포구 월드컵북로 396, 래미안 아파트, 강남역)'
    return ''


def _is_station(doc):
    cat = doc.get('category_name', '') or ''
    return doc.get('category_group_code') == 'SW8' or (cat.startswith('교통,수송') and re.search(r'지하철|전철|기차역|철도', cat))


# ---------------------------------------------------------------- 1) 좌표 찾기
def geocode_origin(text, key, session, get=http_get):
    """출발지 → {'x','y','찾은위치'} / {'오류'}. 결과는 세션에만 둔다(파일 저장 안 함)."""
    bad = origin_problem(text)
    if bad:
        return {'오류': bad}
    q = text.strip()
    cache = session.setdefault('origin', {})
    if q in cache:
        return cache[q]
    code, js = get('/v2/local/search/address.json', {'query': q, 'size': 1}, key)
    if code != 200:
        return {'오류': reason(code)}
    docs = js.get('documents') or []
    if docs and docs[0].get('address_type') in ('REGION', 'ROAD'):        # 행정구역·도로 이름 수준만
        d = docs[0]
        res = {'x': float(d['x']), 'y': float(d['y']), '찾은위치': d.get('address_name', q)}
    elif docs:
        return {'오류': '동·역 이름으로만 입력하세요 (예: 배방역, 서교동)'}
    else:
        code, js = get('/v2/local/search/keyword.json', {'query': q, 'size': 1}, key)
        if code != 200:
            return {'오류': reason(code)}
        docs = js.get('documents') or []
        if not docs:
            return {'오류': f'"{q}"를 찾지 못함 — 동·역 이름으로 다시 입력'}
        if not _is_station(docs[0]):
            return {'오류': f'"{docs[0].get("place_name", q)}"는 역·동이 아님 — 가까운 역이나 동 이름으로 입력'}
        d = docs[0]
        res = {'x': float(d['x']), 'y': float(d['y']), '찾은위치': d.get('place_name', q)}
    cache[q] = res
    return res


def load_corp_cache(path=CORP_CACHE_PATH):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except Exception:
        return {}


def save_corp_cache(cache, path=CORP_CACHE_PATH):
    """임시 파일에 쓰고 바꿔 끼움 — 여러 세션이 동시에 써도 반쯤 쓴 파일이 남지 않게."""
    path = Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.geo', suffix='.tmp')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(cache, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def geocode_company(adres, key, corp_cache, get=http_get):
    """회사 주소 → {'x','y','찾은주소'} / {'오류'}. 주소 검색만(exact), 도로명·지번 주소 결과만 인정."""
    bad = address_problem(adres)
    if bad:
        return {'오류': f'본사 주소 형식이 이상함({bad}) — 기업 주소 자료 확인 필요'}
    q = clean_address(adres)
    if q in corp_cache:
        return corp_cache[q]
    code, js = get('/v2/local/search/address.json', {'query': q, 'analyze_type': 'exact', 'size': 1}, key)
    if code != 200:
        return {'오류': reason(code)}
    docs = js.get('documents') or []
    if not docs or docs[0].get('address_type') not in ('ROAD_ADDR', 'REGION_ADDR'):
        return {'오류': f'주소 "{q}"를 정확히 찾지 못함 — 기업 주소 자료 확인 필요'}
    d = docs[0]
    res = {'x': float(d['x']), 'y': float(d['y']), '찾은주소': d.get('address_name', q)}
    corp_cache[q] = res
    return res


# ---------------------------------------------------------------- 2) 대중교통 시간
ROUTE_STATUS = {'STARTNODES_NULL': '출발지 근처 정류장·역 없음', 'ENDNODES_NULL': '근무지 근처 정류장·역 없음 (시외·외곽이면 직접 입력)',
                'INVALID_REQUEST': '잘못된 요청', 'NO_RESULTS': '대중교통 경로 없음 (시외 통근이면 직접 입력)'}


def nonnegative_number(value):
    """API 비용·거리의 미확인 값은 None. 명시된 0은 보존한다."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return value if math.isfinite(value) and value >= 0 else None
    except OverflowError:
        return None


def parse_route(js):
    """publictraffic 응답 → {'분','환승','요금','종류'} 또는 {'오류'}. 가장 빠른 경로를 쓴다."""
    st = js.get('status')
    if st == 'EQUAL_POINTS':
        return {'분': 0.0, '환승': 0, '요금': 0, '종류': '같은 위치'}
    if st != 'OK' or not js.get('routes'):
        return {'오류': ROUTE_STATUS.get(st, f'경로 조회 실패({st})')}
    import math
    valid = [r['properties'] for r in js['routes'] if isinstance(r,dict) and isinstance(r.get('properties'),dict) and isinstance(r['properties'].get('totalTime'),(int,float)) and not isinstance(r['properties']['totalTime'],bool) and math.isfinite(r['properties']['totalTime']) and r['properties']['totalTime']>=0]
    if not valid:return {'오류':'유효한 소요시간이 없습니다. 시간을 직접 확인해 주세요.'}
    p = min(valid, key=lambda p:p['totalTime'])
    fare = p.get('fare')
    return {'분': round(p['totalTime'] / 60, 1), '환승': p.get('transfers'), '요금': nonnegative_number(fare.get('value')) if isinstance(fare, dict) else None,
            '종류': p.get('type')}


def transit(origin, dest, key, session, get=http_get):
    """경로 결과는 세션에만 둔다(출발지 좌표가 들어 있으므로 파일 저장 안 함)."""
    cache = session.setdefault('route', {})
    k = f"{origin['x']:.5f},{origin['y']:.5f}>{dest['x']:.5f},{dest['y']:.5f}"
    if k in cache:
        return cache[k]
    code, js = get('/v2/routing/publictraffic', {'start_x': origin['x'], 'start_y': origin['y'],
                                                 'end_x': dest['x'], 'end_y': dest['y']}, key)
    if code != 200:
        return {'오류': reason(code)}             # HTTP 실패는 재사용하지 않음 (다음에 다시 시도)
    res = parse_route(js)
    res['조회시각'] = datetime.now().strftime('%Y-%m-%d %H:%M')
    cache[k] = res                                # 성공·'경로 없음' 등 같은 입력이면 같은 결과 → 세션 안 재사용
    return res


# ---------------------------------------------------------------- 묶어서
def commute_minutes(origin_text, dest_addresses, key=None, get=http_get, session=None,
                    corp_cache_path=CORP_CACHE_PATH, max_companies=MAX_COMPANIES, pause=0.05, edited=()):
    """출발지 하나 → 회사 여러 곳 (최대 max_companies).
    dest_addresses = {corp_code: 주소}. 사용자가 근무지를 고쳤으면 고친 주소를 넣는다.
    session: 앱의 세션 저장소(dict, 예: st.session_state.setdefault('commute', {})). 출발지·경로는 여기만 남는다.
    edited: 사용자가 근무지를 고친 회사 코드들. 이 회사들의 좌표도 파일이 아니라 세션에만 둔다.
    돌려주는 값: (minutes {corp_code: 분}, rows [화면 표시용 dict]). 실패한 회사는 minutes에서 빠지고
    score(..., commute_min=minutes)가 그 회사의 출퇴근을 보류·재배분한다."""
    if len(dest_addresses) > max_companies:
        raise CommuteError(f'한 번에 {max_companies}곳까지만 계산 (하루 무료 한도 보호) — 보거나 비교하는 회사만 넣으세요')
    session = {} if session is None else session
    key = key or load_key()
    o = geocode_origin(origin_text, key, session, get)
    if '오류' in o:
        return {}, [{'corp_code': c, '오류': '출발지: ' + o['오류']} for c in dest_addresses]
    corp_cache = load_corp_cache(corp_cache_path)
    n_before = len(corp_cache)
    rows, minutes = [], {}
    for c, adres in dest_addresses.items():
        cache_for = session.setdefault('corp_edit', {}) if c in set(edited) else corp_cache
        d = geocode_company(adres, key, cache_for, get)
        row = {'corp_code': c, '출발지': o['찾은위치'], '근무지주소': adres, '찾은주소': d.get('찾은주소')}
        if '오류' in d:
            row['오류'] = d['오류']
        else:
            r = transit(o, d, key, session, get)
            row.update(r)
            if '분' in r:
                minutes[c] = r['분']
        rows.append(row)
        time.sleep(pause)
    if len(corp_cache) != n_before:
        save_corp_cache(corp_cache, corp_cache_path)
    return minutes, rows


def load_addresses(db, corps=None):
    """DB에서 회사 주소 읽기. duckdb/sqlite 모두. 표 이름은 nf_company(adres)."""
    if str(db).endswith('.duckdb'):
        import duckdb
        con = duckdb.connect(str(db), read_only=True)
        tables = {r[0] for r in con.execute('show tables').fetchall()}
    else:
        import sqlite3
        con = sqlite3.connect(str(db))
        tables = {r[0] for r in con.execute("select name from sqlite_master where type in ('table','view')").fetchall()}
    try:
        t = next((x for x in ('nf_company', 'company', 'corp_info') if x in tables), None)
        if t is None:
            raise CommuteError(f'{db}에 회사 주소 표(nf_company)가 없음 — DART 계정필터의 build_nonfin.py로 만든 DB를 쓰세요')
        rows = con.execute(f'select corp_code, adres from {t}').fetchall()
    finally:
        con.close()
    out = {str(c).zfill(8): a for c, a in rows if a}
    if corps:
        out = {c: out[c] for c in corps if c in out}
    return out


def main():
    ap = argparse.ArgumentParser(description='출발지(동·역) → 회사 본사 대중교통 시간과 출퇴근 점수')
    ap.add_argument('--origin', help='출발지: 동·역 이름 (예: 배방역, 서교동). 상세 주소는 받지 않음')
    ap.add_argument('--db', default='fs_filtered_v11.sqlite', help='회사 주소가 든 DB (nf_company 표)')
    ap.add_argument('--corp', nargs='+', help=f'회사 고유번호 8자리, 최대 {MAX_COMPANIES}곳')
    ap.add_argument('--check-addresses', action='store_true', help='API 없이 DB 전체 주소 정리 결과와 형식 문제만 보기 (키 필요 없음)')
    a = ap.parse_args()
    if a.check_addresses:
        addrs = load_addresses(a.db)
        bad = 0
        for c, ad in addrs.items():
            p = address_problem(ad)
            bad += bool(p)
            print(c, '|', ad, '→', clean_address(ad), f'  ⚠ {p}' if p else '')
        print(f'{len(addrs)}곳 중 형식 문제 {bad}곳 (이 회사들은 자동으로 찾지 않고 근무지 직접 입력 요청)')
        return
    if not a.origin or not a.corp:
        ap.error('--origin 과 --corp 가 필요함 (예: --origin 배방역 --corp 01234507 01275665)')
    from score_v6 import commute_score
    addrs = load_addresses(a.db, a.corp)
    try:
        minutes, rows = commute_minutes(a.origin, addrs)
    except CommuteError as e:
        raise SystemExit(f'계산 못 함: {e}')
    sc = commute_score(minutes) if minutes else {}
    for r in rows:
        if '분' in r:
            print(f"{r['corp_code']} {r['분']:>5}분 → 출퇴근 {float(sc[r['corp_code']]):5.1f}점 | 찾은 주소: {r['찾은주소']} "
                  f"| 환승 {r['환승']} | 조회 {r['조회시각']}")
        else:
            print(f"{r['corp_code']}  계산 못 함: {r['오류']}")


if __name__ == '__main__':
    main()


def driving(origin, dest, key, session, get=http_get, departure_time=None):
    """Real car routing, cached in this session only. Never infer time from distance."""
    cache = session.setdefault('driving_routes', {})
    cache_key = f"{origin['x']:.5f},{origin['y']:.5f}>{dest['x']:.5f},{dest['y']:.5f}" + (":"+departure_time if departure_time else ":now")
    if cache_key in cache:return cache[cache_key]
    params={'origin':f"{origin['x']},{origin['y']}", 'destination':f"{dest['x']},{dest['y']}", 'priority':'TIME', 'summary':'true'}
    if departure_time:params['departure_time']=departure_time
    code, payload = get('/v1/future/directions' if departure_time else '/v1/directions', params, key)
    if code != 200:return {'error':reason(code)}
    import math
    valid=[]
    for route in payload.get('routes', []):
        if not isinstance(route, dict) or not isinstance(route.get('summary'), dict):
            continue
        summary = route['summary']
        duration = nonnegative_number(summary.get('duration'))
        if route.get('result_code') == 0 and duration is not None:
            valid.append(summary)
    if not valid:return {'error':'자차 경로를 확인하지 못했습니다.'}
    # 시간과 거리는 반드시 같은 선택 경로에서 가져온다. 거리 결측은 시간 결과를 막지 않는다.
    chosen = min(valid, key=lambda summary: summary['duration'])
    distance_m = nonnegative_number(chosen.get('distance'))
    result={'minutes':round(chosen['duration']/60,1), 'distance_m': distance_m,
            'distance_km': distance_m / 1000 if distance_m is not None else None,
            'source':'카카오모빌리티 미래 운행 정보' if departure_time else '카카오모빌리티 자동차 길찾기','departure_time':departure_time}
    cache[cache_key]=result
    return result
