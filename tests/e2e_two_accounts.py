"""회원 2명의 설정 분리·재로그인·같은 브라우저 계정 전환을 임시 runtime에서 확인한다.

실제 회원 DB와 실서버 8520에서는 실행하지 않는다.
.venv/bin/python -u tests/e2e_two_accounts.py <temporary_url> <temporary_db> <result_json>
"""
import json
from pathlib import Path
import sqlite3
import sys
import uuid
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright, expect

from capture_screens import app_frame
from e2e_user_sync import server, wait

PW = 'abcd1234'
KEYS = ['company', 'employment', 'pay', 'commute']


def stored(path, user_id):
    with sqlite3.connect('file:' + str(Path(path).resolve()) + '?mode=ro', uri=True) as con:
        favorites = [r[0] for r in con.execute("SELECT kind||':'||corp_code FROM user_favorites WHERE user_id=? ORDER BY rowid", [user_id])]
        compare = [r[0] for r in con.execute("SELECT kind||':'||corp_code FROM user_compare WHERE user_id=? ORDER BY slot", [user_id])]
        importance = dict(con.execute('SELECT criterion,weight FROM user_importance WHERE user_id=?', [user_id]))
        home = con.execute('SELECT home_area FROM users WHERE id=?', [user_id]).fetchone()[0]
        return {'favorites': favorites, 'compare': compare, 'importance': importance, 'home': home}


def browser_state(frame):
    return frame.evaluate("""() => ({favorites:user.rssFavorites||[],compare:(user.dbCompare||[]).map(x=>x.kind+':'+x.code),importance:Object.fromEntries(['company','employment','pay','commute'].map((k,i)=>[k,Number(COMPICK.named('입력값/'+['회사·사업 현황','고용 안정·채용 조건','급여·복리후생','근무지·출퇴근'][i]))])),home:COMPICKLive.account?.home_area})""")



def origin_ui(frame):
    # 출발지 격리 자체를 확인하며 외부 길찾기·주소 API 호출은 하지 않는다.
    frame.evaluate("""()=>{COMPICK.requestCommute=()=>{};const screen=COMPICK.model.screens.find(s=>s.n.includes(' · 내 기준 4 · '));COMPICK.go(screen.id);COMPICK.render()}""")
    field=frame.get_by_role('combobox',name='거주지 주소 또는 가까운 역')
    expect(field).to_be_visible()
    return {'input':field.input_value(),'mode':frame.evaluate('()=>COMPICKCommute.travelMode'),'measured':frame.evaluate('()=>COMPICKCommute.measured()')}


def ui_logout(frame):
    frame.locator('.lv-account-btn.lv-account-in').click()
    frame.get_by_role('button',name='로그아웃',exact=True).click()
    assert wait(lambda: frame.evaluate('()=>!COMPICKLive.account'))


def apply(frame, prefs):
    frame.evaluate("""p => {user.rssFavorites=p.favorites;user.dbCompare=p.compare.map(k=>{const[kind,code]=k.split(':');return{kind,code}});COMPICK.setImportanceWeights(['company','employment','pay','commute'].map(k=>p.importance[k]).concat([0,0,0]));COMPICK.calculate();COMPICK.save();COMPICK.render();}""", prefs)


