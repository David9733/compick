"""글쓰기 '관련 기업' 자동완성 매칭 규칙 (live-community.js의 matchCompanies)을 node로 확인한다.

실행: .venv/bin/python -m pytest tests/test_post_company_suggest.py -q   (node 필요, 없으면 건너뜀)
"""
from pathlib import Path
import json
import shutil
import subprocess

import pytest

JS = Path(__file__).resolve().parents[1] / 'frontend' / 'live-community.js'
NODE = shutil.which('node')

POOL = [
    {'name': '헥토파이낸셜', 'kind': 'general'},
    {'name': '헥토이노베이션', 'kind': 'general'},
    {'name': 'NHN KCP', 'kind': 'general'},
    {'name': '다날', 'kind': 'general'},
    {'name': 'SBI저축은행', 'kind': 'finance'},
    {'name': 'OK저축은행', 'kind': 'finance'},
    {'name': '웰컴저축은행', 'kind': 'finance'},
    {'name': '한국투자저축은행', 'kind': 'finance'},
    {'name': '페퍼저축은행', 'kind': 'finance'},
    {'name': '애큐온저축은행', 'kind': 'finance'},
    {'name': '다올저축은행', 'kind': 'finance'},
    {'name': '신한저축은행', 'kind': 'finance'},
    {'name': 'KB저축은행', 'kind': 'finance'},
    {'name': '하나저축은행', 'kind': 'finance'},
]

STUB = """
const store = {};
globalThis.window = globalThis; globalThis.addEventListener = () => {};
globalThis.document = {addEventListener() {}, querySelector() { return null; }, querySelectorAll() { return []; }};
globalThis.localStorage = {getItem: k => store[k] ?? null, setItem: (k, v) => { store[k] = v; }, removeItem: k => { delete store[k]; }};
globalThis.setInterval = () => 0;
"""


def match(query, limit=8):
    script = STUB + JS.read_text(encoding='utf-8') + (
        f'\nprocess.stdout.write(JSON.stringify(window.COMPICKLive.matchCompanies({json.dumps(query)}, '
        f'{json.dumps(POOL, ensure_ascii=False)}, {limit}).map(x => x.name)));')
    out = subprocess.run([NODE, '-e', script], capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


pytestmark = pytest.mark.skipif(NODE is None, reason='node 없음')


def test_one_korean_character_matches():
    assert match('헥') == ['헥토이노베이션', '헥토파이낸셜']


def test_partial_word_matches_banks_capped_at_limit():
    got = match('저축')
    assert len(got) == 8 and all('저축은행' in n for n in got)


def test_prefix_matches_rank_before_contains():
    got = match('다')
    assert got[:2] == ['다날', '다올저축은행']


def test_case_and_space_insensitive_latin():
    assert match('nhn') == ['NHN KCP']
    assert match('nhnkcp') == ['NHN KCP']


def test_chosung_query():
    assert match('ㅎㅌ') == ['헥토이노베이션', '헥토파이낸셜']
    assert match('ㅇㅋㅇ') == ['애큐온저축은행']


def test_empty_or_unmatched():
    assert match('') == []
    assert match('   ') == []
    assert match('없는회사') == []
