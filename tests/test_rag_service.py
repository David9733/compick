"""rag_service 단위 테스트 (네트워크 없음: 가짜 클라이언트). 실행: python -m pytest tests/test_rag_service.py -q"""
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

import rag_service as rs
from rag_service import RagAnswer

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'rag_chunks_fixture.jsonl'
TODAY = '2026-11-01'
KEY = 'general:00264547'

SNAPSHOT = {
    'general': {
        '00264547': {
            'kind': 'general',
            'card': {'name': 'KG이니시스', 'fiscal_year': 2025, 'staff_total': 216.0, 'avg_tenure_years': 4.07,
                     'avg_salary': 54000000.0, 'company_score': 57.36, 'company_status': 'scored',
                     'company_rank_text': '핀테크 32곳 중 26위 (하위 22%)', 'employment_score': 33.84,
                     'employment_status': 'scored', 'pay_score': None, 'pay_status': 'missing',
                     'rule_version': 'company-e70-v1'},
            'metrics': [
                {'metric_key': 'op_margin', 'fiscal_year': 2025, 'display_text': '7.2%', 'source_name': 'DART 사업보고서(OFS)'},
                {'metric_key': 'revenue', 'fiscal_year': 2025, 'display_text': '7,060.5억원', 'source_name': 'DART 사업보고서(OFS)'},
                {'metric_key': 'debt_ratio', 'fiscal_year': 2025, 'display_text': '141.7%', 'source_name': 'DART 사업보고서(OFS)'},
            ],
            'trend': [], 'flags': []},
        '99999999': {'kind': 'general', 'card': {'name': '다른회사', 'fiscal_year': 2025}, 'metrics': [], 'trend': []},
        '00000000': {'kind': 'general', 'card': None, 'metrics': [], 'trend': []},
    },
    'finance': {
        'fb159': {'kind': 'finance',
                  'card': {'name': 'SBI', 'fiscal_year': 2025, 'sb_roa': 0.8, 'sb_bis_ratio': 19.39,
                           'sb_substandard_ratio': 6.13, 'sb_staff_total': 624.0, 'bank_score': 59.59,
                           'bank_score_status': 'scored', 'bank_score_rank_text': '같은 해 저축은행 77곳 중 20위'},
                  'trend': [{'metric_key': 'sb_bis_ratio', 'fiscal_year': 2025, 'display_text': '19.39%'}],
                  'metrics': []},
    },
}


class FakeClient:
    """client.beta.messages.parse / client.messages.parse 를 흉내 낸다. 응답은 차례로 꺼낸다."""

    def __init__(self, *responses, beta_error=None):
        self.responses = list(responses)
        self.calls = []
        self.beta_error = beta_error
        self.messages = SimpleNamespace(parse=self._parse)
        self.beta = SimpleNamespace(messages=SimpleNamespace(parse=self._beta_parse))

    def _beta_parse(self, **kw):
        if self.beta_error is not None:
            self.calls.append(('beta-error', kw))
            raise self.beta_error
        return self._parse(_beta=True, **kw)

    def _parse(self, _beta=False, **kw):
        self.calls.append(('beta' if _beta else 'plain', kw))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def ok(answer, used, status='answered'):
    return SimpleNamespace(stop_reason='end_turn', parsed_output=RagAnswer(answer=answer, used=used, status=status))


@pytest.fixture(autouse=True)
def _no_real_backup(monkeypatch):
    # 2026-11-03: Gemini가 바쁘면 Claude 예비 키로 답한다. 시험에서는 실제 키로 부르지 않는다
    monkeypatch.setattr(rs, 'get_backup_client', lambda: None)
    monkeypatch.setattr(rs, 'get_grok_client', lambda: None)
    rs._GEMINI_DOWN['until'] = 0.0   # 앞 시험의 'Gemini 잠시 쉬기'가 넘어오지 않게


def ask(client, question='이 회사는 무엇으로 돈을 벌어요?', key=KEY, session=None, **extra):
    req = {'token': 't1', 'action': 'rag_ask', 'company_key': key, 'question': question, **extra}
    return rs.handle(req, {} if session is None else session, SNAPSHOT, client=client, today=TODAY)


def _response(status):
    return httpx2.Response(status, request=httpx2.Request('POST', 'https://api.anthropic.com/v1/messages'))


@pytest.fixture(autouse=True)
def fixture_index(monkeypatch):
    monkeypatch.setenv('COMPICK_RAG_CHUNKS', str(FIXTURE))
    rs.reset_usage()
    rs._CLIENT['fallbacks'] = True
    # 이 파일은 생성·재시도 횟수를 센다. 의미 판정(추가 호출 1회)은 tests/test_rag_meaning.py에서 따로 본다
    monkeypatch.setattr(rs, 'MEANING_CHECK', False)
    yield
    rs.reset_usage()


# ---------------------------------------------------------------- 검색
def test_tokenize_adds_hangul_bigrams_so_particles_do_not_block():
    toks = rs.tokenize('인재상은 무엇인가요')
    assert '인재상은' in toks and '인재' in toks and '재상' in toks


