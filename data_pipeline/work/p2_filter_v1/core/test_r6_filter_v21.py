import copy,json,math,shutil
from pathlib import Path
import pytest
import r6_filter_v21 as f
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'
RECORDS=f.read(ROOT/'verification/current49_v20/filter_candidates_v18.json')

@pytest.fixture(scope='module')
def actual():return f.build(RECORDS,RAW)

def test_actual_fixed49_and539_keep_all_twelve_gaps(actual):
    assert actual['summary']['company_count']==49 and len(actual['inputs'])==539
    assert len(actual['unresolved'])==12
    assert actual['summary']['unresolved_by_field']=={'operating_interest_adjustment_2024':6,'current_assets_2024':2,'current_liab_2024':2,'revenue_2024':1,'revenue_2023':1}
    assert actual['summary']['all_seven_raw_ratios_ready_companies']==41
    assert actual['summary']['conditional_three_year_ready_companies']==40
    assert actual['summary']['semantic_integrity_issues']==[]

def test_actual343_ratios_equal_independently_preverified_data(actual):
    reference={r['corp_code']:r for r in f.read(ROOT/'r6_sources/expected_numerical_audit_baseline.json')}
    for r in actual['companies']:
        for k,v in r['ratios'].items():
            expected=reference[r['corp_code']]['ratios'][k]
            assert (v is None and expected is None) or math.isclose(v,expected,rel_tol=1e-12,abs_tol=1e-12)

def test_no_original_cell_or_missing_row_is_mutated(actual):
    before=json.dumps(RECORDS,sort_keys=True);f.build(RECORDS,RAW)
    assert json.dumps(RECORDS,sort_keys=True)==before
    assert all(x['value'] is None and x['numeric_ready'] is False for x in actual['unresolved'])

def test_signed_operating_losses_and_negative_OCF_are_preserved(actual):
    by={r['corp_code']:r for r in actual['companies']};seen=0
    for r in RECORDS:
        op=f.number(r['financial']['op_income_2024']);rev=f.number(r['financial']['revenue_2024'])
        if op is not None and op<0 and rev is not None and rev>0:
            assert by[r['corp_code']]['ratios']['p']<0;seen+=1
    assert seen>0

def test_no_operational_or_aggregate_score_and_no_invented_weights(actual):
    for r in actual['companies']:
        assert r['aggregate_weights'] is None and r['aggregate_score'] is None
        assert r['growth_relative_score'] is None and r['reference_n'] is None
        assert not r['operational_score_allowed'] and not r['historical_ksic_verified']
        assert r['growth_relative_score_weights']==[.8,.2]

@pytest.mark.parametrize('mutation,why',[
    (lambda r:r.pop(),'R6_company_population_changed'),
    (lambda r:r.append(copy.deepcopy(r[0])),'R6_company_population_changed'),
    (lambda r:r[3].update(fiscal_year=2023),'R6_company_year_or_scope_changed'),
    (lambda r:r[3].update(fs_div='CFS'),'R6_company_year_or_scope_changed'),
])
def test_actual_population_and_scope_mutations_fail(mutation,why):
    records=copy.deepcopy(RECORDS);mutation(records)
    with pytest.raises(ValueError,match=why):f.build(records,RAW)

@pytest.mark.parametrize('bad',[0,-1])
def test_nonpositive_real_denominator_is_held_not_replaced(bad):
    records=copy.deepcopy(RECORDS);records[0]['financial']['current_liab_2024']['value']=bad
    r=f.build(records,RAW)['companies'][0]
    assert r['ratios']['q'] is None and 'invalid_nonpositive_denominator' in r['ratio_holds']['q']

def test_negative_interest_magnitude_is_a_new_semantic_violation():
    records=copy.deepcopy(RECORDS);records[0]['interest_adjustment']['operating_interest_adjustment_2024']['value']=-1
    result=f.build(records,RAW)
    assert any(v['code']=='R6_interest_magnitude_wrong_sign' for v in result['summary']['semantic_integrity_issues'])
    assert result['companies'][0]['ratios']['c'] is None

def test_nonready_number_is_not_accepted_as_source_value():
    records=copy.deepcopy(RECORDS);records[0]['financial']['revenue_2024'].update(value=0,status='unmapped')
    result=f.build(records,RAW)
    assert any(v['code']=='R6_nonready_number_present' for v in result['summary']['semantic_integrity_issues'])
    assert result['companies'][0]['ratios']['g'] is None

@pytest.mark.parametrize('where,value,reason',[
    ('growth_relative_score_weights',[.5,.5],'R6_confirmed_growth_weights_changed'),
    ('aggregate_weights',[.25,.25,.25,.25],'R6_unconfirmed_weights_invented'),
    ('relative_score_definition','endpoint_percentile','R6_relative_score_contract_changed'),
    ('three_year_cash_classification_policy','waived','R6_unconfirmed_three_year_policy_changed'),
])
def test_declared_policy_cannot_be_changed_silently(tmp_path,where,value,reason):
    (tmp_path/'r6_sources').mkdir();shutil.copy2(ROOT/'r6_sources/authoritative_R6_20261026.md',tmp_path/'r6_sources/authoritative_R6_20261026.md');shutil.copy2(ROOT/'expected_universe_v18.json',tmp_path/'expected_universe_v18.json')
    c=f.read(ROOT/'r6_contract_v21.json');c[where]=value;f.write(tmp_path/'r6_contract_v21.json',c)
    with pytest.raises(ValueError,match=reason):f.validate_contract(tmp_path)

@pytest.mark.parametrize('property,value,reason',[
    ('period',2025,'R6_input_period_metadata_changed'),
    ('unit','USD','R6_input_unit_or_requiredness_changed'),
    ('required_for_current_t_raw_formulas',False,'R6_input_unit_or_requiredness_changed'),
    ('metrics',['q'],'R6_metric_input_dependency_changed'),
])
def test_input_metadata_is_part_of_contract(tmp_path,property,value,reason):
    (tmp_path/'r6_sources').mkdir();shutil.copy2(ROOT/'r6_sources/authoritative_R6_20261026.md',tmp_path/'r6_sources/authoritative_R6_20261026.md');shutil.copy2(ROOT/'expected_universe_v18.json',tmp_path/'expected_universe_v18.json')
    c=f.read(ROOT/'r6_contract_v21.json');c['inputs'][0][property]=value;f.write(tmp_path/'r6_contract_v21.json',c)
    with pytest.raises(ValueError,match=reason):f.validate_contract(tmp_path)
