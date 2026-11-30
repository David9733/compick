"""[폐기한 2차 분석] 질문 8 재분석: 규모를 뺀 비율 설계에서 기준을 통과한 k=2, k=4의 내용·연도 안정성·민감도.

실행: python -X utf8 q8_md_types.py [--root COMPICK_폴더]
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

import q8_bank_business_model as q
from q8_data import load
from q8_md_design import HERE, NO_SIZE, features

SHOW = ['sb_total_assets', 'sb_branches', 'sb_staff_total', 'sb_customers', 'cust_per_branch', 'cust_per_staff', 'staff_per_branch', 'assets_per_staff',
        'sb_loan_deposit_ratio', 'loan_yield', 'overdraft_share', 'general_loan_share', 'other_loan_share', 'small_loan_share',
        'loan_share', 'securities_share', 'exp_ratio', 'sb_substandard_ratio', 'delinq', 'sb_bis_ratio', 'sb_roa']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=str(HERE.parent / 'COMPICK_run_package_20261102' / 'COMPICK'))
    root = Path(ap.parse_args().root)
    paths = [root / 'db/compick_fsb_fisis_v1.duckdb', root / 'db/compick_finance_fsb_3y.duckdb']
    before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    rng = np.random.default_rng(q.SEED)
    yearly = load(root)
    cols = list(dict.fromkeys(SHOW + ['sb_deposits_total', 'sb_loans_total', 'fee_to_assets']))
    banks = features(yearly.groupby(['corp_code', 'name'])[cols].mean().reset_index())
    keys = list(NO_SIZE)
    Z, med, iqr = q.robust(banks[keys])
    X = Z.to_numpy()
    y2 = features(yearly)
    out = {}
    for k in (2, 4):
        lab, C = q.kmeans(X, k, rng, 200)
        sil, each = q.silhouette(X, lab)
        jac = q.bootstrap_jaccard(X, lab, k, rng)
        null95 = q.null_silhouette(X, k, rng)
        sizes = np.bincount(lab, minlength=k)
        assign = {}
        for year in q.YEARS:
            cur = y2[y2.year == year].set_index('corp_code').reindex(banks.corp_code)[keys]
            assign[year] = ((q.robust(cur, med, iqr)[0].to_numpy()[:, None] - C[None]) ** 2).sum(2).argmin(1)
        same = np.array([assign[2023][i] == assign[2024][i] == assign[2025][i] for i in range(len(banks))])
        same2 = np.array([assign[2023][i] == lab[i] and assign[2025][i] == lab[i] for i in range(len(banks))])
        # 연도별로 따로 군집해 평균 결과와 비교
        by_year = {}
        for year in q.YEARS:
            cur = y2[y2.year == year].set_index('corp_code').reindex(banks.corp_code)[keys]
            by_year[year] = round(q.ari(lab, q.kmeans(q.robust(cur)[0].to_numpy(), k, rng, q.RULE['starts'])[0]), 3)
        sens = {'no_clip': round(q.ari(lab, q.kmeans(q.robust(banks[keys], clip=None)[0].to_numpy(), k, rng, q.RULE['starts'])[0]), 3)}
        for key in keys:
            sens['drop_' + key] = round(q.ari(lab, q.kmeans(Z[[x for x in keys if x != key]].to_numpy(), k, rng, q.RULE['starts'])[0]), 3)
        for label, names in {'drop_samho': ['삼호'], 'drop_daea_daewon': ['대아', '대원']}.items():
            m = (~banks.name.isin(names)).to_numpy()
            sens[label] = round(q.ari(lab[m], q.kmeans(X[m], k, rng, q.RULE['starts'])[0]), 3)
        size_kw = q.perm_kw(np.log(banks.sb_total_assets), lab, rng)
        outside = {m: q.perm_kw(banks[m], lab, rng) for m in ['general_loan_share', 'other_loan_share', 'small_loan_share', 'loan_share', 'securities_share', 'exp_ratio', 'sb_substandard_ratio', 'delinq', 'sb_bis_ratio', 'sb_roa']}
        banks[f'k{k}'] = lab
        banks[f'k{k}_silhouette'] = each
        banks[f'k{k}_same_all_years'] = same
        prof = []
        for j in range(k):
            z = banks[lab == j]
            prof.append({'cluster': j, 'n': int(sizes[j]), 'jaccard': round(float(jac[j]), 3), 'same_all_years': int(same[lab == j].sum()),
                         'center_z': dict(zip(keys, C[j].round(2).tolist())), 'medians': z[SHOW].median().round(2).to_dict(),
                         'small_loan_known': int(z.small_loan_share.notna().sum()),
                         'banks': z.sort_values('sb_total_assets', ascending=False).name.tolist(),
                         'boundary': z[each[lab == j] < .1].name.tolist()})
        out[str(k)] = {'silhouette': round(float(sil), 3), 'null95': round(null95, 3), 'profile': prof, 'same_all_years': int(same.sum()),
                       'yearly_refit_ari': by_year, 'sensitivity_ari': sens, 'size_kw': size_kw, 'outside_variables': outside}
    assert before == [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    conv = lambda x: x.item() if hasattr(x, 'item') else str(x)
    base = HERE / 'outputs' / 'archive'
    (base / 'q8_md_types.json').write_text(json.dumps(out, ensure_ascii=False, indent=2, default=conv), encoding='utf-8')
    banks.sort_values(['k4', 'sb_total_assets'], ascending=[True, False]).to_csv(base / 'q8_md_types_banks.csv', index=False, encoding='utf-8-sig')
    print(json.dumps(out, ensure_ascii=False, default=conv))
    print('rho with size', {m: round(q.spearman(banks[m], np.log(banks.sb_total_assets))[0], 2) for m in keys})
    print('corr', banks[keys].rank().corr().round(2).to_string())


if __name__ == '__main__':
    main()