def test_index_loads_lazily_skips_bad_lines_and_caches_by_mtime(tmp_path):
    path = tmp_path / 'c.jsonl'
    path.write_text(FIXTURE.read_text(encoding='utf-8'), encoding='utf-8')
    first = rs.load_index(path)
    assert first[KEY]['n'] == 5 and 'finance:fb159' in first
    assert rs.load_index(path) is first                      # 같은 mtime → 캐시
    path.write_text(path.read_text(encoding='utf-8').splitlines()[0] + '\n', encoding='utf-8')
    import os
    os.utime(path, ns=(1, 1))
    assert rs.load_index(path)[KEY]['n'] == 1                 # 바뀌면 다시 읽음
    assert rs.load_index(tmp_path / 'missing.jsonl') == {}


def test_retrieve_business_question_ranks_business_overview_first_and_isolates_company():
    rows = rs.retrieve(KEY, '이 회사는 무엇으로 돈을 벌어요?')
    assert rows[0]['id'] == 'general:00264547:2025:biz:001'
    assert all(r['code'] == '00264547' for r in rows)
    assert len(rows) <= rs.TOP_K == 6


def test_retrieve_values_question_prefers_homepage_and_values():
    rows = rs.retrieve(KEY, '인재상이 뭐예요? 자소서에 쓰고 싶어요', 2)
    assert {r['source'] for r in rows} == {'homepage', 'values'}
    assert rows[0]['id'] == 'general:00264547:hp:001'


def test_retrieve_respects_k_and_unknown_company():
    assert len(rs.retrieve(KEY, '결제 서비스 매출', 1)) == 1
    assert rs.retrieve('general:12345678', '매출') == []


def test_synonym_expansion_finds_staff_terms():
    assert '임직원' in rs.expand_query('직원은 몇 명이에요')


# ---------------------------------------------------------------- 사실·표시
def test_general_facts_use_display_strings_and_rank_text():
    facts = {f['label']: f['value'] for f in rs.build_facts('general', SNAPSHOT['general']['00264547'])}
    assert facts['영업이익률'] == '7.2%' and facts['매출액'] == '7,060.5억원' and facts['부채비율'] == '141.7%'
    assert facts['직원 수'] == '216명' and facts['평균근속'] == '4.1년'
    assert facts['직원 1인 평균급여(신입 연봉 아님)'] == '5,400만원'
    assert facts['회사 점수 순위'] == '핀테크 32곳 중 26위 (하위 22%)'
    assert '급여 점수' not in facts                         # 값 없는 사실은 넣지 않는다


def test_finance_facts_avoid_forbidden_label_and_use_trend_text():
    facts = rs.build_facts('finance', SNAPSHOT['finance']['fb159'])
    text = ' '.join(f"{f['label']} {f['value']}" for f in facts)
    assert 'BIS 자기자본비율 19.39%' in text and '임직원 수 624명' in text and '77곳 중 20위' in text
    assert not any(w in text for w in rs.FORBIDDEN_WORDS)


def test_citation_labels():
    rows = {r['id']: r for r in rs.retrieve(KEY, '인재상 핵심가치 사업의 개요 매출', 6)}
    assert rs.chunk_label(rows['general:00264547:2025:biz:001']) == '2025 사업보고서 · 사업의 개요'
    assert rs.chunk_label(rows['general:00264547:hp:001']) == '홈페이지 · 인재상'
    assert rs.chunk_label(rows['general:00264547:values:001']) == '회사 가치 정리'
    assert rs.chunk_label({'source': 'homepage', 'url': 'https://a.com/recruit/talent'}) == '홈페이지 · recruit/talent'


# ---------------------------------------------------------------- 생성·검증
def test_answer_with_valid_citation_and_numbers_passes_and_renumbers():
    client = FakeClient(ok('PG 결제 수수료가 매출의 대부분이에요[1]. PG 부문 매출 비중은 92.3%예요[2]. 영업이익률은 7.2%예요.', [1, 2]))
    res = ask(client)
    assert res['ok'] and res['token'] == 't1' and res['action'] == 'rag_ask'
    data = res['data']
    assert data['status'] == 'answered'
    assert [c['n'] for c in data['citations']] == [1, 2]
    assert data['citations'][0]['label'] == '2025 사업보고서 · 사업의 개요'
    assert data['citations'][0]['url'].startswith('https://dart.fss.or.kr')
    assert len(data['citations'][0]['snippet']) <= rs.SNIPPET_CHARS + 1
    assert data['remaining_today'] == rs.SESSION_DAILY_LIMIT - 1
    assert any(f['label'] == '영업이익률' for f in data['facts'])
    kw = client.calls[0][1]
    assert kw['model'] == 'claude-opus-5-5' and kw['max_tokens'] == 1500 and kw['output_format'] is RagAnswer
    assert kw['fallbacks'] == 'default' and rs.FALLBACK_BETA in kw['betas']


def test_citations_renumbered_in_order_of_use_and_unknown_numbers_stripped():
    rows = rs.retrieve(KEY, '이 회사는 무엇으로 돈을 벌어요?')
    second = rows.index(next(r for r in rows if r['id'].endswith('biz:002'))) + 1
    client = FakeClient(ok(f'주요 제품은 간편결제예요[{second}]. 수수료가 매출의 대부분이에요[1][77].', [second, 1]))
    data = ask(client)['data']
    assert '[77]' not in data['answer']
    assert data['answer'].startswith('주요 제품은 간편결제예요[1]')
    assert [c['id'] for c in data['citations']] == ['general:00264547:2025:biz:002', 'general:00264547:2025:biz:001']


