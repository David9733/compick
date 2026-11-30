"""기업별 뉴스: Google 뉴스 RSS 검색을 회사마다 돌려 제목·링크·매체만 모은다 (본문은 가져오지 않음).

- 검색어는 회사 전체 이름을 따옴표로 묶고 최근 30일·최근 1년 두 번 검색해 합친다(2026-10-29 팀: 1년까지). 제목에 회사 이름이 낱말로 들어간 기사만 쓴다.
  일반 낱말과 겹치는 이름(머니무브, 핑거, 아톤)은 제목·요약에 업종 낱말이 함께 있어야 한다.
- 같은 소식을 여러 매체가 쓴 것은 제목이 비슷하면 하나로 묶고, 나머지는 also에 남긴다.
- 주제(topic)는 제목 낱말로 나눈다: risk(사고·제재) > earnings(실적) > hiring(채용) > deal(투자·제휴) > people(인사) > product(서비스)
  > csr(사회공헌) > market(주가·시장) > other.
- NewsStore는 회사별 결과를 30분 동안 디스크(JSON)에 보관하고, 오래된 회사만 뒤에서 다시 받는다. 첫 화면은 기다리지 않는다.
- 화면에는 전체 기사를 내려보내지 않는다. page(filters)가 서버에서 거르고 정렬해 10개와 total·주제별·기업별 개수만 돌려준다.
  filters는 화면이 보낸 값이라 parse_filters()가 타입·길이·범위를 먼저 검사한다.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from pathlib import Path
import json
import re
import threading
from urllib.parse import urlencode
from urllib.request import Request

from net_tls import urlopen
import xml.etree.ElementTree as ET

from news_rss import plain, safe_url

CACHE_VERSION = 1  # 예전 30일 캐시도 그대로 읽는다. window_days가 다르면 보여 주면서 뒤에서 1년치로 다시 받는다.
TTL = timedelta(minutes=30)
MAX_AGE = timedelta(days=365)
MAX_ITEMS_PER_COMPANY = 100   # 검색 한 번에서 쓰는 수 (RSS가 주는 만큼, 보통 100건 안팎)
# Google 뉴스는 when:1y 결과를 날짜가 아니라 관련도로 골라 최근 기사가 빠진다(실측: 30일 기사 862 -> 739건).
# 그래서 최근 30일과 1년을 따로 검색해 합친다. 합친 뒤 회사당 최대 STORED_PER_COMPANY건.
WINDOWS = ('30d', '1y')
STORED_PER_COMPANY = 200
PAGE_SIZE = 10
MAX_PAGE = 500
PERIODS = (7, 30, 365)
DEFAULT_DAYS = 30
SORTS = ('new', 'old')
RELATED_DAYS = 30
RELATED_ITEMS = 3
MAX_REQUEST_CHARS = 40_000
MAX_LIST = 500
MAX_BYTES = 2_000_000
WORKERS = 4
SIMILAR = 0.55
SOURCE_NAME = 'Google 뉴스 검색'

# 일반 낱말과 겹치는 회사 이름: 이 낱말 중 하나가 제목이나 요약에 있어야 그 회사 기사로 본다
AMBIGUOUS = {
    '머니무브': ('핀테크', '송금', '앱', '결제', '간편', '플랫폼', '머니무브(주)'),
    '핑거': ('핀테크', '코스닥', '금융', '뱅킹', '보안', '디지털금융', '핑거(주)'),
    '아톤': ('인증', '보안', '핀테크', '코스닥', 'PASS', '패스', '아톤(주)'),
}
# 2026-10-29 승연: 예전 분류는 기사 44%가 '기타'로 숨고 '신규'처럼 뜻이 모호했다. 구직자가 회사를 볼 때 묻는 묶음으로 다시 나눈다.
# 위에서부터 처음 맞는 묶음 하나만 붙인다(순서가 우선순위). 'IR'처럼 짧은 영문은 낱말 경계로만 찾는다.
TOPICS = (
    # 2026-10-30: '허위 평가서 … 경찰 수사' 기사가 '대출' 낱말로 사업(기회)에 들어갔다. 수사·혐의 계열 낱말을 더한다
    ('risk', r'해킹|유출|뚫려|털렸|제재|과징금|현장점검|검사|소송|횡령|배임|피해|사고|징계|영업정지|적발|압수수색|부실|연체|경고|금감원|금융당국|감독|PF|적기시정|경영개선|구조조정|자본잠식|상폐|사기|분쟁|민원|(?<!지)수사(?!업)|혐의|경찰|검찰|기소|고발|고소|허위|위반|불법|의혹|논란|구속|벌금|과태료|파산|회생절차|부도|먹통|지연|무산|공회전|전산장애|전산 장애|접속 장애|서비스 장애|시스템 장애'),
    ('earnings', r'실적|매출|영업이익|영업익|순이익|순익|흑자|적자|[1-4]분기|상반기|하반기|배당|자사주|유상증자|증자|예수금|수익성|외형|건전성|역대 최대|사상 최대'),
    ('csr', r'기부|봉사|장학|후원|사회공헌|금융교육|나눔|ESG|상생|기탁|성금|돕기|예방캠페인|예방 캠페인|공익|전시|개인전'),
    ('people', r'채용|공채|신입|인턴|경력직|대표|선임|사장|CEO|인사(?!이트)|임원|부행장|회장|취임|연임|승진|사명|조직|지점|폐점|출범|새출발|새 출발|최대주주|노조|직원'),
    ('deal', r'MOU|협약|제휴|투자 유치|투자유치|인수|합병|M&A|매각|지분|파트너십|협력|맞손|손잡|손 잡|공급계약|계약|수주|합류|컨소시엄'),
    ('market', r'특징주|주가|급등|급락|상승세|하락세|테마|투자분석|목표가|신고가|상한가|하한가|시가총액|상장|IPO|코스닥|코스피|공모|기업설명회|\bIR\b|저평가|e종목|증권가|株'),
    ('product', r'출시|론칭|선보|서비스|오픈|도입|개편|특판|금리|통장|대출|카드|결제|송금|플랫폼|앱|이용자|가입자|돌파|확대|진출|구축|공급|사업|솔루션|AI|스테이블코인|디지털자산|간편|페이|정산|이벤트|혜택|상품|유지관리|주관|운영|개발|기술'),
)
# 칩이 한 줄에 들어가게 짧은 이름을 쓴다(2026-10-30). 묶음 범위는 위 TOPICS 정규식이 정한다
TOPIC_LABELS = {'earnings': '실적', 'product': '사업', 'deal': '제휴', 'people': '채용·인사',
                'risk': '규제', 'market': '주가', 'csr': '사회공헌', 'other': '기타'}


def search_url(company, window='1y'):
    q = f'"{company["name"]}" when:{window}'
    return 'https://news.google.com/rss/search?' + urlencode({'q': q, 'hl': 'ko', 'gl': 'KR', 'ceid': 'KR:ko'})


def fetch_url(url):
    request = Request(url, headers={'User-Agent': 'Mozilla/5.0 COMPICK-News/1.0', 'Accept': 'application/rss+xml, application/xml'})
    with urlopen(request, timeout=8) as response:
        return response.read(MAX_BYTES + 1)


def name_pattern(aliases):
    parts = ['\\s*'.join(re.escape(ch) for ch in re.sub(r'\s+', '', a)) for a in aliases]
    # 한자도 낱말로 본다: '카카오페이證'(증권 자회사)은 카카오페이가 아니다
    word = r'가-힣A-Za-z0-9\u4e00-\u9fff'
    return re.compile(rf'(?<![{word}])(?:' + '|'.join(parts) + rf')(?=$|[^{word}]|은|는|이|가|와|과|의|에|을|를|도|로)', re.I)


AWARD = r'수상|표창|국무총리상|장관상|대통령상|감사패|공로상|혁신상품 대상|대상\]|인증 획득|인증 취득|브랜드평판|고객만족'


def topic_of(title):
    # 상을 받은 기사는 '피해자 지원'처럼 사고 낱말이 들어 있어도 사고가 아니다
    if re.search(AWARD, title):
        return 'csr'
    for key, pattern in TOPICS:
        if re.search(pattern, title, re.I):
            return key
    return 'other'


def _date(text):
    try:
        dt = parsedate_to_datetime(text)
    except (TypeError, ValueError, IndexError):
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _strip_source(title, source):
    while source and title.endswith(' - ' + source):
        title = title[:-len(source) - 3].rstrip()
    return title


def is_promotional_spam(title):
    """도박 이름과 홍보 문구가 함께 든 제목만 제외한다. 단속·차단 등 보도는 남긴다."""
    text = re.sub(r'\s+', '', title).lower()
    if not re.search(r'토토|카지노|바카라|슬롯', text):
        return False
    if re.search(r'불법|단속|차단|수사|검거|적발|기소|체포|판결|선고|예방|근절|방지|피해자|피해구제', text):
        return False
    return bool(re.search(r'먹튀|보증업체|보증사이트|가입코드|추천코드|꽁머니|첫충|입플|가입머니|환전|배팅|베팅|적중률', text))


def parse_search(xml, company, now=None):
    """Google 뉴스 RSS 응답 -> 이 회사 기사 목록. 외부 XML이라 크기와 DTD를 먼저 막는다."""
    if len(xml) > MAX_BYTES or b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper():
        raise ValueError('Unsupported RSS document')
    root = ET.fromstring(xml)
    if root.tag != 'rss':
        raise ValueError('Not an RSS feed')
    now = now or datetime.now(timezone.utc)
    pattern = name_pattern(company['aliases'])
    context = AMBIGUOUS.get(company['name'])
    rows = []
    for item in root.findall('./channel/item')[:300]:
        source = plain(item.findtext('source'))[:80]
        title = _strip_source(plain(item.findtext('title'))[:500], source)
        url = safe_url(item.findtext('link') or '')
        dt = _date(item.findtext('pubDate'))
        if not title or not url or dt is None or now - dt > MAX_AGE or not pattern.search(title) or is_promotional_spam(title):
            continue
        if context and not any(w in title + ' ' + plain(item.findtext('description')) for w in context):
            continue
        rows.append({'id': sha256(url.encode()).hexdigest()[:24], 'title': title, 'url': url, 'source': source or '출처 미표시',
                     'published_at': dt.astimezone(timezone.utc).isoformat(), 'companies': [company['key']], 'topic': topic_of(title)})
    rows.sort(key=lambda r: r['published_at'], reverse=True)
    return rows[:MAX_ITEMS_PER_COMPANY]


def _bigrams(text):
    s = re.sub(r'[^가-힣A-Za-z0-9]', '', re.sub(r'\[[^\]]*\]', '', text)).lower()
    return {s[i:i + 2] for i in range(len(s) - 1)}


def _time(iso):
    try:
        dt = datetime.fromisoformat(iso) if iso else None
    except (TypeError, ValueError):
        return None
    return dt.replace(tzinfo=timezone.utc) if dt and dt.tzinfo is None else dt


def group_stories(rows, names=()):
    """최신순 기사 -> 같은 URL은 회사 태그를 합치고, 3일 안의 비슷한 제목은 첫 기사 아래 also로 묶는다.

    1년치(회사당 100건)를 매번 모든 묶음과 비교하면 느리므로, 같은 회사·3일 안의 묶음만 후보로 본다(결과는 전과 같다).
    """
    by_url = {}
    for r in sorted(rows, key=lambda r: r['published_at'] or '', reverse=True):
        if r['url'] in by_url:
            by_url[r['url']] = {**by_url[r['url']], 'companies': sorted(set(by_url[r['url']]['companies']) | set(r['companies']))}
        else:
            by_url[r['url']] = {**r, 'companies': sorted(r['companies'])}
    strip = re.compile('|'.join(re.escape(n) for n in sorted(names, key=len, reverse=True))) if names else None
    leads, grams, times, by_company = [], [], [], {}
    window = timedelta(days=3)
    for r in by_url.values():
        g = _bigrams(strip.sub('', r['title']) if strip else r['title'])
        t = _time(r['published_at'])
        candidates = set()
        for k in r['companies']:
            for i in reversed(by_company.get(k, [])):
                if t is not None and times[i] is not None and times[i] - t > window:
                    break  # 묶음은 최신순이라 더 앞은 3일보다 멀다
                candidates.add(i)
        for i in sorted(candidates):
            close = t is None or times[i] is None or abs(times[i] - t) <= window
            if close and g and grams[i] and len(g & grams[i]) / len(g | grams[i]) >= SIMILAR:
                lead = leads[i]
                leads[i] = {**lead, 'also': lead['also'] + [{'id': r.get('id'), 'title': r['title'], 'url': r['url'], 'source': r['source']}]}
                break
        else:
            for k in r['companies']:
                by_company.setdefault(k, []).append(len(leads))
            leads.append({**r, 'also': []})
            grams.append(g)
            times.append(t)
    return leads


def _text(value, limit):
    return value.strip()[:limit] if isinstance(value, str) else ''


def _keys(value, allowed, limit=MAX_LIST):
    if not isinstance(value, list):
        return []
    out = []
    for v in value[:limit]:
        if isinstance(v, str) and v in allowed and v not in out:
            out.append(v)
    return out


ARTICLE_ID = re.compile(r'^[0-9a-f]{24}$')


def parse_filters(raw, company_keys=()):
    """화면이 보낸 rssRequest(JSON 문자열 또는 dict) -> 검사한 필터. 모르는 값은 기본값으로 바꾼다."""
    data = {}
    if isinstance(raw, str) and len(raw) <= MAX_REQUEST_CHARS and raw.lstrip().startswith('{'):
        try:
            data = json.loads(raw)
        except ValueError:
            data = {}
    elif isinstance(raw, dict):
        data = raw
    if not isinstance(data, dict):
        data = {}
    keys = set(company_keys)
    scope = data.get('scope') if data.get('scope') in ('all', 'favorites', 'saved') else 'all'
    company = data.get('company') if isinstance(data.get('company'), str) and data.get('company') in keys else ''
    topic = data.get('topic') if isinstance(data.get('topic'), str) and data.get('topic') in TOPIC_LABELS else ''
    days = data.get('days') if type(data.get('days')) is int and data.get('days') in PERIODS else DEFAULT_DAYS
    sort = data.get('sort') if data.get('sort') in SORTS else 'new'
    page = data.get('page') if type(data.get('page')) is int else 0
    saved = []
    if isinstance(data.get('saved'), list):
        saved = [v for v in data['saved'][:MAX_LIST] if isinstance(v, str) and ARTICLE_ID.match(v)]
    nonce = data.get('n') if isinstance(data.get('n'), str) and re.fullmatch(r'[A-Za-z0-9-]{1,40}', data.get('n')) else ''
    related = data.get('related') if isinstance(data.get('related'), str) and data.get('related') in keys else ''
    return {'scope': scope, 'company': company, 'favorites': _keys(data.get('favorites'), keys), 'saved': list(dict.fromkeys(saved)),
            'topic': topic, 'days': days, 'query': _text(data.get('query'), 50).lower(), 'sort': sort,
            'page': max(0, min(page, MAX_PAGE)), 'related': related, 'nonce': nonce}


class NewsStore:
    """회사별 검색 결과 보관소. refresh_all()은 오래된 회사만 다시 받고 디스크에 저장한다."""

    def __init__(self, companies, path, fetch=fetch_url, now=None, workers=WORKERS):
        self.companies = companies
        self.path = Path(path)
        self.fetch = fetch
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.workers = workers
        self.lock = threading.Lock()
        self.running = False
        self.entries = self._load()
        self._thread = None
        self._grouped = None  # (entries 판, 묶은 기사): 새로 받을 때만 다시 묶는다
        self._generation = 0

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict) or data.get('version') != CACHE_VERSION or not isinstance(data.get('companies'), dict):
            return {}
        keys = {c['key'] for c in self.companies}
        out = {}
        for k, v in data['companies'].items():
            # 깨진 칸 하나 때문에 전체 캐시를 버리지 않는다: 모양이 맞는 회사만 읽고 나머지는 다시 받는다
            if k not in keys or not isinstance(v, dict) or not isinstance(v.get('items'), list) or _time(v.get('fetched_at')) is None:
                continue
            items = [a for a in v['items'] if isinstance(a, dict) and isinstance(a.get('title'), str) and isinstance(a.get('url'), str)
                     and isinstance(a.get('companies'), list) and isinstance(a.get('published_at'), (str, type(None)))]
            out[k] = {**v, 'ok': bool(v.get('ok')), 'items': items}
        return out

    def _save(self):
        with self.lock:
            data = {'version': CACHE_VERSION, 'companies': dict(self.entries)}
        tmp = self.path.with_suffix('.tmp')
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        tmp.replace(self.path)

    def stale_keys(self):
        now = self.now()
        with self.lock:
            entries = dict(self.entries)
        out = []
        for c in self.companies:
            e = entries.get(c['key'])
            # 예전 30일 캐시(window_days 없음)는 보여 주되 1년치로 다시 받는다
            if e is None or not e['ok'] or e.get('window_days') != MAX_AGE.days or now - _time(e['fetched_at']) > TTL:
                out.append(c['key'])
        return out

    def _refresh_one(self, company):
        merged, ok = {}, True
        for window in WINDOWS:
            try:
                rows = parse_search(self.fetch(search_url(company, window)), company, now=self.now())
            except Exception:  # 한 회사·한 검색 실패가 다른 것을 막지 않게 한다. 이전 기사는 그대로 둔다.
                ok = False
                continue
            for r in rows:
                merged.setdefault(r['id'], r)
        if not ok:
            with self.lock:
                old = self.entries.get(company['key'], {}).get('items', [])
            for r in old:
                merged.setdefault(r.get('id') or r['url'], r)
        items = sorted(merged.values(), key=lambda r: r['published_at'] or '', reverse=True)[:STORED_PER_COMPANY]
        entry = {'ok': ok, 'items': items}
        entry = {**entry, 'fetched_at': self.now().isoformat(), 'window_days': MAX_AGE.days}
        with self.lock:
            self.entries[company['key']] = entry
            self._generation += 1

    def refresh_all(self):
        stale = set(self.stale_keys())
        todo = [c for c in self.companies if c['key'] in stale]
        if not todo:
            return
        self.running = True
        try:
            with ThreadPoolExecutor(max_workers=self.workers) as pool:
                list(pool.map(self._refresh_one, todo))
        finally:
            self.running = False
        self._save()

    def start_background(self, every_seconds=120):
        """처음 한 번 바로 받고, 그 뒤로는 every_seconds마다 오래된 회사만 다시 받는다."""
        if self._thread and self._thread.is_alive():
            return

        def loop():
            stop = threading.Event()
            while True:
                try:
                    self.refresh_all()
                except OSError:
                    pass  # 디스크 저장 실패: 메모리 결과는 남아 있고 다음 주기에 다시 저장한다
                stop.wait(every_seconds)

        self._thread = threading.Thread(target=loop, name='compick-news', daemon=True)
        self._thread.start()

    def _stories(self):
        """묶은 기사 전체(최신순)와 entries. 같은 판이면 지난번 결과를 다시 쓴다."""
        with self.lock:
            entries = dict(self.entries)
            generation = self._generation
            cached = self._grouped
        if cached and cached[0] == generation:
            return cached[1], entries
        # 주제 규칙이 바뀌어도 캐시를 기다리지 않게 매번 제목으로 다시 나눈다
        # 이전 캐시에 이미 들어간 홍보 제목도 재수집을 기다리지 않고 제외한다.
        rows = [{**a, 'topic': topic_of(a['title'])} for e in entries.values() for a in e['items']
                if not is_promotional_spam(a['title'])]
        stories = group_stories(rows, [c['name'] for c in self.companies])
        with self.lock:
            if self._generation == generation:
                self._grouped = (generation, stories)
        return stories, entries

    def _meta(self, entries):
        stamps = [e['fetched_at'] for e in entries.values()]
        failed = sum(1 for e in entries.values() if not e['ok'])
        return {'companies': [{k: c[k] for k in ('key', 'kind', 'code', 'name')} for c in self.companies],
                'topics': TOPIC_LABELS,
                'progress': {'done': len(entries), 'total': len(self.companies), 'failed': failed, 'running': self.running},
                'fetched_at': max(stamps) if stamps else None,
                'sources': [{'name': SOURCE_NAME, 'url': 'https://news.google.com/', 'ok': failed == 0}]}

    def snapshot(self):
        """전체 기사 (시험·점검용). 화면은 page()를 쓴다."""
        stories, entries = self._stories()
        return {**self._meta(entries), 'items': stories}

    def page(self, raw=None):
        """화면 한 쪽: 거르기 -> 주제별 개수 -> 주제 -> 정렬 -> 10개 자르기. 전체 기사는 내려보내지 않는다."""
        f = parse_filters(raw, [c['key'] for c in self.companies])
        stories, entries = self._stories()
        now = self.now()
        # 예전 캐시는 오래된 기사가 남아 있을 수 있다. 저장한 기사에도 보관 기간을 적용한다.
        oldest = now - MAX_AGE
        stories = [a for a in stories if _time(a['published_at']) is None or _time(a['published_at']) >= oldest]
        # 기업 옆 건수는 지금 고른 기간 기준으로 센다(2026-10-30 테스터 A: 목록은 1년, 기사는 30일이라 숫자가 안 맞았다)
        period_start = oldest if f['scope'] == 'saved' else now - timedelta(days=f['days'])  # 저장 탭에는 기간 선택이 없다
        per_company = {}
        for a in stories:
            if _time(a['published_at']) is not None and _time(a['published_at']) < period_start:
                continue
            for k in a['companies']:
                per_company[k] = per_company.get(k, 0) + 1
        if f['scope'] == 'saved':
            wanted = set(f['saved'])
            base = [a for a in stories if a.get('id') in wanted or any(x.get('id') in wanted for x in a['also'])]
        else:
            since = now - timedelta(days=f['days'])
            fav = set(f['favorites'])
            base = [a for a in stories
                    if (_time(a['published_at']) is None or _time(a['published_at']) >= since)
                    and (f['scope'] != 'favorites' or fav & set(a['companies']))]
        # 저장 탭에서도 화면에 보이는 기업·제목 필터를 동일하게 적용한다(기간 필터만 제외).
        base = [a for a in base if (not f['company'] or f['company'] in a['companies'])
                and (not f['query'] or f['query'] in a['title'].lower())]
        topic_counts = {}
        for a in base:
            topic_counts[a['topic']] = topic_counts.get(a['topic'], 0) + 1
        rows = [a for a in base if a['topic'] == f['topic']] if f['topic'] else base
        rows = sorted(rows, key=lambda a: a['published_at'] or '', reverse=f['sort'] == 'new')
        pages = max(1, -(-len(rows) // PAGE_SIZE))
        page = min(f['page'], pages - 1)
        out = {**self._meta(entries), 'filters': {**f, 'page': page},
               'items': rows[page * PAGE_SIZE:(page + 1) * PAGE_SIZE],
               'total': len(rows), 'base_total': len(base), 'page': page, 'pages': pages, 'page_size': PAGE_SIZE,
               'has_more': page < pages - 1, 'topic_counts': topic_counts, 'company_counts': per_company}
        if f['related']:
            since = now - timedelta(days=RELATED_DAYS)
            got = [a for a in stories if f['related'] in a['companies']
                   and (_time(a['published_at']) is None or _time(a['published_at']) >= since)][:RELATED_ITEMS]
            out['related'] = {'key': f['related'], 'items': got}
        return out
