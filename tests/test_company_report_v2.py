"""기업분석 보고서 v2 순수 함수 테스트 (경쟁사 선정, 분포 위치, 뉴스 요약, TOWS, 용어 선택, 지원동기 템플릿)."""
from datetime import datetime, timezone
import pytest

from company_report import v2

NOW = datetime(2026, 10, 29, 3, 0, tzinfo=timezone.utc)


# ---------- 분포 위치 ----------
def test_position_counts_ties_as_same_rank_and_respects_direction():
    values = [10, 20, 20, 40]
    assert v2.position(values, 40, higher_is_better=True) == (1, 4)
    assert v2.position(values, 20, higher_is_better=True) == (2, 4)
    assert v2.position(values, 10, higher_is_better=False) == (1, 4)


def test_position_ignores_missing_values_and_missing_target():
    assert v2.position([None, 5, 7], 5, True) == (2, 2)
    assert v2.position([1, 2], None, True) is None


def test_quartile_needs_four_companies():
    assert v2.quartile(1, 4) == 'top'
    assert v2.quartile(4, 4) == 'bottom'
    assert v2.quartile(2, 4) is None
    assert v2.quartile(1, 3) is None


# ---------- 경쟁사 ----------
ROWS = [
    {'code': 'T', 'group': 'A', 'size': 100},
    {'code': 'a1', 'group': 'A', 'size': 90},
    {'code': 'a2', 'group': 'A', 'size': 1000},
    {'code': 'a3', 'group': 'A', 'size': 120},
    {'code': 'a4', 'group': 'A', 'size': None},
    {'code': 'b1', 'group': 'B', 'size': 101},
]


def test_peers_use_same_group_when_three_or_more_and_sort_by_log_size():
    peers, scope = v2.select_peers('T', ROWS)
    assert [p['code'] for p in peers] == ['a1', 'a3', 'a2']
    assert scope == 'group'


def test_peers_fall_back_to_whole_set_when_group_too_small():
    rows = [r for r in ROWS if r['code'] != 'a2']
    peers, scope = v2.select_peers('T', rows)
    assert scope == 'all'
    assert [p['code'] for p in peers] == ['b1', 'a1', 'a3']


def test_peers_empty_when_target_size_missing():
    rows = [dict(r, size=None) if r['code'] == 'T' else r for r in ROWS]
    assert v2.select_peers('T', rows) == ([], 'no_size')


def test_peers_without_group_use_all():
    rows = [dict(r, group=None) for r in ROWS]
    peers, scope = v2.select_peers('T', rows)
    assert scope == 'all' and len(peers) == 3 and 'a4' not in [p['code'] for p in peers]


# ---------- 뉴스 ----------
def item(i, days_ago, topic='other', url=None, title=None):
    t = NOW.timestamp() - days_ago * 86400
    return {'id': str(i), 'title': title or f'제목 {i}', 'url': url or f'https://n/{i}', 'source': '언론',
            'published_at': datetime.fromtimestamp(t, timezone.utc).isoformat(), 'topic': topic}


def test_news_summary_window_counts_and_top_five():
    items = [item(1, 1, 'risk'), item(2, 2, 'deal'), item(3, 3, 'deal'), item(4, 40, 'risk'),
             item(5, 4), item(6, 5, 'product'), item(7, 6, 'hiring'), item(8, 7, 'deal', url='https://n/2')]
    s = v2.summarize_news(items, NOW)
    assert s['total'] == 6  # 40일 전 제외, 같은 URL 중복 제외
    assert s['by_topic'][0] == ('deal', '제휴', 2)
    assert [x['id'] for x in s['top']] == ['1', '2', '3', '5', '6']
    assert s['top'][0]['date'] == '2026-10-28'


def test_news_summary_empty():
    s = v2.summarize_news([], NOW)
    assert s['total'] == 0 and s['top'] == [] and s['by_topic'] == []


def test_news_summary_skips_bad_dates():
    s = v2.summarize_news([{'title': 'x', 'url': 'u', 'published_at': None, 'topic': 'risk'}], NOW)
    assert s['total'] == 0