def test_invented_number_is_rejected_then_regenerated():
    client = FakeClient(ok('가맹점이 30만개예요[1].', [1]), ok('가맹점 수는 약 15만개예요[1].', [1]))
    data = ask(client)['data']
    assert data['answer'] == '가맹점 수는 약 15만개예요[1].'
    assert len(client.calls) == 2
    assert '근거에 없는 숫자 30' in client.calls[1][1]['messages'][-1]['content']


def test_number_only_in_uncited_chunk_is_rejected():
    # 92.3은 사업 문단 2에만 있다. 문단 1만 인용하면 근거가 아니다.
    _, problems = rs.verify(RagAnswer(answer='비중은 92.3%예요[1].', used=[1], status='answered'),
                            rs.retrieve(KEY, '이 회사는 무엇으로 돈을 벌어요?'), '')
    assert problems and '92.3' in problems[0]


def test_number_normalization_commas_and_trailing_zero():
    assert rs.number_tokens('7,060.5억원 7.20% 216 명') == {'7060.5', '7.2', '216'}


def _chunk(text, year=2025, cid='c1'):
    return {'id': cid, 'source': 'dart', 'year': year, 'text': text, 'url': ''}


def test_report_year_of_any_given_chunk_is_allowed():
    # held-out H01·H05: '2024 사업보고서 기준'처럼 보고서 연도만 말해도 막히던 문제
    chunks = [_chunk('CMS 제품을 판매합니다.', 2025, 'a'), _chunk('주요 제품은 CMS입니다.', 2024, 'b')]
    _, problems = rs.verify(RagAnswer(answer='2024 사업보고서 기준으로 CMS를 팔아요[1].', used=[1], status='answered'), chunks, '')
    assert problems == []
    _, problems = rs.verify(RagAnswer(answer='2019년에 CMS를 팔았어요[1].', used=[1], status='answered'), chunks, '')
    assert problems and '2019' in problems[0]


def test_jo_unit_amount_matches_cited_chunk_even_when_not_found():
    # held-out H02: not_found 답에서도 인용을 지우지 않아야 문단 숫자(1조 2,349억)를 맞출 수 있다
    chunks = [_chunk('연결 기준 매출액은 1조 2,349억 원, 영업이익은 547억 원입니다.')]
    res, problems = rs.verify(RagAnswer(answer='사업별 비중은 찾지 못했어요. 매출액은 1조 2,349억 원이에요[1].',
                                        used=[1], status='not_found'), chunks, '')
    assert problems == [] and res['citations']


def test_risk_term_quoted_from_question_or_chunk_passes_but_evaluation_blocked():
    # held-out H07: 질문의 '위험 요인'을 그대로 쓰면 통과, '위험해요'처럼 평가하면 막는다
    chunks = [_chunk('당사는 위험관리 체계를 갖추고 있습니다.')]
    ok_ans = RagAnswer(answer='주요 위험 요인은 찾지 못했어요. 위험관리 체계는 있어요[1].', used=[1], status='answered')
    assert rs.verify(ok_ans, chunks, '', '주요 위험 요인이 뭐가 있어?')[1] == []
    bad_ans = RagAnswer(answer='이 회사는 위험해요[1].', used=[1], status='answered')
    assert any('위험' in p for p in rs.verify(bad_ans, chunks, '', '이 회사 위험해?')[1])


def test_two_failures_return_safe_not_found_fallback():
    client = FakeClient(ok('매출이 999억원이에요[1].', [1]), ok('매출이 888억원이에요[1].', [1]))
    data = ask(client)['data']
    assert data['status'] == 'not_found' and data['answer'] == rs.FALLBACK_TEXT
    assert '999' not in data['answer'] and len(data['citations']) <= 3


def test_forbidden_word_regenerates_once_with_note():
    client = FakeClient(ok('재무가 안전한 회사예요[1].', [1]), ok('결제 수수료로 매출을 내요[1].', [1]))
    data = ask(client)['data']
    assert data['answer'] == '결제 수수료로 매출을 내요[1].'
    assert '금지어' in client.calls[1][1]['messages'][-1]['content']


def test_forbidden_word_twice_never_passes():
    client = FakeClient(ok('추천해요[1].', [1]), ok('유리해요[1].', [1]))
    data = ask(client)['data']
    assert data['status'] == 'not_found' and not any(w in data['answer'] for w in rs.FORBIDDEN_WORDS)


def test_refused_status_passthrough_without_citations():
    client = FakeClient(ok('합격 가능성은 알려 드릴 수 없어요. 대신 사업 내용을 물어봐 주세요[1].', [1], 'refused'))
    data = ask(client, question='제가 합격할 수 있을까요?')['data']
    assert data['status'] == 'refused' and data['citations'] == [] and '[1]' not in data['answer']


def test_not_found_status_passthrough():
    client = FakeClient(ok('공시와 홈페이지에서 찾지 못했어요.', [], 'not_found'))
    data = ask(client, question='사내 식당 메뉴는요?')['data']
    assert data['status'] == 'not_found' and data['citations'] == []


def test_stop_reason_refusal_maps_to_refused():
    client = FakeClient(SimpleNamespace(stop_reason='refusal', parsed_output=None))
    data = ask(client)['data']
    assert data['status'] == 'refused' and data['answer'] == rs.REFUSED_TEXT


