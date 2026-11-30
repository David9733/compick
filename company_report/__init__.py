"""COMPICK 기업분석 리포트 렌더러 (5K-B 디자인 고정) · company_report v1

앱에서 쓰는 법:
    from company_report import lint, build_html, html_to_pdf
    errs, warns = lint(report_dict)          # 오류가 있으면 화면에 띄우고 멈춤
    html = build_html(report_dict)           # 미리보기용 HTML 문자열 (추가 설치 불필요)
    pdf_bytes = html_to_pdf(html, company)   # PDF 바이트 (playwright + chromium 필요)

명령줄:
    python -m company_report 리포트.json [--check]

디자인(색·서체·쪽 나눔·그래프)은 이 파일에서만 바꾼다. LLM은 JSON만 만든다.
"""
import base64, html, json, pathlib, re, sys
# backend 경로: v2.py가 news_service 등 서버 모듈을 쓴다 (2026-10-30 폴더 정리)
_BACKEND = str(pathlib.Path(__file__).resolve().parents[1] / 'backend')
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)
from urllib.parse import urlparse

HERE = pathlib.Path(__file__).parent
INK, NEG, INK2 = "#4a4038", "#b8492a", "#6b625a"
YEL, GRAYBAR, YEL_BG = "#f2ae00", "#8c8178", "#fff6d9"
FONT = '"Noto Sans CJK KR","Noto Sans KR","Apple SD Gothic Neo","Malgun Gothic",sans-serif'

# ---------- 검사 ----------
BANNED = ["다양한", "핵심적인 역할", "혁신적", "획기적", "시너지", "큰 가치", "한 단계 성장", "~에 있어서",
          "라고 할 수 있", "결론적으로", "요약하자면", "무엇보다도", "—", "유망", "추천합니다", "매수 추천", "매수 의견", "안정적인 직장"]
LIMITS = {"summary": 70, "bullet": 110, "issue": 120, "question": 90, "intro_v": 50, "desc": 60}

def lint(d):
    errs, warns = [], []
    ids = {s["id"] for s in d.get("sources", [])}
    def chk(where, item, limit):
        t = item.get("t", "")
        if not item.get("s"):
            errs.append(f"[근거 없음] {where}: {t[:30]}")
        for sid in item.get("s", []):
            if sid not in ids:
                errs.append(f"[없는 출처 id {sid}] {where}")
        if len(t) > limit:
            warns.append(f"[글자 수 {len(t)}>{limit}] {where}: {t[:30]}")
        for b in BANNED:
            if b in t:
                warns.append(f"[금지 표현 '{b}'] {where}: {t[:30]}")
    for i, x in enumerate(d["summary"]): chk(f"summary[{i}]", x, LIMITS["summary"])
    for k in ["vision", "strengths", "weaknesses"]:
        for i, x in enumerate(d.get(k, [])): chk(f"{k}[{i}]", x, LIMITS["bullet"])
    for k in ["ownership", "culture", "hiring", "business"]:
        for i, x in enumerate((d.get(k) or {}).get("bullets", [])): chk(f"{k}.bullets[{i}]", x, LIMITS["bullet"])
    for i, x in enumerate(d.get("issues", [])):
        chk(f"issues[{i}]", x, LIMITS["issue"])
        if x.get("kind") not in ("공시", "보도", "공시·보도", "회사 발표"):
            errs.append(f"[issues[{i}].kind는 공시/보도/공시·보도/회사 발표 중 하나]")
    for i, x in enumerate((d.get("past_questions") or {}).get("items") or []):
        if not x.get("s"): errs.append(f"[기출 출처 없음] past_questions.items[{i}]")
        for sid in x.get("s", []):
            if sid not in ids: errs.append(f"[없는 출처 id {sid}] past_questions.items[{i}]")
    for i, q in enumerate(d.get("questions", [])):
        if not q.get("basis"): errs.append(f"[질문 근거 없음] questions[{i}]")
        if len(q["q"]) > LIMITS["question"]: warns.append(f"[글자 수] questions[{i}]")
    for r in d["intro"]["rows"]:
        if len(r["v"]) > LIMITS["intro_v"]: warns.append(f"[글자 수] intro {r['k']}")
    f = d.get("financials") or {}
    n = len(f.get("years", []))
    for k in ["revenue", "op_income", "net_income", "debt_ratio"]:
        if f and len(f.get(k, [])) != n: errs.append(f"[financials.{k} 길이가 years와 다름]")
    if len(d["kpis"]) != 4: errs.append("[kpis는 정확히 4개]")
    if len(d["summary"]) > 4: warns.append("[summary는 4줄 이하 권장]")
    return errs, warns