# ---------- TOWS ----------
def test_tows_rules_cite_basis():
    metrics = [
        {'label': '영업이익률', 'display': '20.0%', 'rank': 1, 'n': 30, 'year': 2025},
        {'label': '부채비율', 'display': '300.0%', 'rank': 28, 'n': 30, 'year': 2025},
        {'label': 'ROA', 'display': '3.0%', 'rank': 15, 'n': 30, 'year': 2025},
    ]
    news = [item(1, 1, 'deal', title='A사와 제휴'), item(2, 2, 'risk', title='과징금 부과'),
            item(3, 3, 'market', title='주가 급등')]
    flags = [{'level': 'caution', 'message': '유동비율 100% 미만'}, {'level': 'info', 'message': '참고 문구'}]
    t = v2.build_tows(metrics, v2.summarize_news(news, NOW)['items'], flags, group_label='핀테크')
    assert [x['basis'] for x in t['S']] == ['영업이익률 20.0% (2025년, 핀테크 30곳 중 1위)']
    assert [x['basis'] for x in t['W']] == ['부채비율 300.0% (2025년, 핀테크 30곳 중 28위)']
    assert len(t['O']) == 1 and 'A사와 제휴' in t['O'][0]['basis']
    assert len(t['T']) == 2 and any('과징금' in x['basis'] for x in t['T'])
    assert all(x['basis'] for q in 'STWO' for x in t[q])


def test_tows_empty_inputs():
    t = v2.build_tows([], [], [], group_label='저축은행')
    assert t == {'S': [], 'W': [], 'O': [], 'T': [], 'combos': []}


# ---------- 용어 ----------
def test_glossary_selects_only_terms_in_text_keeping_order():
    picked = v2.select_glossary('ROA와 BIS 비율, 고정이하여신비율을 봤어요. PG 사업')
    terms = [g['term'] for g in picked]
    assert 'ROA' in terms and '고정이하여신비율' in terms and 'PG' in terms
    assert 'VAN' not in terms and '예대율' not in terms
    assert terms == [g['term'] for g in v2.GLOSSARY if g['term'] in terms]


def test_glossary_definitions_have_text():
    assert all(g['definition'] and g['triggers'] for g in v2.GLOSSARY)


# ---------- 지원동기 템플릿 ----------
def test_motivation_template_uses_name_and_up_to_three_facts():
    text = v2.motivation_template('쿠콘', ['a', 'b', 'c', 'd'])
    assert '쿠콘' in text and 'a' in text and 'c' in text and 'd' not in text


def test_motivation_template_without_facts_still_marks_blank():
    assert '[' in v2.motivation_template('쿠콘', [])


def test_tows_threat_skips_award_or_support_headlines():
    news = [item(1, 1, 'risk', title='전세사기 피해자 지원 적금 기획, 국무총리상 수상'),
            item(2, 2, 'risk', title='저축은행 과징금 부과')]
    t = v2.build_tows([], v2.summarize_news(news, NOW)['items'], [], group_label='저축은행')
    assert len(t['T']) == 1 and '과징금' in t['T'][0]['basis']


def test_interview_block_lists_public_questions_by_type_with_https_sources_only():
    # 2026-10-30: 공개 웹에서 확인한 면접 질문을 유형별로 보이고, https 출처만 링크로 단다
    from company_report.v2_html import interview_block
    d = {'meta': {'company': '테스트<회사>'}, 'interview': {'checked_at': '2026-10-30', 'questions': [
        {'q': '지원동기는?', 'type': '인성', 'year': 2024, 'source_title': '블로그', 'source_url': 'https://example.com/a'},
        {'q': '신용평가에서 무엇을 보나요?', 'type': '직무', 'year': None, 'source_title': '나쁜링크', 'source_url': 'javascript:alert(1)'},
    ]}}
    html = interview_block(d)
    assert '공개된 면접 질문 (2개)' in html and '(2026-10-30 기준)' in html
    assert html.index('지원동기는?') < html.index('신용평가에서')
    assert '<a href="https://example.com/a" target="_blank" rel="noopener noreferrer">블로그</a>' in html and 'javascript:' not in html
    assert '2024년 면접' in html and '테스트&lt;회사&gt;' not in html  # 회사명은 검색 링크에만 인코딩돼 들어감
    assert 'jobplanet.co.kr/search?query=' in html


def test_interview_block_without_questions_says_so():
    from company_report.v2_html import interview_block
    html = interview_block({'meta': {'company': '회사'}, 'interview': {'questions': []}})
    assert '아직 없어요' in html and '<ul class="iq">' not in html


