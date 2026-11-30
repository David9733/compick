"""보고서 v2 문서(v2_doc.build_document) -> HTML. 5K-B 디자인(page_css)을 그대로 쓴다."""
from __future__ import annotations

import base64
import html
import re
from urllib.parse import quote, urlparse

from company_report import BANNED, HERE, page_css, vbar, v2

E = lambda x: html.escape(str(x), quote=True)

EXTRA_CSS = """
.kpi td b { white-space: nowrap; }
.rank-line { font-size: 9pt; color: #6b625a; margin: 1mm 0 4mm; }
h4 { font-size: 9.8pt; margin: 4mm 0 1.5mm; color: #4a4038; }
table.narrow { width: auto; min-width: 50%; }
table.news td:nth-child(3), table.news th:nth-child(3) { text-align: left; }
table.news td:first-child { white-space: nowrap; }
table.peers th, table.peers td { font-size: 8.4pt; }
.tows { width: 100%; border-collapse: collapse; }
.tows td { width: 50%; vertical-align: top; text-align: left; border: 0.6px solid #bbb; padding: 2mm 3mm; }
.tows b.q { display: block; margin-bottom: 1mm; }
.tows li small, ul.basis li small { display: block; color: #6b625a; font-size: 7.8pt; }
.tows .none { color: #6b625a; font-size: 8.4pt; }
/* 2026-10-30 SWOT 칸마다 색 포인트: 강점 초록, 약점 주황, 기회 파랑, 위협 빨강 */
.tows td.sw-s { border-left: 2.4px solid #2f8a57; background: #f3faf5; } .tows td.sw-s b.q { color: #22703f; }
.tows td.sw-w { border-left: 2.4px solid #d07a1f; background: #fdf7ef; } .tows td.sw-w b.q { color: #a55a0d; }
.tows td.sw-o { border-left: 2.4px solid #2f6fb5; background: #f2f7fd; } .tows td.sw-o b.q { color: #1f5893; }
.tows td.sw-t { border-left: 2.4px solid #c0392b; background: #fdf3f2; } .tows td.sw-t b.q { color: #9f2a1f; }
.tows b.q { font-size: 10pt; letter-spacing: .2px; }
.tows em.hl { font-style: normal; font-weight: 700; }
.tows td.sw-s em.hl, .tows td.sw-s li::marker { color: #22703f; } .tows td.sw-w em.hl, .tows td.sw-w li::marker { color: #a55a0d; }
.tows td.sw-o em.hl, .tows td.sw-o li::marker { color: #1f5893; } .tows td.sw-t em.hl, .tows td.sw-t li::marker { color: #9f2a1f; }
.iq-type.sw-pair-so { background: #e3f3ea; color: #22703f; } .iq-type.sw-pair-st { background: #e6eefa; color: #1f5893; }
.iq-type.sw-pair-wo { background: #fcecd9; color: #a55a0d; } .iq-type.sw-pair-wt { background: #fbe3e0; color: #9f2a1f; }
.tpl { white-space: pre-line; border: 0.6px dashed #bbb; padding: 2.5mm 3mm; font-size: 9pt; background: #fffdf5; }
ul.check { list-style: none; padding-left: 0; } ul.check li::before { content: '☐ '; }
.gl td:first-child { width: 26%; font-weight: 500; } .gl td { text-align: left; }
.tpl, .tows, h4 { break-inside: avoid; } h4 { break-after: avoid; }
/* 2026-11-01: 제목이 쪽 끝에 홀로 남거나 짧은 목록이 한두 줄만 넘어가지 않게 묶는다 (Chrome은 break-after:avoid를 잘 안 지킨다) */
.keep, ul.tl, ul.check, ul.basis, ul.pv, .kpi, table.kv { break-inside: avoid; }
.part { break-before: auto; margin-top: 8mm; }  /* 부록을 새 쪽으로 강제하면 앞 쪽이 거의 빈 채로 넘어간다 */
table.basis3 td:last-child, table.basis3 th:last-child { text-align: left; }
/* 2026-11-02 EXPLORE-10: 표 열 너비를 고정하고(첫 열은 항목 이름이라 넓게), 글 칸은 왼쪽·숫자 칸은 오른쪽, 긴 글·큰 숫자는 칸 안에서 줄바꿈 */
/* 2026-11-02 승연: 칸을 같은 너비로 고정했더니 짧은 숫자가 넓은 칸 끝에 붙어 옆 글 칸과 엉겼다. 숫자 열은 내용만큼만 차지하고
   (오른쪽 정렬, 오른쪽 여백을 넉넉히), 남는 너비는 글 열이 나눠 쓴다. 뉴스 표는 제목 칸이 남는 너비를 모두 쓴다 */
th.txt, td.txt { text-align: left; word-break: keep-all; overflow-wrap: anywhere; }
th.num, td.num { text-align: right; white-space: nowrap; width: 1%; padding-right: 6mm; font-variant-numeric: tabular-nums; }
th.num:last-child, td.num:last-child { padding-right: 2mm; }
table:not(.kpi):not(.tows) { table-layout: auto !important; }
table.narrow { width: 50% !important; min-width: 0; }
table.numgrid th.num, table.numgrid td.num { width: auto; }
table.numgrid th:first-child, table.numgrid td:first-child { width: 30%; }
table.news th, table.news td { white-space: nowrap; width: 1%; }
table.news th:nth-child(3), table.news td:nth-child(3) { white-space: normal; width: auto; }
.missing { font-size: 8.4pt; color: #8c8178; margin: 5mm 0 2mm; }
ul.iq { list-style: none; padding-left: 0; margin: 1mm 0 2mm; } ul.iq li { padding: 1.6mm 0; border-bottom: 0.5px solid #eee5d8; break-inside: avoid; }
ul.iq small { display: block; color: #6b625a; font-size: 7.8pt; margin-top: .6mm; } ul.iq a, .iq-more a { color: #7a5a00; }
.iq-type { display: inline-block; min-width: 13mm; margin-right: 2mm; padding: .2mm 1.6mm; border-radius: 2mm; background: #fff1c2; color: #6c5000; font-size: 7.8pt; text-align: center; }
.iq-more { font-size: 8.4pt; color: #6b625a; margin: 1mm 0 3mm; }
/* 2026-11-02 EXPLORE-08: 핵심가치·인재상 카드를 같은 3칸 격자로(글 길이에 따라 카드 크기가 들쭉날쭉하지 않게), 어절 단위 줄바꿈 */
ul.pv { list-style: none; padding: 0; margin: .5mm 0 2mm; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1.5mm; }
ul.pv li { border: 0.6px solid #e6d7a8; background: #fffaf0; border-radius: 2mm; padding: 1.6mm 2.4mm; font-size: 8.6pt; break-inside: avoid;
  word-break: keep-all; overflow-wrap: break-word; line-height: 1.5; }
ul.pv li b { color: #6c5000; } ul.pv li span { display: block; color: #6b625a; font-size: 7.8pt; margin-top: .4mm; }
.pv-line { margin: .8mm 0; font-size: 9pt; } .pv-line b, .pv-label { color: #6c5000; font-weight: 700; margin-right: 2mm; }
.pv-label { margin: 2mm 0 .5mm; font-size: 8.6pt; }
ul.tl { list-style: none; padding: 0 0 0 3mm; margin: 1mm 0; border-left: 0.8px solid #e0c97a; }
ul.tl li { position: relative; padding: 0 0 1.6mm 3mm; font-size: 8.8pt; break-inside: avoid; }
ul.tl li::before { content: ''; position: absolute; left: -4.15mm; top: 1.4mm; width: 2mm; height: 2mm; border-radius: 50%; background: #f5b800; }
ul.tl li b { display: inline-block; min-width: 15mm; color: #6c5000; font-variant-numeric: tabular-nums; }
.part-label { font-size: 8pt; color: #6b625a; letter-spacing: .5px; }
@media screen {
 .kpi td b { font-size: clamp(18px, 5.4vw, 26px); }
 h4 { font-size: 16px; } .rank-line { font-size: 14px; }
 table.peers th, table.peers td { font-size: 13px; }
 .tows li small, ul.basis li small { font-size: 12px; }
 .tpl { font-size: 14px; } .missing { font-size: 13px; }
 ul.iq li { font-size: 14px; } ul.iq small, .iq-type, .iq-more { font-size: 12px; }
 ul.pv li, .pv-line, ul.tl li { font-size: 14px; } ul.pv li span, .pv-label { font-size: 12px; }
 @media(max-width:600px) {
   table.peers th, table.peers td, table.news td { font-size: 11px; padding: 6px 4px; }
   .tows td { display: block; width: 100%; }
   ul.pv { grid-template-columns: 1fr; }
   table.narrow { width: 100% !important; }
   table.kpi, table.kpi tbody { display: block; }
   table.kpi tr { display: grid; grid-template-columns: 1fr 1fr; }
   table.kpi td { display: block; border-bottom: 0.6px solid #ddd; }
   .kpi td b { font-size: clamp(18px, 6vw, 24px); }
 }
}
"""


