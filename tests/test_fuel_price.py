"""오피넷 유가(2026-11-02): 응답 읽기, 하루 1번 받기, 실패 때 마지막 값, 받은 값이 없을 때 None."""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import fuel_price  # noqa: E402

PAYLOAD = {'RESULT': {'OIL': [
    {'TRADE_DT': '20261102', 'PRODCD': 'B034', 'PRODNM': '고급휘발유', 'PRICE': '2396.89'},
    {'TRADE_DT': '20261102', 'PRODCD': 'B027', 'PRODNM': '휘발유', 'PRICE': '1855.56'},
]}}


def at(text):
    return datetime.fromisoformat(text).replace(tzinfo=fuel_price.KST)


class Calls:
    def __init__(self, payload):
        self.payload, self.count = payload, 0

    def __call__(self, key):
        self.count += 1
        return self.payload


def test_parse_reads_gasoline_only():
    assert fuel_price.parse(PAYLOAD) == {'price': 1855.56, 'trade_date': '2026-11-02'}


def test_parse_rejects_bad_shapes():
    assert fuel_price.parse(None) is None
    assert fuel_price.parse({'RESULT': {'OIL': []}}) is None
    bad = {'RESULT': {'OIL': [{'TRADE_DT': '20261102', 'PRODCD': 'B027', 'PRICE': '-'}]}}
    assert fuel_price.parse(bad) is None
    absurd = {'RESULT': {'OIL': [{'TRADE_DT': '20261102', 'PRODCD': 'B027', 'PRICE': '18'}]}}
    assert fuel_price.parse(absurd) is None


def test_fetches_once_per_day(tmp_path):
    path, get = tmp_path / 'fuel.json', Calls(PAYLOAD)
    first = fuel_price.current(path, at('2026-11-02T09:00:00'), key='k', get=get)
    again = fuel_price.current(path, at('2026-11-02T18:00:00'), key='k', get=get)
    assert first == again == {'price': 1855.56, 'trade_date': '2026-11-02', 'status': 'live', 'source': fuel_price.SOURCE}
    assert get.count == 1


def test_failure_keeps_last_value_and_waits_an_hour(tmp_path):
    path = tmp_path / 'fuel.json'
    fuel_price.current(path, at('2026-11-02T09:00:00'), key='k', get=Calls(PAYLOAD))
    down = Calls(None)
    next_day = fuel_price.current(path, at('2026-11-03T09:00:00'), key='k', get=down)
    assert next_day['status'] == 'stale' and next_day['price'] == 1855.56 and next_day['trade_date'] == '2026-11-02'
    fuel_price.current(path, at('2026-11-03T09:30:00'), key='k', get=down)
    assert down.count == 1
    fuel_price.current(path, at('2026-11-03T10:01:00'), key='k', get=down)
    assert down.count == 2


def test_no_value_ever_returns_missing(tmp_path):
    path = tmp_path / 'fuel.json'
    result = fuel_price.current(path, at('2026-11-02T09:00:00'), key='', get=Calls(PAYLOAD))
    assert result == {'price': None, 'trade_date': None, 'status': 'missing', 'source': fuel_price.SOURCE}


def test_key_never_written_to_cache(tmp_path):
    path = tmp_path / 'fuel.json'
    fuel_price.current(path, at('2026-11-02T09:00:00'), key='SECRET-KEY-123', get=Calls(PAYLOAD))
    assert 'SECRET-KEY-123' not in path.read_text(encoding='utf-8')
    assert json.loads(path.read_text(encoding='utf-8'))['fetched_on'] == '2026-11-02'