def test_interview_questions_filters_bad_rows(tmp_path, monkeypatch):
    import json
    from company_report import v2_doc
    f = tmp_path / 'iq.json'
    f.write_text(json.dumps({'checked_at': '2026-10-30', 'general': {'001': {'questions': [
        {'q': '좋은 행', 'type': '인성', 'source_url': 'https://a.kr'},
        {'q': '유형 이상', 'type': '잡담', 'source_url': 'https://a.kr'},
        {'q': '출처 없음', 'type': '직무', 'source_url': 'http://a.kr'}]}}}, ensure_ascii=False))
    monkeypatch.setattr(v2_doc, 'INTERVIEW_FILE', f)
    v2_doc._interview_data.cache_clear()
    try:
        got = v2_doc.interview_questions('general', '001')
        assert [q['q'] for q in got['questions']] == ['좋은 행']
        assert v2_doc.interview_questions('finance', 'x')['questions'] == []
    finally:
        v2_doc._interview_data.cache_clear()


def test_swot_police_probe_headline_is_threat_not_opportunity():
    # 2026-10-30 승연 제보: '허위 평가서 … 경찰 수사 … 대출' 기사가 '사업 관련 보도'로 기회 칸에 들어갔다
    from news_service import topic_of
    title = "한국기업평가 자회사, 기업은행에 허위 평가서 제공 혐의로 경찰 수사…대출금액 '1000억'"
    assert topic_of(title) == 'risk'
    news = [item(1, 1, 'product', title=title), item(2, 2, 'product', title='신규 결제 서비스 출시'),
            item(3, 3, 'product', title='대출 금리 안내')]
    t = v2.build_tows([], v2.summarize_news(news, NOW)['items'], [], group_label='핀테크')
    assert [x['basis'] for x in t['T']] and '경찰 수사' in t['T'][0]['basis']
    assert not any('경찰' in x['basis'] for x in t['O'])
    assert [x['t'] for x in t['O']] == ['사업: 신규 결제 서비스 출시']  # '대출 금리 안내'처럼 새 사업 신호 없는 기사는 빼기


def test_swot_weakness_falls_back_to_lowest_ranked_metrics_and_strengths_are_capped():
    ranks = [1, 2, 3, 4, 5, 13, 20, 24]  # 하위 25%(26위 아래)는 없음
    metrics = [{'label': f'지표{r}', 'display': f'{r}', 'rank': r, 'n': 34, 'year': 2025} for r in ranks]
    t = v2.build_tows(metrics, [], [], group_label='핀테크')
    assert [x['label'] for x in t['S']] == ['지표1', '지표2', '지표3', '지표4']  # 상위 25% 중 좋은 순 4개
    assert [x['label'] for x in t['W']] == ['지표24', '지표20']  # 중앙값(17위) 아래만, 13위는 약점이 아니다
    assert all('상대적으로 낮은 편' in x['t'] and '34곳 중' in x['t'] for x in t['W'])
    top_half = [{'label': 'A', 'display': '1', 'rank': 2, 'n': 34, 'year': 2025}, {'label': 'B', 'display': '1', 'rank': 13, 'n': 34, 'year': 2025}]
    assert v2.build_tows(top_half, [], [], group_label='핀테크')['W'] == []


def test_swot_combos_pair_first_items_only_when_both_sides_exist():
    metrics = [{'label': '영업이익률', 'display': '20%', 'rank': 1, 'n': 30, 'year': 2025},
               {'label': '부채비율', 'display': '300%', 'rank': 29, 'n': 30, 'year': 2025}]
    news = [item(1, 1, 'deal', title='A사와 전략적 제휴 체결')]
    t = v2.build_tows(metrics, v2.summarize_news(news, NOW)['items'], [], group_label='핀테크')
    assert [c['k'] for c in t['combos']] == ['SO', 'WO']
    assert '영업이익률' in t['combos'][0]['t'] and 'A사와 전략적 제휴' in t['combos'][0]['t']


def test_select_milestones_drops_routine_board_and_address_items_and_keeps_founding():
    events = [{'date': '1983.12', 'text': '회사 설립'}] + \
             [{'date': f'20{10 + i}.03', 'text': f'서비스{i} 출시'} for i in range(12)] + \
             [{'date': '2024.03', 'text': '홍길동 사외이사 재선임(감사위원)'}, {'date': '2020.11', 'text': '본점소재지 변경'}]
    got = v2.select_milestones(events)
    assert len(got) == 10 and got[0]['text'] == '회사 설립' and got[-1]['text'] == '서비스11 출시'
    assert not any('사외이사' in e['text'] or '본점' in e['text'] for e in got)
    assert [e['date'] for e in got] == sorted(e['date'] for e in got)