# ---------- 그래프 ----------
def fmt(v, dec=1):
    return "–" if v is None else f"{v:,.{dec}f}"

def vbar(labels, vals, dec=1, w=300, h=170, hl=-1):
    hl = len(vals) - 1 if hl == -1 else hl
    L, R, T, B = 6, 6, 18, 24
    nums = [v for v in vals if v is not None]
    if any(v < 0 for v in nums):
        B = 36  # 음수 막대 아래 금액과 연도 라벨 사이에 글자 높이만큼 공간을 둔다.
    mx, mn = max([0] + nums), min([0] + nums)
    span = (mx - mn) or 1
    y = lambda v: T + (mx - v) / span * (h - T - B)
    bw = (w - L - R) / len(vals)
    s = [f'<svg viewBox="0 0 {w} {h}" width="100%">']
    for i, v in enumerate(vals):
        x, bwid = L + i * bw + bw * 0.25, bw * 0.5
        s.append(f'<text x="{x + bwid / 2:.1f}" y="{h - 6}" text-anchor="middle" class="l">{E(labels[i])}</text>')
        if v is None:
            s.append(f'<text x="{x + bwid / 2:.1f}" y="{y(0) - 5:.1f}" text-anchor="middle" class="l">미수집</text>')
            continue
        y0, y1 = y(0), y(v)
        top, hh = min(y0, y1), max(1, abs(y1 - y0))
        col = NEG if v < 0 else (YEL if i == hl else GRAYBAR)
        s.append(f'<rect x="{x:.1f}" y="{top:.1f}" width="{bwid:.1f}" height="{hh:.1f}" fill="{col}"/>')
        ty = y1 + 12 if v < 0 else y1 - 5
        s.append(f'<text x="{x + bwid / 2:.1f}" y="{ty:.1f}" text-anchor="middle" class="v">{fmt(v, dec)}</text>')
    s.append(f'<line x1="{L}" x2="{w - R}" y1="{y(0):.1f}" y2="{y(0):.1f}" stroke="#333" stroke-width="0.8"/></svg>')
    return "".join(s)

def hbar(rows, maxv, lab, ref=None, w=520, label_w=120):
    rh, T = 26, 4
    h = T + len(rows) * rh + (16 if ref is not None else 4)
    x = lambda v: label_w + v / maxv * (w - label_w - 70)
    s = [f'<svg viewBox="0 0 {w} {h}" width="100%">']
    for i, (k, v) in enumerate(rows):
        yy = T + i * rh + 6
        s.append(f'<text x="{label_w - 8}" y="{yy + 11}" text-anchor="end" class="l">{E(k)}</text>')
        s.append(f'<rect x="{label_w}" y="{yy}" width="{max(1, x(v) - label_w):.1f}" height="14" fill="{YEL if i == 0 else GRAYBAR}"/>')
        s.append(f'<text x="{x(v) + 6:.1f}" y="{yy + 11}" class="v">{lab(v)}</text>')
    if ref is not None:
        s.append(f'<line x1="{x(ref):.1f}" x2="{x(ref):.1f}" y1="{T}" y2="{h - 14}" stroke="#888" stroke-dasharray="3 3"/>')
        s.append(f'<text x="{x(ref):.1f}" y="{h - 2}" text-anchor="middle" class="l">업종 중앙 50</text>')
    s.append(f'<line x1="{label_w}" x2="{label_w}" y1="{T}" y2="{T + len(rows) * rh}" stroke="#333" stroke-width="0.8"/></svg>')
    return "".join(s)

