"""실회원 DB와 분리한 임시 서버의 비교·용어·상세정보 검증. URL과 캡처 폴더를 인자로 받는다."""
import sys,time,json
from pathlib import Path
sys.path.insert(0,'tests')
from capture_screens import app_frame
from playwright.sync_api import sync_playwright
url=sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:8571'
out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
 b=p.chromium.launch()
 for width in (1440,390):
  page=b.new_page(viewport={'width':width,'height':900},has_touch=width==390)
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(url);f=app_frame(page);time.sleep(2)
  for kind,codes in [('general',['00634728','00260745']),('finance',['fb167','fb183'])]:
   f.evaluate("([kind,codes])=>{user.dbCompare=codes.map(code=>({kind,code}));user.fbCompareOpen=true;COMPICK.go('92:4558');COMPICK.save();COMPICK.render();}",[kind,codes]);time.sleep(1)
   print(width,kind,'groups',f.locator('.cp-matrix-group:visible').all_text_contents(),'tips',f.locator('.cg-term:visible').count())
   assert f.locator('.cp-matrix-group:visible').count()>0
   term=f.locator('.cg-term:visible').first
   if width==1440:
    term.hover();time.sleep(.15);assert f.locator('.cg-tip:visible').count()==1
    page.mouse.move(0,0);time.sleep(.15);assert f.locator('.cg-tip:visible').count()==0
    term.focus();page.keyboard.press('Shift+Tab');page.keyboard.press('Tab');time.sleep(.1)
    assert f.locator('.cg-tip:visible').count()==1
    page.keyboard.press('Escape');assert f.locator('.cg-tip:visible').count()==0
   else:
    term.tap();assert f.locator('.cg-tip:visible').count()==1
    term.tap();assert f.locator('.cg-tip:visible').count()==0
    term.tap()
   for tip in f.locator('.cg-tip:visible').all():
    r=tip.bounding_box();assert r['x']>=-1 and r['x']+r['width']<=width+1,r
   page.screenshot(path=str(out/f'compare_{kind}_{width}.png'),full_page=width==390)
  # Bank detail score and separate availability of employee/pay/commute.
  f.evaluate("()=>{user.dbKind='finance';user.dbSelected='fb167';COMPICK.go('92:3712');COMPICK.save();COMPICK.render();}");time.sleep(.5)
  buttons=f.locator('.report-details-toggle')
  for index in range(4):
   buttons.nth(index).click();time.sleep(.15)
   text=f.locator('dialog[open]').inner_text()
   print(width,'detail',index,text[-350:].replace('\n',' | '))
   assert '기준 점수: 미제공' not in text
   if index==0:assert '94.1 / 100' in text
   if index==1:assert '국민연금' not in text
   if index==2:assert '급여 점수는 산정하지 않아요' in text
   if index==3:assert '저축은행 근무지 주소' in text
   f.locator('dialog[open]').get_by_role('button',name='닫기',exact=True).click()
  # General data table has unique (label,year) rows.
  f.evaluate("()=>{user.dbKind='general';user.dbSelected='00634728';COMPICK.go('92:3712');COMPICK.save();COMPICK.render();}");time.sleep(.3)
  f.locator('[data-name="자료·산정 기준 확인"]').click();time.sleep(.15)
  rows=f.locator('dialog[open] tbody tr').evaluate_all("xs=>xs.map(x=>[...x.children].slice(0,2).map(y=>y.textContent).join('|'))")
  assert len(rows)==len(set(rows)),[x for x in rows if rows.count(x)>1]
  print(width,'sources unique',len(rows),'errors',errors)
  assert not errors,errors
  page.close()
 b.close()
print('COMPARE UI PASS')