def link(text, url) -> str:
    if url and urlparse(url).scheme == 'https':
        return f'<a href="{E(url)}" target="_blank" rel="noopener noreferrer">{E(text)}</a>'
    return E(text)


def cell(value) -> str:
    return link(value['text'], value.get('url')) if isinstance(value, dict) else E(value)


# 2026-11-02 EXPLORE-10: 숫자 칸은 오른쪽, 글 칸은 왼쪽. 숫자·단위·부호·'확인 안 됨' 같은 빈 값 표시만 숫자 칸으로 본다
_NUMERIC = re.compile(r'^(약|최대|최소)?[\s+\-−±▲▼△▽]*[\d,.]+\s*(%p|%|배|원|억원|만원|천원|백만원|조원|명|개|곳|년|개월|일|점|위|회|건|km|분)?'
                      r'(\s*\(.*\))?\s*$')
_EMPTY = {'', '-', '—', '확인 안 됨', '미확인', '해당 없음', '자료 없음'}


def _blank(text) -> bool:
    """값이 없다는 표시(확인 안 됨, 공시 면제, 표시 안 함, 보류)는 열의 정렬을 정할 때 세지 않는다."""
    return text in _EMPTY or text.startswith('확인 안 됨') or any(w in text for w in ('면제', '표시 안 함', '보류'))


