"""[폐기한 2차 분석] 질문 8 재분석: analysis.md 4.2의 원래 설계(총자산, 여수신, 예대율, 점포·직원·거래자, 대출 구성).

점포·거래자 값은 영업 방식의 '단서'로만 쓴다. 판정 기준은 q8_bank_business_model.RULE과 같다.
실행: python -X utf8 q8_md_design.py [--root COMPICK_폴더]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # scripts/ 의 공통 파일을 쓴다
import q8_bank_business_model as q  # noqa: E402
from q8_data import load  # noqa: E402

HERE = Path(__file__).resolve().parents[2]
RAW = {'log_assets': '총자산(로그)', 'log_deposits': '총수신(로그)', 'log_loans': '총여신(로그)', 'ldr': '예대율',
       'log_branches': '점포수(로그)', 'log_staff': '임직원수(로그)', 'log_customers': '거래자수(로그)'}
RATIO = {'log_assets': '총자산(로그)', 'ldr': '예대율', 'log_cust_per_branch': '점포당 거래자(로그)',
         'staff_per_branch': '점포당 임직원', 'log_cust_per_staff': '임직원당 거래자(로그)',
         'overdraft_share': '종합통장대출 비중', 'loan_yield': '대출 수익률'}
NO_SIZE = {k: v for k, v in RATIO.items() if k != 'log_assets'}


def features(frame):
    d = frame.copy()
    d['log_assets'] = np.log(d.sb_total_assets)
    d['log_deposits'] = np.log(d.sb_deposits_total)
    d['log_loans'] = np.log(d.sb_loans_total)
    d['ldr'] = d.sb_loan_deposit_ratio
    d['log_branches'] = np.log(d.sb_branches)
    d['log_staff'] = np.log(d.sb_staff_total)
    d['log_customers'] = np.log(d.sb_customers)
    d['log_cust_per_branch'] = np.log(d.cust_per_branch)
    d['log_cust_per_staff'] = np.log(d.cust_per_staff)
    return d


def evaluate(X, rng):
    rows, fits = [], {}
    for k in q.K_RANGE:
        lab, C = q.kmeans(X, k, rng, q.RULE['starts'])
        sil = q.silhouette(X, lab)[0]
        null95 = q.null_silhouette(X, k, rng)
        jac = q.bootstrap_jaccard(X, lab, k, rng)
        sizes = np.bincount(lab, minlength=k)
        rows.append({'k': k, 'silhouette': round(float(sil), 3), 'null95': round(null95, 3), 'sizes': sizes.tolist(),
                     'jaccard': jac.round(3).tolist(), 'passes_all': bool(sizes.min() >= q.RULE['min_cluster'] and sil > null95 and jac.min() >= q.RULE['min_jaccard'])})
        fits[k] = (lab, C)
    return rows, fits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=str(HERE.parent / 'COMPICK_run_package_20261102' / 'COMPICK'))
    root = Path(ap.parse_args().root)
    paths = [root / 'db/compick_fsb_fisis_v1.duckdb', root / 'db/compick_finance_fsb_3y.duckdb']
    before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    rng = np.random.default_rng(q.SEED)
    yearly = load(root)
    cols = ['sb_total_assets', 'sb_deposits_total', 'sb_loans_total', 'sb_loan_deposit_ratio', 'sb_branches', 'sb_staff_total', 'sb_customers',
            'cust_per_branch', 'cust_per_staff', 'staff_per_branch', 'assets_per_staff', 'overdraft_share', 'general_loan_share', 'other_loan_share',
            'loan_share', 'securities_share', 'loan_yield', 'exp_ratio', 'fee_to_assets', 'small_loan_share', 'sb_substandard_ratio', 'delinq', 'sb_bis_ratio', 'sb_roa']
    banks = yearly.groupby(['corp_code', 'name'])[cols].mean().reset_index()
    banks = features(banks)
    all_exempt = yearly.groupby('corp_code').status_ko.apply(lambda s: s.isin(['공시면제', '면제추정']).all())
    banks['small_loan_all_exempt'] = banks.corp_code.map(all_exempt)
    miss = {k: int(banks[k].isna().sum()) for k in set(RAW) | set(RATIO)}
    results = {}
    for name, spec in {'raw': RAW, 'ratio': RATIO, 'ratio_no_size': NO_SIZE}.items():
        ok = banks[list(spec)].notna().all(axis=1)
        X = q.robust(banks.loc[ok, list(spec)])[0].to_numpy()
        rows, fits = evaluate(X, rng)
        results[name] = {'features': spec, 'n': int(ok.sum()), 'evaluation': rows, 'fits': fits, 'mask': ok}
        print(name, 'n', int(ok.sum()), flush=True)
        for r in rows:
            print('  ', r, flush=True)

    # 설명 대상: 비율 설계. 통과 k 중 실루엣 최대, 없으면 섞은 자료 대비 여유 최대.
    spec = RATIO
    r = results['ratio']
    passing = [e for e in r['evaluation'] if e['passes_all']]
    chosen = max(passing, key=lambda e: e['silhouette'])['k'] if passing else None
    k = chosen or max(r['evaluation'], key=lambda e: e['silhouette'] - e['null95'])['k']
    lab, C = r['fits'][k]
    Z, med, iqr = q.robust(banks[list(spec)])
    X = Z.to_numpy()
    banks['cluster'] = lab
    banks['silhouette'] = q.silhouette(X, lab)[1]

    # 연도 안정성: 은행별 3년 평균의 기준·중심을 고정해 연도별 배정
    y2 = features(yearly)
    assign = {}
    for year in q.YEARS:
        cur = y2[y2.year == year].set_index('corp_code').reindex(banks.corp_code)[list(spec)]
        zy = q.robust(cur, med, iqr)[0].to_numpy()
        a = np.full(len(zy), -1)
        v = ~np.isnan(zy).any(1)
        a[v] = ((zy[v][:, None] - C[None]) ** 2).sum(2).argmin(1)
        assign[year] = a
    same = np.array([assign[2023][i] == assign[2024][i] == assign[2025][i] != -1 for i in range(len(banks))])
    banks['same_all_years'] = same

    # 민감도
    sens = {}
    for key in spec:
        rest = [x for x in spec if x != key]
        sens['drop_' + key] = round(q.ari(lab, q.kmeans(Z[rest].to_numpy(), k, rng, q.RULE['starts'])[0]), 3)
    sens['no_clip'] = round(q.ari(lab, q.kmeans(q.robust(banks[list(spec)], clip=None)[0].to_numpy(), k, rng, q.RULE['starts'])[0]), 3)
    for label, names in {'drop_samho': ['삼호'], 'drop_daea_daewon': ['대아', '대원']}.items():
        m = (~banks.name.isin(names)).to_numpy()
        sens[label] = round(q.ari(lab[m], q.kmeans(X[m], k, rng, q.RULE['starts'])[0]), 3)
    sens['vs_no_size'] = {kk: round(q.ari(lab, results['ratio_no_size']['fits'][kk][0]), 3) for kk in results['ratio_no_size']['fits']}
    top = banks.sb_total_assets.rank(ascending=False)
    sizes = np.bincount(lab, minlength=k)
    # 군집 입력에 쓰지 않은 값과의 관계
    outside = {m: q.perm_kw(banks[m], lab, rng) for m in ['small_loan_share', 'general_loan_share', 'other_loan_share', 'securities_share', 'sb_substandard_ratio', 'delinq', 'sb_bis_ratio', 'sb_roa', 'exp_ratio']}

    show = ['sb_total_assets', 'sb_branches', 'sb_staff_total', 'sb_customers', 'cust_per_branch', 'cust_per_staff', 'staff_per_branch', 'sb_loan_deposit_ratio',
            'loan_yield', 'overdraft_share', 'general_loan_share', 'small_loan_share', 'sb_substandard_ratio', 'sb_bis_ratio', 'sb_roa']
    profile = []
    for j in range(k):
        z = banks[banks.cluster == j]
        profile.append({'cluster': j, 'n': len(z), 'jaccard': r['evaluation'][k - 2]['jaccard'][j], 'same_all_years': int(z.same_all_years.sum()),
                        'small_loan_known': int(z.small_loan_share.notna().sum()), 'small_loan_all_exempt': int(z.small_loan_all_exempt.sum()),
                        'banks': z.sort_values('sb_total_assets', ascending=False).name.tolist(),
                        'medians': z[show].median().round(2).to_dict(), 'center_z': dict(zip(spec, C[j].round(2).tolist()))})
    assert before == [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    result = {'db_sha256': dict(zip([p.name for p in paths], before)), 'db_unchanged': True, 'rule': q.RULE, 'seed': q.SEED, 'missing': miss,
              'small_loan_coverage': {'banks_with_value': int(banks.small_loan_share.notna().sum()), 'banks_all_exempt': int(banks.small_loan_all_exempt.sum())},
              'evaluation': {n: {'features': v['features'], 'n': v['n'], 'rows': v['evaluation']} for n, v in results.items()},
              'chosen_k': chosen, 'report_k': k, 'profile': profile, 'outside_variables': outside, 'sensitivity_ari': sens,
              'all_three_years_same_cluster': {'count': int(same.sum()), 'n': len(banks)}}
    out = HERE / 'outputs' / 'archive'
    conv = lambda x: x.item() if hasattr(x, 'item') else str(x)
    (out / 'q8_md_design.json').write_text(json.dumps(result, ensure_ascii=False, indent=2, default=conv), encoding='utf-8')
    banks.sort_values(['cluster', 'sb_total_assets'], ascending=[True, False]).to_csv(out / 'q8_md_design_banks.csv', index=False, encoding='utf-8-sig')
    print(json.dumps({x: result[x] for x in ('small_loan_coverage', 'chosen_k', 'report_k', 'profile', 'outside_variables', 'sensitivity_ari', 'all_three_years_same_cluster', 'missing')}, ensure_ascii=False, default=conv))


if __name__ == '__main__':
    main()
