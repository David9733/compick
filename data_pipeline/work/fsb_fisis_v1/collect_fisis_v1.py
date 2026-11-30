"""FISIS OpenAPI에서 영업 중 저축은행 79개사 통계표를 받아 설계서 8.2절 스키마로 저장한다.

요청(2026-10-28): SE003·SE004(재무상태표), SE006(손익, b칸 누계), SE008(여신건전성), SE010(수익성),
SE011(유동성, 분기), SE017·SE018(자본적정성), SE019(자산건전성). 2023~2025 연간(Y) + SE011 분기(Q).
평균잔액(평균대출·평균예수금)을 내려면 2022년 말 값이 필요해서 연간은 202212부터 받는다.

응답 형식은 윤호 sb_collect_test.py(2026-10-27 실호출)와 같다: err_cd/err_msg, list[] 행에 base_month,
account_cd, account_nm, a, b. 응답에 단위가 없어서 unit은 규칙으로 정하고 unit_rule에 근거를 적는다.
키: macOS 키체인 FISIS_API_KEY. 메모리에서만 쓰고 원응답·로그·오류 메시지에 넣지 않는다.
"""
import datetime
import hashlib
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / 'raw'
BASE = 'https://fisis.fss.or.kr/openapi'
EXPECTED_LIVE = 79
YEARS = (2023, 2024, 2025)
PLAN = [('SE003', 'Y'), ('SE004', 'Y'), ('SE006', 'Y'), ('SE008', 'Y'), ('SE010', 'Y'), ('SE011', 'Q'),
        ('SE017', 'Y'), ('SE018', 'Y'), ('SE019', 'Y')]
# col_a / col_b의 뜻 (윤호 탐색 F7_컬럼정의, 2026-10-27 응답 description)
COLUMNS = {'SE003': ('금액', '구성비'), 'SE004': ('금액', '구성비'), 'SE006': ('당분기', '누계'), 'SE008': ('값', None),
           'SE010': ('금액', None), 'SE011': ('값', None), 'SE017': ('금액', None), 'SE018': ('금액', None), 'SE019': ('금액', None)}
AUTH_ERRORS = {'010', '011', '012', '013'}
LIMIT_ERROR = '020'
RATIO = re.compile(r'율|률|\(%\)')  # 률: 총자산순이익률(ROA), 자기자본순이익률(ROE)
SLEEP = 0.3


class FisisError(RuntimeError):
    pass


def fisis_key() -> str:
    r = subprocess.run(['security', 'find-generic-password', '-s', 'FISIS_API_KEY', '-w'], capture_output=True, text=True, timeout=20)
    k = r.stdout.strip()
    if r.returncode or not k:
        raise SystemExit('keychain item FISIS_API_KEY missing: security add-generic-password -s FISIS_API_KEY -a compick -w')
    return k


def http_get(service: str, params: dict, key: str) -> dict:
    url = f'{BASE}/{service}.json?' + urllib.parse.urlencode({'auth': key, 'lang': 'kr', **params})
    for attempt in range(3):
        try:
            return json.loads(urllib.request.urlopen(url, timeout=40).read().decode('utf-8'))
        except (OSError, ValueError) as e:  # 오류 문구에 URL(키)을 넣지 않는다
            if attempt == 2:
                raise FisisError(f'{service} {params}: 연결 또는 응답 오류 {type(e).__name__}')
            time.sleep(2 * (attempt + 1))


def _find(o, k):
    if isinstance(o, dict):
        if k in o:
            return o[k]
        for v in o.values():
            r = _find(v, k)
            if r is not None:
                return r
    elif isinstance(o, list):
        for v in o:
            r = _find(v, k)
            if r is not None:
                return r
    return None


def _rows(js) -> list:
    rows = _find(js, 'list') or []
    rows = rows if isinstance(rows, list) else [rows]
    if rows and isinstance(rows[0], dict) and 'row' in rows[0]:
        rows = [x for item in rows for x in (item['row'] if isinstance(item['row'], list) else [item['row']])]
    return rows


def call(service: str, params: dict, key: str, get=http_get, sleep=SLEEP, reuse=True) -> tuple:
    """원응답을 raw/에 키 없이 저장하고 (err_cd, err_msg, rows, path) 반환. reuse면 이미 받은 호출은 파일을 다시 쓴다."""
    name = service + '_' + '_'.join(f'{k}-{v}' for k, v in sorted(params.items())) + '.json'
    path = RAW / service / name
    if reuse and path.exists():
        js = json.loads(path.read_text(encoding='utf-8'))
    else:
        js = get(service, params, key)
        err = str(_find(js, 'err_cd') or '')
        if err in AUTH_ERRORS:
            raise SystemExit(f'FISIS 인증키 문제: {err} {_find(js, "err_msg")}')
        if err == LIMIT_ERROR:
            raise FisisError('FISIS 일일 호출 한도 초과: 받은 것은 raw/에 남아 있어 다시 실행하면 이어서 받는다')
        if err == '000':
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(js, ensure_ascii=False), encoding='utf-8')
        time.sleep(sleep)
    return str(_find(js, 'err_cd') or ''), _find(js, 'err_msg') or '', _rows(js), path


