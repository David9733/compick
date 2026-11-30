import math
import p2_scores_v1 as s

def test_midrank_excludes_missing_from_n():
    r=s.midrank({'a':1,'b':2,'c':None,'d':3})
    assert r['c'] is None and r['a']==100*(0+0.5)/3 and r['d']==100*(2+0.5)/3

def test_missing_does_not_change_other_scores():
    base=s.midrank({'a':1,'b':2,'d':3});with_missing=s.midrank({'a':1,'b':2,'c':None,'d':3})
    assert all(base[k]==with_missing[k] for k in base)

def test_ties_and_nan_never_zero():
    r=s.midrank({'a':5,'b':5,'c':float('nan')})
    assert r['a']==r['b']==50 and r['c'] is None

def full(**over):
    base={'g':0.05,'a':0.04,'p':0.06,'r':0.05,'e':0.6,'q':1.5,'c':0.07}
    return {**base,**over}

def ratios3():
    return {'x':full(g=-0.1,p=0.02,c=0.03),'y':full(g=0.05),'z':full(g=0.2,p=0.1,c=0.12)}

def test_axis_and_company_withheld_when_metric_missing():
    # E70 (2026-10-29): 7개 중 하나라도 없으면 보류, 재가중 없음
    r=ratios3();r['w']=full(c=None)
    out,cal=s.company_scores(r,{k:'58221' for k in r})
    assert out['w']['score'] is None and out['w']['status']=='withheld' and out['w']['axis']['cash'] is None and out['w']['reason']
    assert out['x']['score'] is not None and all(math.isfinite(v) for v in out['x']['axis'].values())
    assert cal['n']==3   # 보류된 회사는 참조집단에서 빠진다

def test_growth_axis_is_points_weighted_mean_of_metric_scores():
    out,_=s.company_scores(ratios3(),{k:'58221' for k in ratios3()})
    m=out['y']['metric']
    assert abs(out['y']['axis']['growth']-(9*m['g']+6*m['a'])/15)<1e-9

def test_employment_combines_tenure_and_loss():
    t=s.midrank({'x':10,'y':5});l=s.midrank({'x':0.1,'y':0.3})
    assert t['x']==75 and l['x']==25 and 0.5*t['x']+0.5*(100-l['x'])==75

def test_company_score_uses_final_points():
    out,_=s.company_scores(ratios3(),{k:'58221' for k in ratios3()})
    a=out['z']['axis']
    assert abs(out['z']['score']-(15*a['growth']+31*a['profit']+31*a['balance']+23*a['cash'])/100)<1e-9
    assert s.AXIS_POINTS=={'growth':15,'profit':31,'balance':31,'cash':23}


def _emp(tmp_path, rows, cc='X', year=2025):
    import json as _j
    d = tmp_path / 'emp'
    d.mkdir(exist_ok=True)
    (d / f'{cc}_{year}.json').write_text(_j.dumps({'list': rows}, ensure_ascii=False))
    return tmp_path


def test_derived_tenure_is_headcount_weighted_only_when_rows_cover_the_company(tmp_path):
    import p2_scores_v1 as sc
    row = lambda sex, n, t: {'sexdstn': sex, 'sm': str(n), 'avrg_cnwk_sdytrn': t, 'stlm_dt': '2025-12-31'}
    raw = _emp(tmp_path, [row('남', 95, '7년11월'), row('여', 47, '5년01월')])
    assert abs(sc.derived_tenure(raw, 'X', 2025, 142) - (95 * (7 + 11 / 12) + 47 * (5 + 1 / 12)) / 142) < 1e-9
    assert sc.derived_tenure(raw, 'X', 2025, 150) is None          # rows do not add up to the company total
    raw = _emp(tmp_path, [row('남', 10, '3'), row('계', 20, '3')])
    assert sc.derived_tenure(raw, 'X', 2025, 20) is None           # not a pure 남/여 split
    raw = _emp(tmp_path, [row('남', 10, '-'), row('여', 10, '2')])
    assert sc.derived_tenure(raw, 'X', 2025, 20) is None           # a blank tenure is never treated as 0


def test_employment_20_40_40_and_partial_reweights():
    full_parts = {'regular_ratio': 50, 'tenure': 100, 'loss_rate_inverse': 0}
    assert s.employment_score(full_parts) == (0.2 * 50 + 0.4 * 100 + 0.4 * 0, 'scored')
    score, status = s.employment_score({'regular_ratio': 50, 'tenure': 100, 'loss_rate_inverse': None})
    assert status == 'scored_partial' and abs(score - (0.2 * 50 + 0.4 * 100) / 0.6) < 1e-9
    assert s.employment_score({'regular_ratio': None, 'tenure': None, 'loss_rate_inverse': None}) == (None, 'withheld')
    assert abs(sum(s.EMPLOYMENT_WEIGHTS.values()) - 1) < 1e-12


def test_regular_ratio_never_invents_a_value():
    assert s.regular_ratio(100, 90, 10) == 0.9
    assert s.regular_ratio(100, 90, None) == 0.9      # contract unknown -> regular / staff
    assert s.regular_ratio(0, 0, 0) is None and s.regular_ratio(None, 90, 10) is None
    assert s.regular_ratio(100, None, None) is None


def test_nps_guard_band_and_small_sample():
    assert s.nps_guard(100, 100) is None and s.nps_guard(None, 100) is None
    assert s.nps_guard(40, 45) == 'nps_small_sample'
    assert s.nps_guard(69, 100) == 'nps_workplace_mismatch' and s.nps_guard(121, 100) == 'nps_workplace_mismatch'
    assert s.nps_guard(80, 100) is None and s.nps_guard(120, 100) is None
    assert set(s.NPS_GUARD_TEXTS) == {'nps_small_sample', 'nps_workplace_mismatch'}