def _text(value) -> str:
    return (value.get('text') if isinstance(value, dict) else str(value if value is not None else '')).strip()


def column_classes(rows, width) -> list[str]:
    """열마다 한 정렬: 빈 값 표시를 빼고 모든 칸이 숫자면 'num', 아니면 'txt'. 첫 열(항목 이름)은 늘 'txt'."""
    out = []
    for i in range(width):
        cells = [_text(r[i]) for r in rows if i < len(r)]
        filled = [t for t in cells if not _blank(t)]
        out.append('num' if i and filled and all(_NUMERIC.match(t) for t in filled) else 'txt')
    return out


def src_line(sources, ids) -> str:
    by = {s['id']: s for s in sources}
    parts = [link(by[i]['label'] + (' ↗' if by[i].get('url') else ''), by[i].get('url')) for i in dict.fromkeys(ids) if i in by]
    return f'<div class="src">자료: {", ".join(parts)}</div>' if parts else ''


def basis_list(items, cls='basis') -> str:
    return f'<ul class="{cls}">' + ''.join(
        f'<li>{E(x["t"])}<small>근거: {link(x["basis"], x.get("url"))}</small></li>' for x in items) + '</ul>'


def _swot_item(x) -> str:
    """앞머리(지표 이름이나 '제휴:' 같은 갈래)를 칸 색으로 굵게, 나머지는 그대로."""
    text, label = x['t'], x.get('label')
    if label and text.startswith(label):
        head, rest = label, text[len(label):]
    elif ': ' in text:
        head, rest = text.split(': ', 1)
        head, rest = head + ':', ' ' + rest
    else:
        head, rest = '', text
    lead = f'<em class="hl">{E(head)}</em>' if head else ''
    basis = x['basis']
    if label:
        # 수치·순위는 분석 줄에 한 번만, 근거 줄에는 해당 연도를 남긴다.
        match = re.search(r'\((\d{4}년),', basis)
        if match:
            basis = match.group(1) + ' 공시값, 비교 묶음 순위 기준'
    elif x.get('title'):
        # 뉴스 제목 전체는 한 번만 표시하고, 출처·날짜는 근거 링크로 유지한다.
        rest = ' ' + x['title'] if head else x['title']
        basis = basis.split('」 (', 1)[-1].removesuffix(')') if '」 (' in basis else basis
    elif basis.startswith('DB 경고: ') and basis[7:] in text:
        basis = '공시 DB 경고 항목'
    return f'<li>{lead}{E(rest)}<small>근거: {link(basis, x.get("url"))}</small></li>'


