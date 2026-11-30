"""질문 10: 저축은행 규모(총자산)에 따라 건전성 지표 분포가 다른가?

KDD
  Selection       저축은행 79곳 × 2023~2025. 규모 = 총자산(결산공시).
                  건전성 = 고정이하여신비율·BIS비율·소액신용대출 연체비율(결산공시), 연체율(FISIS 계산값).
  Preprocessing   결측·공시 면제는 채우지 않고 제외 개수를 기록.
  Transformation  연도별 총자산 4분위 그룹(소형~대형), 총자산 로그.
  Data Mining     ① 그룹별 중앙값·사분위 ② Kruskal-Wallis(그룹 간 분포 차이) + 효과크기 ε²
                  ③ Spearman 상관(로그 총자산 vs 지표) ④ 회귀: 지표 ~ 로그 총자산 + 연도, 은행 단위 군집 표준오차
                  p값은 순열 검정(연도 안에서 섞음, 10,000회). scipy 없이 numpy만 사용.
  Interpretation  ‘분포가 다르다/같이 움직인다’까지만. 판단 단어(안전·위험 등) 쓰지 않음.

결과: outputs/q10_bank_size_soundness.json
"""
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from analysis_common import ANALYSIS_DIR, parse_root

DB = parse_root() / 'db' / 'compick_finance_fsb_3y.duckdb'
OUT = ANALYSIS_DIR / 'outputs' / 'q10_bank_size_soundness.json'
PERMUTATIONS = 10_000
GROUPS = ['소형', '중소형', '중대형', '대형']
METRICS = {
    'sb_substandard_ratio': '고정이하여신비율(%)',
    'delinq': '연체율(%)',
    'sb_bis_ratio': 'BIS비율(%)',
    'sb_small_loan_delinquency': '소액신용대출 연체비율(%)',
}
rng = np.random.default_rng(0)


# ---------- Selection ----------
def select():
    with duckdb.connect(str(DB), read_only=True) as con:
        disclosed = con.execute("""
            SELECT corp_code, name, fiscal_year, metric_key, value, status
            FROM app_bank_metrics
            WHERE metric_key IN ('sb_total_assets', 'sb_substandard_ratio', 'sb_bis_ratio', 'sb_small_loan_delinquency')
        """).fetchdf()
        fisis = con.execute("""
            SELECT corp_code, fiscal_year, 'delinq' AS metric_key, value, missing_reason
            FROM app_bank_score_items WHERE component = 'delinq'
        """).fetchdf()
    return disclosed, fisis


# ---------- Preprocessing ----------
def preprocess(disclosed, fisis):
    status = (disclosed[disclosed.metric_key != 'sb_total_assets']
              .groupby(['metric_key', 'status']).size().rename('n').reset_index())
    wide = disclosed.pivot_table(index=['corp_code', 'name', 'fiscal_year'], columns='metric_key', values='value').reset_index()
    wide = wide.merge(fisis.pivot_table(index=['corp_code', 'fiscal_year'], columns='metric_key', values='value').reset_index(),
                      on=['corp_code', 'fiscal_year'], how='left')
    return wide, status


# ---------- Transformation ----------
def transform(df):
    df = df.copy()
    df['log_assets'] = np.log10(df['sb_total_assets'])
    # 연도마다 따로 4분위: 해마다 규모 분포가 조금씩 달라서
    df['size_group'] = df.groupby('fiscal_year')['sb_total_assets'].transform(
        lambda s: pd.qcut(s, 4, labels=GROUPS)).astype(str)
    return df


# ---------- Data Mining ----------
def rank(x):
    return pd.Series(x).rank().to_numpy()


def kruskal_h(values, groups):
    r = rank(values)
    n = len(values)
    h = 0.0
    for g in np.unique(groups):
        rg = r[groups == g]
        h += len(rg) * (rg.mean() - (n + 1) / 2) ** 2
    return 12 / (n * (n + 1)) * h


def spearman(x, y):
    return float(np.corrcoef(rank(x), rank(y))[0, 1])