def test_render_profile_shows_only_confirmed_parts_with_source():
    from company_report.v2_html import render_profile
    html = render_profile({'values': {'values': [{'name': '도전', 'desc': '새 일을 먼저 시도'}], 'talent': [], 'mission': '',
                                      'vision': '', 'scope': '그룹', 'source_url': 'https://example.co.kr/v'},
                           'values_checked_at': '2026-10-30',
                           'history': {'events': [{'date': '1983.12', 'text': '설립'}], 'total': 30,
                                       'source_url': 'https://dart.fss.or.kr/x', 'source': "DART 사업보고서 '회사의 연혁'"}})
    assert '회사가 내세우는 가치' in html and '<b>도전</b><span>새 일을 먼저 시도</span>' in html and '인재상' not in html
    assert '그룹 공통' in html and 'https://example.co.kr/v' in html
    assert '전체 30건 중' in html and '<b>1983.12</b><span>설립</span>' in html
    assert render_profile({'values': {}, 'history': {'events': []}}) == ''


def test_swot_keeps_one_article_per_story():
    news = [item(1, 1, 'deal', title='광주은행·갤럭시아머니트리, 디지털자산 무역송금 MOU'),
            item(2, 2, 'deal', title='광주은행, 갤럭시아머니트리와 디지털자산 무역송금 협력'),
            item(3, 3, 'deal', title='갤럭시아머니트리, 편의점 결제 제휴 확대')]
    t = v2.build_tows([], v2.summarize_news(news, NOW)['items'], [], group_label='핀테크')
    assert len(t['O']) == 2 and sum('무역송금' in x['t'] for x in t['O']) == 1


def test_swot_strength_falls_back_when_no_top_quartile():
    metrics = [{'label': f'지표{i}', 'display': f'{i}', 'rank': r, 'n': 20, 'year': 2025} for i, r in enumerate([8, 10, 19, 20])]
    t = v2.build_tows(metrics, [], [], group_label='핀테크')
    assert [x['label'] for x in t['S']] == ['지표0', '지표1'] and all('상대적으로 높은 편' in x['t'] for x in t['S'])
    assert [x['label'] for x in t['W']] == ['지표3', '지표2']


def test_swot_same_story_ignores_company_name_and_catches_shared_keywords():
    news = [item(i, i, 'deal', title=f'카카오페이 다른 소식 {i}번') for i in range(1, 6)] + \
           [item(10, 10, 'product', title='카카오페이, 김천김밥축제 줄서기 없앤다…QR오더 도입'),
            item(11, 11, 'product', title="줄 서지 않고 김밥 주문…카카오페이, 축제에 'QR오더' 도입")]
    t = v2.build_tows([], v2.summarize_news(news, NOW)['items'], [], group_label='핀테크')
    assert sum('QR오더' in x['t'] for x in t['O']) <= 1


def test_peer_questions_prefer_same_industry_and_name_the_company(tmp_path, monkeypatch):
    import json
    from company_report import v2_doc
    from company_report.v2_html import interview_block
    q = lambda t, y: {'q': t, 'type': '인성', 'year': y, 'source_title': '후기', 'source_url': 'https://a.kr/' + t}
    f = tmp_path / 'iq.json'
    f.write_text(json.dumps({'checked_at': '2026-10-30', 'general': {
        'A': {'name': 'A사', 'questions': [q('a1', 2024), q('a2', 2025)]},
        'B': {'name': 'B사', 'questions': [q('b1', 2023)]}}}, ensure_ascii=False))
    monkeypatch.setattr(v2_doc, 'INTERVIEW_FILE', f)
    v2_doc._interview_data.cache_clear()
    group = {'cards': {'A': {'name': 'A사', 'industry_name': '정보업'}, 'B': {'name': 'B사', 'industry_name': '통신업'},
                       'C': {'name': 'C사', 'industry_name': '정보업'}, 'D': {'name': 'D사', 'industry_name': '제조업'}}}
    try:
        c = v2_doc.interview_questions('general', 'C', group)
        assert c['questions'] == [] and c['peer']['scope'] == '같은 업종(정보업)'
        assert [x['q'] for x in c['peer']['questions']] == ['a2', 'a1'] and c['peer']['questions'][0]['company'] == 'A사'
        d = v2_doc.interview_questions('general', 'D', group)  # 같은 업종이 없으면 묶음 전체
        assert d['peer']['scope'].startswith('같은 묶음') and {x['company'] for x in d['peer']['questions']} == {'A사', 'B사'}
        assert v2_doc.interview_questions('general', 'A', group)['peer']['questions'] == []  # 자기 질문이 있으면 안 씀
        html = interview_block({'meta': {'company': 'C사'}, 'interview': c})
        assert '같은 업종 회사의 실제 면접 질문 (2개)' in html and '<b>A사</b>' in html and '아직 없어서' in html
    finally:
        v2_doc._interview_data.cache_clear()