def render_tows(t) -> str:
    names = {'S': '강점 S (Strength)', 'W': '약점 W (Weakness)', 'O': '기회 O (Opportunity)', 'T': '위협 T (Threat)'}
    def quad(q):
        empty = {'S': '비교 묶음 중앙값보다 위인 지표가 없어요.', 'W': '모든 지표가 비교 묶음 중앙값 이상이에요.',
                 'O': '최근 30일 뉴스에서 제휴·새 사업 기사를 찾지 못했어요.', 'T': '최근 30일 규제·사건 기사와 공시 경고가 없어요.'}[q]
        body = ('<ul class="basis">' + ''.join(_swot_item(x) for x in t[q]) + '</ul>') if t[q] else f'<p class="none">{empty}</p>'
        return f'<td class="sw-{q.lower()}"><b class="q">{names[q]}</b>{body}</td>'
    table = f'<table class="tows"><tr>{quad("S")}{quad("W")}</tr><tr>{quad("O")}{quad("T")}</tr></table>'
    combos = t.get('combos') or []
    if not combos:
        return table
    rows = ''.join(f'<li><span class="iq-type sw-pair-{c["k"].lower()}">{E(c["name"])}</span>{E(c["t"])}</li>' for c in combos)
    return (table + '<h4>면접에서 써먹을 질문</h4>'
            '<p class="note">강점·약점과 기회·위협을 하나씩 짝지었어요.</p>'
            f'<ul class="iq">{rows}</ul>')


def _chips(items) -> str:
    rows = []
    for x in items:
        if not x.get('name'):
            continue
        desc = f'<span>{E(x["desc"])}</span>' if x.get('desc') else ''
        rows.append(f'<li><b>{E(x["name"])}</b>{desc}</li>')
    return '<ul class="pv">' + ''.join(rows) + '</ul>'


def render_profile(p) -> str:
    """핵심가치·인재상·미션·비전(회사 공식 홈페이지)과 주요 연혁. 확인한 것만 보인다."""
    v, h, out = p.get('values') or {}, p.get('history') or {}, []
    mission, vision = (v.get('mission') or '').strip(), (v.get('vision') or '').strip()
    values, talent = v.get('values') or [], v.get('talent') or []
    ceo = (v.get('ceo_message') or '').strip()   # 2026-11-01 크롤링 추가분: CEO 인사말 요지(원문 표현)
    if mission or vision or values or talent or ceo:
        out.append('<h4>회사가 내세우는 가치</h4>')
        if mission:
            out.append(f'<p class="pv-line"><b>미션</b>{E(mission)}</p>')
        if vision:
            out.append(f'<p class="pv-line"><b>비전</b>{E(vision)}</p>')
        if values:
            out.append('<p class="pv-label">핵심가치</p>' + _chips(values))
        if talent:
            out.append('<p class="pv-label">인재상</p>' + _chips(talent))
        if ceo:
            out.append(f'<p class="pv-line"><b>CEO 인사말</b>{E(ceo)}</p>')
        url = _https(v.get('source_url'))
        scope = ' (그룹 공통)' if v.get('scope') == '그룹' else ''
        link = f'<a href="{E(url)}" {NEW_TAB}>회사 공식 홈페이지{scope} ↗</a>' if url else f'회사 공식 홈페이지{scope}'
        checked = (v.get('fetched_at') or '')[:10] or p.get('values_checked_at') or ''
        how = {'v2_crawl': ' · 홈페이지 원문에서 자동 정리, 원문 대조 통과',
               'v3_official_quote': ' · 홈페이지 원문 문장 그대로 옮김'}.get(v.get('origin'), '')
        out.append(f'<p class="src">출처: {link}, {E(checked)} 확인{how}</p>')
    events = h.get('events') or []
    if events:
        out.append('<h4>주요 연혁</h4><ul class="tl">' + ''.join(
            f'<li><b>{E(e["date"])}</b><span>{E(e["text"])}</span></li>' for e in events) + '</ul>')
        url = _https(h.get('source_url'))
        label = E(h.get('source') or '출처')
        link = f'<a href="{E(url)}" {NEW_TAB}>{label} ↗</a>' if url else label
        more = f"전체 {h.get('total')}건 중 이사 선임·본점 이전 같은 정기 항목을 빼고 {len(events)}건" if h.get('total', 0) > len(events) else f'{len(events)}건'
        out.append(f'<p class="src">{more}. 출처: {link}</p>')
    return ''.join(out)


