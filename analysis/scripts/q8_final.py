"""질문 8 최종 분석: 4.2 설계(PCA + k-means), 거래자수 이상값 점검 포함.

실행 전에 고정한 규칙
- 거래자 이상 표시: 한 해 거래자 변화 50% 이상이면서 같은 해 총수신 변화 25% 미만.
- 주 처리: 은행별 3년 중앙값(값을 고치거나 채우거나 은행을 빼지 않음).
- 설계 A: PCA 누적 80% 성분으로 군집. 설계 B: 규모 축(PC1)을 뺀 나머지 분산의 80% 성분으로 군집.
- 통과: 모든 묶음 5곳 이상, 실루엣 > 섞은 자료 95%, 모든 묶음 Jaccard 0.6 이상. 시드 3개 모두 통과해야 인정.
실행: python -X utf8 q8_final.py [--root COMPICK_폴더]
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

import analysis_common as q
from analysis_common import SEEDS, components, evaluate
from q8_data import load

HERE = Path(__file__).resolve().parents[1]
KEYS = {'log_assets': '총자산(로그)', 'log_deposits': '총수신(로그)', 'log_loans': '대출금(로그)', 'ldr': '예대율',
        'log_branches': '점포수(로그)', 'log_staff': '임직원수(로그)', 'log_customers': '거래자수(로그)', 'overdraft_share': '종합통장대출 비중'}
SHOW = ['sb_total_assets', 'sb_deposits_total', 'sb_branches', 'sb_staff_total', 'sb_customers', 'cust_per_branch', 'cust_per_staff', 'staff_per_branch',
        'deposit_per_customer', 'ldr', 'overdraft_share', 'general_loan_share', 'small_loan_share', 'loan_yield', 'loan_share', 'securities_share',
        'exp_ratio', 'sb_substandard_ratio', 'delinq', 'sb_bis_ratio', 'sb_roa']


def prepare(y):
    d = y.copy()
    d['log_assets'] = np.log(d.sb_total_assets)
    d['log_deposits'] = np.log(d.sb_deposits_total)
    d['log_loans'] = np.log(d.loans.where(d.loans > 0))  # 결산공시 총여신은 공란이 있어 FISIS 대출금 사용
    d['ldr'] = d.sb_loan_deposit_ratio
    d['log_branches'] = np.log(d.sb_branches)
    d['log_staff'] = np.log(d.sb_staff_total)
    d['log_customers'] = np.log(d.sb_customers)
    d['deposit_per_customer'] = d.sb_deposits_total / d.sb_customers
    return d


def audit(y):
    w = y.pivot_table(index=['corp_code', 'name'], columns='year', values=['sb_customers', 'sb_deposits_total', 'sb_staff_total', 'sb_branches'])
    rows = []
    for (code, name), r in w.iterrows():
        for a, b in ((2023, 2024), (2024, 2025)):
            cu = r['sb_customers'][b] / r['sb_customers'][a] - 1
            de = r['sb_deposits_total'][b] / r['sb_deposits_total'][a] - 1
            st = r['sb_staff_total'][b] / r['sb_staff_total'][a] - 1
            if abs(cu) >= .5 and abs(de) < .25:
                rows.append({'corp_code': code, 'name': name, 'period': f'{a}→{b}', 'customers_before': r['sb_customers'][a], 'customers_after': r['sb_customers'][b],
                             'customers_change_pct': round(cu * 100, 1), 'deposits_change_pct': round(de * 100, 1), 'staff_change_pct': round(st * 100, 1)})
    return pd.DataFrame(rows)


def describe(banks, lab, jac, same, keys):
    out = []
    for j in range(lab.max() + 1):
        z = banks[lab == j]
        out.append({'cluster': j, 'n': len(z), 'jaccard': round(float(jac[j]), 3), 'same_all_years': int(same[lab == j].sum()),
                    'small_loan_known': int(z.small_loan_share.notna().sum()), 'flagged': z[z.flagged].name.tolist(),
                    'banks': z.sort_values('sb_total_assets', ascending=False).name.tolist(), 'medians': z[SHOW].median().round(2).to_dict()})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=str(HERE.parent / 'COMPICK_run_package_20261102' / 'COMPICK'))
    root = Path(ap.parse_args().root)
    paths = [root / 'db/compick_fsb_fisis_v1.duckdb', root / 'db/compick_finance_fsb_3y.duckdb']
    before = [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    y = prepare(load(root))
    flags = audit(y)
    print('거래자 이상 표시', len(flags))
    print(flags.to_string(index=False) if len(flags) else '없음', flush=True)
    keys = list(KEYS)
    cols = list(dict.fromkeys(keys + SHOW))
    banks = y.groupby(['corp_code', 'name'])[cols].median().reset_index()
    banks['flagged'] = banks.corp_code.isin(flags.corp_code if len(flags) else [])
    assert banks[keys].notna().all().all()
    # 수신 대비 거래자 수가 유독 동떨어진 은행(군집에는 쓰지 않는 점검)
    ldc = np.log(banks.deposit_per_customer)
    rz = (ldc - ldc.median()) / (ldc.quantile(.75) - ldc.quantile(.25))
    odd = banks.assign(z=rz)[rz.abs() > 3][['name', 'sb_customers', 'sb_deposits_total', 'deposit_per_customer', 'z']].round(2)
    print('수신 대비 거래자 극단(|z|>3)', odd.to_string(index=False), flush=True)
    frame = banks[keys]
    res = {}
    for name, drop in {'A': False, 'B': True}.items():
        P, info = components(frame, drop)
        print('설계', name, 'var', info['var'], 'used', info['used'], flush=True)
        rows, fits = evaluate(P)
        ok = [r for r in rows if r['passes_all_seeds']]
        chosen = max(ok, key=lambda r: r['seeds'][0]['silhouette'])['k'] if ok else None
        res[name] = {'P': P, 'info': info, 'rows': rows, 'fits': fits, 'chosen': chosen}
        print('설계', name, '통과 k', [r['k'] for r in ok], '선택', chosen, flush=True)

    Vt = res['A']['info']['Vt']
    loadings = {f'PC{i + 1}': dict(zip(keys, Vt[i].round(2).tolist())) for i in range(4)}
    print('loadings', loadings, flush=True)

    def treat(frame2, ref, k, drop):
        P2 = components(frame2, drop)[0]
        return round(q.ari(ref, q.kmeans(P2, k, np.random.default_rng(SEEDS[0]), 100)[0]), 3)

    summary = {}
    for name, drop in {'A': False, 'B': True}.items():
        R = res[name]
        ks = sorted({r['k'] for r in R['rows'] if r['passes_all_seeds']})
        for k in ks:
            lab, C, jac = R['fits'][k]
            info = R['info']
            assign = {}
            for yr in q.YEARS:
                cur = y[y.year == yr].set_index('corp_code').reindex(banks.corp_code)[keys]
                zy = q.robust(cur, info['med'], info['iqr'])[0].to_numpy() - info['mean']
                py = zy @ info['Vt'].T[:, info['first']:info['n']]
                assign[yr] = ((py[:, None] - C[None]) ** 2).sum(2).argmin(1)
            same = np.array([assign[2023][i] == assign[2024][i] == assign[2025][i] for i in range(len(banks))])
            sens = {}
            mean_f = y.groupby(['corp_code', 'name'])[keys].mean().reset_index()
            sens['mean_3y'] = treat(mean_f[keys], lab, k, drop)
            ly = y[y.year == 2025].set_index('corp_code').reindex(banks.corp_code)[keys].reset_index(drop=True)
            sens['year_2025_only'] = treat(ly, lab, k, drop)
            sens['no_customers'] = treat(frame[[x for x in keys if x != 'log_customers']], lab, k, drop)
            m = (~banks.flagged).to_numpy()
            sens['drop_flagged'] = round(q.ari(lab[m], q.kmeans(components(frame[m], drop)[0], k, np.random.default_rng(SEEDS[0]), 100)[0]), 3)
            for nm, ban in {'drop_daea_daewon': ['대아', '대원'], 'drop_samho': ['삼호']}.items():
                mm = (~banks.name.isin(ban)).to_numpy()
                sens[nm] = round(q.ari(lab[mm], q.kmeans(components(frame[mm], drop)[0], k, np.random.default_rng(SEEDS[0]), 100)[0]), 3)
            for key in keys:
                sens['drop_' + key] = treat(frame[[x for x in keys if x != key]], lab, k, drop)
            rng = np.random.default_rng(SEEDS[0])
            top = banks.sb_total_assets.rank(ascending=False) <= np.bincount(lab).min()
            size = q.perm_kw(np.log(banks.sb_total_assets), lab, rng, 5000)
            outside = {m2: q.perm_kw(banks[m2], lab, rng, 5000) for m2 in ['loan_yield', 'general_loan_share', 'small_loan_share', 'loan_share', 'securities_share', 'exp_ratio', 'sb_substandard_ratio', 'delinq', 'sb_bis_ratio', 'sb_roa']}
            prof = describe(banks, lab, jac, same, keys)
            summary[f'{name}_k{k}'] = {'profile': prof, 'same_all_years': int(same.sum()), 'sensitivity_ari': sens, 'size_kw': size, 'outside': outside}
            banks[f'{name}_k{k}'] = lab
            print(f'\n=== {name} k={k} 3년같음 {int(same.sum())}/79 규모 ε² {size["epsilon2"]:.3f}', flush=True)
            print('민감도', sens)
            print('군집 밖', {a: (b['n'], round(b['p'], 4), round(b['epsilon2'], 3)) for a, b in outside.items()})
            for p in prof:
                print(p)
    assert before == [hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    conv = lambda x: x.item() if hasattr(x, 'item') else str(x)
    out = HERE / 'outputs'
    payload = {'rule': q.RULE, 'seeds': SEEDS, 'features': KEYS, 'db_unchanged': True, 'db_sha256': dict(zip([p.name for p in paths], before)),
               'customer_flags': flags.to_dict('records') if len(flags) else [], 'deposit_per_customer_extreme': odd.to_dict('records'),
               'pca': {n: {'variance': res[n]['info']['var'], 'used_components': res[n]['info']['used']} for n in res}, 'loadings': loadings,
               'evaluation': {n: res[n]['rows'] for n in res}, 'chosen': {n: res[n]['chosen'] for n in res}, 'results': summary}
    (out / 'q8_final.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=conv), encoding='utf-8')
    banks.sort_values('sb_total_assets', ascending=False).to_csv(out / 'q8_final_banks.csv', index=False, encoding='utf-8-sig')


if __name__ == '__main__':
    main()