# ---------- 조각 ----------
def display_text(value):
    pairs = {
        '급여·복리후생':'급여 및 복리후생','회사·사업':'회사 및 사업',
        '근무지·출퇴근':'근무지 및 출퇴근','핀테크·금융IT':'핀테크 및 금융IT',
        '공시·보도':'공시 및 보도','공시·공개 자료':'공시 및 공개 자료',
    }
    for before, after in pairs.items(): value=value.replace(before, after)
    return re.sub(r'\s*·\s*', ', ', value)

def E(value, quote=True):
    return html.escape(display_text(value), quote=quote)
EMPTY = '<p class="note">관련 원문을 수집하지 않아 확인하지 못했습니다.</p>'

def src_line(d, ids):
    sources = {s["id"]: s for s in d["sources"]}
    labels = []
    for sid in dict.fromkeys(ids):
        source = sources.get(sid)
        if not source: continue
        label = E(source["label"])
        url = source.get("url", "")
        if urlparse(url).scheme == "https":
            label = f'<a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{label} ↗</a>'
        labels.append(label)
    return '<div class="src">자료: ' + ", ".join(labels) + '</div>' if labels else ""

def ul(items):
    return "<ul>" + "".join(f"<li>{E(x['t'])}</li>" for x in items) + "</ul>" if items else EMPTY

def ids_of(items):
    return [i for x in items for i in x.get("s", [])]

def fig(title, unit, svg):
    return f'<div class="fig"><span class="t">{E(title)}</span><span class="u">단위: {E(unit)}</span>{svg}</div>'

