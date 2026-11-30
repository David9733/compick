"""출발지 입력 검사 (2026-10-29: 상세 주소·주변 건물도 받는다). 실행: .venv/bin/python -m pytest tests/test_commute_origin.py -q"""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
import commute_cache  # noqa: E402
import commute_service  # noqa: E402
import commute_transport as ct  # noqa: E402


def test_detailed_addresses_and_landmarks_pass():
    for text in ('서울 마포구 월드컵북로 396', '경기 성남시 분당구 정자동 178-1', '래미안 아파트', '강남역 2호선', '서교동', 'IFC몰'):
        assert ct.origin_problem(text) == '', text


def test_links_symbols_and_empty_are_rejected():
    for text in ('', ' ', '가', 'https://evil.example', 'a@b.com', '<script>', '서울' * 60):
        assert ct.origin_problem(text), text


def test_detailed_origin_never_goes_to_disk_cache():
    # 상세 주소 출발지는 공개 출발지(역·동 이름)가 아니라 캐시에 쓰지 않는다
    assert not commute_cache.public_origin({'name': '서울 마포구 월드컵북로 396', 'x': 126.9, 'y': 37.5})


def test_detailed_unit_numbers_are_stripped_before_search():
    # 2026-10-30: 동·호수·층까지 넣어도 찾는다. 검색에는 건물 주소까지만 쓴다
    cases = {'서울 마포구 월드컵북로 396 101동 1203호': '서울 마포구 월드컵북로 396', '월드컵북로 396, 1203호': '월드컵북로 396',
             '래미안 아파트 102동 1501호': '래미안 아파트', '역삼동 123-4 3층': '역삼동 123-4', '서교동(홍대입구)': '서교동', '강남역 2호선': '강남역 2호선'}
    for raw, want in cases.items():
        assert ct.search_text(raw) == want, raw


def test_search_origin_sends_stripped_query_and_accepts_buildings():
    import commute_service as cs
    sent = []

    def fake_get(path, params, key):
        sent.append(params['query'])
        if path.endswith('address.json'):
            return 200, {'documents': [{'address_name': '서울 마포구 상암동 1601', 'road_address_name': '서울 마포구 월드컵북로 396',
                                        'address_type': 'ROAD_ADDR', 'x': '126.89', 'y': '37.58'}]}
        return 200, {'documents': [{'place_name': '누리꿈스퀘어', 'address_name': '서울 마포구 상암동 1605', 'x': '126.891', 'y': '37.581',
                                    'category_group_code': '', 'category_name': '부동산 > 빌딩'}]}
    got = cs.search_origin('서울 마포구 월드컵북로 396 101동 1203호', 'k', get=fake_get)
    assert sent == ['서울 마포구 월드컵북로 396', '서울 마포구 월드컵북로 396']
    assert {p['name'] for p in got} >= {'서울 마포구 상암동 1601', '누리꿈스퀘어'}


def test_missing_key_message_says_which_setting_to_add(monkeypatch):
    monkeypatch.setattr(commute_service, 'api_key', lambda: '')
    monkeypatch.setattr(commute_service, 'catalog', lambda snapshot: {})

    reply = commute_service.process({'token': 't', 'op': 'suggest', 'consent': True, 'origin': '강남역'}, {}, {})

    assert 'KAKAO_REST_API_KEY' in reply['error']
    assert '.env' in reply['error']


@pytest.mark.parametrize('payload', [
    '﻿KAKAO_REST_API_KEY=abc123\n'.encode('utf-8'),
    '# 카카오 키\nKAKAO_REST_API_KEY=abc123\n'.encode('cp949'),
])
def test_env_file_saved_by_windows_notepad_still_gives_key(monkeypatch, tmp_path, payload):
    monkeypatch.delenv('KAKAO_REST_API_KEY', raising=False)
    env_file = tmp_path / '.env'
    env_file.write_bytes(payload)

    assert ct.load_key(env_file) == 'abc123'


def test_origin_status_line_is_not_removed_by_copy_cleanup():
    """design-polish가 지우는 문구를 상태 줄에 쓰면 줄이 사라져 오류 안내가 보이지 않는다."""
    commute_js = (Path(__file__).resolve().parents[1] / 'frontend' / 'commute.js').read_text(encoding='utf-8')

    assert '주소나 장소를 입력하면 관련 주소 목록이 표시됩니다.' not in commute_js