def live_companies(key, get=http_get, sleep=SLEEP) -> list:
    err, msg, rows, _ = call('companySearch', {'partDiv': 'E'}, key, get, sleep, reuse=False)  # 대상 집합은 매번 새로
    if err != '000':
        raise FisisError(f'companySearch 실패 {err} {msg}')
    live = [r for r in rows if '[폐]' not in str(r.get('finance_nm', ''))]
    if len(live) != EXPECTED_LIVE:
        raise FisisError(f'영업 중 저축은행이 {len(live)}곳 (기대 {EXPECTED_LIVE}곳, 전체 {len(rows)}곳): 대상 집합을 먼저 확인')
    return sorted(live, key=lambda r: r['finance_cd'])


def unit_of(list_no: str, account_nm: str, col: str) -> tuple:
    """(단위, 근거). FISIS 응답에 단위가 없어 설계서 8.2절(금액 원, 비율 %)과 칸 정의로 정한다."""
    if col == 'b' and COLUMNS[list_no][1] == '구성비':
        return '%', 'col_b 구성비(F7 칸 정의)'
    # '수지비율_영업비용'처럼 비율 아래 줄은 마지막 '_' 뒤가 그 줄의 뜻이다(분자·분모 금액)
    leaf = (account_nm or '').split('_')[-1]
    if RATIO.search(leaf):
        return '%', '계정명에 율/률/비율'
    return '원', '금액 계정(설계서 8.2: 금액은 원)'


def relabel_units(records: list) -> list:
    """단위 규칙만 바뀌었을 때 원자료 값은 그대로 두고 unit, unit_b, unit_rule만 새로 계산한 사본을 돌려준다."""
    out = []
    for r in records:
        ua, ra = unit_of(r['list_no'], r.get('account_nm'), 'a')
        ub, rb = unit_of(r['list_no'], r.get('account_nm'), 'b') if COLUMNS[r['list_no']][1] else (None, None)
        out.append({**r, 'unit': ua, 'unit_b': ub, 'unit_rule': ra if ub is None else f'a: {ra} / b: {rb}'})
    return out


def periods(term: str) -> tuple:
    if term == 'Y':
        return f'{min(YEARS) - 1}12', f'{max(YEARS)}12'
    return f'{min(YEARS)}01', f'{max(YEARS)}12'


def collect(key, get=http_get, sleep=SLEEP, log=print) -> dict:
    acquired = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    comps = live_companies(key, get, sleep)
    records, calls = [], []
    total = len(comps) * len(PLAN)
    for i, c in enumerate(comps):
        for list_no, term in PLAN:
            start, end = periods(term)
            p = {'financeCd': c['finance_cd'], 'listNo': list_no, 'term': term, 'startBaseMm': start, 'endBaseMm': end}
            err, msg, rows, path = call('statisticsInfoSearch', p, key, get, sleep)
            calls.append({'finance_cd': c['finance_cd'], 'list_no': list_no, 'term': term, 'start': start, 'end': end,
                          'err_cd': err, 'err_msg': msg, 'n_rows': len(rows),
                          'raw_sha256': hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None})
            for r in rows:
                ua, ra = unit_of(list_no, r.get('account_nm'), 'a')
                ub, rb = unit_of(list_no, r.get('account_nm'), 'b') if COLUMNS[list_no][1] else (None, None)
                records.append({'finance_cd': c['finance_cd'], 'finance_nm': c['finance_nm'], 'list_no': list_no,
                                'account_cd': r.get('account_cd'), 'account_nm': r.get('account_nm'), 'term': term,
                                'base_month': str(r.get('base_month')), 'col_a': r.get('a'), 'col_b': r.get('b'),
                                'unit': ua, 'unit_b': ub, 'unit_rule': ra if ub is None else f'a: {ra} / b: {rb}',
                                'acquired_at': acquired, 'status': 'provisional'})
        log(f'{i + 1}/{len(comps)} {c["finance_nm"]} ({(i + 1) * len(PLAN)}/{total} 호출)')
    return {'companies': comps, 'records': records, 'calls': calls, 'acquired_at': acquired}


if __name__ == '__main__':
    if sys.argv[1:] == ['--relabel-units']:  # 네트워크 없이 저장된 수집본의 단위만 다시 매긴다
        f = HERE / 'fisis_collect_v1.json'
        data = json.loads(f.read_text(encoding='utf-8'))
        new = relabel_units(data['records'])
        changed = sum(a['unit'] != b['unit'] or a['unit_b'] != b['unit_b'] for a, b in zip(data['records'], new))
        f.write_text(json.dumps({**data, 'records': new}, ensure_ascii=False), encoding='utf-8')
        print(f'단위 바뀐 행 {changed}개')
        sys.exit(0)
    out = collect(fisis_key())
    (HERE / 'fisis_collect_v1.json').write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
    bad = [c for c in out['calls'] if c['err_cd'] != '000' or c['n_rows'] == 0]
    print(f"회사 {len(out['companies'])}곳, 호출 {len(out['calls'])}번, 행 {len(out['records'])}개, 비정상 호출 {len(bad)}번")
    sys.exit(1 if bad else 0)