def page_css():
    """A4 인쇄용과 화면용 공통 CSS. v2 문서도 같이 쓴다."""
    css = f"""
@page {{ size: A4; margin: 20mm 18mm; }}
* {{ box-sizing: border-box; }}
body {{ font-family: {FONT}; font-size: 9.6pt; line-height: 1.7; color: #1a1a1a; margin: 0; word-break: keep-all; }}
h1 {{ font-size: 24pt; font-weight: 700; margin: 0; letter-spacing: -0.5px; }}
h2 {{ font-size: 14pt; font-weight: 700; color: {INK}; margin: 0 0 4mm; padding: 1.5mm 0 1.5mm 3mm; border-left: 5px solid {YEL}; border-bottom: 1px solid #ddd; }}
h3 {{ font-size: 11pt; font-weight: 700; margin: 6mm 0 2mm; }}
h3 span {{ color: {INK}; background: {YEL}; padding: 0 1.5mm; margin-right: 6px; font-size: 9.5pt; }}
p {{ margin: 0 0 2mm; }} ul {{ margin: 0 0 2mm; padding-left: 4.5mm; }} li {{ margin-bottom: 1.2mm; }}
table {{ width: 100%; border-collapse: collapse; font-size: 9pt; margin: 1mm 0 2mm; }}
th, td {{ border-top: 0.6px solid #bbb; border-bottom: 0.6px solid #bbb; padding: 1.6mm 2mm; text-align: right; font-variant-numeric: tabular-nums; }}
th {{ background: {YEL_BG}; font-weight: 500; }} th:first-child, td:first-child {{ text-align: left; }}
table.kv td:first-child {{ width: 26%; background: {YEL_BG}; }} table.kv td {{ text-align: left; }}
.src {{ font-size: 7.8pt; color: {INK2}; margin-top: 1mm; }}
.note {{ font-size: 8.4pt; color: {INK2}; border-left: 2px solid {YEL}; padding-left: 3mm; margin: 2mm 0; }}
.fig {{ margin: 2mm 0; }} .fig .t {{ font-size: 9pt; font-weight: 500; }} .fig .u {{ font-size: 7.8pt; color: {INK2}; float: right; }}
.two {{ display: flex; gap: 8mm; }} .two > div {{ flex: 1; min-width: 0; }}
svg text {{ font-family: {FONT}; }} svg .v {{ font-size: 9px; fill: #222; }} svg .l {{ font-size: 9px; fill: {INK2}; }}
.part {{ break-before: page; }} table, .fig, .two, .note, .cr-questions {{ break-inside: avoid; }} h2, h3 {{ break-after: avoid; }}
.cover {{ display: flex; justify-content: space-between; align-items: flex-end; border-top: 7px solid {YEL}; border-bottom: 1px solid #ddd; padding: 6mm 0 5mm; margin-bottom: 7mm; }}
.brand {{ font-size: 9pt; font-weight: 700; color: {INK}; background: {YEL}; display: inline-block; padding: 1mm 3mm; margin-bottom: 3mm; }}
.company-brand-logo {{ width: 40mm; height: 13mm; object-fit: contain; object-position: left center; margin-top: 4mm; }} .logo {{ height: 34mm; }} .cover-meta {{ color: {INK2}; font-size: 9pt; margin-top: 2mm; line-height: 1.6; }}
.kpi td {{ text-align: center; border-top: 3px solid {YEL}; }} .kpi td b {{ display: block; font-size: 13pt; font-weight: 700; }} .kpi td span {{ font-size: 8pt; color: {INK2}; }}
ol.q {{ padding-left: 5mm; margin: 0; }} ol.q li {{ margin-bottom: 2mm; }} ol.q small {{ display: block; color: {INK2}; font-size: 8pt; }}
.tl td:first-child {{ width: 14%; font-weight: 500; }} .tl td {{ text-align: left; }}"""
    # Screen uses the available width; PDF retains the A4 print styles above.
    screen_css = """
@media screen {
 html { background:#fff; }
 body { width:100%; padding:32px 40px; margin:0; font-size:16px; line-height:1.8; overflow-wrap:anywhere; }
 h1 { font-size:34px; } h2 { font-size:24px; } h3 { font-size:19px; } h3 span { font-size:16px; }
 table { font-size:14px; table-layout:fixed; } th,td { padding:10px 12px; }
 .cover { padding:24px 0; margin-bottom:30px; } .cover-meta { font-size:14px; }
 .brand { font-size:13px; } .logo { height:120px; max-width:24%; object-fit:contain; }
 .kpi td b { font-size:26px; } .kpi td span { font-size:13px; }
 .two { gap:28px; } .fig .t { font-size:15px; } .fig .u,.src { font-size:12px; }
 .fig svg { display:block; width:100%; max-height:250px; margin:8px auto; }
 .note { font-size:14px; } ol.q small { font-size:13px; }
 .part { height:28px; } .src a { color:inherit; text-decoration:underline; }
 @media(max-width:600px) {
   body { padding:20px 16px; font-size:14px; } h1 { font-size:26px; } h2 { font-size:20px; } h3 { font-size:17px; }
   .cover-meta { font-size:12px; } .logo { height:80px; } .two { gap:12px; }
   table { font-size:12px; } th,td { padding:7px 5px; }
   .kpi td b { font-size:18px; } .kpi td span { font-size:11px; }
   .fig .t { font-size:13px; } .fig .u { font-size:11px; }
 }
}
"""
    return css + screen_css


