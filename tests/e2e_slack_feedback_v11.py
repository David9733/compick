"""v11 Slack 12~18 피드백과 뉴스·금융분석의 실제 브라우저 회귀.

임시 runtime 서버 전용. 실제 회원 DB에 로그인·가입·글쓰기하지 않는다.
커뮤니티 긴 목록은 브라우저 DOM 복제만 사용한다.
.venv/bin/python -u tests/e2e_slack_feedback_v11.py <url> <out_dir>
"""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import traceback

from playwright.sync_api import expect, sync_playwright

from capture_screens import app_frame


def navigate(frame, screen):
    frame.evaluate("id => {COMPICK.go(id);COMPICK.render();}", screen)


def main(url, out):
    out.mkdir(parents=True, exist_ok=True)
    results, errors = [], []

    def check(name, fn, page):
        try:
            details = fn()
            results.append({'name': name, 'pass': True, 'details': details})
            print('PASS', name, json.dumps(details, ensure_ascii=False), flush=True)
        except Exception as error:
            results.append({'name': name, 'pass': False, 'error': str(error), 'trace': traceback.format_exc()})
            page.screenshot(animations='disabled', path=str(out / (name.replace('/', '_') + '_FAIL.png')))
            print('FAIL', name, str(error), flush=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in [1440, 390]:
            context = browser.new_context(viewport={'width': width, 'height': 900 if width == 1440 else 844}, reduced_motion='no-preference')
            page = context.new_page()
            page.on('pageerror', lambda err: errors.append(str(err)))
            page.goto(url)
            frame = app_frame(page)

            def scorecard():
                frame.evaluate("()=>{COMPICK.setImportanceWeights([4,3,5,2,0,0,0]);COMPICK.calculate();COMPICK.go('90:77');COMPICK.render();}")
                lead = frame.locator('.fb-persona.tf-say > span')
                expect(lead).to_have_count(1)
                assert lead.evaluate('(n)=>getComputedStyle(n).display') == 'block'
                assert lead.locator('b').inner_text() == '급여 및 복리후생'
                geometry = lead.evaluate("""n => {
                    const b=n.querySelector('b'), t=[...n.childNodes].find(x=>x.nodeType===Node.TEXT_NODE&&x.nodeValue.trim());
                    const r=document.createRange();r.setStart(t,0);r.setEnd(t,1);
                    return {bold:b.getBoundingClientRect().toJSON(),tail:r.getBoundingClientRect().toJSON(),text:n.textContent};
                }""")
                assert abs(geometry['bold']['top'] - geometry['tail']['top']) < 4, geometry
                lead.scroll_into_view_if_needed()
                page.screenshot(animations='disabled', path=str(out / f'persona_{width}.png'))
                button = frame.locator('.tf-company-report').first
                expect(frame.locator('.tf-company-report')).to_have_count(3)
                assert button.get_attribute('aria-label').endswith('기업 보고서 열기')
                initial = button.evaluate('(n)=>getComputedStyle(n).transform')
                button.hover()
                page.wait_for_timeout(180)
                hover = button.evaluate('(n)=>({transform:getComputedStyle(n).transform,cursor:getComputedStyle(n).cursor})')
                assert hover['cursor'] == 'pointer' and hover['transform'] != initial, (initial, hover)
                # Tab으로 :focus-visible 상태를 만들어 실제 키보드 테두리를 확인한다.
                button.focus();button.press('Shift+Tab');page.keyboard.press('Tab')
                expect(button).to_be_focused()
                assert button.evaluate('(n)=>parseFloat(getComputedStyle(n).outlineWidth)') >= 2
                name = button.inner_text()
                page.screenshot(animations='disabled', path=str(out / f'scorecard_{width}.png'))
                button.press('Enter')
                expect(frame.locator('.report-company-name')).to_have_text(name)
                return {'persona_inline': True, 'top3_buttons': 3, 'hover': hover, 'report_company': name}
            check(f'{width}_12_15_scorecard', scorecard, page)

            def home_loop():
                # 타이머를 만드는 스크립트가 로드되기 전에 Clock을 설치한다.
                hc = browser.new_context(viewport={'width': width, 'height': 900 if width == 1440 else 844}, reduced_motion='no-preference')
                hp = hc.new_page();hp.clock.install();hp.goto(url);hf=app_frame(hp)
                try:
                    expect(hf.locator('.cp-kokki-replay')).to_have_count(0)
                    stage = hf.locator('.cp-kokki-scene.is-ready')
                    expect(stage).to_have_count(1)
                    before = stage.get_attribute('data-scene')
                    hp.clock.fast_forward(11000)
                    middle = stage.get_attribute('data-scene')
                    hp.clock.fast_forward(9000)
                    after = stage.get_attribute('data-scene')
                    assert len({before, middle, after}) == 2 and after == before, [before, middle, after]
                    expect(hf.locator('.hc-dot')).to_have_count(2)
                    hp.screenshot(animations='disabled', path=str(out / f'home_loop_{width}.png'))
                    return {'scene_trace': [before, middle, after], 'replay_controls': 0}
                finally:
                    hc.close()
            check(f'{width}_16_home_loop', home_loop, page)

            if width == 390:
                def mobile_menu():
                    navigate(frame, '90:2')
                    nav = frame.locator('[data-name="Global navigation"]')
                    expect(nav.locator('[data-name="Navigation item / 커뮤니티"]')).to_have_count(0)
                    nav.get_by_role('button', name='메뉴', exact=True).click()
                    buttons = frame.locator('.ui-mobile-menu-item')
                    expect(buttons).to_have_count(6)
                    details = buttons.evaluate_all("""ns => ns.map(n=>{const c=getComputedStyle(n);return {text:n.textContent.trim(),label:n.getAttribute('aria-label'),icons:n.querySelectorAll('svg,img').length,nested:n.querySelectorAll('button,[role=button],[tabindex="0"]').length,background:c.backgroundColor,weight:c.fontWeight,radius:c.borderRadius,padding:c.padding,minHeight:c.minHeight};})""")
                    assert {d['text'] for d in details} == {'홈','내 점수표','기업 탐색','기업 비교','커뮤니티','뉴스'}
                    assert all(d['text']==d['label'] and d['nested']==0 for d in details)
                    for key in ['icons','background','weight','radius','padding','minHeight']:
                        assert len({d[key] for d in details}) == 1, (key, details)
                    page.screenshot(animations='disabled', path=str(out / 'mobile_menu_390.png'))
                    frame.get_by_role('button',name='커뮤니티',exact=True).click()
                    expect(frame.locator('.lv-board')).to_have_count(1)
                    return details
                check('390_17_18_mobile_menu', mobile_menu, page)

            def community():
                navigate(frame, '382:89315')
                expect(frame.locator('.lv-list:not(.lv-dim) article.lv-card').first).to_be_visible()
                frame.evaluate("()=>{window.__qaBarrier=false;COMPICKLive.call('list_posts',{category:'all',sort:'latest',page:1},()=>window.__qaBarrier=true)}")
                frame.wait_for_function('()=>window.__qaBarrier')
                assert frame.locator('.lv-scroll').evaluate('(n)=>getComputedStyle(n).overflowY') == 'visible'
                assert frame.locator('.content-scroll').evaluate('(n)=>!n.classList.contains("fit-scaled")')
                frame.evaluate("""()=>{
                    const list=document.querySelector('.lv-list'), sample=list.querySelector('article.lv-card');
                    for(let i=0;i<12;i++){const c=sample.cloneNode(true);c.dataset.qaClone='true';list.append(c);}
                    const marker=document.createElement('p');marker.className='qa-v11-end';marker.textContent='긴 목록 마지막 확인';document.querySelector('.lv-main').append(marker);
                }""")
                frame.wait_for_function("()=>{const s=document.querySelector('.content-scroll'),b=document.querySelector('.lv-board');const p=document.querySelector('.content-plane');return s.scrollHeight>s.clientHeight+1800&&p.offsetHeight>=b.offsetTop+b.scrollHeight-2&&!!document.querySelector('.qa-v11-end');}")
                sticky = None
                if width > 700:
                    frame.locator('.content-scroll').evaluate('(n)=>n.scrollTop=700')
                    page.wait_for_timeout(100)
                    first = frame.locator('.lv-rules-card').bounding_box()
                    frame.locator('.content-scroll').evaluate('(n)=>n.scrollTop=1000')
                    page.wait_for_timeout(100)
                    second = frame.locator('.lv-rules-card').bounding_box()
                    assert abs(first['y']-second['y']) < 3, (first,second)
                    assert frame.locator('.lv-rules-card').evaluate('(n)=>getComputedStyle(n).position') == 'sticky'
                    sticky = {'first_y':first['y'],'second_y':second['y']}
                    page.screenshot(animations='disabled', path=str(out / 'community_sticky_1440.png'))
                else:
                    assert frame.locator('.lv-rules-card').evaluate('(n)=>getComputedStyle(n).position') == 'static'
                frame.locator('.content-scroll').evaluate('(n)=>n.scrollTop=n.scrollHeight')
                page.wait_for_timeout(100)
                bounds = frame.evaluate("""()=>{const s=document.querySelector('.content-scroll'),m=document.querySelector('.qa-v11-end'),r=document.querySelector('.lv-rules-card');return {scroll:s.scrollTop,max:s.scrollHeight-s.clientHeight,viewport:s.getBoundingClientRect().toJSON(),marker:m.getBoundingClientRect().toJSON(),rules:r.getBoundingClientRect().toJSON()};}""")
                assert abs(bounds['scroll']-bounds['max']) < 3, bounds
                end = bounds['rules'] if width <= 700 else bounds['marker']
                assert end['bottom'] <= bounds['viewport']['bottom']+2 and end['bottom'] > bounds['viewport']['top'], bounds
                page.screenshot(animations='disabled', path=str(out / f'community_bottom_{width}.png'))
                return {'single_scroll':True,'sticky':sticky,'bottom':bounds}
            check(f'{width}_13_14_community', community, page)

            def news_finance():
                # 공개 뉴스 응답만 기록해 서버 페이지·정렬을 실제 응답으로 확인한다.
                frame.evaluate("""()=>{window.__qaNews=null;window.addEventListener('message',e=>{const n=e.data?.args?.news_response;if(e.data?.type==='streamlit:render'&&n)window.__qaNews=n;});user.rssScope='all';user.rssCompany='';user.rssQuery='';user.rssTopic='';user.rssSort='new';user.rssDays=365;user.rssPage=0;COMPICK.go('430:96275');COMPICK.render();}""")
                frame.wait_for_function("()=>{const n=window.__qaNews;let s;try{s=JSON.parse(user.rssRequest)}catch{return false}return n?.filters?.nonce===s.n&&n.items.length>0;}",timeout=30000)
                new = frame.evaluate('()=>window.__qaNews')
                assert len(new['items']) <= 10 and new['total'] >= len(new['items'])
                stamps = [r['published_at'] for r in new['items']]
                assert stamps == sorted(stamps,reverse=True)
                if new['total'] > 10:assert len(new['items']) == 10
                frame.get_by_role('button',name='오래된순',exact=True).click()
                frame.wait_for_function("()=>window.__qaNews?.filters?.sort==='old'&&window.__qaNews?.filters?.nonce===JSON.parse(user.rssRequest).n")
                old = frame.evaluate('()=>window.__qaNews')
                assert [r['published_at'] for r in old['items']] == sorted(r['published_at'] for r in old['items'])
                if old['pages'] > 1:
                    frame.locator('.rss-pager').get_by_role('button',name='2페이지',exact=True).click()
                    frame.wait_for_function("()=>window.__qaNews?.page===1&&window.__qaNews?.filters?.nonce===JSON.parse(user.rssRequest).n")
                    assert len(frame.evaluate('()=>window.__qaNews.items')) <= 10
                navigate(frame,'90:337');frame.locator('.fa-entry').click()
                expect(frame.locator('[role=tab]')).to_have_count(4)
                for tab in ['general','finance','change']:
                    frame.locator('#fa-tab-'+tab).click()
                    expect(frame.locator('#fa-tab-'+tab)).to_have_attribute('aria-selected','true')
                    assert frame.locator('.fa-card').count()>0
                frame.locator('.fa-dialog').press('Escape')
                expect(frame.locator('.fa-dialog')).to_have_count(0)
                return {'news_total':new['total'],'page_size':len(new['items']),'sorts':['new','old'],'financial_tabs':3}
            check(f'{width}_news_financial_regression', news_finance, page)
            context.close()
        browser.close()
    report={'at':datetime.now(timezone(timedelta(hours=9))).isoformat(),'results':results,'pageerrors':errors,'screenshots':sorted(p.name for p in out.glob('*.png')),'capture_note':'유한 화면 진입 애니메이션 완료 프레임을 저장함. 홈 반복은 별도 Clock 격리 context에서 검사.'}
    (out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    failures=[r['name'] for r in results if not r['pass']]
    print('RESULT',len(results)-len(failures),'/',len(results),'pageerrors',errors,flush=True)
    return 1 if failures or errors else 0


if __name__=='__main__':
    sys.exit(main(sys.argv[1],Path(sys.argv[2])))