def permute_within_year(values, years):
    out = values.copy()
    for y in np.unique(years):
        idx = np.where(years == y)[0]
        out[idx] = rng.permutation(values[idx])
    return out


def kruskal_test(d, metric):
    """연도별 4분위 그룹 간 차이. 세 해를 합쳐 검정하되 섞기는 같은 해 안에서만."""
    v, g, y = d[metric].to_numpy(), d['size_group'].to_numpy(), d['fiscal_year'].to_numpy()
    h = kruskal_h(v, g)
    null = np.array([kruskal_h(permute_within_year(v, y), g) for _ in range(PERMUTATIONS)])
    eps2 = h / (len(v) - 1)   # Kruskal-Wallis 효과크기 ε² (0~1)
    return h, float((null >= h).mean()), float(eps2)


def spearman_test(d, metric):
    x, v, y = d['log_assets'].to_numpy(), d[metric].to_numpy(), d['fiscal_year'].to_numpy()
    rho = spearman(x, v)
    null = np.array([spearman(x, permute_within_year(v, y)) for _ in range(PERMUTATIONS)])
    return rho, float((np.abs(null) >= abs(rho)).mean())


def ols_cluster(d, metric):
    """지표 = a + b·log10(총자산) + 연도 더미. 같은 은행의 3개 연도는 독립이 아니라 은행 단위 군집 표준오차."""
    years = sorted(d['fiscal_year'].unique())
    X = np.column_stack([np.ones(len(d)), d['log_assets']] + [(d['fiscal_year'] == y).astype(float) for y in years[1:]])
    yv = d[metric].to_numpy()
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ yv
    resid = yv - X @ beta
    meat = np.zeros((X.shape[1], X.shape[1]))
    for c in d['corp_code'].unique():
        m = (d['corp_code'] == c).to_numpy()
        s = X[m].T @ resid[m]
        meat += np.outer(s, s)
    g, n, k = d['corp_code'].nunique(), len(yv), X.shape[1]
    V = (g / (g - 1)) * ((n - 1) / (n - k)) * XtX_inv @ meat @ XtX_inv
    se = float(np.sqrt(V[1, 1]))
    r2 = 1 - (resid ** 2).sum() / ((yv - yv.mean()) ** 2).sum()
    return float(beta[1]), se, float(r2)


def describe(d, metric):
    rows = []
    for gname in GROUPS:
        v = d.loc[d['size_group'] == gname, metric]
        a = d.loc[d['size_group'] == gname, 'sb_total_assets']
        rows.append({'group': gname, 'n': int(v.size), 'assets_range_억원': [float(a.min()), float(a.max())],
                     'q1': float(v.quantile(.25)), 'median': float(v.median()), 'q3': float(v.quantile(.75))})
    return rows


