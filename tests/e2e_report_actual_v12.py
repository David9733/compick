"""실제 라피치·인지소프트 보고서 표/출처/PDF와 DB, 대아 보류 일관성 검증."""
import json
from pathlib import Path
import subprocess
import sys
import time
from playwright.sync_api import sync_playwright, expect
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
from data_reports import load_report,open_db
from capture_screens import app_frame
BUNDLED='/Users/wonseung-yeon/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3'


def main(url,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);checks=[];errors=[]
    with sync_playwright() as p:
        browser=p.chromium.launch();context=browser.new_context(viewport={'width':1440,'height':900},accept_downloads=True);page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url);frame=app_frame(page)
        for code in ['01466832','00641171']:
            report=load_report('general',code);name=report['card']['name']
            frame.evaluate("code=>{user.dbKind='general';user.dbSelected=code;COMPICK.go('127:528');COMPICK.render()}",code)
            expect(frame.locator('.cr-document')).to_have_count(1)
            doc=frame.frame_locator('.cr-document');expect(doc.locator('h1')).to_have_text(name,timeout=30000)
            table=doc.locator('table').filter(has=doc.locator('tr').filter(has_text='2023년').filter(has_text='2024년').filter(has_text='2025년'))
            expect(table).to_have_count(1)
            body=doc.locator('body').inner_text();assert name in body and '2025년' in body
            compared=[]
            db=open_db()
            try:
                for key in ['revenue','op_income','net_income','operating_cf','total_assets','total_liabilities','total_equity','op_margin','debt_ratio']:
                    series=[r for r in report['trend'] if r['metric_key']==key]
                    if not series:continue
                    label=series[0]['label'];row=table.locator('tr').filter(has=doc.locator('th').filter(has_text=label))
                    # 보고서 row uses td in both label and value columns.
                    rows=table.locator('tr').evaluate_all('ns=>ns.map(n=>[...n.children].map(c=>c.textContent.trim()))')
                    cells=next(r for r in rows if r[0]==label)
                    for year in [2023,2024,2025]:
                        source=next(r for r in series if r['fiscal_year']==year)
                        raw=db.g.execute('SELECT value,status,source_name,rcept_no FROM latest_metrics WHERE corp_code=? AND fiscal_year=? AND metric_key=?',[code,year,key]).fetchone()
                        assert raw and raw[0]==source['value']
                        # Raw money/ratio independently convert to UI rounding convention.
                        expected='확인 안 됨' if raw[0] is None else f'{raw[0]*100:,.1f}%' if key in ('op_margin','debt_ratio') else f'{raw[0]/1e8:,.1f}억원'
                        observed=cells[year-2023+1];assert observed==expected,(name,key,year,raw,observed,expected)
                        assert 'DART 2025년 사업보고서' in body and '2023~2025년 별도 재무정보' in body
                        receipt=raw[3];assert receipt
                        assert doc.locator('a[href*="'+str(receipt)+'"]').count()>0,(name,key,receipt)
                        compared.append({'metric':key,'label':label,'year':year,'raw':raw[0],'ui':observed,'receipt':receipt})
            finally:db.close()
            table.scroll_into_view_if_needed();page.wait_for_timeout(1000);page.screenshot(animations='disabled',path=str(out/f'report_{code}.png'))
            (out/f'report_{code}.txt').write_text(body)
            checks.append({'case':name+' actual report vs DB','pass':True,'rows':compared})
            with page.expect_download(timeout=60000) as dl:
                frame.get_by_role('button',name='보고서 PDF 만들기 ↓',exact=True).click()
            download=dl.value;pdf=out/download.suggested_filename;download.save_as(pdf);assert pdf.stat().st_size>10000
            # bundled pypdf has no dependence on app runtime modules.
            script="""import json,sys
from pypdf import PdfReader
r=PdfReader(sys.argv[1]);print(json.dumps({'pages':len(r.pages),'text':'\\n'.join(p.extract_text() or '' for p in r.pages),'links':[str(a.get_object().get('/A',{}).get('/URI','')) for p in r.pages for a in p.get('/Annots',[])]},ensure_ascii=False))"""
            extracted=json.loads(subprocess.check_output([BUNDLED,'-c',script,str(pdf)]))
            text=extracted['text'];assert name in text and '2025' in text
            for row in compared:
                assert row['ui'].replace('억원','') in text,(name,row['ui'])
            receipts={r['receipt'] for r in compared}
            for receipt in receipts: assert any(str(receipt) in link for link in extracted['links']),(name,receipt)
            (out/f'pdf_{code}.txt').write_text(text)
            checks.append({'case':name+' service PDF','pass':True,'bytes':pdf.stat().st_size,'pages':extracted['pages'],'source_receipts':sorted(receipts),'checked_values':len(compared),'file':str(pdf)})
        # 실제 대아의 보류 이유가 DB와 UI에 같고 점수/기여에서 제외되는지.
        held=load_report('finance','fb104');card=held['card'];assert card['bank_score_status']=='withheld' and card['bank_score'] is None
        assert '30% 미만' in card['bank_score_status_text']
        frame.evaluate("()=>{user.dbKind='finance';user.dbSelected='fb104';COMPICK.go('92:3712');COMPICK.render()}")
        text=frame.locator('.screen').inner_text();assert '비교 보류' in text and '30% 미만' in text
        score=frame.locator('[data-name="Overall match"]');assert '비교 보류' in score.inner_text()
        assert frame.locator('.fb-result-total').count()==0
        page.wait_for_timeout(1000);page.screenshot(animations='disabled',path=str(out/'withheld_detail.png'))
        frame.locator('.fa-entry').click();frame.locator('#fa-tab-change').click();frame.locator('#fa-year').select_option('2025');frame.locator('#fa-company').select_option('fb104')
        assert frame.locator('.fa-contribution').count()==0
        assert '비교 보류' in frame.locator('.fa-panel').inner_text()
        page.wait_for_timeout(1000);page.screenshot(animations='disabled',path=str(out/'withheld_analysis.png'))
        checks.append({'case':'대아 DB사유→상세UI→점수기여제외','pass':True,'db_score':card['bank_score'],'db_status':card['bank_score_status'],'db_reason':card['bank_score_reason'],'ui_reason':card['bank_score_status_text'],'contribution_rows':0})
        browser.close()
    result={'checks':checks,'pageerrors':errors,'all_pass':all(x['pass'] for x in checks)and not errors};(out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result['all_pass'] else 1
if __name__=='__main__':sys.exit(main(*sys.argv[1:]))