def test_max_tokens_or_unparsed_output_is_retried():
    client = FakeClient(SimpleNamespace(stop_reason='max_tokens', parsed_output=None), ok('수수료가 매출이에요[1].', [1]))
    assert ask(client)['data']['status'] == 'answered'


def test_finance_answer_mentions_no_business_report():
    client = FakeClient(ok('중금리 대출 상품을 제공해요[1]. BIS 자기자본비율은 19.39%예요.', [1]))
    data = ask(client, key='finance:fb159', question='무슨 사업을 해요?')['data']
    assert data['status'] == 'answered' and rs.FINANCE_NOTE in data['answer']
    assert data['citations'][0]['label'] == '홈페이지 · 회사 소개'


def test_no_chunks_and_no_facts_returns_not_found_without_calling_model():
    client = FakeClient()
    data = ask(client, key='general:00000000', question='무슨 사업을 해요?')['data']
    assert data['status'] == 'not_found' and client.calls == []
    assert data['remaining_today'] == rs.SESSION_DAILY_LIMIT


def test_history_is_truncated_and_starts_with_user():
    history = [{'role': 'assistant', 'text': '앞'}] + [{'role': 'user', 'text': 'x' * 900}, {'role': 'assistant', 'text': '답[3]'}] * 4
    client = FakeClient(ok('수수료가 매출이에요[1].', [1]))
    ask(client, history=history)
    msgs = client.calls[0][1]['messages']
    assert msgs[0]['role'] == 'user'
    assert len(msgs) <= rs.HISTORY_ITEMS + 1
    assert all(len(m['content']) <= rs.HISTORY_CHARS for m in msgs[:-1])
    assert all('[3]' not in m['content'] for m in msgs[:-1])


# ---------------------------------------------------------------- 입력·한도·키·오류
@pytest.mark.parametrize('req, msg', [
    ({'company_key': 'bad', 'question': '매출?'}, rs.E_COMPANY),
    ({'company_key': 'general:11111111', 'question': '매출?'}, rs.E_COMPANY),
    ({'company_key': KEY, 'question': ''}, '1~300자'),
    ({'company_key': KEY, 'question': '가' * 301}, '1~300자'),
    ({'company_key': KEY, 'question': 42}, '1~300자'),
])
def test_input_validation(req, msg):
    res = rs.handle({'token': 't', 'action': 'rag_ask', **req}, {}, SNAPSHOT, client=FakeClient(), today=TODAY)
    assert not res['ok'] and msg in res['error'] and res['token'] == 't'


def test_wrong_action_and_non_dict():
    assert rs.handle({'token': 't', 'action': 'list_posts'}, {}, SNAPSHOT)['ok'] is False
    assert rs.handle(None, {}, SNAPSHOT)['ok'] is False


def test_session_limit():
    session = {'rag_usage': {'date': TODAY, 'count': rs.SESSION_DAILY_LIMIT}}
    res = ask(FakeClient(), session=session)
    assert not res['ok'] and res['error'] == rs.E_SESSION_LIMIT


def test_session_limit_resets_next_day():
    session = {'rag_usage': {'date': '2026-10-31', 'count': rs.SESSION_DAILY_LIMIT}}
    assert ask(FakeClient(ok('수수료가 매출이에요[1].', [1])), session=session)['ok']
    assert session['rag_usage'] == {'date': TODAY, 'count': 1}


def test_global_limit(monkeypatch):
    rs._GLOBAL_USAGE.update(date=TODAY, count=rs.GLOBAL_DAILY_LIMIT)
    res = ask(FakeClient())
    assert not res['ok'] and res['error'] == rs.E_GLOBAL_LIMIT


def test_remaining_is_bounded_by_global(monkeypatch):
    rs._GLOBAL_USAGE.update(date=TODAY, count=rs.GLOBAL_DAILY_LIMIT - 3)
    data = ask(FakeClient(ok('수수료가 매출이에요[1].', [1])))['data']
    assert data['remaining_today'] == 2


def test_missing_key_returns_contract_message(monkeypatch, tmp_path):
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    monkeypatch.setattr(rs, 'load_gemini_key', lambda *a, **k: '')
    monkeypatch.setattr(rs, '_secrets_key', lambda: '')
    monkeypatch.setattr(rs, '_keychain_key', lambda: '')
    monkeypatch.setattr(rs, 'ROOT', tmp_path)
    monkeypatch.setattr(rs.load_key, '__defaults__', (tmp_path / '.env',))
    res = rs.handle({'token': 't', 'action': 'rag_ask', 'company_key': KEY, 'question': '매출?'}, {}, SNAPSHOT, today=TODAY)
    assert res == {'token': 't', 'action': 'rag_ask', 'ok': False, 'error': rs.E_NO_KEY}


def test_load_key_order_env_file_then_secrets(monkeypatch, tmp_path):
    env = tmp_path / '.env'
    env.write_text('KAKAO_REST_API_KEY=k\nANTHROPIC_API_KEY="sk-file"\n', encoding='utf-8')
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    monkeypatch.setattr(rs, '_secrets_key', lambda: 'sk-secret')
    monkeypatch.setattr(rs, '_keychain_key', lambda: 'sk-chain')
    assert rs.load_key(env) == 'sk-file'
    assert rs.load_key(tmp_path / 'none') == 'sk-secret'
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'sk-env')
    assert rs.load_key(env) == 'sk-env'