def main():
    disclosed, fisis = select()
    wide, status = preprocess(disclosed, fisis)
    df = transform(wide)

    print('## 전처리: 지표별 공시 상태 (결산공시)')
    print(status.to_string(index=False))
    tiny = df.nsmallest(3, 'sb_total_assets')[['name', 'fiscal_year', 'sb_total_assets']]
    print('\n## 총자산 하위 3건 (이상값 확인)')
    print(tiny.to_string(index=False))

    print('\n## 규모 그룹 경계 (연도별 총자산 4분위, 억원)')
    print(df.groupby(['fiscal_year', 'size_group'])['sb_total_assets'].agg(['count', 'min', 'max'])
          .reindex(GROUPS, level=1).round(0).to_string())

    result = {'permutations': PERMUTATIONS, 'metrics': {}}
    for metric, label in METRICS.items():
        d = df.dropna(subset=[metric])
        excluded = len(df) - len(d)
        h, p_kw, eps2 = kruskal_test(d, metric)
        rho, p_rho = spearman_test(d, metric)
        b, se, r2 = ols_cluster(d, metric)
        desc = describe(d, metric)
        result['metrics'][metric] = {'label': label, 'n': len(d), 'excluded': excluded, 'by_group': desc,
                                     'kruskal': {'H': h, 'p_perm': p_kw, 'epsilon2': eps2},
                                     'spearman': {'rho': rho, 'p_perm': p_rho},
                                     'ols': {'slope_per_10x_assets': b, 'cluster_se': se, 'r2': r2}}
        print(f'\n## {label}  (n={len(d)}, 제외 {excluded})')
        print('  그룹     n   Q1     중앙값   Q3')
        for r in desc:
            print(f"  {r['group']:<5} {r['n']:>3}  {r['q1']:6.2f}  {r['median']:6.2f}  {r['q3']:6.2f}")
        print(f'  Kruskal-Wallis H={h:.1f}, 순열 p={p_kw:.4f}, ε²={eps2:.2f}')
        print(f'  Spearman ρ(로그 총자산)={rho:+.2f}, 순열 p={p_rho:.4f}')
        print(f'  회귀: 총자산 10배당 {b:+.2f}%p (은행 군집 SE {se:.2f}, 95% 구간 {b - 1.96 * se:+.2f}~{b + 1.96 * se:+.2f}), R²={r2:.2f}')

    # 같은 은행이 3년치로 세 번 들어가 독립 표본이 79곳뿐이다. 237건으로 센 p값은 과대하게 작으므로
    # 은행별 3년 평균(79곳)으로 다시 검정하고, 이 결과를 주 결과로 쓴다. 극단적으로 작은 대원(총자산 34~46억)을 뺀 경우도 확인.
    result['bank_level'] = {}
    for drop in ([], ['대원']):
        key = 'all' if not drop else 'without_' + '_'.join(drop)
        sub = df[~df['name'].isin(drop)]
        print(f"\n## 은행별 3년 평균 (n={sub['corp_code'].nunique()}){' - ' + ', '.join(drop) + ' 제외' if drop else ''}")
        result['bank_level'][key] = {}
        for metric, label in METRICS.items():
            if metric == 'sb_small_loan_delinquency':
                continue
            b = sub.groupby('corp_code')[['log_assets', metric]].mean().dropna()
            grp = pd.qcut(b['log_assets'], 4, labels=GROUPS).astype(str).to_numpy()
            v, x = b[metric].to_numpy(), b['log_assets'].to_numpy()
            rho = spearman(x, v)
            p_rho = float(np.mean([abs(spearman(x, rng.permutation(v))) >= abs(rho) for _ in range(PERMUTATIONS)]))
            h = kruskal_h(v, grp)
            p_kw = float(np.mean([kruskal_h(rng.permutation(v), grp) >= h for _ in range(PERMUTATIONS)]))
            medians = {g: float(np.median(v[grp == g])) for g in GROUPS}
            per_year = {int(y): spearman(g['log_assets'], g[metric]) for y, g in sub.dropna(subset=[metric]).groupby('fiscal_year')}
            result['bank_level'][key][metric] = {'n': len(b), 'spearman': rho, 'spearman_p': p_rho, 'kruskal_p': p_kw,
                                                 'epsilon2': h / (len(b) - 1), 'medians': medians, 'spearman_by_year': per_year}
            print(f"  {label}: ρ={rho:+.2f}(p={p_rho:.3f}), KW p={p_kw:.3f}, ε²={h / (len(b) - 1):.2f}, 중앙값 "
                  + ' / '.join(f'{g} {m:.2f}' for g, m in medians.items())
                  + ' | 연도별 ρ ' + ', '.join(f'{y} {r:+.2f}' for y, r in per_year.items()))

    # 소액신용대출 연체비율: 공시 면제가 규모와 관련 있는지(결측이 무작위가 아닐 수 있음)
    df['small_loan_missing'] = df['sb_small_loan_delinquency'].isna()
    miss = df.groupby('size_group')['small_loan_missing'].mean().reindex(GROUPS)
    result['small_loan_missing_by_group'] = {k: float(v) for k, v in miss.items()}
    print('\n## 소액신용대출 연체비율 결측(공시 면제) 비율, 규모 그룹별')
    print('  ' + ', '.join(f'{k} {v:.0%}' for k, v in miss.items()))

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