def build_html(d, logo_uri=None):
    if logo_uri is None:
        logo_uri = "data:image/png;base64," + base64.b64encode((HERE / "assets" / "logo_5kb.png").read_bytes()).decode()
    m, f, b, hi = d["meta"], d.get("financials") or {}, d.get("business") or {}, d.get("hiring") or {}
    P = []
    def missing(key):
        text=(d.get('empty_text') or {}).get(key)
        return f'<p class="note">{E(text)}</p>' if text else EMPTY
    def bullets(key,items): return ul(items) if items else missing(key)
    P.append(f'''<div class="cover"><div><div class="brand">5K-B, COMPICK 기업분석 리포트</div>
<h1>{E(m["company"])}</h1><div class="cover-meta">{E(m["market"])} {E(m["stock_code"])}, {E(m["industry"])}<br>
작성 기준일 {E(m["as_of"])}{(", " + E(m["sample_label"])) if m.get("sample_label") else ""}</div></div>
<img src="{logo_uri}" class="logo" alt="5K-B"></div>''')
    P.append('<h2>한눈에 보기</h2><table class="kpi"><tr>' + "".join(
        f'<td><span>{E(k["label"])}</span><b>{E(k["value"])}</b><span>{E(k["sub"])}</span></td>' for k in d["kpis"]) + "</tr></table>")
    P.append(ul(d["summary"]))
    P.append('<h3><span>I</span>기업 소개</h3><table class="kv">' + "".join(
        f'<tr><td>{E(r["k"])}</td><td>{E(r["v"])}</td></tr>' for r in d["intro"]["rows"]) + "</table>" + src_line(d, d["intro"]["s"]))

    P.append('<div class="part"></div><h2>I. 기업 핵심 파악</h2>')
    n = 1
    own = d.get("ownership")
    if own:
        c = own["chart"]
        P.append(f'<h3><span>{n:02d}</span>최대주주 변경</h3><div class="two"><div>{fig(c["title"], c["unit"], vbar(c["labels"], c["values"], dec=c.get("dec", 2)))}</div><div>{ul(own["bullets"])}</div></div>{src_line(d, ids_of(own["bullets"]))}')
        n += 1
    P.append(f'<h3><span>{n:02d}</span>경영철학 및 비전</h3>{bullets("vision",d.get("vision", []))}{src_line(d, ids_of(d.get("vision", [])))}'); n += 1
    cu = d.get("culture") or {}
    P.append(f'<h3><span>{n:02d}</span>기업 문화</h3>{bullets("culture",cu.get("bullets", []))}'
             + (f'<p class="note">{E(cu["note"])}</p>' if cu.get("note") else "") + src_line(d, ids_of(cu.get("bullets", [])))); n += 1
    P.append(f'<h3><span>{n:02d}</span>인재 채용</h3>{ul(hi.get("bullets", []))}')
    if hi.get("years"):
        P.append(f'<div class="two"><div>{fig("직원 수", "명", vbar(hi["years"], hi["employees"], dec=0))}</div>'
                 f'<div>{fig("1인 평균 급여", "백만원", vbar(hi["years"], hi["avg_salary_mil"], dec=0))}</div></div>')
    if hi.get("note"): P.append(f'<p class="note">{E(hi["note"])}</p>')
    P.append(src_line(d, ids_of(hi.get("bullets", [])) + hi.get("s", [])))

    P.append('<h2 style="margin-top:8mm">II. 기업 심화 분석</h2><h3><span>01</span>사업 내용</h3>')
    if b.get("segments"):
        P.append('<table><tr><th>부문</th><th style="text-align:left">주요 내용</th><th>매출</th></tr>' + "".join(
            f'<tr><td>{E(r["seg"])}</td><td style="text-align:left">{E(r["desc"])}</td><td>{fmt(r["amount"])}억원</td></tr>' for r in b["segments"]) + "</table>")
    if b.get("mix"):
        mx = b["mix"]; tot = mx["total"]
        P.append(fig(f'사업부문별 매출 ({mx["basis"]}, 합계 {fmt(tot)}억원)', "억원",
                     hbar(mx["rows"], max(v for _, v in mx["rows"]) * 1.02, lambda v: f"{fmt(v, 0)}억원 ({fmt(v / tot * 100)}%)")))
    P.append(bullets("business",b.get("bullets", [])) + src_line(d, ids_of(b.get("bullets", [])) + b.get("s", [])))

    if f:
        P.append(f'<h3><span>02</span>재무 정보</h3><div class="two"><div>{fig(f"매출액 ({f["basis"]})", "억원", vbar(f["years"], f["revenue"]))}</div>'
                 f'<div>{fig(f"영업이익 ({f["basis"]})", "억원", vbar(f["years"], f["op_income"]))}</div></div>')
        rows = [("매출액", f["revenue"], "{}"), ("영업이익", f["op_income"], "{}"), ("당기순이익", f["net_income"], "{}"), ("부채비율", f["debt_ratio"], "{}%")]
        P.append(f'<table><tr><th>구분 ({f["basis"]}, 억원)</th>' + "".join(f"<th>{y}</th>" for y in f["years"]) + "</tr>" + "".join(
            f"<tr><td>{k}</td>" + "".join(f"<td>{'미수집' if v is None else t.format(fmt(v))}</td>" for v in vs) + "</tr>" for k, vs, t in rows) + "</table>")
        if f.get("percentiles"):
            ns = ", ".join(f"{k} {n}곳" for k, _, n in f["percentiles"])
            P.append(fig(f"업종 내 위치 ({f['years'][-1]}, 같은 업종 상장사 백분위 점수, 높을수록 좋음)", "점",
                         hbar([(k, v) for k, v, _ in f["percentiles"]], 100, lambda v: f"{fmt(v)}점", ref=50)))
            P.append(f'<p class="note">{E(f.get("note", ""))} 비교 대상은 {E(ns)}.</p>')
        elif f.get("note"):
            P.append(f'<p class="note">{E(f["note"])}</p>')
        P.append(src_line(d, f.get("s", [])))

    P.append('<h3><span>03</span>'+E(d.get('analysis_title','재무로 본 강점과 약점'))+'</h3><table><tr><th style="width:50%;text-align:left">강점</th><th style="text-align:left">'+E(d.get('weakness_label','약점'))+'</th></tr>'
             f'<tr><td style="vertical-align:top">{bullets("strengths",d.get("strengths", []))}</td><td style="vertical-align:top;text-align:left">{bullets("weaknesses",d.get("weaknesses", []))}</td></tr></table>')
    if d.get('analysis_note'): P.append('<p class="note">'+E(d['analysis_note'])+'</p>')
    rt = d.get("ratings")
    if rt:
        P.append('<table><tr><th>평가일</th>' + "".join(f"<th>{x}</th>" for x in rt["dates"]) + "</tr>"
                 + "<tr><td>기업신용등급</td>" + "".join(f"<td>{x}</td>" for x in rt["credit"]) + "</tr>"
                 + "<tr><td>현금흐름등급</td>" + "".join(f"<td>{x}</td>" for x in rt["cashflow"]) + "</tr></table>")
    P.append('<p class="note">재무 신호만으로 고용 안정성이나 회사의 앞날을 단정할 수 없음.</p>'
             + src_line(d, ids_of(d.get("strengths", []) + d.get("weaknesses", [])) + (rt or {}).get("s", [])))

    P.append('<h2 style="margin-top:8mm">III. 기업 최신 이슈</h2><h3><span>01</span>주요 이슈</h3>')
    iss = d.get("issues", [])
    P.append(('<table><tr><th style="width:15%">시기</th><th style="text-align:left">내용</th><th style="width:13%">확인</th></tr>' + "".join(
        f'<tr><td>{E(x["when"])}</td><td style="text-align:left">{E(x["t"])}</td><td>{E(x["kind"])}</td></tr>' for x in iss) + "</table>") if iss else missing("issues"))
    P.append(src_line(d, ids_of(iss)))
    tl = d.get("timeline", [])
    P.append('<h3><span>02</span>연도별 흐름</h3>' + (('<table class="tl">' + "".join(
        f'<tr><td>{E(x["when"])}</td><td>{E(x["t"])}</td></tr>' for x in tl) + "</table>") if tl else missing("timeline")) + src_line(d, d.get("timeline_s", [])))

    P.append('<h2 style="margin-top:8mm">IV. 최종 정리</h2><h3><span>01</span>공개 면접 기출</h3>')
    pq = d.get("past_questions") or {}
    items = pq.get("items") or []
    if items:
        P.append('<table><tr><th style="width:13%">시기</th><th style="width:20%;text-align:left">직무 및 구분</th><th style="text-align:left">질문 요지</th><th style="width:14%">출처</th></tr>' + "".join(
            f'<tr><td>{E(x["when"])}</td><td style="text-align:left">{E(x["role"])}</td><td style="text-align:left">{E(x["q"])}</td><td>{E(x.get("src_short", ""))}</td></tr>' for x in items) + "</table>")
        P.append('<p class="note">로그인 없이 공개된 면접 후기에서 질문 요지만 옮김. 후기 작성자의 기억에 의존한 내용임.</p>')
    else:
        P.append(f'<p>{E(pq.get("none_text", "공개된 면접 기출을 찾지 못함."))}</p>')
    if pq.get("stats"):
        P.append(f'<table><tr><th>항목</th><th style="text-align:left">{E(pq.get("title", ""))}</th></tr>' + "".join(
            f'<tr><td>{E(k)}</td><td style="text-align:left">{E(v)}</td></tr>' for k, v in pq["stats"]) + "</table>")
    if pq.get("text"): P.append(f'<p>{E(pq["text"])}</p>')
    P.append(src_line(d, pq.get("s", []) + [i for x in items for i in x.get("s", [])]))
    P.append('<section class="cr-questions"><h3><span>02</span>AI 예상 질문</h3>')
    if d.get('questions'):
        P.append('<p class="note">'+E(d.get('questions_note','위 자료를 근거로 AI가 만든 예상 질문입니다. 실제 기출이 아닙니다.'))+'</p><ol class="q">'+''.join(f'<li>{E(q["q"])}<small>근거: {E(q["basis"])}</small></li>' for q in d['questions'])+'</ol>')
    else:
        P.append('<p class="note">AI 예상 질문은 현재 제공하지 않습니다.</p>')
    P.append('</section>')
    if d.get("keywords"):
        P.append('<h3><span>03</span>핵심 키워드</h3><p>' + ", ".join(E(k) for k in d["keywords"]) + "</p>")
    P.append('<h3>작성 기준</h3><ul style="font-size:7.8pt;line-height:1.5;color:%s">' % INK2
             + "<li>자료: " + ", ".join(E(s["label"]) for s in d["sources"]) + "</li>"
             + (f'<li>제외한 항목: {E(d["excluded"])}</li>' if d.get("excluded") else "")
             + "<li>투자 권유나 입사 판단의 단독 근거로 쓰지 말 것.</li></ul>")

    css = page_css()
    screen_script = ""
    return f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>기업분석 리포트 {E(m["company"])}</title><style>{css}</style></head><body>{"".join(P)}{screen_script}</body></html>'

