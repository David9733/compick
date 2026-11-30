"""질문 6: 수록 34곳의 2025년 평균급여는 평균근속·직원 수·정규직 비율과 함께 움직이는가.

범위: 팀이 고른 상장 34곳, 2025년 한 해의 회사 간 비교. 업계 전체·시간 변화·개인 임금으로 일반화하지 않는다.

실행 전에 고정한 규칙
- 주 결과: 평균급여와 세 변수의 Spearman ρ. 순열 p(양측 100,000회, Holm 보정 3개), 회사 재표집 95% 구간(10,000회).
- 보조: 회귀 log(평균급여) ~ 변수 1개씩, 그리고 근속 + log(직원 수). 설명 변수는 4.1대로 2개까지. 회사 재표집 95% 구간.
- 값을 고치거나 회사를 빼지 않는다. 계산·충돌 표시 근속, 소규모, 상위 급여 회사는 민감도로만 뺀다.
실행: python -X utf8 q6_salary_factors.py [--root COMPICK_폴더]
"""
import argparse
import hashlib
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

import analysis_common as q
from analysis_common import Q11_BY_NAME

HERE = Path(__file__).resolve().parents[1]
SEED = 20261102
PERMS = 100_000
BOOTS = 10_000
VARS = {'tenure': '평균근속(년)', 'log_staff': '직원 수(로그)', 'regular_ratio': '정규직 비율'}


def load(root):
    with duckdb.connect(str(root / 'db/compick_general_p2_fy2025.duckdb'), read_only=True) as c:
        d = c.execute("""select a.corp_code, a.name, a.market, a.industry_name, a.staff_total, a.regular, a.contract, a.contract_derived,
            a.avg_tenure_years tenure, a.avg_tenure_method tenure_method, a.avg_salary, a.employment_regular_ratio regular_ratio,
            list_contains(a.flags,'settlement_caution') settlement, s.raw_total_row, s.aggregation_method
            from app_company_card a join employee_headcount_sources s on a.corp_code=s.corp_code and a.fiscal_year=s.fiscal_year""").fetchdf()
    assert len(d) == 34 and not d.corp_code.duplicated().any()
    assert d[['staff_total', 'tenure', 'avg_salary', 'regular_ratio']].notna().all().all()
    d['log_staff'] = np.log(d.staff_total)
    d['log_salary'] = np.log(d.avg_salary)
    d['salary_man'] = d.avg_salary / 1e4
    d['q11_type'] = d.name.map(Q11_BY_NAME)
    return d


def rank(x):
    return pd.Series(x).rank().to_numpy()


def spearman(x, y, rng):
    rx, ry = rank(x), rank(y)
    rx_c, ry_c = rx - rx.mean(), ry - ry.mean()
    denom = np.sqrt((rx_c ** 2).sum() * (ry_c ** 2).sum())
    rho = float((rx_c * ry_c).sum() / denom)
    hits = 0
    for start in range(0, PERMS, 5000):
        n = min(5000, PERMS - start)
        perm = np.array([rng.permutation(ry_c) for _ in range(n)])
        hits += int((np.abs(perm @ rx_c / denom) >= abs(rho) - 1e-12).sum())
    p = (1 + hits) / (PERMS + 1)
    boots = []
    for _ in range(BOOTS):
        i = rng.integers(len(rx), size=len(rx))
        a, b = rank(np.asarray(x)[i]), rank(np.asarray(y)[i])
        if a.std() and b.std():
            boots.append(np.corrcoef(a, b)[0, 1])
    leave = [np.corrcoef(rank(np.delete(x, i)), rank(np.delete(y, i)))[0, 1] for i in range(len(rx))]
    return {'rho': rho, 'p': p, 'ci95': [float(v) for v in np.quantile(boots, [.025, .975])], 'leave_one_out': [float(min(leave)), float(max(leave))], 'n': len(rx)}


def holm(ps):
    order = sorted(ps, key=ps.get)
    out, prev = {}, 0.0
    for i, k in enumerate(order):
        prev = max(prev, min(1.0, ps[k] * (len(order) - i)))
        out[k] = prev
    return out


def ols(y, X):
    A = np.column_stack([np.ones(len(y)), X])
    b, *_ = np.linalg.lstsq(A, y, rcond=None)
    res = y - A @ b
    r2 = 1 - (res ** 2).sum() / ((y - y.mean()) ** 2).sum()
    return b, float(r2)


def regression(d, names, rng):
    y, X = d.log_salary.to_numpy(), d[names].to_numpy()
    b, r2 = ols(y, X)
    boots = []
    for _ in range(BOOTS):
        i = rng.integers(len(y), size=len(y))
        if np.linalg.matrix_rank(np.column_stack([np.ones(len(y)), X[i]])) == X.shape[1] + 1:
            boots.append(ols(y[i], X[i])[0][1:])
    boots = np.array(boots)
    leave = np.array([ols(np.delete(y, i), np.delete(X, i, axis=0))[0][1:] for i in range(len(y))])
    n, m = len(y), len(names)
    return {'terms': names, 'n': n, 'r2': r2, 'adj_r2': 1 - (1 - r2) * (n - 1) / (n - m - 1),
            'coef': {k: float(v) for k, v in zip(names, b[1:])},
            'ci95': {k: [float(v) for v in np.quantile(boots[:, j], [.025, .975])] for j, k in enumerate(names)},
            'leave_one_out': {k: [float(leave[:, j].min()), float(leave[:, j].max())] for j, k in enumerate(names)}}