def render_block(b, sources) -> str:
    kind = b['type']
    if kind == 'p':
        return f'<p>{E(b["text"])}</p>'
    if kind == 'note':
        return f'<p class="note">{E(b["text"])}</p>'
    if kind == 'h4':
        return f'<h4>{E(b["text"])}</h4>'
    if kind == 'list':
        return basis_list(b['items'])
    if kind == 'src':
        return src_line(sources, b['ids'])
    if kind == 'tows':
        return render_tows(b['tows'])
    if kind == 'profile':
        return render_profile(b['profile'])
    if kind == 'table':
        cols = column_classes(b['rows'], len(b['head']))
        head = ''.join(f'<th class="{cols[i]}">{E(h)}</th>' for i, h in enumerate(b['head']))
        rows = ''.join('<tr>' + ''.join(f'<td class="{cols[i] if i < len(cols) else "txt"}">{cell(v)}</td>' for i, v in enumerate(r))
                       + '</tr>' for r in b['rows'])
        # 첫 열 말고 모두 숫자인 표(연도별 재무, 경쟁사 비교)는 숫자 열을 같은 너비로 고르게 편다
        grid = ' numgrid' if len(cols) >= 3 and all(c == 'num' for c in cols[1:]) else ''
        return f'<table class="{E(b.get("cls", ""))}{grid}"><tr>{head}</tr>{rows}</table>'
    if kind == 'charts':
        figs = ''.join(f'<div><div class="fig"><span class="t">{E(c["title"])}</span><span class="u">단위: {E(c["unit"])}</span>'
                       f'{vbar(c["labels"], c["values"]).replace(">미수집<", ">확인 안 됨<")}</div></div>' for c in b['items'])
        return f'<div class="two">{figs}</div>'
    raise ValueError(f'unknown block {kind}')


def _text_of(markup: str) -> str:
    return html.unescape(re.sub(r'<[^>]+>', ' ', markup))


NEW_TAB = 'target="_blank" rel="noopener noreferrer"'


def _https(url) -> str | None:
    return url if isinstance(url, str) and urlparse(url).scheme == 'https' and urlparse(url).netloc else None


