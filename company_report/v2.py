"""기업분석 보고서 v2의 순수 함수. DB나 파일을 읽지 않고, 받은 값만으로 계산한다.

- position/quartile: 같은 묶음 안 분포 위치(점수 아님)
- select_peers: 규모가 가까운 비교 회사 3곳
- summarize_news: 최근 30일 뉴스 제목 요약(본문 없음)
- build_tows: 데이터 규칙으로만 만드는 SWOT(네 칸 + 짝 질문), 모든 항목에 근거 문구
- select_glossary / motivation_template: 부록용
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
NEWS_DAYS = 30
TOP_HEADLINES = 5
TOWS_NEWS_LIMIT = 3
from news_service import TOPICS as NEWS_TOPICS, TOPIC_LABELS  # 뉴스 화면과 같은 주제 이름 (2026-10-29 재분류)
OPPORTUNITY_TOPICS = ('deal', 'product')
THREAT_TOPICS = ('risk',)
THREAT_FLAG_LEVELS = ('risk', 'caution')
# 리스크 낱말이 있어도 수상·지원·예방 기사면 위협으로 보지 않는다.
# 스포츠단 기사('감독')·대응 강화·근절 캠페인·사고 예방 협력 기사는 위험 낱말이 있어도 위협이 아니다(2026-10-30 전수 확인).
SPORTS = r'배구|농구|야구|축구|당구|PBA|선수|구단|챔프|리그|드래프트|우승|핑크스파이더스'
THREAT_EXCLUDE = re.compile(r'수상|표창|국무총리상|장관상|감사패|피해자 지원|피해 지원|피해 예방|예방|캠페인|고도화|강화|근절|차단|막는다|막아|'
                            r'자격|취득|협력|맞손|' + SPORTS)
# 지분·주식 보유 공시, 매각 협상, 스포츠 후원, 사내 복지는 사업 기회 신호가 아니다.
OPPORTUNITY_EXCLUDE = re.compile(r'지분|주식 수량|소유 주식|특별관계자|담보|매각|복지|\[은행\]|' + SPORTS)


# ---------- 분포 위치 ----------
def position(values: list, value, higher_is_better: bool) -> tuple[int, int] | None:
    """(순위, 비교 수). 값이 없는 회사는 빼고, 같은 값은 같은 순위."""
    if value is None:
        return None
    known = [v for v in values if v is not None]
    if not known:
        return None
    better = sum(1 for v in known if (v > value if higher_is_better else v < value))
    return better + 1, len(known)


def quartile(rank: int, n: int) -> str | None:
    """상위 25%면 'top', 하위 25%면 'bottom'. 4곳 미만이면 판단하지 않는다."""
    if n < 4:
        return None
    if rank / n <= 0.25:
        return 'top'
    if rank > n * 0.75:
        return 'bottom'
    return None


# ---------- 경쟁사 ----------
def _log_size(size) -> float | None:
    return math.log(size) if isinstance(size, (int, float)) and size > 0 else None


def select_peers(target_code: str, rows: list[dict], k: int = 3, min_group: int = 3) -> tuple[list[dict], str]:
    """rows: {'code','group','size'}. 같은 group이 k곳 이상이면 그 안에서, 아니면 전체에서 규모(log)가 가까운 순."""
    target = next((r for r in rows if r['code'] == target_code), None)
    base = _log_size(target.get('size')) if target else None
    if base is None:
        return [], 'no_size'
    others = [r for r in rows if r['code'] != target_code and _log_size(r.get('size')) is not None]
    same = [r for r in others if target.get('group') is not None and r.get('group') == target.get('group')]
    pool, scope = (same, 'group') if len(same) >= min_group else (others, 'all')
    ranked = sorted(pool, key=lambda r: (abs(_log_size(r['size']) - base), r['code']))
    return ranked[:k], scope


# ---------- 뉴스 ----------
def _parse_time(text) -> datetime | None:
    if not text:
        return None
    try:
        t = datetime.fromisoformat(str(text))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def summarize_news(items: list[dict], now: datetime, days: int = NEWS_DAYS, top: int = TOP_HEADLINES) -> dict:
    """최근 days일 제목만 요약. 같은 URL·같은 제목은 한 번만 센다."""
    start = now - timedelta(days=days)
    seen, kept = set(), []
    for x in sorted(items, key=lambda r: r.get('published_at') or '', reverse=True):
        t = _parse_time(x.get('published_at'))
        if t is None or not (start <= t <= now + timedelta(hours=1)):
            continue
        keys = {('u', x.get('url')), ('t', (x.get('title') or '').strip())}
        if keys & seen:
            continue
        seen |= keys
        kept.append({**x, 'date': t.astimezone(KST).strftime('%Y-%m-%d'),
                     'topic_label': TOPIC_LABELS.get(x.get('topic') or 'other', '기타')})
    counts: dict[str, int] = {}
    for x in kept:
        counts[x.get('topic') or 'other'] = counts.get(x.get('topic') or 'other', 0) + 1
    by_topic = sorted(((k, TOPIC_LABELS.get(k, '기타'), n) for k, n in counts.items()),
                      key=lambda r: (-r[2], list(TOPIC_LABELS).index(r[0]) if r[0] in TOPIC_LABELS else 99))
    return {'total': len(kept), 'by_topic': by_topic, 'top': kept[:top], 'items': kept,
            'start': start.astimezone(KST).strftime('%Y-%m-%d'), 'end': now.astimezone(KST).strftime('%Y-%m-%d')}


# ---------- TOWS ----------
def _metric_basis(m: dict, group_label: str) -> str:
    return f"{m['label']} {m['display']} ({m['year']}년, {group_label} {m['n']}곳 중 {m['rank']}위)"


def _news_basis(x: dict) -> str:
    return f"뉴스 제목 「{x['title']}」 ({x.get('source') or '출처 미상'}, {x['date']})"


# 사업(product) 주제는 범위가 넓어 '대출'·'서비스' 한 낱말로도 걸린다. 기회로는 새 사업 신호가 있는 제목만 쓴다.
OPPORTUNITY_PRODUCT = re.compile(r'출시|론칭|선보|진출|수주|공급계약|선정|돌파|오픈|인가|허가|취득|상장|확대|구축|도입')
SWOT_MAX = 4
WEAK_FALLBACK = 2


def _metric_line(m: dict, group_label: str) -> str:
    return f"{m['label']} {m['display']}, {group_label} {m['n']}곳 중 {m['rank']}위"


def _short(title: str, limit: int = 34) -> str:
    title = re.sub(r'\s*[-|]\s*[^-|]{1,20}$', '', title or '').strip()  # 끝의 '- 언론사' 떼기
    if len(title) <= limit:
        return title
    cut = title[:limit]
    cut = cut[:cut.rfind(' ')] if ' ' in cut[limit // 2:] else cut  # 낱말 중간에서 자르지 않기
    return cut.rstrip(' ,·…') + '…'


WORKFORCE_LABELS = ('1인 평균급여', '평균 근속', '국민연금 상실률')
SAME_STORY = 0.3  # 제목 낱말이 이만큼 겹치면 같은 사건을 다룬 다른 언론사 기사로 본다


def _words(title: str) -> set:
    return {w for w in re.findall(r'[가-힣A-Za-z0-9]{2,}', title or '')}


def _same_story(title: str, picked: list[dict], common: frozenset = frozenset()) -> bool:
    """회사 이름처럼 거의 모든 제목에 나오는 낱말(common)은 빼고, 겹치는 비율이 높거나 고유 낱말이 2개 이상 겹치면 같은 사건."""
    a = _words(title) - common
    for x in picked:
        b = _words(x['title']) - common
        shared = a & b
        if a and b and (len(shared) / len(a | b) >= SAME_STORY or len(shared) >= 2):
            return True
    return False


def _common_words(news_items: list[dict]) -> frozenset:
    counts: dict[str, int] = {}
    for x in news_items:
        for w in _words(x.get('title')):
            counts[w] = counts.get(w, 0) + 1
    return frozenset(w for w, n in counts.items() if n >= max(3, len(news_items) * 0.3))


def _combos(out: dict) -> list[dict]:
    """강점·약점과 기회·위협을 짝지어 면접·자소서에서 생각해 볼 질문으로 만든다(데이터가 있는 짝만)."""
    # 급여·근속 같은 인력 지표는 사업 기회·위협과 짝지으면 어색하다. 재무 지표만 짝짓는다.
    def first(k):
        return next((x for x in out[k] if k in 'OT' or x.get('label') not in WORKFORCE_LABELS), None)
    s, w, o, t = (first(k) for k in 'SWOT')
    rows = []
    if s and o:
        rows.append({'k': 'SO', 'name': '강점×기회', 't': f"{s['label']} 강점을 「{o['short']}」 같은 기회에 어떻게 쓸 수 있을까?"})
    if s and t:
        rows.append({'k': 'ST', 'name': '강점×위협', 't': f"{s['label']} 강점으로 「{t['short']}」 같은 위험에 어떻게 대응할 수 있을까?"})
    if w and o:
        rows.append({'k': 'WO', 'name': '약점×기회', 't': f"「{o['short']}」 기회를 살리려면 {w['label']}은(는) 어떻게 보완해야 할까?"})
    if w and t:
        rows.append({'k': 'WT', 'name': '약점×위협', 't': f"{w['label']}과(와) 「{t['short']}」 같은 위험이 겹치면 무엇을 먼저 확인해야 할까?"})
    return rows


def build_tows(metrics: list[dict], news_items: list[dict], flags: list[dict], group_label: str) -> dict:
    """SWOT 네 칸과 짝(SO·ST·WO·WT) 질문.

    S: 비교 묶음 상위 25% 지표(좋은 순, 최대 4). W: 하위 25%(나쁜 순, 최대 4). 한쪽이 비면
    회사 지표 가운데 순위가 가장 높은(낮은) 2개를 '상대적으로 높은(낮은) 편'으로 보인다(비교 묶음 위치를 그대로 적음).
    O: 제휴 기사와 새 사업 신호가 있는 사업 기사. 위험 낱말이 든 제목은 기회로 쓰지 않는다.
    T: 규제·사건 기사(수상·지원 기사 제외)와 주의 이상 공시 경고.
    """
    out: dict[str, list] = {'S': [], 'W': [], 'O': [], 'T': []}
    order = sorted(metrics, key=lambda m: m['rank'] / m['n'])
    for m in order:
        q = quartile(m['rank'], m['n'])
        if q == 'top' and len(out['S']) < SWOT_MAX:
            out['S'].append({'t': _metric_line(m, group_label), 'label': m['label'], 'basis': _metric_basis(m, group_label)})
    if not out['S']:
        for m in [m for m in order if m['n'] >= 4 and m['rank'] <= m['n'] / 2][:WEAK_FALLBACK]:  # 중앙값 위만
            out['S'].append({'t': _metric_line(m, group_label) + ' (회사 지표 중 상대적으로 높은 편)',
                             'label': m['label'], 'basis': _metric_basis(m, group_label)})
    for m in reversed(order):
        if quartile(m['rank'], m['n']) == 'bottom' and len(out['W']) < SWOT_MAX:
            out['W'].append({'t': _metric_line(m, group_label), 'label': m['label'], 'basis': _metric_basis(m, group_label)})
    if not out['W']:
        strong = {x['label'] for x in out['S']}
        for m in [m for m in reversed(order) if m['label'] not in strong and m['n'] >= 4
                  and m['rank'] > m['n'] / 2][:WEAK_FALLBACK]:  # 중앙값 아래만
            out['W'].append({'t': _metric_line(m, group_label) + ' (회사 지표 중 상대적으로 낮은 편)',
                             'label': m['label'], 'basis': _metric_basis(m, group_label)})
    risky = re.compile(dict(NEWS_TOPICS)['risk'])
    common = _common_words(news_items)
    for x in news_items:
        title = x.get('title') or ''
        if len(out['O']) >= TOWS_NEWS_LIMIT or risky.search(title) or OPPORTUNITY_EXCLUDE.search(title) \
                or _same_story(title, out['O'], common):
            continue
        if x.get('topic') == 'deal' or (x.get('topic') in OPPORTUNITY_TOPICS and OPPORTUNITY_PRODUCT.search(title)):
            out['O'].append({'t': f"{x['topic_label']}: {_short(title)}", 'short': _short(title, 30), 'title': title,
                             'basis': _news_basis(x), 'url': x.get('url')})
    for x in news_items:
        title = x.get('title') or ''
        if len(out['T']) >= TOWS_NEWS_LIMIT:
            break
        if (x.get('topic') in THREAT_TOPICS or risky.search(title)) and not THREAT_EXCLUDE.search(title) \
                and not _same_story(title, [y for y in out['T'] if 'title' in y], common):
            out['T'].append({'t': f"규제·사건 보도: {_short(title)}", 'short': _short(title, 30), 'title': title,
                             'basis': _news_basis(x), 'url': x.get('url')})
    for f in flags:
        if f.get('level') in THREAT_FLAG_LEVELS:
            out['T'].append({'t': f"공시 수치 경고: {f['message']}", 'short': f['message'][:22], 'basis': f"DB 경고: {f['message']}"})
    out['combos'] = _combos(out)
    return out


# ---------- 연혁 ----------
# 사업보고서 연혁에는 이사 재선임·본점 이전 같은 정기 항목이 많다. 보고서에는 회사의 큰 변화만 보인다.
ROUTINE_HISTORY = re.compile(r'사외이사|사내이사|기타비상무이사|감사위원|재선임|주주총회|정기주총|임시주총|본점|소재지|사옥 이전|'
                             r'^\S+(?:시|도) \S+(?:구|군|시)\b|모범납세자')
MILESTONE_LIMIT = 10


def select_milestones(events: list[dict], limit: int = MILESTONE_LIMIT) -> list[dict]:
    """정기 항목을 빼고 날짜순 정렬. 가장 이른 항목(설립 등) 하나 + 최근 항목으로 limit개."""
    kept = [e for e in events if e.get('date') and e.get('text') and not ROUTINE_HISTORY.search(e['text'])]
    kept = sorted(kept, key=lambda e: e['date'])
    if len(kept) <= limit:
        return kept
    return kept[:1] + kept[-(limit - 1):]


# ---------- 용어 ----------
GLOSSARY = [
    {'term': '별도재무제표(OFS)', 'triggers': ('별도', 'OFS'),
     'definition': '자회사를 합치지 않고 회사 한 곳만의 숫자로 만든 재무제표예요. 연결재무제표와 숫자가 다를 수 있어요.'},
    {'term': '매출액증가율', 'triggers': ('매출액증가율',), 'definition': '올해 매출이 작년보다 몇 % 늘었는지 보여 줘요. (올해 매출 ÷ 작년 매출) − 1.'},
    {'term': '총자산증가율', 'triggers': ('총자산증가율',), 'definition': '회사가 가진 자산 전체가 1년 동안 몇 % 늘었는지예요.'},
    {'term': '영업이익률', 'triggers': ('영업이익률',), 'definition': '매출 중 본업에서 남긴 이익의 비율이에요. 영업이익 ÷ 매출액.'},
    {'term': 'ROA', 'triggers': ('ROA', '총자산이익율'),
     'definition': '총자산이익률. 가진 자산으로 1년에 이익을 얼마나 냈는지 보여 줘요. 당기순이익 ÷ (평균)총자산.'},
    {'term': 'ROE', 'triggers': ('ROE', '자기자본이익율'),
     'definition': '자기자본이익률. 주주 돈(자기자본)으로 이익을 얼마나 냈는지예요. 당기순이익 ÷ 자기자본.'},
    {'term': '부채비율', 'triggers': ('부채비율',), 'definition': '자본 대비 부채의 크기예요. 부채총계 ÷ 자본총계. 업종마다 보통 수준이 달라요.'},
    {'term': '자기자본비율', 'triggers': ('자기자본비율',),
     'definition': '전체 자산 중 갚을 필요가 없는 자기 돈(자본)의 비중이에요. 자본총계 ÷ 자산총계.'},
    {'term': '유동비율', 'triggers': ('유동비율',),
     'definition': '1년 안에 갚을 빚(유동부채) 대비 1년 안에 현금화할 수 있는 자산(유동자산)의 비율이에요. 100% 미만이면 단기 지급 여력을 따로 확인해 봐야 해요.'},
    {'term': '영업활동현금흐름', 'triggers': ('영업활동현금흐름',),
     'definition': '본업으로 실제 들어오고 나간 현금의 합이에요. 장부상 이익과 다를 수 있어요.'},
    {'term': '현금창출력', 'triggers': ('현금창출력',),
     'definition': '영업활동현금흐름 ÷ 평균자산. 이자 지급을 영업활동에 넣어 공시한 회사는 그 이자를 다시 더해 회사마다 기준을 맞춰요.'},
    {'term': '정산금', 'triggers': ('정산금',),
     'definition': '결제대행사가 가맹점에 넘겨주기 전까지 잠시 맡아 두는 돈이에요. 부채로 잡혀 부채비율이 높아 보일 수 있어요.'},
    {'term': 'BIS 자기자본비율', 'triggers': ('BIS',),
     'definition': '위험가중자산 대비 자기자본 비율이에요. 손실이 나도 버틸 자본이 충분한지 보는 건전성 지표예요.'},
    {'term': '고정이하여신비율', 'triggers': ('고정이하여신',),
     'definition': '전체 대출 중 고정·회수의문·추정손실로 분류된 부실 대출의 비율이에요. 낮을수록 대출 건전성이 좋아요.'},
    {'term': '유동성비율(저축은행)', 'triggers': ('유동성비율',),
     'definition': '만기 3개월 이내 유동성부채 대비 유동성자산의 비율이에요. 예금 인출 등에 바로 대응할 수 있는지 봐요.'},
    {'term': '예대율', 'triggers': ('예대율',), 'definition': '받은 예금 대비 내준 대출의 비율이에요.'},
    {'term': '소액신용대출', 'triggers': ('소액신용대출',),
     'definition': '저축은행이 담보 없이 내주는 소액(300만원 이하) 신용대출이에요.'},
    {'term': '소액신용대출 연체비율', 'triggers': ('소액신용대출',),
     'definition': '담보 없이 300만원 이하로 내준 소액 신용대출 가운데 제때 갚지 못한 대출의 비중이에요.'},
    {'term': '국민연금 상실률', 'triggers': ('상실률', '상실자'),
     'definition': '12개월 동안 국민연금 가입 자격을 잃은 인원을 평균 가입자 수로 나눈 값이에요. 퇴사 외에 납부예외 등도 포함돼 퇴사율과 같지 않아요.'},
    {'term': '국민연금 취득률', 'triggers': ('취득률',),
     'definition': '12개월 동안 새로 가입 자격을 얻은 인원을 평균 가입자 수로 나눈 값이에요. 입사자 수와 정확히 같지는 않아요.'},
    {'term': 'PG', 'triggers': ('PG', '전자지급결제대행', '전자지불', '전자결제'),
     'definition': '전자지급결제대행. 온라인 가맹점 대신 카드·계좌 결제를 처리하고 대금을 정산해 주는 사업이에요.'},
    {'term': 'VAN', 'triggers': ('VAN', '부가통신'),
     'definition': '부가가치통신망. 가맹점 단말기와 카드사 사이에서 결제 승인 정보를 중계하는 사업이에요.'},
    {'term': 'SWOT 분석', 'triggers': ('SWOT',),
     'definition': '회사 안의 강점(S)·약점(W)과 회사 밖의 기회(O)·위협(T)을 네 칸에 나눠 보는 정리 방법이에요. 칸끼리 짝지어 전략을 생각하면 TOWS라고도 불러요.'},
]


def select_glossary(text: str, glossary: list[dict] | None = None) -> list[dict]:
    entries = GLOSSARY if glossary is None else glossary
    return [g for g in entries if any(t in text for t in g['triggers'])]


# ---------- 면접 준비 템플릿 ----------
def motivation_template(company: str, facts: list[str]) -> str:
    picked = facts[:3]
    lines = [f'저는 [관심 분야] 때문에 {company}에 지원했습니다.']
    if picked:
        lines.append('보고서에서 확인한 사실: ' + ' / '.join(picked) + '.')
        lines.append('이 중 [한 가지]가 제 [경험·역량]과 이어지는 이유는 [구체적인 사례]입니다.')
    else:
        lines.append('[회사에서 확인한 사실 1~2개]와 제 [경험·역량]이 이어지는 이유는 [구체적인 사례]입니다.')
    lines.append('입사 후에는 [직무]에서 [첫 1년 목표]를 해내고 싶습니다.')
    return '\n'.join(lines)


SELF_INTRO_TEMPLATE = '\n'.join([
    '안녕하세요, [지원 직무]에 지원한 [이름]입니다.',
    '저는 [핵심 역량 1가지]를 갖춘 사람입니다. [경험: 언제, 무엇을, 어떤 결과]가 그 근거입니다.',
    '이 경험을 [회사 이름]의 [사업·직무]에서 [이렇게] 쓰고 싶습니다.',
])

SELF_CHECKLIST = [
    '회사 주력 사업을 한 문장으로 말할 수 있다.',
    '최근 3년 매출·이익 흐름(늘었는지, 줄었는지)을 숫자로 말할 수 있다.',
    '비교할 회사 1곳을 정하고, 주력 사업·매출 흐름·고용 조건 중 한 항목의 차이를 자료와 함께 설명할 수 있다.',
    '최근 한 달 뉴스 중 지원 직무와 관련된 것을 하나 골라 의견을 말할 수 있다.',
    '보고서의 유의점(약점·위협) 하나에 대해 내 생각을 정리했다.',
    '지원 직무가 실제로 하는 일을 채용 공고나 현직자 자료로 확인했다.',
    '1분 자기소개를 소리 내어 시간을 재며 연습했다.',
    '면접 마지막에 할 질문을 2개 준비했다.',
]
