"""월 통근비에 쓰는 API 메타데이터. 실제 API·회원 데이터·캐시 DB에 접근하지 않는다."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import commute_transport as ct
import commute_service as service


ORIGIN = {'x': 127.0, 'y': 37.5, 'name': '검증 출발지'}
DEST = {'x': 127.1, 'y': 37.6, 'name': '검증 기업'}


@pytest.mark.parametrize('fare', [None, True, False, -1, float('inf'), float('-inf'), float('nan'), '1500', {}])
def test_invalid_fare_keeps_time_and_unknown_cost(fare):
    r = ct.parse_route({'status': 'OK', 'routes': [{'properties': {'totalTime': 2700, 'fare': {'value': fare}}}]})
    assert r['분'] == 45
    assert r['요금'] is None


@pytest.mark.parametrize('fare', [0, 1500])
def test_explicit_fare_and_selected_transit_route(fare):
    r = ct.parse_route({'status': 'OK', 'routes': [
        {'properties': {'totalTime': 3600, 'fare': {'value': 9999}}},
        {'properties': {'totalTime': 2700, 'fare': {'value': fare}}},
    ]})
    assert r['분'] == 45
    assert r['요금'] == fare


@pytest.mark.parametrize('malformed', [None, '1500', 1500, []])
def test_malformed_fare_object_does_not_discard_time(malformed):
    r = ct.parse_route({'status': 'OK', 'routes': [{'properties': {'totalTime': 2700, 'fare': malformed}}]})
    assert r['분'] == 45
    assert r['요금'] is None


def driving(routes, session=None):
    calls = []
    def get(path, params, key):
        calls.append(path)
        return 200, {'routes': routes}
    state = {} if session is None else session
    result = ct.driving(ORIGIN, DEST, 'fixture', state, get)
    return result, state, calls, get


def test_driving_distance_belongs_to_fastest_time_and_cache_never_requeries():
    r, state, calls, get = driving([
        {'result_code': 0, 'summary': {'duration': 1800, 'distance': 10000}},
        {'result_code': 0, 'summary': {'duration': 1200, 'distance': 20000}},
    ])
    assert (r['minutes'], r['distance_m'], r['distance_km']) == (20, 20000, 20)
    assert ct.driving(ORIGIN, DEST, 'fixture', state, get) == r
    assert calls == ['/v1/directions']


@pytest.mark.parametrize('distance', [None, True, False, -1, float('inf'), float('nan'), '10000'])
def test_missing_or_invalid_distance_never_uses_another_route(distance):
    r, _, _, _ = driving([
        {'result_code': 0, 'summary': {'duration': 1800, 'distance': 10000}},
        {'result_code': 0, 'summary': {'duration': 1200, 'distance': distance}},
    ])
    assert r['minutes'] == 20
    assert r['distance_m'] is None and r['distance_km'] is None


@pytest.mark.parametrize('distance', [0, 12345.678])
def test_driving_distance_preserves_zero_and_precision(distance):
    r, _, _, _ = driving([{'result_code': 0, 'summary': {'duration': 1200, 'distance': distance}}])
    assert r['distance_m'] == distance
    assert r['distance_km'] == distance / 1000


def setup_service(monkeypatch, fare=1500):
    company = {'key': 'general:fixture', 'name': '검증 기업', 'address': '검증 회사 주소',
               'address_source': '검증 자료', 'x': DEST['x'], 'y': DEST['y'], 'api_address': '검증 회사 주소'}
    monkeypatch.setattr(service, 'catalog', lambda _: {company['key']: company})
    monkeypatch.setattr(service, 'load_settings', lambda: {'rule': {'full_min': 30, 'zero_min': 90, 'version': 'fixture'}})
    monkeypatch.setattr(service.commute_cache, 'transit', lambda *args: {'분': 45, '환승': 1, '요금': fare})
    request = {'token': 'request', 'op': 'route', 'targets': [{'key': company['key']}],
               'travel_mode': 'transit', 'include_modes': True, 'consent': True, 'lookup_token': 'lookup', 'origin_index': 0}
    state = {'lookup_token': 'lookup', 'choices': [ORIGIN]}
    return request, state


@pytest.mark.parametrize('mode', ['transit', 'car'])
def test_service_mode_and_top_level_metadata_are_consistent(monkeypatch, mode):
    request, state = setup_service(monkeypatch)
    request['travel_mode'] = mode
    calls = []
    def get(path, params, key):
        calls.append(path)
        return 200, {'routes': [{'result_code': 0, 'summary': {'duration': 2400, 'distance': 12345}}]}
    reply = service.process(request, state, {}, key='fixture', get=get)
    assert 'error' not in reply
    r = reply['rows'][0]
    assert r['modes']['transit']['fare'] == 1500
    assert r['modes']['car']['distance_m'] == 12345
    assert r['modes']['car']['distance_km'] == 12.345
    if mode == 'car':
        assert (r['minutes'], r['score']) == (40, 83.3)
        assert r['fare'] is None
        assert (r['distance_m'], r['distance_km']) == (12345, 12.345)
    else:
        assert (r['minutes'], r['score'], r['fare']) == (45, 75, 1500)
        assert r['distance_m'] is None and r['distance_km'] is None
    assert calls == ['/v1/directions']


@pytest.mark.parametrize('fare', [None, True, -1, float('inf'), '1500', 0])
def test_service_sanitizes_legacy_transit_cache(monkeypatch, fare):
    request, state = setup_service(monkeypatch, fare)
    request['include_modes'] = False
    reply = service.process(request, state, {}, key='fixture', get=lambda *a: pytest.fail('Unexpected API request'))
    r = reply['rows'][0]
    assert (r['minutes'], r['score']) == (45, 75)
    assert r['fare'] == (0 if fare == 0 else None)


def test_manual_time_has_no_invented_fare_or_distance(monkeypatch):
    request, state = setup_service(monkeypatch)
    request.update(op='manual', origin='검증역', include_modes=False)
    request['targets'][0]['minutes'] = 45
    reply = service.process(request, state, {}, key='fixture', get=lambda *a: pytest.fail('Unexpected API request'))
    r = reply['rows'][0]
    assert (r['minutes'], r['score']) == (45, 75)
    assert r['fare'] is None and r['distance_m'] is None and r['distance_km'] is None