def _footer(company):
    return (f'<div style="width:100%;font-size:7pt;color:#777;padding:1.5mm 18mm 0;display:flex;justify-content:space-between;font-family:{FONT.replace(chr(34), chr(39))};border-top:1.5px solid {YEL};-webkit-print-color-adjust:exact">'
            f'<span>5K-B, COMPICK 기업분석 보고서, {E(company)}</span><span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')


def html_to_pdf(html_str, company=""):
    """HTML 문자열을 A4 PDF 바이트로 바꾼다. playwright 동기 API를 써서 Streamlit 안에서도 안전하다."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        # Prefer installed Chrome; the bundled Chromium remains the portable fallback.
        chrome = pathlib.Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
        br = p.chromium.launch(**({'channel': 'chrome'} if chrome.exists() else {}))
        pg = br.new_page()
        pg.emulate_media(media="print")
        pg.route("http://**/*", lambda route: route.abort())
        pg.route("https://**/*", lambda route: route.abort())
        pg.set_content(html_str, wait_until="load")
        pg.evaluate("document.fonts.ready")
        pdf = pg.pdf(format="A4", print_background=True, display_header_footer=True,
                     header_template="<span></span>", footer_template=_footer(company),
                     margin={"top": "18mm", "bottom": "18mm", "left": "18mm", "right": "18mm"})
        br.close()
    return pdf


def main():
    src = pathlib.Path(sys.argv[1])
    d = json.loads(src.read_text(encoding="utf-8"))
    errs, warns = lint(d)
    for w in warns: print("경고", w)
    for e in errs: print("오류", e)
    if errs:
        sys.exit("오류가 있어 PDF를 만들지 않음. JSON을 고친 뒤 다시 실행.")
    if "--check" in sys.argv:
        print("검사 통과"); return
    out = src.with_suffix("")
    hp, pp = out.with_suffix(".html"), out.with_suffix(".pdf")
    h = build_html(d)
    hp.write_text(h, encoding="utf-8")
    pp.write_bytes(html_to_pdf(h, d["meta"]["company"]))
    print("완료", pp)

if __name__ == "__main__":
    main()