def audit(d):
    """공시 합계 행과 DB 값을 대조. 합계 행의 급여총액 ÷ 1인 평균 = 급여 계산에 쓰인 인원의 근사값."""
    rows = []
    for r in d.itertuples():
        raw = json.loads(r.raw_total_row)
        num = lambda s: float(str(s).replace(',', '')) if str(s).replace(',', '').replace('.', '').replace('-', '').isdigit() else None
        vals = [num(v) for v in raw]
        pay, avg = vals[-3] if len(vals) >= 3 else None, vals[-2] if len(vals) >= 2 else None
        implied = pay / avg if pay and avg else None
        rows.append({'name': r.name, 'parts_sum_ok': bool(r.regular + r.contract == r.staff_total), 'raw_len': len(raw), 'implied_headcount': implied,
                     'implied_to_staff': implied / r.staff_total if implied else None, 'aggregation_method': r.aggregation_method})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=str(HERE.parent / 'COMPICK_run_package_20261102' / 'COMPICK'))
    root = Path(ap.parse_args().root)
    path = root / 'db/compick_general_p2_fy2025.duckdb'
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    d = load(root)
    rng = np.random.default_rng(SEED)
    y = d.avg_salary.to_numpy()

    corr = {k: spearman(d[k].to_numpy(), y, rng) for k in VARS}
    adj = holm({k: v['p'] for k, v in corr.items()})
    for k in corr:
        corr[k]['p_holm'] = adj[k]
    print('Spearman', json.dumps(corr, ensure_ascii=False), flush=True)
    among = d[list(VARS)].rank().corr().round(2).to_dict()
    print('변수 간 순위상관', among, flush=True)

    models = {'tenure': regression(d, ['tenure'], rng), 'log_staff': regression(d, ['log_staff'], rng), 'regular_ratio': regression(d, ['regular_ratio'], rng),
              'tenure_log_staff': regression(d, ['tenure', 'log_staff'], rng)}
    for k, v in models.items():
        print('회귀', k, json.dumps(v, ensure_ascii=False), flush=True)

    # 민감도: 빠른 점추정만 본다
    def rhos(mask):
        z = d[mask]
        return {k: round(float(np.corrcoef(rank(z[k].to_numpy()), rank(z.avg_salary.to_numpy()))[0, 1]), 3) for k in VARS} | {'n': int(mask.sum())}
    top2 = d.nlargest(2, 'avg_salary').name.tolist()
    low_regular = d[d.regular_ratio < .75].name.tolist()
    sens = {'disclosed_tenure_only': rhos(d.tenure_method == 'disclosed'), 'no_contract_derived': rhos(d.contract_derived == 0),
            'drop_moneymove': rhos(d.name != '머니무브'), 'drop_top2_salary': rhos(~d.name.isin(top2)),
            'drop_low_regular': rhos(~d.name.isin(low_regular)), 'drop_settlement_flag': rhos(~d.settlement)}
    print('민감도', sens, '상위2', top2, '정규직 75% 미만', low_regular, flush=True)

    # 탐색: 같은 근속대 안의 급여 폭. 사업 유형·정산 표시별 차이(4.6의 활용 후보, 사전 가설 아님)
    bands = pd.cut(d.tenure, [0, 4, 5, 7, 12], right=False)
    band = d.groupby(bands, observed=True).salary_man.agg(['count', 'min', 'median', 'max']).round(0)
    print(band.to_string(), flush=True)
    labs = d.q11_type.astype('category').cat.codes.to_numpy()
    by_type = {m: {kk: round(vv, 4) for kk, vv in q.perm_kw(d[m], labs, rng, 5000).items()} for m in ['avg_salary', 'tenure', 'staff_total', 'regular_ratio']}
    type_table = d.groupby('q11_type').agg(n=('name', 'size'), salary_median=('salary_man', 'median'), salary_min=('salary_man', 'min'), salary_max=('salary_man', 'max'), tenure_median=('tenure', 'median')).round(1)
    print(type_table.to_string(), '\n사업 유형 차이', by_type, flush=True)

    aud = audit(d)
    print(aud.round(3).to_string(), flush=True)
    assert before == hashlib.sha256(path.read_bytes()).hexdigest()
    payload = {'scope': '팀이 고른 상장 34곳, 2025년 단면. 업계·시간 변화·개인 임금으로 일반화하지 않음', 'db_unchanged': True, 'db_sha256': before, 'seed': SEED, 'permutations': PERMS, 'bootstraps': BOOTS,
               'variables': VARS, 'spearman': corr, 'rank_corr_among': among, 'models': models, 'sensitivity': sens, 'top2_salary': top2, 'low_regular': low_regular,
               'tenure_methods': d.tenure_method.value_counts().to_dict(), 'tenure_bands': {str(k): v for k, v in band.to_dict('index').items()},
               'q11_table': type_table.to_dict('index'), 'q11_kw': by_type, 'audit': aud.to_dict('records'),
               'salary_summary_man': d.salary_man.describe().round(1).to_dict(), 'salary_round_100man_share': float((d.salary_man % 100 == 0).mean())}
    out = HERE / 'outputs'
    (out / 'q6_salary_factors.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=lambda x: x.item() if hasattr(x, 'item') else str(x)), encoding='utf-8')
    d.drop(columns=['raw_total_row']).sort_values('avg_salary', ascending=False).to_csv(out / 'q6_companies.csv', index=False, encoding='utf-8-sig')


if __name__ == '__main__':
    main()