def main(url, db_path, output):
    assert urlparse(url).port != 8520, '실서버에서는 실행하지 않음'
    assert '/work/' in str(Path(db_path).resolve()), '검증용 work runtime DB만 사용'
    run = uuid.uuid4().hex[:8]
    users = [
        {'username': 'qa_a_' + run, 'nickname': '검증계정가', 'home': '서울역', 'favorites': ['general:00634728'], 'compare': ['general:00634728'], 'importance': dict(zip(KEYS,[5,1,2,0]))},
        {'username': 'qa_b_' + run, 'nickname': '검증계정나', 'home': '강남역', 'favorites': ['general:00260745'], 'compare': ['general:00260745'], 'importance': dict(zip(KEYS,[1,5,2,3]))},
    ]
    checks, errors = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        contexts, frames = [], []
        for u in users:
            context = browser.new_context();page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(url);frame=app_frame(page)
            res=server(frame,'signup',username=u['username'],nickname=u['nickname'],password=PW,home_area=u['home'])
            assert res and res['ok'],res
            u['id']=res['data']['id'];contexts.append(context);frames.append(frame)
            assert wait(lambda: len(stored(db_path,u['id'])['importance'])==4),'초기 설정 저장 대기 실패'
            apply(frame,u)
            expected={k:u[k] for k in ['favorites','compare','importance','home']}
            assert wait(lambda: stored(db_path,u['id'])==expected),(u['username'],stored(db_path,u['id']))
            checks.append({'case':'독립 브라우저 설정 저장','account':u['username'],'pass':True,'observed':stored(db_path,u['id'])})
        # 양쪽 모두 저장한 뒤에도 첫 계정의 설정이 그대로인지 재확인한다.
        expected_a={k:users[0][k] for k in ['favorites','compare','importance','home']}
        expected_b={k:users[1][k] for k in ['favorites','compare','importance','home']}
        assert stored(db_path,users[0]['id'])==expected_a
        for u in users:
            context=browser.new_context();page=context.new_page();page.goto(url);frame=app_frame(page)
            res=server(frame,'login',username=u['username'],password=PW);assert res and res['ok'],res
            expected={k:u[k] for k in ['favorites','compare','importance','home']}
            assert wait(lambda: browser_state(frame)==expected),(u['username'],browser_state(frame))
            checks.append({'case':'빈 브라우저 재로그인 복원','account':u['username'],'pass':True,'observed':browser_state(frame)})
            context.close()
        # 실제 출발지 입력 화면에 A의 값이 올라간 상태에서 계정을 전환한다.
        frame=frames[0]
        a_origin=origin_ui(frame);assert a_origin['input']=='서울역',a_origin
        checks.append({'case':'A 출발지 실제 UI','pass':True,'observed':a_origin})
        # 같은 기기에서 A 로그아웃 후 B 로그인 시 A의 관심기업을 B에 합치면 안 된다.
        assert server(frame,'logout')['ok']
        assert wait(lambda: frame.evaluate('()=>!COMPICKLive.account'))
        assert server(frame,'login',username=users[1]['username'],password=PW)['ok']
        assert wait(lambda: frame.evaluate('()=>COMPICKLive.account?.username')==users[1]['username'])
        # 실제 저장 작업이 끝난 상태를 기준으로 브라우저·DB 양쪽을 확인한다.
        assert wait(lambda: browser_state(frame)['importance']==expected_b['importance'])
        barrier=server(frame,'prefs_get');assert barrier and barrier['ok'],barrier
        observed=browser_state(frame)
        isolated=observed==expected_b
        checks.append({'case':'같은 브라우저 A→B 계정 전환','pass':isolated,'expected':expected_b,'observed':observed})
        db_b=stored(db_path,users[1]['id'])
        checks.append({'case':'계정 전환 후 B DB 분리','pass':db_b==expected_b,'expected':expected_b,'observed':db_b})
        checks.append({'case':'계정 전환 후 A DB 보존','pass':stored(db_path,users[0]['id'])==expected_a,'observed':stored(db_path,users[0]['id'])})
        b_origin=origin_ui(frame)
        checks.append({'case':'계정 전환 후 B 출발지 실제 UI','pass':b_origin=={'input':'강남역','mode':'transit','measured':[]},'observed':b_origin})
        # 아직 저장값이 없는 새 회원은 직전 회원의 빈목록·null기본값을 가져오지 않는다.
        assert server(frame,'logout')['ok'];assert wait(lambda:frame.evaluate('()=>!COMPICKLive.account'))
        c=server(frame,'signup',username='qa_c_'+run,nickname='검증계정다',password=PW)
        assert c and c['ok'],c
        cid=c['data']['id'];default={'favorites':[],'compare':[],'importance':dict(zip(KEYS,[4,3,5,2])),'home':None}
        assert wait(lambda:stored(db_path,cid)==default),stored(db_path,cid)
        print('PASS A/B 저장·재로그인·전환, 새 C 기본값',flush=True)
        cstate=browser_state(frame);corigin=origin_ui(frame)
        checks.append({'case':'빈 새 회원 기본설정·출발지 분리','pass':cstate==default and corigin=={'input':'','mode':'transit','measured':[]},'observed':cstate,'origin':corigin})
        zero={'favorites':[],'compare':[],'importance':dict(zip(KEYS,[0,0,1,0])),'travel_mode':'transit'}
        assert server(frame,'prefs_set',**zero)['ok']
        assert server(frame,'logout')['ok'];assert wait(lambda:frame.evaluate('()=>!COMPICKLive.account'))
        assert server(frame,'login',username=users[0]['username'],password=PW)['ok']
        assert wait(lambda:browser_state(frame)==expected_a)
        assert server(frame,'logout')['ok'];assert wait(lambda:frame.evaluate('()=>!COMPICKLive.account'))
        assert server(frame,'login',username='qa_c_'+run,password=PW)['ok']
        zero_state={**default,'importance':dict(zip(KEYS,[0,0,1,0]))}
        assert wait(lambda:browser_state(frame)==zero_state),browser_state(frame)
        print('PASS C 개별0·빈목록 복원',flush=True)
        checks.append({'case':'저장된 개별 중요도 0·빈 목록 복원','pass':True,'observed':browser_state(frame)})
        # 실제 로그인 UI가 만든 remember 토큰으로 페이지를 새로 연 뒤 자신의 값이 복원된다.
        assert server(frame,'logout')['ok'];assert wait(lambda:frame.evaluate('()=>!COMPICKLive.account'))
        frame.evaluate('()=>COMPICKLive.openLogin()')
        frame.locator('.lv-form [name=username]').fill(users[0]['username']);frame.locator('.lv-form [name=password]').fill(PW)
        frame.locator('.lv-form button[type=submit]').click()
        assert wait(lambda:browser_state(frame)==expected_a)
        assert frame.evaluate("()=>!!localStorage.getItem('compick.remember.v1')")
        pages=contexts[0].pages;pages[0].reload();frame=app_frame(pages[0])
        assert wait(lambda:browser_state(frame)==expected_a),browser_state(frame)
        resumed_origin=origin_ui(frame)
        checks.append({'case':'remember 새로고침 복원','pass':resumed_origin['input']=='서울역','observed':browser_state(frame),'origin':resumed_origin})
        ui_logout(frame)
        assert not frame.evaluate("()=>!!localStorage.getItem('compick.remember.v1')")
        checks.append({'case':'UI 로그아웃 remember 제거','pass':True})
        # 비회원의 점수표는 새로고침 후 유지되지만 회원 DB로 흘러들지 않는다.
        gc=browser.new_context();gp=gc.new_page();gp.goto(url);gf=app_frame(gp)
        guest={'favorites':['general:00260745'],'compare':['general:00260745'],'importance':dict(zip(KEYS,[2,1,3,0]))}
        apply(gf,guest);gp.reload();gf=app_frame(gp)
        guest_state=browser_state(gf)
        checks.append({'case':'비회원 새로고침·회원 DB 보존','pass':guest_state['favorites']==guest['favorites'] and guest_state['compare']==guest['compare'] and guest_state['importance']==guest['importance'] and gf.evaluate('()=>!COMPICKLive.account') and stored(db_path,users[0]['id'])==expected_a,'observed':guest_state})
        gc.close()
        for context in contexts:context.close()
        browser.close()
    result={'checks':checks,'pageerrors':errors,'temporary_db':str(db_path),'all_pass':all(c['pass'] for c in checks) and not errors}
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print(json.dumps(result,ensure_ascii=False,indent=2),flush=True)
    return 0 if result['all_pass'] else 1


if __name__=='__main__':
    sys.exit(main(*sys.argv[1:]))
