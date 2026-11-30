"""Publisher RSS headlines matched to the supplied company catalog (no article scraping)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import unescape
import re
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request

from net_tls import urlopen
import xml.etree.ElementTree as ET

FEEDS = (
    ('한국경제 · 증권', 'https://www.hankyung.com/feed/finance'),
    ('한국경제 · 경제', 'https://www.hankyung.com/feed/economy'),
    ('한국경제 · IT', 'https://www.hankyung.com/feed/it'),
    ('매일경제 · 경제', 'https://www.mk.co.kr/rss/30100041/'),
    ('매일경제 · 기업', 'https://www.mk.co.kr/rss/50100032/'),
    ('매일경제 · 증권', 'https://www.mk.co.kr/rss/50200011/'),
    ('전자신문 · 속보', 'https://rss.etnews.com/Section902.xml'),
    ('전자신문 · 금융', 'https://rss.etnews.com/02027.xml'),
    ('전자신문 · SW', 'https://rss.etnews.com/04.xml'),
)


def plain(value):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]*>', ' ', unescape(value or ''))).strip()


def safe_url(value):
    try:
        p = urlsplit(value.strip())
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
            return None
        return urlunsplit((p.scheme, p.netloc, p.path, p.query, ''))
    except (ValueError, AttributeError):
        return None


def parse_feed(xml, source):
    # Public XML is untrusted; reject DTDs and cap response size before parsing.
    if len(xml) > 2_000_000 or b'<!DOCTYPE' in xml.upper() or b'<!ENTITY' in xml.upper():
        raise ValueError('Unsupported RSS document')
    root = ET.fromstring(xml)
    if root.tag != 'rss' or root.find('channel') is None:
        raise ValueError('Not an RSS feed')
    rows = []
    for item in root.findall('./channel/item')[:300]:
        title = plain(item.findtext('title'))[:500]
        url = safe_url(item.findtext('link') or '')
        date = item.findtext('pubDate') or item.findtext('{http://purl.org/dc/elements/1.1/}date')
        try:
            dt = parsedate_to_datetime(date)
        except (ValueError, TypeError, AttributeError):
            try:
                dt = datetime.fromisoformat((date or '').replace('Z', '+00:00'))
            except ValueError:
                dt = None
        if dt is not None and dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if not title or not url:
            continue
        rows.append({'id': sha256(url.encode()).hexdigest()[:24], 'title': title,
                     'url': url, 'source': source.split(' · ')[0],
                     'published_at': dt.astimezone(timezone.utc).isoformat() if dt else None,
                     '_match_text': title + ' ' + plain(item.findtext('description'))[:12000]})
    return rows


def company_catalog(catalogs):
    rows = []
    for kind, companies in catalogs.items():
        for c in companies:
            name = c['name']
            if kind == 'finance' and not name.endswith('저축은행'):
                name += '저축은행'
            aliases = [name]
            # Only full company names: never match a bank's parent group or short abbreviation.
            if name == 'NHN KCP':
                aliases.append('엔에이치엔케이씨피')
            rows.append({'key': kind + ':' + c['corp_code'], 'kind': kind,
                         'code': c['corp_code'], 'name': name, 'aliases': aliases})
    return rows


def match_articles(articles, companies):
    patterns = []
    for company in companies:
        parts = ['\\s*'.join(re.escape(ch) for ch in re.sub(r'\s+', '', a))
                 for a in company['aliases']]
        pattern = re.compile(r'(?<![가-힣A-Za-z0-9])(?:' + '|'.join(parts)
                             + r')(?=$|[^가-힣A-Za-z0-9]|은|는|이|가|와|과|의|에|을|를|도|로)', re.I)
        patterns.append((company['key'], pattern))
    merged = {}
    for article in articles:
        keys = [key for key, pattern in patterns if pattern.search(article['_match_text'])]
        if not keys:
            continue
        if article['url'] in merged:
            merged[article['url']]['companies'] = sorted(set(merged[article['url']]['companies'] + keys))
        else:
            merged[article['url']] = {k: v for k, v in article.items() if not k.startswith('_')}
            merged[article['url']]['companies'] = keys
    return sorted(merged.values(), key=lambda a: a['published_at'] or '', reverse=True)[:300]


def fetch_feed(feed):
    name, url = feed
    try:
        request = Request(url, headers={'User-Agent': 'COMPICK-RSS/1.0', 'Accept': 'application/rss+xml, application/xml, text/xml'})
        with urlopen(request, timeout=8) as response:
            xml = response.read(2_000_001)
        rows = parse_feed(xml, name)
        return rows, {'name': name, 'url': url, 'ok': True, 'items': len(rows)}
    except Exception:
        return [], {'name': name, 'url': url, 'ok': False, 'items': 0,
                    'message': 'RSS를 불러오지 못했습니다.'}


def load_news(companies):
    with ThreadPoolExecutor(max_workers=len(FEEDS)) as pool:
        results = list(pool.map(fetch_feed, FEEDS))
    articles = [a for rows, _ in results for a in rows]
    return {'companies': companies, 'items': match_articles(articles, companies),
            'sources': [status for _, status in results],
            'fetched_at': datetime.now(timezone.utc).isoformat()}
