"""v12 기업변화·개인기여도·회사하위근거 실제 UI 회귀. 화면 읽기 전용."""
import json
from pathlib import Path
import sys
import traceback
from playwright.sync_api import sync_playwright, expect
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
from financial_analysis import load_financial_analysis
from capture_screens import app_frame
from check_word_breaks import PROBE


def nav(frame,screen):
    frame.evaluate("s=>{COMPICK.go(s);COMPICK.render()}",screen)


def main(url,out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    data=load_financial_analysis();companies=data['general']['companies']
    lap=next(c for c in companies if c['name']=='라피치');other=next(c for c in companies if c['code']=='00634728')
    checks=[];errors=[];breaks=[]
    def check(name,fn,page):
        try: details=fn();checks.append({'case':name,'pass':True,'details':details});print('PASS',name,details,flush=True)
        except Exception as e:
            checks.append({'case':name,'pass':False,'error':str(e),'trace':traceback.format_exc()});page.screenshot(animations='disabled',path=str(out/(name+'_FAIL.png')));print('FAIL',name,traceback.format_exc(),flush=True);frame.locator('.fa-dialog[open]').evaluate_all('ns=>ns.forEach(n=>n.remove())')
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for width in [390,1440]:
            context=browser.new_context(viewport={'width':width,'height':900});page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)));page.goto(url);frame=app_frame(page)
            def business():
                frame.evaluate("()=>{user.dbKind='general';user.dbSelected='00634728';COMPICK.go('90:337');COMPICK.render()}")
                frame.locator('.fa-entry').click();frame.locator('#fa-tab-business').click()
                assert frame.locator('#fa-company option').count()==34
                rows=[]
                for c in [lap,other]:
                    frame.locator('#fa-company').select_option(c['code']);frame.locator('#fa-year').select_option('2025')
                    r=next(y for y in c['years'] if y['year']==2025)
                    assert c['name'] in frame.locator('.fa-business-intro').inner_text()
                    assert frame.locator('.fa-waterfall').count()==int(bool(r['operating_change']))+int(bool(r['balance_change']))
                    # table row amounts compare directly with independent backend contract.
                    change=r['operating_change'];assert change
                    cell=frame.locator('.fa-operating-change tbody tr').last.locator('td').inner_text().replace(',','')
                    assert abs(float(cell)-change['delta']/1e8)<.011,(cell,change['delta'])
                    gap=frame.locator('.fa-profit-gap .fa-stat').last.inner_text()
                    expected=f"{r['profit_gap']/1e8:+,.2f}"
                    assert expected in gap,(expected,gap)
                    assert '차이 전체를 영업외이익이나 일회성 이익으로 단정하지 않아요' in frame.locator('.fa-profit-gap').inner_text()
                    assert '부채 증가 전체가 차입금 유입' in frame.locator('.fa-balance-change').inner_text()
                    frame.locator('.fa-dialog details').evaluate_all('ns=>ns.forEach(n=>n.open=true)')
                    breaks.extend({'width':width,'company':c['name'],**b} for b in frame.evaluate(PROBE))
                    assert frame.locator('.fa-dialog').evaluate('n=>n.scrollWidth<=n.clientWidth+1')
                    assert '자산' in frame.locator('.fa-dialog').inner_text()
                    rows.append({'name':c['name'],'profit_gap':r['profit_gap'],'waterfalls':frame.locator('.fa-waterfall').count()})
                frame.locator('#fa-company').select_option(lap['code']);frame.locator('#fa-year').select_option('2025')
                page.screenshot(animations='disabled',path=str(out/f'business_{width}.png'))
                frame.locator('#fa-year').select_option('2023')
                assert frame.locator('.fa-waterfall').count()==0
                assert frame.locator('.fa-operating-change .fa-notice').inner_text()
                assert frame.locator('.fa-balance-change .fa-notice').inner_text()
                page.screenshot(animations='disabled',path=str(out/f'first_year_{width}.png'))
                # Existing banks and held scores remain distinguishable.
                frame.locator('#fa-tab-finance').click();frame.locator('#fa-year').select_option('2025')
                sbi=next(c for c in data['finance']['banks'] if c['name']=='SBI');held=next(c for c in data['finance']['banks'] if c['years'][-1]['status']=='withheld')
                frame.locator('#fa-company').select_option(sbi['code']);assert frame.locator('.fa-chart-grid .fa-chart').count()==2
                frame.locator('#fa-tab-change').click();assert frame.locator('.fa-contribution').count()==4
                frame.locator('#fa-company').select_option(held['code']);assert frame.locator('.fa-contribution').count()==0
                frame.locator('.fa-dialog').press('Escape');expect(frame.locator('.fa-entry')).to_be_focused()
                return rows
            check(f'{width}_business',business,page)
            def contributions():
                frame.evaluate("()=>{COMPICK.setImportanceWeights([4,3,5,0,0,0,0]);COMPICK.calculate();COMPICK.go('90:77');COMPICK.render()}")
                expect(frame.locator('.fb-result')).to_have_count(3)
                expected=frame.evaluate("()=>{const I=COMPICKDataInternals;return I.reports('general').map(r=>({r,p:I.personal(r)})).filter(x=>x.p.score!=null).sort((a,b)=>b.p.used.length-a.p.used.length||b.p.score-a.p.score).slice(0,3).map(({r,p})=>({name:I.publicName(r),values:p.values.map((v,i)=>i===3?'반영 안 함':typeof v==='number'&&Number.isFinite(v)&&p.weights[i]>0?(v*p.weights[i]).toFixed(2)+'점':'계산 제외'),total:p.score.toFixed(1)+'점'}))}")
                for i,x in enumerate(expected):
                    card=frame.locator('.fb-result').nth(i)
                    assert card.locator('.fb-chip-points').all_inner_texts()==x['values']
                    assert card.locator('.fb-result-total').inner_text()==x['total']
                    details=card.locator('.fb-contribution-basis');assert not details.evaluate('n=>n.open');details.locator('summary').click()
                    assert details.locator('.fb-contribution-row').count()==4
                    assert '중요도 0' in details.inner_text()
                marker=frame.locator('.fb-contribution-method').last;marker.scroll_into_view_if_needed();page.wait_for_timeout(200)
                bounds=frame.evaluate("()=>{const s=document.querySelector('.content-scroll'),n=[...document.querySelectorAll('.fb-contribution-method')].at(-1);return {scroller:s.getBoundingClientRect().toJSON(),last:n.getBoundingClientRect().toJSON(),scroll:s.scrollTop,max:s.scrollHeight-s.clientHeight,scaled:s.classList.contains('fit-scaled')}}")
                assert bounds['last']['bottom']<=bounds['scroller']['bottom']+2,bounds
                assert bounds['last']['top']>=bounds['scroller']['top']-2,bounds
                page.screenshot(animations='disabled',path=str(out/f'contributions_{width}.png'))
                frame.evaluate("()=>{user.dbKind='general';user.dbSelected='00634728';COMPICK.go('92:3712');COMPICK.render()}")
                d=frame.locator('.tf-company-basis');expect(d).to_have_count(1);assert not d.evaluate('n=>n.open');d.locator('summary').click();assert d.locator('.tf-axis').count()==4
                last=d.locator('.tf-company-basis-note').last;last.scroll_into_view_if_needed();page.wait_for_timeout(200)
                rect=last.bounding_box();viewport=frame.locator('.content-scroll').bounding_box();assert rect['y']+rect['height']<=viewport['y']+viewport['height']+2,(rect,viewport)
                assert '회사 점수 순위' in frame.locator('.screen').inner_text()
                assert '4개 기준 모두 반영' not in frame.locator('[data-name="Overall match"]').inner_text(), '중요도0인데4개기준반영안내'
                page.screenshot(animations='disabled',path=str(out/f'company_basis_{width}.png'))
                return {'top3':expected,'expanded_end_bounds':bounds,'company_axes':4}
            check(f'{width}_contributions',contributions,page)
            context.close()
        browser.close()
    result={'checks':checks,'pageerrors':errors,'wordbreaks':breaks,'all_pass':all(x['pass'] for x in checks)and not errors and not breaks}
    (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2));return 0 if result['all_pass'] else 1
if __name__=='__main__':sys.exit(main(*sys.argv[1:]))
