"""질문 7: COMPICK 수록 34곳 안에서 재무 구조로 묶음이 나뉘는가 (PCA + k-means).

범위: DART 전체 조회가 아니라 팀이 고른 34곳(전부 상장사)이다. 핀테크 업계 전체의 유형으로 일반화하지 않는다.

실행 전에 고정한 규칙
- 변수: analysis.md 4.2의 6개(매출액증가율, 영업이익률, ROA, 자기자본비율, 유동비율, 현금창출력). 2025년 DB 값.
- 결측은 채우지 않는다(현금창출력이 없는 이니텍은 주 분석 제외). 머니무브는 값이 있으므로 빼지 않고 민감도만 본다.
- 스케일링·PCA 80%·통과 기준·시드 3개는 질문 8 최종 분석과 같다.
실행: python -X utf8 q7_financial_types.py [--root COMPICK_폴더]
"""
import argparse
import hashlib
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

import analysis_common as q
from analysis_common import Q11_BY_NAME, SEEDS, components, evaluate

HERE = Path(__file__).resolve().parents[1]
KEYS = {'revenue_growth': '매출액증가율', 'op_margin': '영업이익률', 'roa': 'ROA', 'equity_ratio': '자기자본비율',
        'current_ratio': '유동비율', 'cash_generation': '현금창출력'}


def load(root):
    with duckdb.connect(str(root / 'db/compick_general_p2_fy2025.duckdb'), read_only=True) as c:
        w = c.execute("""select corp_code, name, metric_key, value, status from app_metrics where fiscal_year=2025
            and metric_key in ('revenue_growth','asset_growth','op_margin','roa','equity_ratio','current_ratio','cash_generation','total_assets','revenue')""").fetchdf()
        card = c.execute("""select corp_code, market, industry_name, staff_total, list_contains(flags,'settlement_caution') settlement,
            list_contains(flags,'capital_impairment') capital_impairment, company_status from app_company_card""").fetchdf()
    wide = w.pivot(index=['corp_code', 'name'], columns='metric_key', values='value').reset_index()
    cash_status = w[w.metric_key == 'cash_generation'].set_index('corp_code').status
    d = wide.merge(card, on='corp_code')
    d['cash_status'] = d.corp_code.map(cash_status)
    d['q11_type'] = d.name.map(Q11_BY_NAME)
    d['log_assets'] = np.log(d.total_assets)
    assert len(d) == 34 and not d.corp_code.duplicated().any() and d.q11_type.notna().all()
    return d


