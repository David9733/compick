"""시연용 출발지(서울역·강남역)에서 모든 회사까지 대중교통 시간을 미리 받아 db/commute_prefill.json에 둔다 (2026-10-31).

앱(commute_cache.get)은 이 파일을 먼저 보고, 없을 때만 카카오 API를 부른다. 그래서 배포 서버에 키가 없거나
여러 사람이 동시에 들어와도 시연 경로는 바로 나온다. 결과는 출발 시각을 반영하지 않는 대중교통 시간이다.
이미 runtime/commute_cache.sqlite에 있는 조합은 다시 부르지 않는다. 카카오 키는 화면·파일에 쓰지 않는다.
  .venv/bin/python tools/prefill_commute.py
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
import commute_cache  # noqa: E402
import commute_service as cs  # noqa: E402
import commute_transport as transport  # noqa: E402
from data_reports import load_catalog, load_report  # noqa: E402

OUT = commute_cache.PREFILL
# (검색어, 앱이 보여 주는 후보 이름) — 사용자가 이 후보를 고르면 미리 받은 결과를 쓴다
ORIGINS = [('서울역', '서울역'), ('서울역', '서울역 1호선'), ('서울역', '서울역 4호선'), ('강남역', '강남역 2호선')]
WORKERS = 6


def main():
    key = cs.api_key()
    if not key:
        raise SystemExit('카카오 키가 없어요(.env KAKAO_REST_API_KEY).')
    origins = []
    for text, name in ORIGINS:
        found = next((p for p in cs.search_origin(text, key) if p['name'] == name), None)
        if not found:
            raise SystemExit(f'출발지 후보 "{name}"을 찾지 못했어요.')
        origins.append({k: found[k] for k in ('name', 'x', 'y')})
    snap = {k: {c['corp_code']: load_report(k, c['corp_code']) for c in load_catalog(k)} for k in ('general', 'finance')}
    dests = [{'x': c['x'], 'y': c['y'], 'name': c['name']} for c in cs.catalog(snap).values() if 'x' in c]
    pairs = [(o, d) for o in origins for d in dests]

    def one(pair):
        o, d = pair
        hit = commute_cache.get(o, d)
        if hit:
            return pair, {k: hit[k] for k in ('분', '환승', '요금', '종류', '조회시각')}, False
        return pair, transport.transit(o, d, key, {}), True

    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(one, pairs))
    routes, failed, called = {}, [], 0
    for (o, d), r, was_called in results:
        called += was_called
        if '오류' in r or r.get('분') is None:
            failed.append((o['name'], d['name'], r.get('오류', '시간 없음')))
            continue
        routes[f'{commute_cache._key(o)}>{commute_cache._key(d)}'] = {k: r.get(k) for k in ('분', '환승', '요금', '종류', '조회시각')}
    OUT.write_text(json.dumps({'generated_at': datetime.now().isoformat(timespec='seconds'), 'origins': origins,
                               'note': '대중교통, 출발 시각 미반영. tools/prefill_commute.py', 'routes': routes},
                              ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(f'경로 {len(routes)}/{len(pairs)} 저장 (API 호출 {called}번)', file=sys.stderr)
    for o, d, why in failed:
        print(f'  없음 {o} → {d}: {why}', file=sys.stderr)


if __name__ == '__main__':
    main()
