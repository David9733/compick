"""Independent Fraction hand calculations vs actual scoring.js and the comparison UI.

Usage: .venv/bin/python tests/e2e_weight_scenarios_v12.py <temporary-server-url> <output-folder>
Only an isolated temporary server may be used. No account/login/post or commute API calls.
"""
import csv
from fractions import Fraction
import json
import math
from pathlib import Path
import sys
import time

import duckdb
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
from data_reports import load_catalog, load_report
from capture_screens import app_frame

APP = Path(__file__).resolve().parents[1]
CASES = [('동일 중요도',[1,1,1,1]),('회사 중심',[5,1,1,1]),('급여 중심',[1,1,5,1])]
LABELS = ['회사·사업 현황','고용 안정·채용 조건','급여·복리후생','근무지·출퇴근']


def fraction_score(values,importance):
    # Reproduce the specified weighted mean independently of any production Python scoring helper.
    included=[i for i,v in enumerate(values) if v is not None and math.isfinite(v) and 0<=v<=100 and importance[i]>0]
    denominator=sum(importance[i] for i in included)
    fractions=[Fraction(str(values[i]))*Fraction(importance[i],denominator) if i in included else None for i in range(4)]
    return {'score':float(sum(v for v in fractions if v is not None)),
            'exact':str(sum(v for v in fractions if v is not None)),
            'weights':[importance[i]/denominator if i in included else 0 for i in range(4)],
            'contributions':[float(v) if v is not None else None for v in fractions],
            'denominator':denominator}


def main(url,out):
    out.mkdir(parents=True,exist_ok=True)
    general=[load_report('general',c['corp_code']) for c in load_catalog('general') if c['name'] in ('인지소프트','한국기업평가')]
    bank_catalog=load_catalog('finance')
    bank_cards=[next(c for c in bank_catalog if c['name']=='SBI'),next(c for c in bank_catalog if c['bank_score_status']=='withheld')]
    banks=[load_report('finance',c['corp_code']) for c in bank_cards]
    bank_expected={}
    with duckdb.connect(str(APP/'data/compick_finance_fsb_3y.duckdb'),read_only=True) as db:
        for card in bank_cards:
            if card['bank_score_status']!='scored':
                bank_expected[card['corp_code']]=None;continue
            parts=db.execute("SELECT percentile,weight FROM app_bank_score_items WHERE corp_code=? AND fiscal_year=? AND kind='scored'",[card['corp_code'],card['fiscal_year']]).fetchall()
            assert len(parts)==9 and all(v is not None and w is not None for v,w in parts)
            bank_expected[card['corp_code']]=float(sum(Fraction(str(v))*Fraction(str(w))/100 for v,w in parts))
    results=[];errors=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch();page=browser.new_page(viewport={'width':1440,'height':900})
        page.on('pageerror',lambda err:errors.append(str(err)))
        page.goto(url);frame=app_frame(page);time.sleep(1)
        for kind,reports in [('general',general),('finance',banks)]:
            for case,importance in CASES:
                codes=[r['card']['corp_code'] for r in reports]
                frame.evaluate("""([kind,codes,w])=>{user.dbCompare=codes.map(code=>({kind,code}));
                  COMPICK.setImportanceWeights([...w,0,0,0]);COMPICK.calculate();COMPICK.go('92:4558');COMPICK.save();COMPICK.render();}""",[kind,codes,importance])
                time.sleep(.3)
                cards=frame.locator('.fb-compare-card');assert cards.count()==2
                for i,report in enumerate(reports):
                    card=report['card'];code=card['corp_code'];name=card['name']
                    displayed=cards.nth(i).locator('.fb-compare-total').inner_text()
                    if kind=='general':
                        values=[card['company_score'],card['employment_score'],card['pay_score'],None]
                        expected=fraction_score(values,importance)
                        actual=frame.evaluate("""([code,w])=>{const r=COMPICKDataInternals.reports('general').find(r=>r.card.corp_code===code);
                          return {weights:COMPICKDataInternals.weights(),commute:COMPICKCommute.result(r)?.score??null,
                            score:COMPICKScoring.personal(r,w,null),ui_score:COMPICKDataInternals.personal(r)};}""",[code,importance])
                        assert actual['commute'] is None and actual['weights']==importance
                        assert math.isclose(actual['score']['score'],expected['score'],abs_tol=1e-10)
                        assert math.isclose(actual['ui_score']['score'],expected['score'],abs_tol=1e-10)
                        assert actual['score']['partial'] and actual['score']['missing']==[LABELS[3]]
                        assert displayed==f"{expected['score']:.1f}점",(name,case,displayed,expected)
                        chips=cards.nth(i).locator('.fb-chip-points').all_text_contents()
                        assert chips[3]=='계산 제외'
                        for j,c in enumerate(expected['contributions'][:3]):
                            assert chips[j]==f'{c:.2f}점',(name,case,chips,expected)
                        basis=cards.nth(i).locator('.fb-contribution-basis');basis.evaluate('(n)=>n.open=true')
                        basis_text=basis.inner_text()
                        for raw in values[:3]:assert f'{raw:.2f}점' in basis_text
                        row={'kind':kind,'name':name,'code':code,'scenario':case,'importance':importance,
                             'input_scores':values,'manual_fraction':expected['exact'],'manual_score':expected['score'],
                             'effective_denominator':expected['denominator'],'effective_weights':expected['weights'],
                             'contributions':expected['contributions'],'js_score':actual['score']['score'],'ui_text':displayed,
                             'ui_contributions':chips,'commute':'미입력: 실제0점과구분하여제외','pass':True}
                    else:
                        expected=bank_expected[code]
                        actual=frame.evaluate("""code=>{const c=COMPICKDataInternals.reports('finance').find(r=>r.card.corp_code===code).card;
                          return {score:c.bank_score,status:c.bank_score_status};}""",code)
                        if expected is None:
                            assert displayed=='비교 보류' and actual['status']=='withheld'
                        else:
                            assert math.isclose(actual['score'],expected,abs_tol=1e-10)
                            assert displayed==f'{expected:.1f}점'
                        assert cards.nth(i).locator('.fb-contribution-group').count()==0
                        row={'kind':kind,'name':name,'code':code,'scenario':case,'importance':importance,
                             'manual_score':expected,'js_score':actual['score'],'ui_text':displayed,
                             'bank_status':actual['status'],'method':'저축은행 v0.2 지표9개 백분위×고정배점; 개인가중치적용안함','pass':True}
                    results.append(row);print('PASS',kind,name,case,displayed,flush=True)
                page.screenshot(path=str(out/f'{kind}_{CASES.index((case,importance))+1}.png'))
        browser.close()
    assert not errors,errors
    payload={'status':'PASS','cases':len(results),'assumption':'모든 일반기업 출퇴근 미입력. UI의 현재 규칙은 미확인 기준 제외 후 재가중.',
             'rounding':'수계산 Fraction, JS비교1e-10; 기여도 UI2자리, 총점 UI1자리',
             'general_companies':2,'bank_companies':2,'importance_conditions':3,'results':results,'page_errors':errors}
    (out/'weight_scenarios_v12.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    with (out/'weight_scenarios_v12.csv').open('w',encoding='utf-8-sig',newline='') as f:
        keys=['kind','name','scenario','importance','manual_score','js_score','ui_text','pass']
        writer=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');writer.writeheader();writer.writerows(results)
    print('12/12 scenarios PASS',flush=True)


if __name__=='__main__':main(sys.argv[1],Path(sys.argv[2]))
