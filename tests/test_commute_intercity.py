"""시외 출퇴근 (2026-11-04): 카카오 대중교통이 NO_RESULTS면 결과가 비지 않게 자차 길찾기로 계산한다."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))
import commute_cache  # noqa: E402
import commute_service as cs  # noqa: E402

SNAP = json.loads((ROOT / 'frontend/data/snapshot.json').read_text(encoding='utf-8'))
ORIGIN = {'name': '강남역', 'x': 127.02, 'y': 37.49}


def _key(name):
    return next(k for k, c in cs.catalog(SNAP).items() if c['name'].startswith(name))


def _route(monkeypatch, tmp_path, transit, driving):
    monkeypatch.setattr(commute_cache, 'transit', lambda *a, **k: transit)
    monkeypatch.setattr(cs.transport, 'driving', lambda *a, **k: driving)
    session = {'lookup_token': 't', 'choices': [ORIGIN]}
    return cs.process({'token': 'r', 'op': 'route', 'consent': True, 'lookup_token': 't', 'origin_index': 0,
                       'targets': [{'key': _key('우리')}], 'travel_mode': 'transit'}, session, SNAP, key='k',
                      get=lambda *a, **k: (200, {'documents': [{'x': '129', 'y': '35', 'address_name': '부산'}]}))


def test_no_transit_route_falls_back_to_driving(monkeypatch, tmp_path):
    out = _route(monkeypatch, tmp_path, {'오류': cs.transport.ROUTE_STATUS['NO_RESULTS']},
                 {'minutes': 260.0, 'distance_m': 390000, 'distance_km': 390.0, 'source': '카카오모빌리티 자동차 길찾기'})
    row = out['results'][0] if 'results' in out else out['rows'][0]
    assert 'error' not in row and row['minutes'] == 260.0 and row['score'] == 0
    assert row['transit_fallback'] is True and '자차' in row['source']


def test_other_transit_errors_stay_errors(monkeypatch, tmp_path):
    out = _route(monkeypatch, tmp_path, {'오류': '출발지 근처 정류장·역 없음'}, {'minutes': 10.0})
    row = out['results'][0] if 'results' in out else out['rows'][0]
    assert row['error'] and row['minutes'] is None


def test_no_route_and_no_driving_keeps_error(monkeypatch, tmp_path):
    out = _route(monkeypatch, tmp_path, {'오류': cs.transport.ROUTE_STATUS['NO_RESULTS']}, {'error': '자차 경로를 확인하지 못했습니다.'})
    row = out['results'][0] if 'results' in out else out['rows'][0]
    assert row['error']


def test_every_company_has_an_address():
    # 동양저축은행은 중앙회 주소가 건물 이름뿐이라 지번 주소로 찾는다
    missing = [c['name'] for c in cs.catalog(SNAP).values() if not c['address']]
    assert missing == []
