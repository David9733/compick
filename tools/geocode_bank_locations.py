"""저축은행 본점 주소의 좌표를 카카오 주소검색으로 찾아 db/commute_company_locations.json에 더한다 (2026-10-31).

핀테크 항목은 건드리지 않는다. 카카오 키는 .env(KAKAO_REST_API_KEY)에서 읽고 화면·파일에 쓰지 않는다.
  .venv/bin/python tools/geocode_bank_locations.py
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
import commute_service as cs  # noqa: E402
import commute_transport as transport  # noqa: E402
from data_reports import load_catalog, load_report  # noqa: E402

OUT = ROOT / 'db' / 'commute_company_locations.json'
WORKERS = 8


def main():
    key = cs.api_key()
    if not key:
        raise SystemExit('카카오 키가 없어요(.env KAKAO_REST_API_KEY).')
    snap = {k: {c['corp_code']: load_report(k, c['corp_code']) for c in load_catalog(k)} for k in ('general', 'finance')}
    banks = [c for c in cs.catalog(snap).values() if c['kind'] == 'finance' and c['address']]
    locations = json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else {}

    def one(c):
        return c, transport.geocode_company(c['address'], key, {})

    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(one, banks))
    failed = []
    for c, d in results:
        if '오류' in d:
            failed.append((c['name'], d['오류']))
            locations.pop(c['key'], None)
            continue
        locations[c['key']] = {'name': c['name'], 'address': c['address'], 'x': d['x'], 'y': d['y'], '찾은주소': d['찾은주소']}
    OUT.write_text(json.dumps(locations, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'저축은행 좌표 {len(results) - len(failed)}/{len(results)}곳', file=sys.stderr)
    for name, why in failed:
        print(f'  실패 {name}: {why}', file=sys.stderr)


if __name__ == '__main__':
    main()
