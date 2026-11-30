"""[폐기한 1차 분석] 질문 8: 저축은행 사업 구성 유형 (PCA + k-means, numpy만 사용).

DB는 읽기 전용. 판정 기준은 결과를 보기 전에 아래 RULE에 고정했다.
실행: python -X utf8 q8_bank_business_model.py [--root COMPICK_폴더]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/ 의 공통 파일을 쓴다
from analysis_common import (K_RANGE, RULE, SEED, YEARS, ari, bootstrap_jaccard, kmeans, null_silhouette, perm_kw, robust,  # noqa: E402
                             silhouette, spearman)
from q8_data import bank_years  # noqa: E402

HERE = Path(__file__).resolve().parents[2]
FEATURES = {
    'loan_share': '대출금/자산총계',
    'securities_share': '유가증권/자산총계',
    'overdraft_share': '종합통장대출/대출금',
    'other_loan_share': '기타대출채권/대출금',
    'loan_yield': '대출금이자(누계)/평균 대출금',
    'exp_ratio': '총자산경비율(공시값)',
    'fee_to_assets': '수수료수익(누계)/평균 자산',
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=str(HERE.parent / 'COMPICK_run_package_20261102' / 'COMPICK'))
    root = Path(ap.parse_args().root)
    paths = [root / 'db/compick_fsb_fisis_v1.duckdb', root / 'db/compick_finance_fsb_3y.duckdb']
    before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    rng = np.random.default_rng(SEED)
    yearly = bank_years(root)
    keys = list(FEATURES)
    assert not yearly.duplicated(['corp_code', 'year']).any()
    counts = yearly.groupby('year').corp_code.nunique().to_dict()
    missing = yearly[keys].isna().sum().to_dict()
    extra = ['cash_share', 'general_loan_share', 'sb_total_assets', 'sb_staff_total', 'sb_substandard_ratio', 'sb_bis_ratio', 'sb_roa', 'delinq']
    banks = yearly.groupby(['corp_code', 'name'])[keys + extra].mean().reset_index()
    complete = banks[keys].notna().all(axis=1)
    excluded = banks.loc[~complete, 'name'].tolist()
    banks = banks[complete].reset_index(drop=True)
    Z, med, iqr = robust(banks[keys])
    X = Z.to_numpy()

    # PCA: 유형 해석용 요약
    U, S, Vt = np.linalg.svd(X - X.mean(0), full_matrices=False)
    var = (S ** 2 / (S ** 2).sum()).tolist()
    loadings = {f'PC{i + 1}': dict(zip(keys, Vt[i].round(3).tolist())) for i in range(3)}
    corr = banks[keys].rank().corr().round(2).to_dict()

    evaluation, fits = [], {}
    for k in K_RANGE:
        lab, C = kmeans(X, k, rng, RULE['starts'])
        sil = silhouette(X, lab)[0]
        null95 = null_silhouette(X, k, rng)
        jac = bootstrap_jaccard(X, lab, k, rng)
        sizes = np.bincount(lab, minlength=k)
        ok = bool(sizes.min() >= RULE['min_cluster'] and sil > null95 and jac.min() >= RULE['min_jaccard'])
        evaluation.append({'k': k, 'silhouette': float(sil), 'null95': null95, 'sizes': sizes.tolist(),
                           'jaccard': jac.round(3).tolist(), 'jaccard_min': float(jac.min()), 'passes_all': ok})
        fits[k] = (lab, C)
        print(evaluation[-1], flush=True)
    passing = [e for e in evaluation if e['passes_all']]
    chosen = max(passing, key=lambda e: e['silhouette'])['k'] if passing else None
    report_k = chosen or max(evaluation, key=lambda e: e['silhouette'] - e['null95'])['k']
    lab, C = fits[report_k]
    sil_each = silhouette(X, lab)[1]

    banks['cluster'] = lab
    banks['silhouette'] = sil_each
    banks['boundary'] = sil_each < .1
    banks['log_assets'] = np.log(banks.sb_total_assets)

    profile = []
    for j in range(report_k):
        z = banks[banks.cluster == j]
        profile.append({'cluster': j, 'n': len(z), 'banks': z.sort_values('sb_total_assets', ascending=False).name.tolist(),
                        'medians': z[keys + extra].median().round(3).to_dict(), 'center_z': dict(zip(keys, C[j].round(2).tolist()))})

    # 군집에 쓰지 않은 값과의 관계만 검정한다(쓴 변수를 다시 검정하면 순환 논리)
    outside = {m: perm_kw(banks[m], lab, rng) for m in ['log_assets', 'sb_staff_total', 'sb_substandard_ratio', 'delinq', 'sb_bis_ratio', 'sb_roa']}
    size_rho = {m: dict(zip(('rho', 'n'), spearman(banks[m], banks.log_assets))) for m in keys}

    # 민감도: 기본 군집과의 ARI
    sens = {}
    z_raw = robust(banks[keys], clip=None)[0].to_numpy()
    sens['no_clip'] = ari(lab, kmeans(z_raw, report_k, rng, RULE['starts'])[0])
    k2 = int(np.searchsorted(np.cumsum(var), .8) + 1)
    sens['pca_80pct'] = {'components': k2, 'ari': ari(lab, kmeans(U[:, :k2] * S[:k2], report_k, rng, RULE['starts'])[0])}
    for drop in keys:
        rest = [x for x in keys if x != drop]
        sens['drop_' + drop] = ari(lab, kmeans(Z[rest].to_numpy(), report_k, rng, RULE['starts'])[0])
    with_size = np.column_stack([X, robust(banks[['log_assets']])[0].to_numpy()])
    sens['add_log_assets'] = ari(lab, kmeans(with_size, report_k, rng, RULE['starts'])[0])
    big = banks.sb_total_assets >= banks.sb_total_assets.quantile(.1)
    sens['drop_smallest_10pct'] = ari(lab[big], kmeans(X[big], report_k, rng, RULE['starts'])[0])

    # 연도 안정성: 같은 기준·중심으로 연도별 배정 후 3년 모두 같은 묶음인 은행 비율
    assign = {}
    for y in YEARS:
        cur = yearly[yearly.year == y].set_index('corp_code').reindex(banks.corp_code)[keys]
        zy = robust(cur, med, iqr)[0].to_numpy()
        valid = ~np.isnan(zy).any(1)
        a = np.full(len(zy), -1)
        a[valid] = ((zy[valid][:, None] - C[None]) ** 2).sum(2).argmin(1)
        assign[y] = a
    same = np.array([assign[2023][i] == assign[2024][i] == assign[2025][i] != -1 for i in range(len(banks))])
    banks['same_all_years'] = same
    banks['changed_years'] = [' / '.join(str(assign[y][i]) for y in YEARS) for i in range(len(banks))]

    after = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    assert before == after
    result = {'db_version_folder': root.name and str(root.parent.name), 'db_sha256': dict(zip([p.name for p in paths], before)), 'db_unchanged': True,
              'rule': RULE, 'seed': SEED, 'features': FEATURES, 'n_banks': len(banks), 'bank_counts_by_year': counts,
              'missing_bank_years': missing, 'excluded_banks': excluded, 'pca_variance': var, 'pca_loadings': loadings,
              'feature_rank_corr': corr, 'evaluation': evaluation, 'chosen_k': chosen, 'report_k': report_k,
              'silhouette_boundary_banks': banks.loc[banks.boundary, 'name'].tolist(), 'profile': profile,
              'outside_variables': outside, 'feature_size_spearman': size_rho, 'sensitivity_ari': sens,
              'all_three_years_same_cluster': {'count': int(same.sum()), 'n': len(banks)},
              'feature_summary': banks[keys + extra].describe().round(3).to_dict()}
    out = HERE / 'outputs' / 'archive'
    (out / 'q8_bank_business_model.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, default=lambda x: x.item() if hasattr(x, 'item') else str(x)), encoding='utf-8')
    banks.sort_values(['cluster', 'sb_total_assets'], ascending=[True, False]).to_csv(out / 'q8_banks.csv', index=False, encoding='utf-8-sig')
    print(json.dumps({k: v for k, v in result.items() if k not in ('feature_rank_corr', 'feature_summary', 'db_sha256', 'features', 'rule')}, ensure_ascii=False, indent=1, default=lambda x: x.item() if hasattr(x, 'item') else str(x)))


if __name__ == '__main__':
    main()
