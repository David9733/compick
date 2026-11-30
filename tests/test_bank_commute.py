"""저축은행 본점 주소(DB 2.10.0)와 시연 출발지 미리 받은 경로(db/commute_prefill.json) 검사."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
import commute_cache  # noqa: E402
import commute_service as cs  # noqa: E402
from data_reports import load_catalog, load_report  # noqa: E402

SNAP = {k: {c['corp_code']: load_report(k, c['corp_code']) for c in load_catalog(k)} for k in ('general', 'finance')}
CATALOG = cs.catalog(SNAP)


def test_banks_get_head_office_address_from_db():
    banks = [c for c in CATALOG.values() if c['kind'] == 'finance']
    assert len(banks) == 79
    with_address = [c for c in banks if c['address']]
    assert len(with_address) >= 78
    assert all(c['address_source'].startswith('첨부 DB, 저축은행중앙회 본점 주소') for c in banks)
    # 번지가 없는 주소는 지어내지 않고 직접 입력으로 남긴다
    assert all(c['address_status'] == 'needs_manual' for c in banks if not c['address'])


def test_bank_address_normalization():
    place = cs._bank_place({'address_status': 'found', 'address_raw': '경상북도 포항시 북구 중흥로321(죽도동)'})
    assert place['address_clean'] == '경상북도 포항시 북구 중흥로 321'
    assert cs._bank_place({'address_status': 'found', 'address_raw': '서울특별시 중구 세종대로 39,10층'})['address_clean'] == '서울특별시 중구 세종대로 39'
    assert cs._bank_place({'address_status': 'found', 'address_raw': '신동해빌딩 1,2,3층'})['address_status'] == 'needs_manual'
    assert cs._bank_place({'address_status': 'missing', 'address_raw': None}) == {}


def test_prefill_routes_are_served_before_api():
    data = json.loads(commute_cache.PREFILL.read_text(encoding='utf-8'))
    assert {o['name'] for o in data['origins']} >= {'서울역', '강남역 2호선'}
    origin = data['origins'][0]
    dest = next(c for c in CATALOG.values() if 'x' in c and f'{commute_cache._key(origin)}>{commute_cache._key(c)}' in data['routes'])

    def no_api(*_):
        raise AssertionError('미리 받은 경로가 있으면 API를 부르지 않아야 해요')

    r = commute_cache.transit(origin, {'x': dest['x'], 'y': dest['y']}, 'k', {}, None, no_api)
    assert r['저장된 결과'] is True and r['분'] > 0
    assert all(v['분'] is not None for v in data['routes'].values())
