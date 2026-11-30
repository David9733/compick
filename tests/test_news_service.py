"""기업별 뉴스 (news_service). 네트워크 없이 예시 RSS로 확인한다. 실행: .venv/bin/python -m pytest tests/test_news_service.py -q"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys
import threading

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
import news_service as ns  # noqa: E402

NOW = datetime(2026, 10, 29, 3, 0, tzinfo=timezone.utc)


def item(title, source='머니투데이', hours=1, link=None, desc=''):
    date = (NOW - timedelta(hours=hours)).strftime('%a, %d %b %Y %H:%M:%S GMT')
    link = link or 'https://news.google.com/rss/articles/' + str(abs(hash(title)))
    return (f'<item><title>{title} - {source}</title><link>{link}</link><pubDate>{date}</pubDate>'
            f'<description>{desc}</description><source url="https://x.example">{source}</source></item>')


def feed(*items):
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>t</title>'
            + ''.join(items) + '</channel></rss>').encode()


COMPANY = {'key': 'general:1', 'kind': 'general', 'code': '1', 'name': '헥토파이낸셜', 'aliases': ['헥토파이낸셜']}


def test_parse_strips_publisher_suffix_and_keeps_source():
    rows = ns.parse_search(feed(item('헥토파이낸셜, AI 결제 MOU', '뉴시스')), COMPANY, now=NOW)
    assert rows[0]['title'] == '헥토파이낸셜, AI 결제 MOU' and rows[0]['source'] == '뉴시스'
    assert rows[0]['companies'] == ['general:1'] and rows[0]['url'].startswith('https://news.google.com/')


def test_title_must_name_the_company():
    rows = ns.parse_search(feed(item('스테이블코인 결제 본격화'), item('헥토파이낸셜 3분기 실적')), COMPANY, now=NOW)
    assert [r['title'] for r in rows] == ['헥토파이낸셜 3분기 실적']


def test_name_inside_a_longer_word_is_not_a_match():
    bank = {'key': 'finance:2', 'kind': 'finance', 'code': '2', 'name': 'JT저축은행', 'aliases': ['JT저축은행']}
    rows = ns.parse_search(feed(item('JT친애저축은행 금리 인상'), item('JT저축은행, 예금 특판')), bank, now=NOW)
    assert [r['title'] for r in rows] == ['JT저축은행, 예금 특판']


def test_affiliate_with_hanja_suffix_is_not_the_company():
    kp = {'key': 'general:4', 'kind': 'general', 'code': '4', 'name': '카카오페이', 'aliases': ['카카오페이']}
    rows = ns.parse_search(feed(item('신호철 카카오페이證 대표 취임'), item('카카오페이, 결제 통합')), kp, now=NOW)
    assert [r['title'] for r in rows] == ['카카오페이, 결제 통합']


def test_ambiguous_name_needs_a_context_word():
    mm = {'key': 'general:3', 'kind': 'general', 'code': '3', 'name': '머니무브', 'aliases': ['머니무브']}
    rows = ns.parse_search(feed(item('700조 연금시장 쟁탈전…증권사로 머니무브'), item('머니무브, 핀테크 송금 앱 개편')), mm, now=NOW)
    assert [r['title'] for r in rows] == ['머니무브, 핀테크 송금 앱 개편']


def test_old_articles_are_dropped():
    rows = ns.parse_search(feed(item('헥토파이낸셜 신규 서비스', hours=24 * 400), item('헥토파이낸셜 9월 서비스', hours=24 * 200)), COMPANY, now=NOW)
    assert [r['title'] for r in rows] == ['헥토파이낸셜 9월 서비스']   # 1년까지 남긴다


@pytest.mark.parametrize('title', [
    '조용한 환경에서 확인할 이니텍 토토 먹튀 소리 옵션',
    '이니텍 카지노 가입코드 첫충 안내',
    '이니텍 바카라 꽁머니 받기',
])
def test_promotional_gambling_titles_are_dropped(title):
    company = {**COMPANY, 'name': '이니텍', 'aliases': ['이니텍']}
    assert ns.parse_search(feed(item(title)), company, now=NOW) == []


@pytest.mark.parametrize('title', [
    '이니텍, 불법 토토 먹튀 사이트 차단 기술 공개',
    '이니텍, 카지노 자금세탁 수사 협조',
    '이니텍 토토 먹튀 피해자 구제 지원',
    '이니텍, 주식 먹튀 논란에 공식 입장',
    '이니텍 카지노 인증 서비스 출시',
])
def test_gambling_reporting_and_non_promotional_titles_are_kept(title):
    company = {**COMPANY, 'name': '이니텍', 'aliases': ['이니텍']}
    assert [a['title'] for a in ns.parse_search(feed(item(title)), company, now=NOW)] == [title]


@pytest.mark.parametrize('title, topic', [
    ('헥토파이낸셜 3분기 영업이익 32% 증가', 'earnings'),
    ('헥토파이낸셜, 2026 신입 공채', 'people'),
    ('뱅크웨어글로벌, OK저축은행과 161억 규모 공급계약', 'deal'),
    ('상상인저축은행 매각 여부, 다음 달로 재연기', 'deal'),
    ('OK저축은행 예금 창구 또 뚫려 518명 털렸다', 'risk'),
    ('고려신용정보 명예회장, 생필품 기탁', 'csr'),
    ('SBI저축은행, 고객만족경영 인증 획득', 'csr'),
    ('한패스, 코스닥 상장 앞두고 기업설명회', 'market'),
    ('웹케시, 미래에셋증권 베트남에 솔루션 공급', 'product'),
    ('한국정보인증, 68억 규모 자사주 취득 결정', 'earnings'),
    ('FIRST 데이터 이야기', 'other'),
    ('헥토파이낸셜-t54, AI 결제 MOU', 'deal'),
    ('웰컴저축은행 해킹 정보유출…금감원 현장점검', 'risk'),
    ('헥토파이낸셜, 신임 대표에 홍길동 선임', 'people'),
    ('헥토파이낸셜, 스테이블코인 결제 서비스 출시', 'product'),
    ('애큐온저축은행, 연풍초 금융교육…장학금 전달', 'csr'),
    ('특징주, 아톤-정보보안 테마 상승세', 'market'),
    ("'전세사기 피해자 지원' 앞장…SBI저축은행 팀장 국무총리상", 'csr'),
    ('헥토파이낸셜 이야기', 'other'),
])
def test_topic(title, topic):
    assert ns.topic_of(title) == topic


def test_same_story_from_many_outlets_is_grouped():
    rows = [
        {'id': 'a', 'title': '웰컴저축은행, 해킹 정보유출 보상 추진…금융권 첫 사례', 'url': 'u1', 'source': 'A', 'published_at': '2026-10-13T02:00:00+00:00', 'companies': ['k']},
        {'id': 'b', 'title': '웰컴저축은행 해킹 정보유출 보상 추진 금융권 첫 사례', 'url': 'u2', 'source': 'B', 'published_at': '2026-10-13T01:00:00+00:00', 'companies': ['k']},
        {'id': 'c', 'title': '웰컴저축은행, 예금 특판 출시', 'url': 'u3', 'source': 'C', 'published_at': '2026-10-12T01:00:00+00:00', 'companies': ['k']},
    ]
    out = ns.group_stories(rows)
    assert [r['id'] for r in out] == ['a', 'c']
    assert [s['source'] for s in out[0]['also']] == ['B']


def test_same_url_from_two_companies_merges_tags():
    a = {'id': 'x', 'title': '다날·헥토파이낸셜 협력', 'url': 'u', 'source': 'S', 'published_at': '2026-10-13T01:00:00+00:00', 'companies': ['general:1']}
    b = {**a, 'companies': ['general:2']}
    assert ns.group_stories([a, b])[0]['companies'] == ['general:1', 'general:2']


class FakeFetch:
    def __init__(self, xml):
        self.xml, self.calls = xml, []
        self.lock = threading.Lock()

    def __call__(self, url):
        with self.lock:
            self.calls.append(url)
        if 'boom' in url or '%EB%B6%90' in url:
            raise OSError('down')
        return self.xml


def test_store_refreshes_saves_and_reports_progress(tmp_path):
    companies = [COMPANY, {**COMPANY, 'key': 'general:9', 'code': '9', 'name': 'boom', 'aliases': ['boom']}]
    fetch = FakeFetch(feed(item('헥토파이낸셜 3분기 실적')))
    store = ns.NewsStore(companies, tmp_path / 'news.json', fetch=fetch, now=lambda: NOW)
    assert store.snapshot()['progress'] == {'done': 0, 'total': 2, 'failed': 0, 'running': False}
    store.refresh_all()
    snap = store.snapshot()
    assert snap['progress'] == {'done': 2, 'total': 2, 'failed': 1, 'running': False}
    assert [a['title'] for a in snap['items']] == ['헥토파이낸셜 3분기 실적'] and snap['items'][0]['topic'] == 'earnings'
    # saved to disk without the query URL or any key; a new store reads it back and does not refetch fresh entries
    saved = json.loads((tmp_path / 'news.json').read_text())
    assert set(saved) == {'version', 'companies'} and 'news.google.com/rss/search' not in json.dumps(saved)
    again = ns.NewsStore(companies, tmp_path / 'news.json', fetch=FakeFetch(feed()), now=lambda: NOW)
    assert again.stale_keys() == ['general:9']   # only the failed one
    assert [a['title'] for a in again.snapshot()['items']] == ['헥토파이낸셜 3분기 실적']


def test_query_url_quotes_name_and_limits_period():
    url = ns.search_url({**COMPANY, 'name': 'OK저축은행'})
    assert 'news.google.com/rss/search' in url and '%22OK%EC%A0%80%EC%B6%95%EC%9D%80%ED%96%89%22' in url and 'when%3A1y' in url
    assert 'when%3A30d' in ns.search_url(COMPANY, '30d')


def test_recent_and_year_searches_are_merged(tmp_path):
    # 1년 검색은 관련도 순이라 최근 기사가 빠질 수 있다: 30일 검색 결과와 합친다
    feeds = {'30d': feed(item('헥토파이낸셜 어제 소식', hours=20)),
             '1y': feed(item('헥토파이낸셜 지난봄 소식', hours=24 * 180), item('헥토파이낸셜 어제 소식', hours=20))}
    fetch = lambda url: feeds['30d' if 'when%3A30d' in url else '1y']
    s = ns.NewsStore([COMPANY], tmp_path / 'n.json', fetch=fetch, now=lambda: NOW)
    s.refresh_all()
    assert [a['title'] for a in s.page({'days': 365})['items']] == ['헥토파이낸셜 어제 소식', '헥토파이낸셜 지난봄 소식']
    assert s.entries['general:1']['ok'] is True


def test_rejects_dtd():
    with pytest.raises(ValueError):
        ns.parse_search(b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>', COMPANY, now=NOW)


# ---- 2026-10-29 서버 쪽 쪽 나누기 (page) ----
KEYS = ['general:1', 'general:2', 'finance:3']
CATALOG = [{'key': k, 'kind': k.split(':')[0], 'code': k.split(':')[1], 'name': n, 'aliases': [n]}
           for k, n in zip(KEYS, ['헥토파이낸셜', '다날', 'OK저축은행'])]
WORDS = ['결제', '송금', '보안', '플랫폼', '해외', '정산', '카드', '예금', '대출', '앱', '인증', '스테이블코인', '가맹점', '수수료', '제휴']


def story(i, key, days_ago, title=None):
    return {'id': f'{i:024x}', 'title': title or f'{WORDS[i % 15]} {WORDS[(i * 7) % 15]} {i}번째 {WORDS[(i * 3) % 15]} 소식',
            'url': f'https://e.example/{i}', 'source': 'S', 'published_at': (NOW - timedelta(days=days_ago, minutes=i)).isoformat(),
            'companies': [key], 'topic': 'other'}


def make_store(tmp_path, rows_by_key):
    entries = {k: {'ok': True, 'fetched_at': NOW.isoformat(), 'window_days': 365, 'items': rows} for k, rows in rows_by_key.items()}
    (tmp_path / 'news.json').write_text(json.dumps({'version': 1, 'companies': entries}, ensure_ascii=False))
    return ns.NewsStore(CATALOG, tmp_path / 'news.json', fetch=FakeFetch(feed()), now=lambda: NOW)


@pytest.fixture
def store(tmp_path):
    rows = {'general:1': [story(i, 'general:1', i * 10) for i in range(30)],          # 0~290일 전
            'general:2': [story(100 + i, 'general:2', i) for i in range(5)],
            'finance:3': [story(200, 'finance:3', 2, '대출 금리 인하 특판'), story(201, 'finance:3', 3, '저축은행 해킹 정보유출 조사')]}
    return make_store(tmp_path, rows)


def test_page_returns_ten_with_total_and_has_more(store):
    p = store.page(json.dumps({'days': 365}))
    assert len(p['items']) == 10 and p['total'] == 37 and p['pages'] == 4 and p['has_more'] is True and p['page'] == 0
    last = store.page({'days': 365, 'page': 3})
    assert len(last['items']) == 7 and last['has_more'] is False
    seen = [a['id'] for n in range(4) for a in store.page({'days': 365, 'page': n})['items']]
    assert len(seen) == len(set(seen)) == 37


def test_page_is_clamped_to_last_page(store):
    p = store.page({'days': 365, 'page': 99})
    assert p['page'] == 3 and p['filters']['page'] == 3


def test_page_sends_much_less_than_snapshot(store):
    assert len(json.dumps(store.page({'days': 365}))) < len(json.dumps(store.snapshot())) / 2


def test_sort_newest_and_oldest(store):
    new = store.page({'days': 365})['items']
    old = store.page({'days': 365, 'sort': 'old'})['items']
    assert [a['published_at'] for a in new] == sorted([a['published_at'] for a in new], reverse=True)
    assert old[0]['published_at'] < new[-1]['published_at'] and old == sorted(old, key=lambda a: a['published_at'])


@pytest.mark.parametrize('days, total', [(7, 1 + 5 + 2), (30, 3 + 5 + 2), (365, 37)])
def test_period_filter(store, days, total):
    # 7일: 헥토 0일(1건)·다날 5·OK 2 / 30일: 헥토 0·10·20일(3건)·다날 5·OK 2 / 1년: 전부
    assert store.page({'days': days})['total'] == total


def test_default_period_is_30_days_and_unknown_period_falls_back(store):
    assert store.page({})['filters']['days'] == 30
    assert store.page({'days': 90})['filters']['days'] == 30
    assert store.page({'days': '365'})['filters']['days'] == 30   # 문자열은 받지 않는다


def test_company_topic_and_counts(store):
    p = store.page({'company': 'finance:3', 'days': 365})
    assert p['total'] == 2 and p['topic_counts'] == {'product': 1, 'risk': 1}
    assert p['company_counts'] == {'general:1': 30, 'general:2': 5, 'finance:3': 2}
    risk = store.page({'company': 'finance:3', 'days': 365, 'topic': 'risk'})
    assert [a['title'] for a in risk['items']] == ['저축은행 해킹 정보유출 조사'] and risk['base_total'] == 2


def test_favorites_and_saved_scopes(store):
    fav = store.page({'scope': 'favorites', 'favorites': ['general:2', 'nope'], 'days': 365})
    assert fav['total'] == 5 and fav['filters']['favorites'] == ['general:2']
    saved = store.page({'scope': 'saved', 'saved': [f'{200:024x}', f'{3:024x}', 'bad id'], 'days': 7})
    assert sorted(a['id'] for a in saved['items']) == [f'{3:024x}', f'{200:024x}']   # 저장 탭은 기간과 상관없이 찾는다
    assert saved['filters']['saved'] == [f'{200:024x}', f'{3:024x}']


def test_saved_scope_respects_company_and_query_filters(store):
    saved = [f'{200:024x}', f'{201:024x}', f'{3:024x}']
    page = store.page({'scope': 'saved', 'saved': saved, 'company': 'finance:3', 'query': '해킹', 'days': 7})
    assert [a['id'] for a in page['items']] == [f'{201:024x}']
    assert page['total'] == 1 and page['topic_counts'] == {'risk': 1}


def test_cached_spam_is_removed_from_page_related_and_counts(tmp_path):
    spam = story(1, 'general:1', 1, '조용한 환경에서 확인할 이니텍 토토 먹튀 소리 옵션')
    news = story(2, 'general:1', 1, '이니텍 불법 토토 먹튀 사이트 차단')
    s = make_store(tmp_path, {'general:1': [spam, news]})
    page = s.page({'days': 365, 'related': 'general:1'})
    assert [a['id'] for a in page['items']] == [news['id']]
    assert page['company_counts'] == {'general:1': 1}
    assert [a['id'] for a in page['related']['items']] == [news['id']]
    assert s.page({'scope': 'saved', 'saved': [spam['id']]})['total'] == 0


def test_saved_article_older_than_one_year_expires_from_legacy_cache(tmp_path):
    expired = story(1, 'general:1', 366)
    recent = story(2, 'general:1', 200)
    s = make_store(tmp_path, {'general:1': [expired, recent]})
    page = s.page({'scope': 'saved', 'saved': [expired['id'], recent['id']]})
    assert [a['id'] for a in page['items']] == [recent['id']]
    assert page['company_counts'] == {'general:1': 1}


def test_query_matches_title(store):
    p = store.page({'query': '  해킹 ', 'days': 365})
    assert [a['id'] for a in p['items']] == [f'{201:024x}']


@pytest.mark.parametrize('raw', [None, '', '1730000000-abc', '{bad json', '[1,2]', json.dumps({'scope': 'x', 'company': 5, 'topic': 'zzz',
                                 'sort': 'random', 'page': -4, 'query': 'x' * 500, 'favorites': 'general:1', 'saved': [1, None]}),
                                 'x' * (ns.MAX_REQUEST_CHARS + 1)])
def test_bad_requests_fall_back_to_defaults(store, raw):
    f = store.page(raw)['filters']
    assert f['scope'] in ('all',) and f['company'] == '' and f['topic'] == '' and f['sort'] == 'new'
    assert f['page'] == 0 and len(f['query']) <= 50 and f['favorites'] == [] and f['saved'] == []


def test_page_upper_bound_and_list_limits():
    f = ns.parse_filters({'page': 10 ** 9, 'saved': [f'{i:024x}' for i in range(5000)], 'n': 'abc-1'}, KEYS)
    assert f['page'] == ns.MAX_PAGE and len(f['saved']) == ns.MAX_LIST and f['nonce'] == 'abc-1'
    assert ns.parse_filters({'page': True, 'n': '<script>'}, KEYS)['page'] == 0
    assert ns.parse_filters({'n': '<script>'}, KEYS)['nonce'] == ''


def test_related_gives_recent_items_for_one_company(store):
    p = store.page({'related': 'general:1'})
    assert [a['id'] for a in p['related']['items']] == [f'{0:024x}', f'{1:024x}', f'{2:024x}']   # 30일 안, 최신 3건
    assert 'related' not in store.page({'related': 'unknown:9'})


def test_saved_id_of_grouped_duplicate_still_found(tmp_path):
    a = story(1, 'general:1', 1, '헥토파이낸셜 해외 결제 정산 플랫폼 출시')
    b = {**story(2, 'general:1', 1, '헥토파이낸셜, 해외 결제 정산 플랫폼 출시'), 'published_at': (NOW - timedelta(days=1, hours=2)).isoformat()}
    s = make_store(tmp_path, {'general:1': [a, b]})
    assert len(s.snapshot()['items']) == 1
    assert len(s.page({'scope': 'saved', 'saved': [b['id']]})['items']) == 1


def test_old_30_day_cache_is_read_and_refetched(tmp_path):
    old = {'version': 1, 'companies': {'general:1': {'ok': True, 'fetched_at': NOW.isoformat(), 'items': [story(5, 'general:1', 3)]},
                                       'general:2': {'ok': True, 'fetched_at': 'not a date', 'items': []},
                                       'finance:3': 'broken'}}
    (tmp_path / 'news.json').write_text(json.dumps(old))
    s = ns.NewsStore(CATALOG, tmp_path / 'news.json', fetch=FakeFetch(feed()), now=lambda: NOW)
    assert s.page({})['total'] == 1                      # 예전 기사는 바로 보인다
    assert s.stale_keys() == KEYS                        # 30일치 캐시는 1년치로 다시 받는다
    s.refresh_all()
    assert all(e['window_days'] == 365 for e in s.entries.values()) and s.stale_keys() == []


def test_grouping_cache_is_rebuilt_after_refresh(tmp_path):
    s = make_store(tmp_path, {'general:1': [story(1, 'general:1', 1)]})
    first = s.page({})
    assert s.page({})['items'] == first['items']
    s.fetch = FakeFetch(feed(item('헥토파이낸셜 신규 서비스 출시')))
    s.entries['general:1'] = {**s.entries['general:1'], 'fetched_at': (NOW - timedelta(hours=1)).isoformat()}
    s.refresh_all()
    assert [a['title'] for a in s.page({})['items']] == ['헥토파이낸셜 신규 서비스 출시']


def _group_reference(rows, names=()):
    """바꾸기 전 group_stories (모든 묶음과 비교). 새 구현이 같은 결과를 내는지 본다."""
    by_url = {}
    for r in sorted(rows, key=lambda r: r['published_at'] or '', reverse=True):
        if r['url'] in by_url:
            by_url[r['url']] = {**by_url[r['url']], 'companies': sorted(set(by_url[r['url']]['companies']) | set(r['companies']))}
        else:
            by_url[r['url']] = {**r, 'companies': sorted(r['companies'])}
    import re
    strip = re.compile('|'.join(re.escape(n) for n in sorted(names, key=len, reverse=True))) if names else None
    leads, grams = [], []
    for r in by_url.values():
        g = ns._bigrams(strip.sub('', r['title']) if strip else r['title'])
        t = datetime.fromisoformat(r['published_at'])
        for i, lead in enumerate(leads):
            close = abs(datetime.fromisoformat(lead['published_at']) - t) <= timedelta(days=3)
            if close and g and grams[i] and len(g & grams[i]) / len(g | grams[i]) >= ns.SIMILAR and set(lead['companies']) & set(r['companies']):
                leads[i] = {**lead, 'also': lead['also'] + [r['url']]}
                break
        else:
            leads.append({**r, 'also': []})
            grams.append(g)
    return [(l['url'], l['also']) for l in leads]


def test_fast_grouping_matches_reference():
    rows = []
    for i in range(400):
        keys = [KEYS[i % 3]] + ([KEYS[(i + 1) % 3]] if i % 11 == 0 else [])
        title = f'{WORDS[i % 6]} {WORDS[(i // 6) % 5]} 서비스 {WORDS[(i // 30) % 4]} 확대'
        rows.append({**story(i, keys[0], (i * 37 % 900) / 24), 'companies': keys, 'title': title})
    got = [(l['url'], [x['url'] for x in l['also']]) for l in ns.group_stories(rows, ['헥토파이낸셜'])]
    assert got == _group_reference(rows, ['헥토파이낸셜'])
    assert any(also for _, also in got)


def test_company_counts_follow_selected_period(tmp_path):
    # 2026-10-30 테스터 A: 기업 옆 건수(1년)와 기사 목록(30일)이 달라 '더즌 (62)'를 눌러도 6건만 보였다
    s = make_store(tmp_path, {'general:1': [story(1, 'general:1', 3), story(2, 'general:1', 100)]})
    assert s.page({'days': 30})['company_counts'] == {'general:1': 1}
    assert s.page({'days': 365})['company_counts'] == {'general:1': 2}


def test_risk_words_do_not_fire_inside_other_words():
    # 2026-10-30: '지수사업'의 '수사', '대한장애인체육회'의 '장애'로 위협 기사가 됐다
    from news_service import topic_of
    assert topic_of("에프앤가이드, 3분기 영업익 3배 급증…ETF 지수사업 '황금알'") != 'risk'
    assert topic_of('대한장애인체육회-JT저축은행, 아시안패러게임 유망주 3명 후원') != 'risk'
    assert topic_of('A사, 허위 평가서 제공 혐의로 경찰 수사') == 'risk'
    assert topic_of('B은행 전산장애로 이체 지연') == 'risk'
