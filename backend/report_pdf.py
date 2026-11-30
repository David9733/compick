"""Build a company-specific PDF using exactly the displayed database snapshot."""
from io import BytesIO
from html import escape
from pathlib import Path
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from data_reports import latest_rows, show_number

FONT_DIR = Path(__file__).resolve().parents[1] / 'frontend/assets'
for name, weight in [('CompickKR', 'Regular'), ('CompickBold', 'Bold')]:
    if name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / f'IBMPlexSansKR-{weight}.ttf')))


def build_pdf(report):
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=(595, 842), rightMargin=42, leftMargin=42, topMargin=45, bottomMargin=48,
                            title=report['card']['name'] + ' 기업분석 보고서', author='COMPICK')
    body = ParagraphStyle('body', fontName='CompickKR', fontSize=9, leading=14, wordWrap='CJK')
    title = ParagraphStyle('title', parent=body, fontName='CompickBold', fontSize=22, leading=30, spaceAfter=16)
    heading = ParagraphStyle('heading', parent=body, fontName='CompickBold', fontSize=13, leading=19, spaceBefore=14, spaceAfter=8, keepWithNext=True)
    small = ParagraphStyle('small', parent=body, fontSize=7.5, leading=11, textColor=HexColor('#60584C'))
    story = []
    source_ids = {}
    def p(text, style=body):
        return Paragraph(escape(str(text)).replace('\n', '<br/>'), style)
    def add(text, style=body):
        story.append(p(text, style))
        if style is not heading: story.append(Spacer(1, 7))
    def grid(headers, rows, widths):
        t = Table([[p(v, small) for v in row] for row in [headers] + rows], colWidths=widths, repeatRows=1, hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), HexColor('#FFF5D2')), ('VALIGN',(0,0),(-1,-1),'TOP'),
                              ('LINEBELOW',(0,0),(-1,-1),.35,HexColor('#DEDAD3')),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]))
        story.append(t)
    card = report['card']; year = card['fiscal_year']; bank = report['kind'] == 'finance'
    add('COMPICK / COMPANY REPORT', small)
    add(card['name'] + ('저축은행' if bank and not card['name'].endswith('저축은행') else '') + ' 기업분석 보고서', title)
    add(f'기준 연도 {year} · ' + ('저축은행중앙회 결산공시 · 금융 모델' if bank else 'DART 사업보고서 · 별도재무제표(OFS)'))
    if bank:
        add('수치는 각 저축은행이 직접 입력한 값이며 금융감독원·저축은행중앙회가 검증하지 않았습니다. 점수와 규제 충족 판정을 제공하지 않습니다.')
    else:
        add(card['products'] or '사업 설명 확인 안 됨')
        for level, msg in zip(card['flag_levels'], card['flag_messages']):
            add(f'[{ {"risk":"위험","caution":"주의","info":"참고"}.get(level,level)}] {msg}')
        add('경고는 첨부 DB 규칙에 따른 표시이며, 주의 기준은 잠정입니다. 경고 없음은 안전 확인을 의미하지 않습니다.', small)
    add('재무·공시 지표', heading)
    rows = list(latest_rows(report).values())
    grid(['항목', str(year), '상태·확인 사항'], [[r['label'],r['display_text'],r.get('status_reason') or r['status_text']] for r in rows], [180,115,216])
    if not bank:
        add('직원·급여·국민연금',heading)
        grid(['항목','값'], [['직원 수', show_number(card['staff_total'],'명')],['정규직',show_number(card['regular'],'명')],
             ['계약직',show_number(card['contract'],'명') + (' (전체 - 정규직 계산)' if card['contract_derived'] else '')],
             ['평균근속',show_number(card['avg_tenure_years'],'년',decimals=1)],['평균급여',show_number(card['avg_salary'],'만원',scale=10000)],
             ['국민연금 상실률(12개월)',show_number(card['nps_loss_rate_12m'],'%',scale=.01,decimals=1)]],[220,291])
        add(card['salary_note']);add('국민연금 상실자는 납부예외 등을 포함하며 실제 퇴사자 수와 다릅니다. 집계에는 1개월 시차가 있습니다.');add(f'국민연금 12개월 구간 종료: {card.get("nps_latest_ym") or "확인 안 됨"}',small)
        add(f'직원·급여 출처: DART {year} 사업보고서 · 접수번호 {card.get("rcept_no") or "확인 안 됨"}',small)
    add('연도별 추이와 출처',heading)
    # Keep explicit zeroes and NULL statuses; never fill missing observations.
    for key in dict.fromkeys(r['metric_key'] for r in report['trend']):
        series=[r for r in report['trend'] if r['metric_key']==key]
        add(series[0]['label'],heading)
        grid(['연도','값','상태·확인 사항'],[[str(r['fiscal_year']),r['display_text'],r.get('status_reason') or r['status_text']] for r in series],[65,160,286])
        refs=[]
        for r in series:
            src=r.get('source_url') or r.get('source_file') or card.get('source_url') or '첨부 DB'
            if src not in source_ids: source_ids[src]=len(source_ids)+1
            refs.append(f'{r["fiscal_year"]}년 [출처 {source_ids[src]}]')
        add(' / '.join(refs),small)
    if not bank:
        add('계산 지표·정책 근거',heading)
        for m in report['metrics']:
            add(f'{m["label"]}: {m["display_text"]} / {m.get("help") or ""}',body)
            if m.get('status_reason'):add(m['status_reason'],small)
        add('첨부 데이터에는 사업 원문·뉴스·공식 채용 URL이 포함되지 않아 별도로 생성하지 않았습니다.',small)
    add('출처 목록',heading)
    for src, num in source_ids.items():
        if src.startswith('https://'):
            story.extend([Paragraph(f'[출처 {num}] <link href="{escape(src,quote=True)}" color="#087F55">{escape(src)}</link>',small),Spacer(1,7)])
        else:
            add(f'[출처 {num}] 저축은행중앙회 결산공시 원자료: {src}',small)
    def footer(c, doc):
        c.setFont('CompickKR',8);c.setFillColor(HexColor('#60584C'))
        c.drawString(42,26,'COMPICK · 첨부 DB 기반 · 결측값은 확인 상태를 그대로 표시')
        c.drawRightString(553,26,str(doc.page))
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()