def interview_block(d) -> str:
    """공개 웹에서 확인한 면접 질문(유형별) + 더 찾아볼 링크. 질문이 없으면 없다고만 쓴다."""
    company, info = d['meta']['company'], d.get('interview') or {}
    questions = info.get('questions') or []
    out = [f'<h4>공개된 면접 질문{f" ({len(questions)}개)" if questions else ""}</h4>']
    if questions:
        out.append(f'<p class="note">공개된 면접 후기에 나온 질문이에요. 연도·직무에 따라 다를 수 있어요. '
                   f'({E(info.get("checked_at") or "")} 기준)</p>')
        items = []
        for kind in ('인성', '직무', 'PT·토론', '기타'):
            for q in (x for x in questions if x['type'] == kind):
                url, year = _https(q.get('source_url')), q.get('year')
                src = (f'<a href="{E(url)}" target="_blank" rel="noopener noreferrer">{E(q.get("source_title") or "출처")}</a>' if url else E(q.get('source_title') or ''))
                items.append(f'<li><span class="iq-type">{E(kind)}</span>{E(q["q"])}'
                             f'<small>{f"{E(year)}년 면접 · " if year else ""}{src}</small></li>')
        out.append(f'<ul class="iq">{"".join(items)}</ul>')
    else:
        peer = info.get('peer') or {}
        pq = peer.get('questions') or []
        if pq:
            out[0] = f'<h4>{E(peer.get("title") or "같은 업종 회사의")} 실제 면접 질문 ({len(pq)}개)</h4>'
            out.append(f'<p class="note">이 회사 면접 후기는 아직 없어서 {E(peer.get("scope") or "")} 다른 회사의 질문을 모았어요. '
                       f'({E(info.get("checked_at") or "")} 기준)</p>')
            items = []
            for q in pq:
                url, year = _https(q.get('source_url')), q.get('year')
                src = (f'<a href="{E(url)}" {NEW_TAB}>{E(q.get("source_title") or "출처")}</a>' if url else E(q.get('source_title') or ''))
                items.append(f'<li><span class="iq-type">{E(q["type"])}</span>{E(q["q"])}'
                             f'<small><b>{E(q["company"])}</b> · {f"{E(year)}년 면접 · " if year else ""}{src}</small></li>')
            out.append(f'<ul class="iq">{"".join(items)}</ul>')
        else:
            out.append('<p class="note">공개 웹페이지에서 확인한 이 회사 면접 질문이 아직 없어요.</p>')
    query = quote(f'{company} 면접 후기')
    out.append('<p class="iq-more">더 찾아보기: '
               f'<a href="https://www.jobplanet.co.kr/search?query={quote(company)}" {NEW_TAB}>잡플래닛 ↗</a> · '
               f'<a href="https://www.google.com/search?q={query}" {NEW_TAB}>웹 검색 ↗</a></p>')
    return ''.join(out)


def appendix(d, body_text) -> str:
    glossary = v2.select_glossary(body_text + ' SWOT')
    gl = ''.join(f'<tr><td>{E(g["term"])}</td><td>{E(g["definition"])}</td></tr>' for g in glossary)
    checks = ''.join(f'<li>{E(x)}</li>' for x in v2.SELF_CHECKLIST)
    return ('<div class="part"></div><h2>부록</h2>'
            f'<h3><span>A</span>보고서에 나온 용어</h3><table class="gl">{gl}</table>'
            '<h3><span>B</span>면접 준비</h3>'
            + interview_block(d) +
            f'<h3><span>C</span>셀프 체크리스트</h3><ul class="check">{checks}</ul>')


def check(d) -> list[str]:
    """출판 전 검사: TOWS 근거 누락, 금지 표현."""
    errors = []
    for s in d['sections']:
        for b in s['blocks']:
            if b['type'] == 'tows':
                errors += [f'SWOT {q} 근거 없음' for q, items in b['tows'].items() if q in 'SWOT' for x in items if not x.get('basis')]
    return errors


# 제목 안에는 <span>만 온다고 보고, 제목 밖 문단까지 삼키지 않게 다른 태그가 나오면 멈춘다
_HEAD = r'<h([34])\b[^>]*>(?:(?!</?(?:h[1-6]|p|div|ul|ol|table)\b).)*?</h\{n}>'
_HEAD_RUN = re.compile(r'((?:' + _HEAD.format(n=2) + r'\s*)(?:<h([34])\b[^>]*>(?:(?!</?(?:h[1-6]|p|div|ul|ol|table)\b).)*?</h\3>\s*)?)'
                       r'((?:<p\b[^>]*>(?:(?!</?(?:p|div|ul|ol|table)\b).)*?</p>\s*){0,2}'  # 제목과 표 사이 설명 문단(최대 2개)
                       r'<(ul|ol|table)\b[^>]*>(?:(?!<\5\b).)*?</\5>)', re.S)