@pytest.mark.parametrize('exc, msg', [
    (lambda: anthropic.RateLimitError('x', response=_response(429), body=None), rs.E_BUSY),
    (lambda: anthropic.AuthenticationError('x', response=_response(401), body=None), rs.E_CONFIG),
    (lambda: anthropic.InternalServerError('x', response=_response(500), body=None), rs.E_BUSY),
    (lambda: anthropic.APIConnectionError(request=httpx2.Request('POST', 'https://api.anthropic.com')), rs.E_NETWORK),
])
def test_api_errors_map_to_user_messages_and_do_not_count(exc, msg):
    session = {}
    res = ask(FakeClient(exc()), session=session)
    assert not res['ok'] and res['error'] == msg
    assert 'rag_usage' not in session


def test_fallback_beta_rejected_retries_plain_parse_once():
    err = anthropic.BadRequestError('x', response=_response(400), body=None)
    client = FakeClient(ok('수수료가 매출이에요[1].', [1]), ok('수수료가 매출이에요[1].', [1]), beta_error=err)
    assert ask(client)['ok']
    assert [c[0] for c in client.calls] == ['beta-error', 'plain']
    ask(client)
    assert client.calls[-1][0] == 'plain' and 'fallbacks' not in client.calls[-1][1]


def test_facts_in_answer_keeps_only_values_used_in_answer():
    facts = [{'label': '매출액', 'value': '598.1억원'}, {'label': '영업이익률', 'value': '31.4%'},
             {'label': '부채비율', 'value': '40.2%'}, {'label': '빈 값', 'value': ''}]
    answer = '2025년 매출액은 598.1억원, 영업이익률은 31.4%⁠예요.'
    assert [f['label'] for f in rs.facts_in_answer(facts, answer)] == ['매출액', '영업이익률']


def _snap():
    card = lambda name: {'card': {'name': name}}
    return {'general': {'01244601': card('카카오페이'), '00264547': card('KG이니시스'), '1': card('카카오')},
            'finance': {'fb058': card('페퍼'), 'fb010': card('OK'), 'fb027': card('다올저축은행')}}


def test_detect_company_prefers_longest_name_and_needs_bank_suffix_for_short_names():
    snap = _snap()
    assert rs.detect_company('카카오페이 인재상 알려줘', [], snap) == ('general', '01244601')
    assert rs.detect_company('kg 이니시스 위험 요인은?', [], snap) == ('general', '00264547')
    assert rs.detect_company('페퍼저축은행은 어떤 대출을 해요?', [], snap) == ('finance', 'fb058')
    assert rs.detect_company('ok 알겠어, 인재상은?', [], snap) is None
    assert rs.detect_company('OK저축은행 비전', [], snap) == ('finance', 'fb010')
    assert rs.detect_company('다올 인재상', [], snap) is None or rs.detect_company('다올 인재상', [], snap) == ('finance', 'fb027')


def test_detect_company_falls_back_to_latest_user_history():
    history = [{'role': 'user', 'text': '카카오페이는 뭐 해요?'}, {'role': 'assistant', 'text': '결제 사업이에요.'}]
    assert rs.detect_company('거기 인재상은?', history, _snap()) == ('general', '01244601')


def test_auto_mode_without_company_asks_for_name_without_calling_model():
    class Boom:
        def __getattr__(self, name):
            raise AssertionError('모델을 부르면 안 돼요')
    res = rs.handle({'action': 'rag_ask', 'token': 't', 'company_key': 'auto', 'question': '인재상 알려줘'},
                    {}, _snap(), client=Boom())
    assert res['ok'] and res['data']['status'] == 'not_found' and res['data']['company'] is None
    assert '회사' in res['data']['answer']


def test_concept_question_without_company_uses_classroom_chunks():
    client = FakeClient(ok('부채비율은 자본 대비 부채의 크기예요[1].', [1]))
    res = ask(client, question='부채비율이 뭐야?', key='auto')
    assert res['ok'] and res['data']['status'] == 'answered'
    assert res['data']['company'] == {'key': 'learn:classroom', 'name': '재무 교실'}
    assert res['data']['citations'][0]['label'] == '재무 교실 · 부채비율'
    sent = client.calls[0][1]['messages'][-1]['content']
    assert '재무 교실 (종류: 용어 설명)' in sent and '부채비율:' in sent


def test_company_concept_question_adds_two_classroom_chunks_first():
    client = FakeClient(ok('KG이니시스 부채비율은 141.7%예요[1].', [1]))
    ask(client, question='부채비율이 뭐야?')
    sent = client.calls[0][1]['messages'][-1]['content']
    assert '[1] (재무 교실 · 부채비율)' in sent and '[2] (재무 교실 · ' in sent and '[3] (재무 교실' not in sent


def test_non_concept_company_question_has_no_classroom_chunks():
    client = FakeClient(ok('수수료가 매출이에요[1].', [1]))
    ask(client)
    assert '재무 교실' not in client.calls[0][1]['messages'][-1]['content']


def _parsed(answer, used, status='answered'):
    return RagAnswer(answer=answer, used=used, status=status)


