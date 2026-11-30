"""E70 회사 점수 (e70_v1). 기준: COMPICK_점수산식_통합_최종본 PART 4, 03_e70_score.py --selftest 예제."""
import math

import pytest

import e70_v1 as e70

# 해설서 7절 케이비아이동국실업 FY2024 (t는 소수 다섯째, G·R·E는 둘째 자리 반올림)
EX_T = {'g': -0.17269, 'a': 0.45810, 'p': 0.09368, 'r': 0.32184, 'e': -0.14819, 'q': -0.14681, 'c': 0.44877}
EX_G = {'g': 40.39, 'a': 60.12, 'p': 44.16, 'r': 56.85, 'e': 25.83, 'q': 24.15, 'c': 47.18}
EX_R = {'g': 36.83, 'a': 57.01, 'p': 43.46, 'r': 55.61, 'e': 31.18, 'q': 27.40, 'c': 48.81}
EX_E = {'g': 42.38, 'a': 70.09, 'p': 53.90, 'r': 63.99, 'e': 43.20, 'q': 43.22, 'c': 68.92}


def test_document_example_metric_scores_and_total():
    total = 0.0
    for m in e70.METRICS:
        E = e70.combine(EX_T[m], EX_G[m], EX_R[m])
        assert abs(E - EX_E[m]) < 0.006, m
        total += e70.WEIGHTS[m] * E
    assert abs(total - 55.59) < 0.01


def test_document_example_anchor_distance():
    assert abs(e70.anchor_t('p', 0.01092287, 0.10567557) - 0.09368) < 1e-5
    assert e70.anchor_t('e', 0.5, None) == 0 and e70.anchor_t('q', 1.0, None) == 0


@pytest.mark.parametrize('t', [-0.9, -1e-9, 1e-9, 0.9])
@pytest.mark.parametrize('pos', [0, 50, 100])
def test_sign_is_kept(t, pos):
    E = e70.combine(t, pos, pos)
    assert (E - 50) * t > 0          # 적자·현금유출 지표는 반드시 50점 미만


def test_weights_and_areas():
    assert abs(sum(e70.WEIGHTS.values()) - 1) < 1e-12
    assert {k: round(sum(e70.WEIGHTS[m] for m in ms) * 100) for k, ms in e70.AREAS.items()} == {'growth': 15, 'profit': 31, 'balance': 31, 'cash': 23}


def test_robust_scale_and_bandwidth():
    ref = [0.0, 0.1, 0.2, 0.3, 0.4]
    s = e70.robust_scale(ref)
    assert abs(s - 0.2 / 1.349) < 1e-12
    cal = e70.calibrate({'x%d' % i: {m: v for m in e70.METRICS} for i, v in enumerate([0.1, 0.2, 0.3, 0.4, 0.5])})
    assert cal['n'] == 5 and abs(cal['h']['g'] - cal['s']['g'] * 5 ** -0.2) < 1e-12


def company(e=0.6, q=1.5, **over):
    base = {'g': 0.05, 'a': 0.04, 'p': 0.06, 'r': 0.05, 'e': e, 'q': q, 'c': 0.07}
    return {**base, **over}


def peers():
    vals = [-0.1, -0.02, 0.0, 0.03, 0.05, 0.08, 0.12, 0.2]
    return {f'P{i}': company(g=v, a=v / 2, p=v, r=v / 2, e=0.3 + i * 0.07, q=0.8 + i * 0.3, c=v) for i, v in enumerate(vals)}


def test_withhold_rules_do_not_reweight():
    ref = peers()
    cases = {'M': company(c=None), 'E0': company(e=0.0), 'E1': company(e=1.2), 'Q': company(q=-0.1), 'G': company(g=-1.5), 'A': company(a=-1.0)}
    out = e70.score_all({**ref, **cases}, industry={k: '58' for k in {**ref, **cases}})
    for k in cases:
        assert out[k]['score'] is None and out[k]['status'] == 'withheld' and out[k]['reason'], k
    assert all(out[k]['status'] == 'scored' for k in ref)


def test_loss_company_metric_below_50_but_total_can_exceed_50():
    ref = peers()
    ref['L'] = company(p=-0.01, r=0.15, e=0.9, q=4.0, g=0.3, a=0.2, c=0.25)
    out = e70.score_all(ref, industry={k: '58' for k in ref})
    assert out['L']['metric']['p']['E'] < 50 and out['L']['score'] > 50


def test_industry_shrinkage_falls_back():
    ref = peers()
    ind = {k: '58' for k in ref}
    ind['P0'] = '75'                                    # 혼자인 중분류, 같은 대분류도 없음 → R = G
    out = e70.score_all(ref, industry=ind)
    m = out['P0']['metric']['g']
    assert out['P0']['industry_group'] == 'none' and m['R'] == m['G']
    m1 = out['P1']['metric']['g']
    lam = 7 / (7 + 15)
    assert abs(m1['R'] - (lam * m1['L'] + (1 - lam) * m1['G'])) < 1e-9


def test_ksic_section():
    assert e70.ksic_section('58221') == 'J' and e70.ksic_section('661') == 'K' and e70.ksic_section('75993') == 'N'
    assert e70.ksic_section(None) is None and e70.ksic_section('') is None


def test_missing_industry_withholds():
    ref = peers()
    out = e70.score_all(ref, industry={**{k: '58' for k in ref}, 'P3': None})
    assert out['P3']['status'] == 'withheld' and '업종' in out['P3']['reason']