def check_identities(root, d):
    """DB 비율을 3개년 원값으로 다시 계산해 대조한다. 유동비율·현금창출력은 재료가 DB에 없어 대조하지 못한다."""
    with duckdb.connect(str(root / 'db/compick_general_p2_fy2025.duckdb'), read_only=True) as c:
        t = c.execute("select corp_code, fiscal_year, metric_key, value from app_trend where metric_key in ('revenue','op_income','net_income','total_assets','total_equity')").fetchdf()
    w = t.pivot_table(index='corp_code', columns=['metric_key', 'fiscal_year'], values='value')
    x = d.set_index('corp_code')
    return {'equity_ratio': float((x.equity_ratio - w['total_equity'][2025] / w['total_assets'][2025]).abs().max()),
            'op_margin': float((x.op_margin - w['op_income'][2025] / w['revenue'][2025]).abs().max()),
            'revenue_growth': float((x.revenue_growth - (w['revenue'][2025] / w['revenue'][2024] - 1)).abs().max()),
            'asset_growth': float((x.asset_growth - (w['total_assets'][2025] / w['total_assets'][2024] - 1)).abs().max()),
            'roa_on_average_assets': float((x.roa - w['net_income'][2025] / ((w['total_assets'][2025] + w['total_assets'][2024]) / 2)).abs().max()),
            'roa_on_year_end_assets': float((x.roa - w['net_income'][2025] / w['total_assets'][2025]).abs().max())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=str(HERE.parent / 'COMPICK_run_package_20261102' / 'COMPICK'))
    root = Path(ap.parse_args().root)
    path = root / 'db/compick_general_p2_fy2025.duckdb'
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    all34 = load(root)
    keys = list(KEYS)
    d = all34[all34[keys].notna().all(axis=1)].reset_index(drop=True)
    excluded = all34.loc[all34[keys].isna().any(axis=1), 'name'].tolist()
    print('주 분석', len(d), '제외', excluded, flush=True)

    frame = d[keys]
    P, info = components(frame, False)
    print('분산', info['var'], '사용 성분', info['used'], flush=True)
    loadings = {f'PC{i + 1}': dict(zip(keys, info['Vt'][i].round(2).tolist())) for i in range(min(4, len(keys)))}
    print(loadings, flush=True)
    rows, fits = evaluate(P)
    passing = [r for r in rows if r['passes_all_seeds']]
    chosen = max(passing, key=lambda r: r['seeds'][0]['silhouette'])['k'] if passing else None
    margin = max(rows, key=lambda r: r['seeds'][0]['silhouette'] - r['seeds'][0]['null95'])['k']
    print('통과', [r['k'] for r in passing], '선택', chosen, '여유 최대', margin, flush=True)

    # PCA 없이 표준화 값 그대로도 같은 기준으로 본다(질문 8에서 PCA 공간만 본 한계 보완)
    Xz = q.robust(frame)[0].to_numpy()
    rows_nopca, _ = evaluate(Xz)

    # 통과 k, 여유 최대 k, 그리고 PCA 없이 실루엣을 넘은 k=2의 구성을 함께 기록한다
    report_ks = sorted({r['k'] for r in passing} | {margin, 2})
    m_no = (d.name != '머니무브').to_numpy()
    info_no = components(frame[m_no], False)[1]
    pca_without_moneymove = {'variance': info_no['var'], 'PC1': dict(zip(keys, info_no['Vt'][0].round(2).tolist()))}
    print('머니무브 제외 PCA', pca_without_moneymove, flush=True)
    identity = check_identities(root, all34)
    print('산식 대조(최대 절대오차)', identity, flush=True)
    results = {}
    for k in report_ks:
        lab, C, jac = fits[k]
        d[f'k{k}'] = lab
        rng0 = lambda: np.random.default_rng(SEEDS[0])
        cluster = lambda M: q.kmeans(M, k, rng0(), 100)[0]
        sens = {}
        for key in keys:
            sens['drop_' + key] = round(q.ari(lab, cluster(components(frame[[x for x in keys if x != key]], False)[0])), 3)
        for nm, ban in {'drop_moneymove': ['머니무브'], 'drop_moneymove_infobine': ['머니무브', '인포바인']}.items():
            m = (~d.name.isin(ban)).to_numpy()
            sens[nm] = round(q.ari(lab[m], cluster(components(frame[m], False)[0])), 3)
        alt = frame.copy()
        alt['revenue_growth'] = d.asset_growth
        sens['asset_growth_instead'] = round(q.ari(lab, cluster(components(alt, False)[0])), 3)
        alt = frame.copy()
        alt['current_ratio'] = np.log(d.current_ratio)
        sens['log_current_ratio'] = round(q.ari(lab, cluster(components(alt, False)[0])), 3)
        sens['no_pca'] = round(q.ari(lab, cluster(Xz)), 3)
        Znc = q.robust(frame, clip=None)[0].to_numpy()
        sens['no_clip'] = round(q.ari(lab, cluster(Znc)), 3)
        # 이니텍 포함: 현금창출력을 뺀 5개 변수, 34곳. 비교는 공통 33곳.
        nocash = [x for x in keys if x != 'cash_generation']
        lab34 = cluster(components(all34[nocash], False)[0])
        sens['with_innitech_no_cash'] = round(q.ari(lab, lab34[all34[keys].notna().all(axis=1).to_numpy()]), 3)

        rng = np.random.default_rng(SEEDS[0])
        each = q.silhouette(P, lab)[1]
        d[f'k{k}_silhouette'] = each.round(3)
        outside = {m: q.perm_kw(d[m], lab, rng, 5000) for m in ['log_assets', 'staff_total', 'asset_growth']}
        profile = []
        for j in range(k):
            z = d[lab == j]
            profile.append({'cluster': j, 'n': len(z), 'jaccard': round(float(jac[j]), 3), 'banks': z.sort_values('total_assets', ascending=False).name.tolist(),
                            'medians': z[keys + ['asset_growth', 'total_assets', 'staff_total']].median().round(3).to_dict(),
                            'settlement': int(z.settlement.sum()), 'low_silhouette': z[each[lab == j] < .1].name.tolist(),
                            'industries': z.industry_name.value_counts().to_dict(), 'q11': z.q11_type.value_counts().to_dict()})
        vs = {'industry_ari': round(q.ari(lab, d.industry_name.to_numpy()), 3), 'q11_ari': round(q.ari(lab, d.q11_type.to_numpy()), 3),
              'settlement_ari': round(q.ari(lab, d.settlement.astype(int).to_numpy()), 3)}
        results[f'k{k}'] = {'k': k, 'passes': k in [r['k'] for r in passing], 'profile': profile, 'sensitivity_ari': sens, 'outside': outside, 'versus': vs}
        print(f'\n=== k={k}', vs, '\n민감도', sens, '\n군집 밖', {a: (round(b['p'], 4), round(b['epsilon2'], 3)) for a, b in outside.items()}, flush=True)
        for p in profile:
            print(p, flush=True)

    # 업종·사업 유형이 재무 지표를 얼마나 가르는가 (사후 기술, 집단이 작아 탐색)
    rng = np.random.default_rng(SEEDS[0])
    groupings = {'industry': d.industry_name.astype('category').cat.codes.to_numpy(), 'q11': d.q11_type.astype('category').cat.codes.to_numpy(),
                 'settlement': d.settlement.astype(int).to_numpy()}
    by_group = {g: {m: {kk: round(vv, 4) for kk, vv in q.perm_kw(d[m], lab_g, rng, 5000).items()} for m in keys} for g, lab_g in groupings.items()}
    print('\n집단별 차이(p, ε²)', {g: {m: (v['p'], v['epsilon2']) for m, v in x.items()} for g, x in by_group.items()}, flush=True)
    size_rho = {m: dict(zip(('rho', 'n'), q.spearman(d[m], d.log_assets))) for m in keys}
    rank_corr = d[keys].rank().corr().round(2).to_dict()
    print('규모 ρ', {m: round(v['rho'], 2) for m, v in size_rho.items()}, flush=True)
    print('변수 순위상관', rank_corr, flush=True)

    assert before == hashlib.sha256(path.read_bytes()).hexdigest()
    conv = lambda x: x.item() if hasattr(x, 'item') else str(x)
    payload = {'scope': '팀이 선정한 상장 34곳. DART 전체 조회가 아니며 업계 전체로 일반화하지 않음', 'db_unchanged': True, 'db_sha256': before, 'rule': q.RULE, 'seeds': SEEDS,
               'features': KEYS, 'n_total': 34, 'n_primary': len(d), 'excluded_missing': excluded, 'market_counts': all34.market.value_counts().to_dict(),
               'cash_policy_applied': d[d.cash_status == 'policy_applied'].name.tolist(), 'pca': {'variance': info['var'], 'used': info['used'], 'loadings': loadings}, 'pca_without_moneymove': pca_without_moneymove, 'identity_max_abs_error': identity,
               'evaluation': rows, 'evaluation_no_pca': rows_nopca, 'chosen_k': chosen, 'margin_k': margin, 'results': results, 'by_group': by_group, 'size_spearman': size_rho, 'rank_corr': rank_corr}
    out = HERE / 'outputs'
    (out / 'q7_financial_types.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=conv), encoding='utf-8')
    d.sort_values('name').to_csv(out / 'q7_companies.csv', index=False, encoding='utf-8-sig')


if __name__ == '__main__':
    main()