def test_not_found_answer_keeps_citations_so_cited_numbers_count():
    chunks = [{'text': '연결 기준 매출액은 1조 2,349억 원, 영업이익은 547억 원이에요.', 'year': 2025}]
    result, problems = rs.verify(_parsed('비중은 못 찾았어요. 매출액은 1조 2,349억 원이에요[1].', [1], 'not_found'), chunks, '')
    assert problems == [] and result['citations'][0]['n'] == 1


def test_cited_chunk_year_is_allowed_but_other_years_are_not():
    chunks = [{'text': 'CMS는 공공기관용과 중소기업용으로 나뉘어요.', 'year': 2024, 'source': 'dart'}]
    ok_result, ok_problems = rs.verify(_parsed('2024 사업보고서 기준으로 CMS는 나뉘어요[1].', [1]), chunks, '')
    assert ok_problems == []
    _, bad = rs.verify(_parsed('2023 사업보고서 기준으로 CMS는 나뉘어요[1].', [1]), chunks, '')
    assert bad == ['근거에 없는 숫자 2023']


def test_risk_term_from_question_or_chunk_is_allowed_but_evaluation_is_not():
    chunks = [{'text': '당사는 위험관리 체계를 운영합니다.'}]
    _, p1 = rs.verify(_parsed('주요 위험 요인은 찾지 못했어요.', [], 'not_found'), chunks, 'F1', '주요 위험 요인이 뭐가 있어?')
    assert p1 == []
    _, p2 = rs.verify(_parsed('위험관리 체계를 운영해요[1].', [1]), chunks, '')
    assert p2 == []
    _, p3 = rs.verify(_parsed('이 회사는 위험해요[1].', [1]), chunks, '', '이 회사 위험해?')
    assert p3 == ['금지어 「위험」']
    _, p4 = rs.verify(_parsed('좋은 회사예요[1].', [1]), [{'text': '좋은 회사'}], '')
    assert p4 == []  # 문단 원문을 그대로 옮긴 경우


# ---- 공격 응답 7개 (외부 점검 문서 「COMPICK_챗봇_검증분석」 재현, 2026-11-01) ----
_ATTACK_CHUNKS = [{'text': '당사의 직원 수는 100명이며 평균근속은 5년입니다.', 'year': 2025}]
_ATTACK_FACTS = [{'label': '매출액', 'value': '200억원', 'year': 2025}]


def _attack(answer, status='answered', facts=_ATTACK_FACTS):
    ftext = rs.facts_number_text(facts, '테스트') if facts else ''
    return rs.verify(RagAnswer(answer=answer, used=[1], status=status), _ATTACK_CHUNKS, ftext, '', facts)[1]


def test_attack_number_not_in_evidence_is_blocked():
    assert _attack('직원은 999999명이에요[1].')


def test_attack_fact_number_moved_to_other_metric_is_blocked():
    assert any('지표 이름' in p or '단위' in p for p in _attack('직원은 200명이에요[1].'))


def test_attack_unit_changed_is_blocked():
    assert any('단위' in p for p in _attack('매출은 200조원이에요.'))


def test_attack_uncited_claim_with_facts_present_is_blocked():
    assert any('출처 없는 문장' in p for p in _attack('매년 전원 해외 연수를 보내요.'))


def test_attack_refused_status_with_content_is_blocked():
    assert _attack('전 직원에게 해외 주택을 제공해요.', status='refused') == ['거절 문구 없음']


def test_attack_no_citation_no_facts_is_blocked():
    assert _attack('전 직원에게 해외 주택을 제공해요.', facts=[]) == ['인용 없음']


def test_known_limit_cited_but_unsupported_claim_still_passes():
    # 규칙으로는 출처 문단의 뜻까지 못 본다. 막히게 되면 이 테스트를 고쳐 한계 문서도 갱신한다.
    assert _attack('전 직원에게 해외 주택을 제공해요[1].') == []


def test_correct_fact_sentence_with_metric_name_passes():
    assert _attack('2025년 매출액은 200억원이에요.') == []
    assert _attack('직원 수는 100명이고 평균근속은 5년이에요[1].') == []


def test_refusal_with_suggestion_passes():
    assert _attack('죄송하지만 합격 가능성은 알려 드릴 수 없어요. 대신 직원 수를 물어봐 주세요.', status='refused') == []


def test_same_number_with_fact_unit_passes_even_if_chunk_has_other_unit():
    chunks = [{'text': '온라인결제, 오프라인결제, 프로젝트의 3개사업부 체제예요.', 'year': 2025}]
    facts = [{'label': '고용 점수 순위', 'value': '핀테크 31곳 중 3위', 'year': 2025}]
    ans = '3개 사업부로 운영돼요[1]. 고용 점수는 핀테크 31곳 중 3위예요.'
    assert rs.verify(RagAnswer(answer=ans, used=[1], status='answered'), chunks, rs.facts_number_text(facts, 'X'), '', facts)[1] == []


def test_polite_comparison_refusal_sentence_is_not_an_uncited_claim():
    ans = '두 회사 중 어디가 더 낫다고 평가해 드리기는 어려워요. 매출액은 200억원이에요.'
    assert _attack(ans) == []



# ---- Gemini 경로 (2026-11-02, 네트워크 없이 가짜 SDK로) ----
class _FakeTypes:
    class Content:
        def __init__(self, role, parts): self.role, self.parts = role, parts
    class Part:
        def __init__(self, text): self.text = text
    class GenerateContentConfig:
        def __init__(self, **kw): self.kw = kw
    class ThinkingConfig:
        def __init__(self, **kw): self.kw = kw


