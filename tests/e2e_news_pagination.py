"""실제 뉴스 버튼으로 서버 페이지·정렬·저장·관심 기업을 검사한다.

임시 runtime으로 실행한 서버만 사용:
  .venv/bin/python tests/e2e_news_pagination.py http://127.0.0.1:8571 <capture_dir>
회원가입·로그인·게시글 작성은 하지 않는다.
"""
import json
from pathlib import Path
import sys
import time

from playwright.sync_api import sync_playwright

from capture_screens import app_frame


def response(frame, **filters):
    # UI의 pending 표시가 사라지고 실제 서버 응답이 요청 번호 및 원하는 조건과 같아야 한다.
    frame.wait_for_function("""(expected) => {
      const r=window.__newsProbe, list=document.querySelector('.rss-list');
      let s;try{s=JSON.parse(user.rssRequest);}catch{return false;}
      return r&&list&&list.getAttribute('aria-busy')==='false'&&r.filters.nonce===s.n
        &&Object.entries(expected).every(([k,v])=>r.filters[k]===v);
    }""", arg=filters, timeout=45000)
    result = frame.evaluate('window.__newsProbe')
    assert frame.locator('.rss-article').count() == len(result['items']) <= 10
    assert result['page_size'] == 10
    return result


def main(url, out):
    out.mkdir(parents=True, exist_ok=True)
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={'width': 1440, 'height': 810})
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(url)
        f = app_frame(page)
        time.sleep(1)
        f.evaluate("""() => {
          const receive=window.COMPICKNews.receive;
          window.COMPICKNews.receive=function(args){
            if(args?.news_response)window.__newsProbe=args.news_response;
            return receive.call(this,args);
          };
          COMPICK.go('430:96275');COMPICK.save();COMPICK.render();
        }""")
        first = response(f)
        print('PASS initial server page', json.dumps({'total': first['total'], 'items': len(first['items']), 'pages': first['pages']}), flush=True)
        f.locator('.rss-days').get_by_role('button', name='1년', exact=True).click()
        year = response(f, days=365, page=0)
        assert year['total'] > 10, '페이지 이동 검증에 11개 이상 기사가 필요함'
        print('PASS one year', year['total'], flush=True)
        f.locator('.rss-sort').get_by_role('button', name='최신순', exact=True).click()
        newest = response(f, sort='new', page=0)
        dates = [a['published_at'] for a in newest['items']]
        assert dates == sorted(dates, reverse=True)
        f.locator('.rss-sort').get_by_role('button', name='오래된순', exact=True).click()
        oldest = response(f, sort='old', page=0)
        dates = [a['published_at'] for a in oldest['items']]
        assert dates == sorted(dates)
        assert oldest['items'][0]['published_at'] < newest['items'][-1]['published_at']
        print('PASS sorting', newest['items'][0]['published_at'], oldest['items'][0]['published_at'], flush=True)
        initial_ids = {a['id'] for a in oldest['items']}
        f.locator('.rss-pager').get_by_role('button', name='다음 ›', exact=True).click()
        second = response(f, page=1, sort='old')
        assert not initial_ids & {a['id'] for a in second['items']}
        assert f.locator('.rss-pager [aria-current="page"]').inner_text() == '2'
        print('PASS next page distinct items', len(second['items']), flush=True)
        page.screenshot(path=str(out / 'news_desktop_page2.png'), full_page=True)

        # 화면에 있는 책갈피와 저장 탭을 클릭한다.
        saved_id = second['items'][0]['id']
        f.locator('.rss-star').first.click()
        f.locator('.sa-tabs').get_by_role('button', name='저장한 기사', exact=False).click()
        saved = response(f, scope='saved', page=0)
        assert saved['total'] == 1 and saved['items'][0]['id'] == saved_id
        print('PASS bookmark and saved tab', flush=True)
        f.locator('.rss-star').first.click()
        empty = response(f, scope='saved', page=0)
        assert empty['total'] == 0 and f.locator('.rss-empty').count() == 1
        print('PASS remove last saved item', flush=True)

        f.locator('.sa-tabs').get_by_role('button', name='전체', exact=True).click()
        current = response(f, scope='all', page=0)
        company = current['items'][0]['companies'][0]
        f.get_by_label('뉴스 기업 선택', exact=True).select_option(company)
        selected = response(f, company=company, page=0)
        assert all(company in a['companies'] for a in selected['items'])
        f.get_by_role('button', name='♡ 관심 기업에 추가', exact=True).click()
        f.locator('.sa-tabs').get_by_role('button', name='관심 기업', exact=False).click()
        favorites = response(f, scope='favorites', company=company, page=0)
        assert favorites['total'] and all(company in a['companies'] for a in favorites['items'])
        print('PASS company and favorites filters', company, favorites['total'], flush=True)

        # 작은 화면에서도 처음 10개와 동일한 정렬·페이지 버튼을 확인한다.
        f.locator('.sa-tabs').get_by_role('button', name='전체', exact=True).click()
        response(f, scope='all')
        f.get_by_label('뉴스 기업 선택', exact=True).select_option('')
        response(f, company='')
        page.set_viewport_size({'width': 390, 'height': 844})
        time.sleep(1)
        f.locator('.rss-sort').get_by_role('button', name='최신순', exact=True).click()
        mobile = response(f, sort='new', page=0)
        assert f.locator('.rss-article').count() == 10
        f.locator('.rss-pager').get_by_role('button', name='다음 ›', exact=True).click()
        response(f, sort='new', page=1)
        page.screenshot(path=str(out / 'news_mobile_page2.png'), full_page=True)
        print('PASS mobile sort and page', flush=True)
        links = f.locator('.rss-article h2 a').evaluate_all('(links)=>links.map(a=>({target:a.target,rel:a.rel}))')
        assert all(a['target'] == '_blank' and 'noopener' in a['rel'] for a in links)
        assert not errors, errors
        print('PASS external article links and no browser errors', flush=True)
        browser.close()


if __name__ == '__main__':
    main(sys.argv[1], Path(sys.argv[2]))