def _keep_headings(html: str) -> str:
    """연달아 오는 소제목(h3, h4)과 바로 뒤 목록·표 하나를 한 덩어리로 감싼다. 한 쪽보다 길면 브라우저가 알아서 나눈다."""
    return _HEAD_RUN.sub(_keep_block, html)


_LI = re.compile(r'<li\b.*?</li>', re.S)
KEEP_LIST_ITEMS = 2  # 긴 목록은 제목과 첫 두 항목만 묶어 쪽 아래가 크게 비지 않게 한다


def _keep_block(m) -> str:
    head, block, tag = m.group(1), m.group(4), m.group(5)
    # 면접 질문(ul.iq)만 길어서 나눈다. 연혁·체크리스트처럼 짧은 줄 목록은 통째로 묶는다
    items = _LI.findall(block) if tag == 'ul' and re.search(r'<ul class="iq"', block) else []
    if len(items) <= 4:
        return f'<div class="keep">{head}{block}</div>'
    start = block.index(items[0])
    open_ul, rest_items = block[:start], block[block.index(items[KEEP_LIST_ITEMS]):]
    lead = block[start:block.index(items[KEEP_LIST_ITEMS])]
    intro = block[:block.index('<ul')]  # 설명 문단
    ul_tag = open_ul[len(intro):]
    return (f'<div class="keep">{head}{intro}{ul_tag}{lead}</ul></div>'
            f'{ul_tag.replace(">", " style=\"margin-top:0\">", 1)}{rest_items}')


def build_v2_html(d, logo_uri=None) -> str:
    errors = check(d)
    if errors:
        raise ValueError('; '.join(errors))
    if logo_uri is None:
        logo_uri = 'data:image/png;base64,' + base64.b64encode((HERE / 'assets' / 'logo_5kb.png').read_bytes()).decode()
    m, src = d['meta'], d['sources']
    P = [f'<div class="cover"><div><div class="brand">{E(m["team"])}, COMPICK 기업분석 보고서</div><h1>{E(m["company"])}</h1>'
         f'<div class="cover-meta">{E(m["basis"])}, {E(m["fiscal_year"])}년 기준<br>작성 {E(m["as_of"])}, 공시 DB와 뉴스 제목으로 자동 작성</div></div>'
         f'<img src="{logo_uri}" class="logo" alt="{E(m["team"])}"></div>',
         '<h2>한눈에 보기</h2><table class="kpi"><tr>' + ''.join(
             f'<td><span>{E(k["label"])}</span><b>{E(k["value"])}</b><span>{E(k["sub"])}</span></td>' for k in d['kpis']) + '</tr></table>',
         f'<p class="rank-line">{E(d["rank_line"])}</p>',
         '<table class="kv">' + ''.join(f'<tr><td>{E(k)}</td><td>{E(v)}</td></tr>' for k, v in d['intro']) + '</table>']
    body = []
    for s in d['sections']:
        body.append(f'<h3><span>{E(s["no"])}</span>{E(s["title"])}</h3>' + ''.join(render_block(b, src) for b in s['blocks']))
    P += body
    if d.get('missing'):
        P.append(f'<p class="missing">아직 자료가 없는 항목: {E(", ".join(d["missing"]))}</p>')
    P.append(appendix(d, _text_of(''.join(P))))
    P.append('<h3>작성 기준</h3><ul style="font-size:7.8pt;line-height:1.5;color:#6b625a">'
             + '<li>자료: ' + ', '.join(link(s['label'], s.get('url')) for s in src) + '</li>'
             + '<li>값이 없으면 0이나 평균으로 채우지 않고 확인 안 됨으로 표시해요.</li>'
             + '<li>투자 권유나 입사 판단의 단독 근거로 쓰지 마세요.</li></ul>')
    text = _text_of(''.join(P))
    hits = [w for w in BANNED if w in text and w not in ('—',)]
    if '—' in text:
        hits.append('—')
    css = page_css() + EXTRA_CSS
    P = [_keep_headings(x) for x in P]
    return (f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>기업분석 보고서 {E(m["company"])}</title><style>{css}</style></head><body>{"".join(P)}</body></html>'), hits