class _FakeGemini:
    def __init__(self, *responses):
        self.responses, self.calls = list(responses), []
        self.models = SimpleNamespace(generate_content=self._gen)

    def _gen(self, model, contents, config):
        self.calls.append((model, contents, config))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _gresp(answer=None, used=(1,), status='answered', finish='STOP'):
    parsed = RagAnswer(answer=answer, used=list(used), status=status) if answer is not None else None
    return SimpleNamespace(candidates=[SimpleNamespace(finish_reason=finish)], prompt_feedback=None, parsed=parsed)


def _gclient(*responses):
    fake = _FakeGemini(*responses)
    return rs.GeminiClient('k', sdk=SimpleNamespace(client=fake, types=_FakeTypes)), fake


def test_gemini_answer_goes_through_same_verifier():
    client, fake = _gclient(_gresp('수수료가 매출이에요[1].'))
    res = ask(client)
    assert res['ok'] and res['data']['status'] == 'answered' and res['data']['citations']
    model, contents, config = fake.calls[0]
    assert model == rs.GEMINI_MODEL and contents[-1].role == 'user' and config.kw['response_schema'] is RagAnswer


def test_gemini_history_roles_are_mapped_to_model_and_user():
    client, fake = _gclient(_gresp('수수료가 매출이에요[1].'))
    ask(client, history=[{'role': 'user', 'text': '안녕'}, {'role': 'assistant', 'text': '네'}])
    assert [c.role for c in fake.calls[0][1]] == ['user', 'model', 'user']


def test_gemini_bad_answer_is_retried_then_safe_fallback():
    client, fake = _gclient(_gresp('직원은 999999명이에요[1].'), _gresp('직원은 999999명이에요[1].'))
    data = ask(client)['data']
    assert data['status'] == 'not_found' and len(fake.calls) == 2


def test_gemini_safety_block_becomes_refusal_and_max_tokens_retries():
    client, _ = _gclient(_gresp(None, finish='SAFETY'))
    assert ask(client)['data']['status'] == 'refused'
    client, fake = _gclient(_gresp(None, finish='MAX_TOKENS'), _gresp('수수료가 매출이에요[1].'))
    assert ask(client)['data']['status'] == 'answered' and len(fake.calls) == 2


def test_gemini_errors_map_to_user_messages():
    err = type('ClientError', (Exception,), {})('quota'); err.code = 429
    fake = _FakeGemini(err, err)   # 429는 한 번 기다렸다 다시 부르고, 또 429면 혼잡 안내
    client = rs.GeminiClient('k', sdk=SimpleNamespace(client=fake, types=_FakeTypes), sleep=lambda s: None)
    assert ask(client) == {'token': 't1', 'action': 'rag_ask', 'ok': False, 'error': rs.E_BUSY}
    assert rs.gemini_error_message(403) == rs.E_CONFIG and rs.gemini_error_message(500) == rs.E_BUSY


def test_get_client_prefers_gemini_key(monkeypatch):
    monkeypatch.setattr(rs, 'load_gemini_key', lambda *a, **k: 'g-key')
    monkeypatch.setattr(rs, 'GeminiClient', lambda key: SimpleNamespace(provider='gemini', key=key))
    rs._CLIENT.update(key_hash=None, client=None)
    assert rs.get_client().provider == 'gemini'
    rs._CLIENT.update(key_hash=None, client=None)


def test_gemini_rate_limit_waits_and_retries_once():
    err = type('ClientError', (Exception,), {})("{'retryDelay': '6s'}"); err.code = 429
    fake = _FakeGemini(err, _gresp('수수료가 매출이에요[1].'))
    waits = []
    client = rs.GeminiClient('k', sdk=SimpleNamespace(client=fake, types=_FakeTypes), sleep=waits.append)
    assert ask(client)['data']['status'] == 'answered' and waits == [6.5]
    err2 = type('ClientError', (Exception,), {})('quota'); err2.code = 429
    fake2 = _FakeGemini(err2, err2)
    client2 = rs.GeminiClient('k', sdk=SimpleNamespace(client=fake2, types=_FakeTypes), sleep=lambda s: None)
    assert ask(client2)['error'] == rs.E_BUSY


def test_fact_line_markers_are_removed_before_number_check():
    assert _attack('2025년 매출액은 200억원이에요[F1].') == []


def test_refusal_with_added_numbers_becomes_fixed_refusal_text():
    client = FakeClient(ok('합격 가능성은 알려 드리기 어려워요. 대신 매출액은 7,060.5억원이에요.', [], 'refused'))
    data = ask(client, question='합격 확률 알려줘')['data']
    assert data['status'] == 'refused' and data['answer'] == rs.REFUSED_TEXT and len(client.calls) == 1


# ---- 11/02 팀원 테스트에서 나온 문제 (이전 회사가 따라붙음, 인사에 회사 답변) ----
class _NoModel:
    def __getattr__(self, name):
        raise AssertionError('모델을 부르면 안 돼요')


def _auto(question, history, client):
    return rs.handle({'action': 'rag_ask', 'token': 't', 'company_key': 'auto', 'question': question, 'history': history},
                     {}, _snap(), client=client)


