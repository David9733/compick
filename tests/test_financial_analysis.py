"""Analysis contract, missing observations, peer populations and real-data regressions.

Fixture databases are synthetic and created under pytest's temporary directory.
The packaged databases are only opened read-only and their bytes are preserved.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys

import duckdb
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
from financial_analysis import FINANCE_FILE, GENERAL_FILE, load_financial_analysis

APP = Path(__file__).resolve().parents[1]


def general_fixture(root, values, statuses=None, *, sources=True):
    data = root / 'db'
    data.mkdir(parents=True, exist_ok=True)
    db = duckdb.connect(str(data / GENERAL_FILE))
    db.execute('CREATE TABLE app_company_card(corp_code VARCHAR,name VARCHAR,industry_name VARCHAR,fiscal_year INTEGER,source_url VARCHAR,rcept_no VARCHAR)')
    db.execute("INSERT INTO app_company_card VALUES ('c','테스트기업','금융IT',2025,NULL,'20260311003697')")
    db.execute('CREATE TABLE app_trend(corp_code VARCHAR,fiscal_year INTEGER,metric_key VARCHAR,value DOUBLE,status VARCHAR,status_reason VARCHAR)')
    for key, value in values.items():
        status = (statuses or {}).get(key, 'observed' if value is not None else 'not_confirmed')
        db.execute('INSERT INTO app_trend VALUES (?,?,?,?,?,?)', ['c', 2025, key, value, status, '원문 미확인' if status == 'not_confirmed' else ''])
    db.execute('CREATE TABLE app_metrics(corp_code VARCHAR,fiscal_year INTEGER,metric_key VARCHAR,source_url VARCHAR,source_name VARCHAR,rcept_no VARCHAR,base_year INTEGER,unit VARCHAR,value DOUBLE)')
    if sources:
        for key in values:
            db.execute('INSERT INTO app_metrics VALUES (?,?,?,?,?,?,?,?,?)', ['c',2025,key,'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260311003697','DART 사업보고서(OFS)','20260311003697',2025,'원',values[key]])
    db.execute('CREATE TABLE db_version(package_version VARCHAR,recorded_at VARCHAR)')
    db.execute("INSERT INTO db_version VALUES ('fixture-v1','2026-10-29T00:00:00+09:00')")
    db.close()


def finance_fixture(root, score_rows, item_rows):
    data = root / 'db'
    data.mkdir(parents=True, exist_ok=True)
    db = duckdb.connect(str(data / FINANCE_FILE))
    db.execute('CREATE TABLE app_bank_score(corp_code VARCHAR,name VARCHAR,fiscal_year INTEGER,status VARCHAR,status_text VARCHAR,status_reason VARCHAR,score DOUBLE,area_profitability DOUBLE,area_asset_quality DOUBLE,area_capital DOUBLE,area_liquidity DOUBLE)')
    for row in score_rows:
        db.execute('INSERT INTO app_bank_score VALUES (?,?,?,?,?,?,?,?,?,?,?)', row)
    db.execute('CREATE TABLE app_bank_score_items(corp_code VARCHAR,fiscal_year INTEGER,component VARCHAR,value DOUBLE,percentile DOUBLE,missing_reason VARCHAR)')
    for row in item_rows:
        db.execute('INSERT INTO app_bank_score_items VALUES (?,?,?,?,?,?)', row)
    db.close()


def bank_row(code, year, score, areas, status='scored'):
    return (code, code, year, status, '비교 보류' if status != 'scored' else '점수 계산',
            '대출 비중 30% 미만' if status == 'withheld' else None, score, *areas)


def first_general(root):
    return load_financial_analysis(root)['general']['companies'][0]['years'][0]


@pytest.mark.parametrize('revenue',[None,0,-100])
def test_missing_zero_and_negative_revenue_do_not_produce_ratios(tmp_path,revenue):
    general_fixture(tmp_path,{'revenue':revenue,'net_income':10,'operating_cf':-5,'op_income':0})
    row=first_general(tmp_path)
    assert row['net_margin'] is row['cash_margin'] is row['gap_margin'] is None
    assert row['gap']==-15  # The amount remains meaningful without a positive revenue denominator.
    assert row['op_income']==0
    assert row['ratio_status']!='available'


def test_missing_profit_does_not_become_zero_or_hide_cash_observation(tmp_path):
    general_fixture(tmp_path,{'revenue':100,'net_income':None,'operating_cf':20,'op_income':5})
    row=first_general(tmp_path)
    assert row['net_income'] is row['net_margin'] is row['gap'] is row['gap_margin'] is None
    assert row['cash_margin']==20 and row['status']=='partial'
    assert '당기순이익' in row['status_text']


def test_zero_profit_and_negative_profit_keep_their_signs(tmp_path):
    general_fixture(tmp_path,{'revenue':100,'net_income':0,'operating_cf':-10,'op_income':-5})
    row=first_general(tmp_path)
    assert row['net_margin']==0 and row['cash_margin']==-10 and row['gap_margin']==-10


def test_not_confirmed_residual_number_and_nonfinite_are_not_observations(tmp_path):
    general_fixture(tmp_path,{'revenue':100,'net_income':12,'operating_cf':float('inf'),'op_income':float('nan')}, {'net_income':'not_confirmed'})
    row=first_general(tmp_path)
    assert row['net_income'] is row['operating_cf'] is row['op_income'] is None
    json.dumps(load_financial_analysis(tmp_path),allow_nan=False)


def test_report_link_fallback_is_identified_and_not_fabricated_metric_provenance(tmp_path):
    general_fixture(tmp_path,{'revenue':100,'net_income':10,'operating_cf':20,'op_income':5},sources=False)
    row=first_general(tmp_path)
    assert row['source_url'].endswith('20260311003697')
    assert row['source_scope']=='company_report' and row['source_report_year']==2025
    assert not row['metric_sources']['revenue']


def test_years_follow_database_and_change_contributions_sum_to_total(tmp_path):
    finance_fixture(tmp_path,[bank_row('A',2024,50,(50,50,50,50)),bank_row('A',2025,53.25,(60,45,55,65))],[])
    result=load_financial_analysis(tmp_path)['finance']
    assert result['years']==[2024,2025]
    rows=result['banks'][0]['years']
    assert rows[0]['change'] is None
    change=rows[1]['change']
    assert change['previous_year']==2024 and change['delta']==3.25
    assert sum(p['contribution'] for p in change['contributions'])==pytest.approx(change['delta'])
    assert [p['contribution'] for p in change['contributions']]==pytest.approx([1.5,-2,1.5,2.25])


@pytest.mark.parametrize('status,score',[('withheld',99),('held',99),('scored',None),('scored',float('nan'))])
def test_withheld_and_invalid_score_hide_residual_percentiles_and_areas(tmp_path,status,score):
    finance_fixture(tmp_path,[bank_row('A',2024,50,(50,50,50,50)),bank_row('A',2025,score,(99,99,99,99),status)],
                    [('A',2025,'spread',3.5,None,None),('A',2025,'roa',0.8,99,None)])
    row=load_financial_analysis(tmp_path)['finance']['banks'][0]['years'][-1]
    assert row['score'] is row['roa_percentile'] is row['change'] is None
    assert all(v is None for v in row['areas'].values())
    assert row['spread']==3.5 and row['roa']==0.8  # Withheld banks retain their public raw indicators.


def test_benchmarks_use_scored_population_and_preserve_zero_and_negative_values(tmp_path):
    finance_fixture(tmp_path,[bank_row('A',2025,0,(0,0,0,0)),bank_row('B',2025,50,(50,50,50,50)),bank_row('H',2025,99,(99,99,99,99),'withheld')],
                    [('A',2025,'spread',0,None,None),('B',2025,'spread',4,None,None),('H',2025,'spread',900,None,None),
                     ('A',2025,'credit_cost',-2,50,None),('B',2025,'credit_cost',0,50,None),('H',2025,'credit_cost',900,50,None),
                     ('A',2025,'roa',0,50,None),('B',2025,'roa',1,50,None),('H',2025,'roa',900,50,None)])
    result=load_financial_analysis(tmp_path)['finance'];bench=result['benchmarks']['2025']
    assert bench['scored_n']==2
    assert bench['spread_median']==2 and bench['spread_n']==2
    assert bench['credit_cost_median']==-1 and bench['credit_cost_n']==2
    assert bench['roa_median']==.5 and bench['roa_n']==2
    assert next(b for b in result['banks'] if b['code']=='A')['years'][0]['score']==0


@pytest.mark.parametrize('rows',[
    [bank_row('A',2023,50,(50,50,50,50)),bank_row('A',2025,60,(60,60,60,60))],
    [bank_row('A',2024,50,(50,50,50,50)),bank_row('A',2025,60,(99,99,99,99))],
    [bank_row('A',2024,50,(50,50,50,50)),bank_row('A',2025,60,(60,None,60,60))],
])
def test_nonconsecutive_or_inconsistent_or_partial_areas_do_not_create_attribution(tmp_path,rows):
    finance_fixture(tmp_path,rows,[])
    assert load_financial_analysis(tmp_path)['finance']['banks'][0]['years'][-1]['change'] is None


def test_environment_override_and_explicit_application_root(tmp_path,monkeypatch):
    general_fixture(tmp_path,{'revenue':100,'net_income':10,'operating_cf':20,'op_income':5})
    monkeypatch.setenv('COMPICK_DB_DIR',str(tmp_path/'db'))
    assert load_financial_analysis()['database_versions']['general']=='fixture-v1'
    monkeypatch.setenv('COMPICK_DB_DIR',str(tmp_path/'wrong'))
    assert load_financial_analysis(tmp_path)['general']['companies'][0]['code']=='c'
    assert load_financial_analysis()['errors']


@pytest.fixture(scope='module')
def real_analysis():
    return load_financial_analysis(APP)


def test_real_coverage_provenance_and_json_contract(real_analysis):
    a=real_analysis
    assert not a['errors'] and a['database_versions']=={'general':'2.12.2','finance':'2.12.2'}
    assert a['general']['years']==a['finance']['years']==[2023,2024,2025]
    assert len(a['general']['companies'])==34 and len(a['finance']['banks'])==79
    for company in a['general']['companies']:
        assert len(company['years'])==3
        for row in company['years']:
            assert row['source_url'].startswith('https://dart.fss.or.kr/')
            for source in row['metric_sources'].values():
                assert source['source_url'].startswith('https://dart.fss.or.kr/') and source['rcept_no']
    assert all(b['scored_n']==b['roa_n']==b['spread_n']==b['credit_cost_n']==77 for b in a['finance']['benchmarks'].values())
    json.dumps(a,ensure_ascii=False,allow_nan=False)


def test_lapichi_2025_cash_profit_gap_real_data(real_analysis):
    row=next(c for c in real_analysis['general']['companies'] if c['name']=='라피치')['years'][-1]
    assert row['year']==2025 and row['net_income']==624728415 and row['operating_cf']==-5459256951
    assert row['revenue']==16063931473 and row['gap']==-6083985366
    assert row['gap_margin']==pytest.approx(-37.87357644189323)
    assert row['net_margin']>0 and row['cash_margin']<0


def test_sbi_change_and_absolute_vs_relative_roa_real_data(real_analysis):
    bank=next(b for b in real_analysis['finance']['banks'] if b['name']=='SBI')
    before,after=bank['years'][-2:]
    assert before['year']==2024 and after['year']==2025
    assert before['roa']==.56 and after['roa']==.8
    assert before['roa_percentile']>after['roa_percentile']
    assert after['change']['delta']==pytest.approx(-2.402597402597408)
    assert sum(c['contribution'] for c in after['change']['contributions'])==pytest.approx(after['change']['delta'])
    assert after['spread']==pytest.approx(6.8254288023638265) and after['credit_cost']==pytest.approx(6.4309694072)
    assert 'risk_adj_spread' not in after


def test_read_only_load_preserves_packaged_database_bytes():
    paths=[APP/'db'/GENERAL_FILE,APP/'db'/FINANCE_FILE]
    before=[sha256(p.read_bytes()).hexdigest() for p in paths]
    load_financial_analysis(APP)
    assert before==[sha256(p.read_bytes()).hexdigest() for p in paths]


# v12 business-analysis regressions. These fixtures have matched filing scope,
# won units and exact assets=liabilities+equity unless a test deliberately changes one.
def general_history_fixture(root, history):
    general_fixture(root, history[max(history)])
    db = duckdb.connect(str(root / 'db' / GENERAL_FILE))
    db.execute('DELETE FROM app_trend')
    db.execute('DELETE FROM app_metrics')
    for year, values in history.items():
        for key, value in values.items():
            status = 'observed' if value is not None else 'not_confirmed'
            db.execute('INSERT INTO app_trend VALUES (?,?,?,?,?,?)', ['c',year,key,value,status,'원문 미확인' if value is None else ''])
            db.execute('INSERT INTO app_metrics VALUES (?,?,?,?,?,?,?,?,?)', ['c',year,key,'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20260311003697','DART 사업보고서(OFS)','20260311003697',2025,'원',value])
    db.close()


def business_values(revenue=100, op_income=10, net_income=8, operating_cf=5, assets=100, liabilities=60, equity=40):
    return {'revenue':revenue,'op_income':op_income,'net_income':net_income,'operating_cf':operating_cf,
            'total_assets':assets,'total_liabilities':liabilities,'total_equity':equity}


def last_business(root):
    return load_financial_analysis(root)['general']['companies'][0]['years'][-1]


@pytest.mark.parametrize('before,after,expected',[
    (business_values(),business_values(revenue=120,op_income=12), (2,0,2)),
    (business_values(),business_values(op_income=15), (0,5,5)),
    (business_values(),business_values(revenue=120,op_income=24), (3,11,14)),
    (business_values(op_income=-10),business_values(revenue=120,op_income=12), (0,22,22)),
    (business_values(op_income=0),business_values(revenue=120,op_income=0), (0,0,0)),
])
def test_symmetric_operating_change_examples_and_signs(tmp_path,before,after,expected):
    general_history_fixture(tmp_path,{2024:before,2025:after})
    row=last_business(tmp_path);change=row['operating_change']
    assert (change['revenue_effect'],change['margin_effect'],change['delta'])==pytest.approx(expected)
    assert change['revenue_effect']+change['margin_effect']==pytest.approx(change['delta'])
    assert change['reconciliation_error']==0
    assert change['previous_op_income']==before['op_income'] and change['current_op_income']==after['op_income']


@pytest.mark.parametrize('year',[2024,2025])
@pytest.mark.parametrize('revenue',[0,-100,None])
def test_operating_change_requires_two_positive_revenues(tmp_path,year,revenue):
    history={2024:business_values(),2025:business_values(revenue=120,op_income=12)}
    history[year]['revenue']=revenue
    general_history_fixture(tmp_path,history)
    row=last_business(tmp_path)
    assert row['operating_change'] is None and row['operating_change_status_text']
    assert row['balance_change'] is not None  # Independent valid analysis stays available.


def test_profit_gap_is_exact_difference_and_not_an_earnings_cause_label(tmp_path):
    general_history_fixture(tmp_path,{2025:business_values(op_income=10,net_income=25)})
    row=last_business(tmp_path)
    assert row['profit_gap']==15 and row['profit_gap_margin']==15
    assert '세금' in row['profit_gap_status_text'] and '원인' in row['profit_gap_status_text']
    assert row['operating_change'] is row['balance_change'] is None


@pytest.mark.parametrize('net_income,op_income',[(None,10),(25,None),(0,0),(-5,-10)])
def test_profit_gap_missing_is_not_zero_and_explicit_zero_survives(tmp_path,net_income,op_income):
    general_history_fixture(tmp_path,{2025:business_values(net_income=net_income,op_income=op_income)})
    row=last_business(tmp_path)
    if net_income is None or op_income is None:
        assert row['profit_gap'] is row['profit_gap_margin'] is None
    else:
        assert row['profit_gap']==net_income-op_income


def test_balance_bridge_preserves_negative_equity_and_negative_changes(tmp_path):
    general_history_fixture(tmp_path,{2024:business_values(assets=100,liabilities=120,equity=-20),
                                      2025:business_values(assets=90,liabilities=115,equity=-25)})
    row=last_business(tmp_path);change=row['balance_change']
    assert (change['delta_assets'],change['delta_liabilities'],change['delta_equity'])==(-10,-5,-5)
    assert change['reconciliation_error']==0
    assert '현금 조달' in row['balance_change_status_text']


@pytest.mark.parametrize('year',[2024,2025])
def test_balance_bridge_rejects_even_one_won_source_identity_mismatch(tmp_path,year):
    history={2024:business_values(),2025:business_values(assets=130,liabilities=80,equity=50)}
    history[year]['total_assets']+=1
    general_history_fixture(tmp_path,history)
    row=last_business(tmp_path)
    assert row['balance_change'] is None and str(year) in row['balance_change_status_text']
    assert row['operating_change'] is not None


def test_missing_balance_component_is_not_residual_filled(tmp_path):
    general_history_fixture(tmp_path,{2024:business_values(),2025:business_values(equity=None)})
    row=last_business(tmp_path)
    assert row['total_equity'] is None and row['balance_change'] is None
    assert '자본총계' in row['balance_change_status_text']


@pytest.mark.parametrize('field,value',[
    ('unit','천원'),('source_name','DART 사업보고서(CFS)'),('base_year',2024),
    ('rcept_no','different-filing'),('rcept_no',None),('value',999),
])
def test_changes_require_matching_units_scope_filing_and_provenance_values(tmp_path,field,value):
    general_history_fixture(tmp_path,{2024:business_values(),2025:business_values()})
    db=duckdb.connect(str(tmp_path/'db'/GENERAL_FILE))
    # field is selected only from the static parameter list above.
    db.execute("UPDATE app_metrics SET "+field+"=? WHERE fiscal_year=2024 AND metric_key IN ('revenue','total_assets')",[value])
    db.close()
    row=last_business(tmp_path)
    assert row['operating_change'] is row['balance_change'] is None
    assert row['operating_change_status_text'] and row['balance_change_status_text']


def test_nonconsecutive_general_years_do_not_create_a_one_year_change(tmp_path):
    general_history_fixture(tmp_path,{2023:business_values(),2025:business_values()})
    row=last_business(tmp_path)
    assert row['operating_change'] is row['balance_change'] is None
    assert '전년도' in row['operating_change_status_text']


def test_duplicate_conflicting_provenance_is_not_silently_last_row_wins(tmp_path):
    general_history_fixture(tmp_path,{2024:business_values(),2025:business_values()})
    db=duckdb.connect(str(tmp_path/'db'/GENERAL_FILE))
    db.execute("INSERT INTO app_metrics SELECT corp_code,fiscal_year,metric_key,source_url,source_name,'other-receipt',base_year,unit,value FROM app_metrics WHERE fiscal_year=2025 AND metric_key='revenue'")
    db.close()
    row=last_business(tmp_path)
    assert row['operating_change'] is None and row['metric_sources']['revenue']['ambiguous']


def test_real_business_coverage_scopes_and_all_exact_reconciliations(real_analysis):
    rows=[row for company in real_analysis['general']['companies'] for row in company['years']]
    assert len(rows)==102
    for row in rows:
        assert row['profit_gap'] is not None
        for key in ('total_assets','total_liabilities','total_equity'):
            assert row[key] is not None
        assert row['total_assets']==row['total_liabilities']+row['total_equity']
        assert len(row['metric_sources'])==7
        assert all(s['unit']=='원' and s['fs_div']=='OFS' and s['base_year']==2025 and s['value_matches'] for s in row['metric_sources'].values())
        if row['year']==2023:
            assert row['operating_change'] is row['balance_change'] is None
        else:
            assert row['operating_change'] is not None and row['balance_change'] is not None
            op=row['operating_change'];balance=row['balance_change']
            assert op['revenue_effect']+op['margin_effect']==pytest.approx(op['delta'],abs=.0001)
            assert balance['delta_liabilities']+balance['delta_equity']==balance['delta_assets']
            assert op['reconciliation_error']==balance['reconciliation_error']==0
    assert sum(r['operating_change'] is not None for r in rows)==68
    assert sum(r['balance_change'] is not None for r in rows)==68


def test_inzisoft_real_2025_profit_gap_and_business_bridges(real_analysis):
    row=next(c for c in real_analysis['general']['companies'] if c['name']=='인지소프트')['years'][-1]
    assert row['profit_gap']==19023279605
    assert row['profit_gap_margin']==pytest.approx(100.53377370241061)
    change=row['operating_change']
    assert change['delta']==1182718634
    assert change['revenue_effect']==pytest.approx(3046725.0948353102)
    assert change['margin_effect']==pytest.approx(1179671908.9051647)
    balance=row['balance_change']
    assert balance['delta_assets']==21131936705
    assert balance['delta_liabilities']==3948524970
    assert balance['delta_equity']==17183411735
    assert '20260814001568' in row['source_url']
