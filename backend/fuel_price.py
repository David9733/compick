"""오피넷 전국 평균 휘발유 가격 (2026-11-02 승연: 자차 주유비의 1,700원 가정값 대신 실제 평균 유가).

오피넷(한국석유공사) 무료 API avgAllPrice.do에서 휘발유(B027) 전국 평균 가격을 하루 1번 받아 runtime/fuel_price.json에 둔다.
받지 못하면 마지막으로 받은 값을 쓰고, 받은 값이 한 번도 없으면 price=None을 돌려준다(화면은 가정값을 쓰고 그렇게 밝힌다).
키는 OPINET_API_KEY(환경변수 → .env → streamlit secrets → macOS 키체인). 키를 파일·로그·오류 문구에 쓰지 않는다.
"""
import http.client
import json
import os
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import net_tls
from runtime_paths import runtime_file

ROOT = Path(__file__).resolve().parents[1]
KST = timezone(timedelta(hours=9))
URL = 'https://www.opinet.co.kr/api/avgAllPrice.do'
GASOLINE = 'B027'
SOURCE = '오피넷 전국 평균 휘발유 판매가격'
RETRY_AFTER = timedelta(hours=1)  # 받기에 실패하면 1시간 동안 다시 묻지 않는다(화면이 다시 그려질 때마다 기다리지 않게)
TIMEOUT = 5


def load_key(env_path=ROOT / '.env'):
    key = os.environ.get('OPINET_API_KEY', '').strip()
    if not key and Path(env_path).exists():
        for line in Path(env_path).read_text(encoding='utf-8-sig', errors='replace').splitlines():
            if line.strip().startswith('OPINET_API_KEY='):
                key = line.split('=', 1)[1].strip().strip('"').strip("'")
    if key:
        return key
    try:
        import streamlit as st
        key = str(st.secrets.get('OPINET_API_KEY', '')).strip()
        if key:
            return key
    except Exception:          # secrets.toml이 없으면 streamlit이 여러 종류의 예외를 낸다
        pass
    try:
        out = subprocess.run(['security', 'find-generic-password', '-s', 'OPINET_API_KEY', '-w'],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def http_get(key, timeout=TIMEOUT):
    """오피넷 응답 JSON. 실패하면 None. 오류에 URL(키 포함)을 남기지 않는다."""
    url = URL + '?' + urllib.parse.urlencode({'out': 'json', 'code': key})
    try:
        with net_tls.urlopen(url, timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except (OSError, TimeoutError, ValueError, UnicodeDecodeError, http.client.HTTPException):
        return None


def parse(payload):
    """응답에서 휘발유 가격과 거래일. 형식이 다르거나 값이 이상하면 None."""
    try:
        oils = payload['RESULT']['OIL']
    except (KeyError, TypeError):
        return None
    for oil in oils if isinstance(oils, list) else []:
        if not isinstance(oil, dict) or oil.get('PRODCD') != GASOLINE:
            continue
        try:
            price = float(str(oil.get('PRICE', '')).strip())
            day = datetime.strptime(str(oil.get('TRADE_DT', '')).strip(), '%Y%m%d').date().isoformat()
        except ValueError:
            return None
        return {'price': price, 'trade_date': day} if 500 <= price <= 5000 else None
    return None


def _read(path):
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path, data):
    tmp = Path(path).with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)


def current(path=None, now=None, key=None, get=http_get):
    """화면에 보낼 유가. status: live(오늘 받음) · stale(예전에 받은 값) · missing(받은 값 없음)."""
    path = Path(path or runtime_file('fuel_price.json'))
    now = now or datetime.now(KST)
    cache = _read(path)
    today = now.date().isoformat()
    last_try = cache.get('attempted_at')
    recently_failed = bool(last_try) and cache.get('fetched_on') != today and \
        now - datetime.fromisoformat(last_try) < RETRY_AFTER
    if cache.get('fetched_on') != today and not recently_failed:
        key = key if key is not None else load_key()
        got = parse(get(key)) if key else None
        cache = {**cache, 'attempted_at': now.isoformat(timespec='seconds')}
        if got:
            cache = {**cache, **got, 'fetched_on': today}
        try:
            _write(path, cache)
        except OSError:        # 저장에 실패해도 이번 화면에는 받은 값을 쓴다
            pass
    price = cache.get('price')
    if not isinstance(price, (int, float)):
        return {'price': None, 'trade_date': None, 'status': 'missing', 'source': SOURCE}
    return {'price': float(price), 'trade_date': cache.get('trade_date'),
            'status': 'live' if cache.get('fetched_on') == today else 'stale', 'source': SOURCE}