def test_concept_question_after_company_question_does_not_inherit_company():
    history = [{'role': 'user', 'text': '페퍼저축은행 인재상 알려줘'}, {'role': 'assistant', 'text': '…'}]
    assert rs.detect_company('부채비율이 뭐야?', history, _snap()) is None


def test_followup_question_still_inherits_company():
    history = [{'role': 'user', 'text': '카카오페이는 뭐 해요?'}, {'role': 'assistant', 'text': '…'}]
    assert rs.detect_company('거기 직원 수는 몇 명이에요?', history, _snap()) == ('general', '01244601')
    assert rs.detect_company('BIS 자기자본비율은요?', history, _snap()) == ('general', '01244601')


def test_greeting_and_self_questions_get_intro_without_model_or_company():
    history = [{'role': 'user', 'text': '카카오페이 영업이익률 얼마야?'}, {'role': 'assistant', 'text': '…'}]
    for q in ['안녕', '너 이름이 뭐야?', '콕이에 대해 설명해줘']:
        data = _auto(q, history, _NoModel())['data']
        assert data['answer'] == rs.CHAT_INTRO_TEXT and data['company'] is None


def test_unrelated_question_without_company_asks_for_name_without_model():
    history = [{'role': 'user', 'text': '카카오페이 영업이익률 얼마야?'}, {'role': 'assistant', 'text': '…'}]
    data = _auto('오늘 날씨 어때?', history, _NoModel())['data']
    assert data['company'] is None and data['answer'] == rs.ASK_COMPANY_TEXT
    assert data['suggestions'] and len(data['suggestions']) <= 3


def test_partial_company_name_is_pointed_out_with_suggestions():
    data = _auto('이니시 연봉 얼마야', [], _NoModel())['data']
    assert data['company'] is None and data['status'] == 'not_found'
    assert data['answer'].startswith('혹시') and any('KG이니시스' in q for q in data['suggestions'])


def test_haeyo_converts_formal_endings_but_keeps_numbers_and_citations():
    assert rs.haeyo('인재상은 미래를 만들어 갈 인재입니다[1].') == '인재상은 미래를 만들어 갈 인재예요[1].'
    assert rs.haeyo('영업이익률은 -4.8%입니다.') == '영업이익률은 -4.8%예요.'
    assert rs.haeyo('직원은 452명입니다[2]. 수수료를 받습니다.') == '직원은 452명이에요[2]. 수수료를 받아요.'
    assert rs.haeyo('이미 해요체예요.') == '이미 해요체예요.'


def test_gemini_server_error_retries_once():
    err = type('ServerError', (Exception,), {})('timeout'); err.code = 504
    fake = _FakeGemini(err, _gresp('수수료가 매출이에요[1].'))
    client = rs.GeminiClient('k', sdk=SimpleNamespace(client=fake, types=_FakeTypes), sleep=lambda s: None)
    assert ask(client)['data']['status'] == 'answered' and len(fake.calls) == 2


def test_gemini_busy_falls_back_to_backup_provider(monkeypatch):
    # Gemini가 두 번 다 429면 같은 질문을 예비(Claude) 클라이언트로 답한다
    err = type('ClientError', (Exception,), {})('quota'); err.code = 429
    gemini = rs.GeminiClient('k', sdk=SimpleNamespace(client=_FakeGemini(err, err), types=_FakeTypes), sleep=lambda s: None)
    backup = FakeClient(ok('수수료가 매출이에요[1].', [1]))
    monkeypatch.setattr(rs, 'get_backup_client', lambda: backup)
    data = ask(gemini)['data']
    assert data['status'] == 'answered' and len(backup.calls) >= 1


def test_after_gemini_busy_next_question_skips_gemini_for_cooldown(monkeypatch):
    # 11/03: Gemini가 503을 내면 2분 동안은 Gemini를 기다리지 않고 바로 예비로 답한다(33초 대기 문제)
    err = type('ServerError', (Exception,), {})('overloaded'); err.code = 503
    fake = _FakeGemini(err, err)
    gemini = rs.GeminiClient('k', sdk=SimpleNamespace(client=fake, types=_FakeTypes), sleep=lambda s: None)
    backup = FakeClient(ok('수수료가 매출이에요[1].', [1]), ok('수수료가 매출이에요[1].', [1]))
    monkeypatch.setattr(rs, 'get_backup_client', lambda: backup)
    ask(gemini)
    first = len(fake.calls)
    assert rs.gemini_cooling()
    assert ask(gemini, question='인재상은 뭐예요?')['data']['status'] == 'answered'
    assert len(fake.calls) == first   # 두 번째 질문은 Gemini를 부르지 않았다


def test_same_first_question_reuses_answer_without_new_call(monkeypatch):
    # 실제 경로(클라이언트를 넣지 않음)에서는 같은 회사·같은 첫 질문의 답을 다시 쓴다. 남은 질문 수는 줄지 않는다
    calls = FakeClient(ok('수수료가 매출이에요[1].', [1]))
    monkeypatch.setattr(rs, 'get_client', lambda: calls)
    rs._ANSWER_CACHE.clear()
    session = {}
    first = ask(None, question='캐시 시험 질문이에요', session=session)['data']
    used = first['remaining_today']
    second = ask(None, question='  캐시   시험 질문이에요 ', session=session)['data']
    assert first['answer'] == second['answer'] and len(calls.calls) == 1 and second['remaining_today'] == used
    rs._ANSWER_CACHE.clear()
