"""질문 9: 저축은행 업권의 인력·점포는 3년간(2023~2025) 어떻게 변했나?

KDD
  Selection       저축은행 79곳 × 2023~2025 결산공시: 임직원수, 점포수, 거래자수, (맥락) 총자산.
  Preprocessing   79곳 모두 3년 값 있음(결측 0). 3년 모두 12월 말 결산이라 연도 비교 가능.
                  점포수 중앙값이 2개라 1개 변화가 ±50%가 되므로 비율보다 개수 변화를 주로 본다.
  Transformation  은행별 2023→2025 변화량·변화율. 구조 지표: 점포당 임직원, 임직원 1인당 거래자·총자산.
                  규모 그룹은 2023년 총자산 4분위로 고정(규모 변화가 그룹을 바꾸지 않게).
  Data Mining     ① 업권 합계 추이 ② 은행별 증감 분포 ③ 업권 변화가 소수 은행에 몰렸는지(집중도)
                  ④ 규모 그룹별 변화 ⑤ 은행별 변화의 방향 검정(부호 뒤집기 순열 검정, 10,000회)
  Interpretation  ‘늘었다/줄었다, 어디에 몰렸다’까지. 판단 단어 쓰지 않음.
                  임직원 순증감은 채용 규모가 아니다(채용과 퇴직이 상쇄된 결과).

결과: outputs/q9_bank_workforce_branches.json
"""
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from analysis_common import ANALYSIS_DIR, parse_root

DB = parse_root() / 'db' / 'compick_finance_fsb_3y.duckdb'
OUT = ANALYSIS_DIR / 'outputs' / 'q9_bank_workforce_branches.json'
PERMUTATIONS = 10_000
GROUPS = ['소형', '중소형', '중대형', '대형']
LABELS = {'sb_staff_total': '임직원수(명)', 'sb_branches': '점포수(개)', 'sb_customers': '거래자수(명)', 'sb_total_assets': '총자산(억원)'}
rng = np.random.default_rng(0)


def select():
    with duckdb.connect(str(DB), read_only=True) as con:
        rows = con.execute("""
            SELECT corp_code, name, fiscal_year, metric_key, value FROM app_bank_metrics
            WHERE metric_key IN ('sb_staff_total', 'sb_branches', 'sb_customers', 'sb_total_assets')
        """).fetchdf()
    return rows.pivot_table(index=['corp_code', 'name', 'fiscal_year'], columns='metric_key', values='value').reset_index()


def transform(df):
    df = df.copy()
    df['staff_per_branch'] = df['sb_staff_total'] / df['sb_branches']
    df['customers_per_staff'] = df['sb_customers'] / df['sb_staff_total']
    df['assets_per_staff'] = df['sb_total_assets'] / df['sb_staff_total']   # 억원/명
    base = df[df.fiscal_year == 2023].set_index('corp_code')['sb_total_assets']
    groups = pd.qcut(base, 4, labels=GROUPS).astype(str)
    df['size_group_2023'] = df['corp_code'].map(groups)
    return df


def sign_flip_p(diffs):
    """은행별 변화의 평균이 0이라는 가정에서, 부호를 무작위로 뒤집어 같은 크기 이상이 나올 확률."""
    d = np.asarray(diffs, float)
    obs = abs(d.mean())
    null = np.abs((d * rng.choice([-1, 1], size=(PERMUTATIONS, len(d)))).mean(axis=1))
    return float((null >= obs).mean())


def main():
    df = transform(select())
    result = {}
    y0, y1 = df[df.fiscal_year == 2023].set_index('corp_code'), df[df.fiscal_year == 2025].set_index('corp_code')

    # ① 업권 합계
    totals = df.groupby('fiscal_year')[list(LABELS)].sum()
    result['totals'] = {LABELS[k]: {int(y): float(v) for y, v in totals[k].items()} for k in LABELS}
    print('## ① 업권 합계 (79곳)')
    for k, label in LABELS.items():
        t = totals[k]
        print(f'  {label}: ' + ' → '.join(f'{v:,.0f}' for v in t) + f'  (2023→2025 {t[2025] - t[2023]:+,.0f}, {(t[2025] / t[2023] - 1) * 100:+.1f}%)')

    # ② 은행별 증감 분포
    print('\n## ② 은행별 2023→2025 증감')
    result['bank_changes'] = {}
    for k in ('sb_staff_total', 'sb_branches', 'sb_customers'):
        diff = (y1[k] - y0[k])
        pct = (y1[k] / y0[k] - 1) * 100
        up, same, down = int((diff > 0).sum()), int((diff == 0).sum()), int((diff < 0).sum())
        p = sign_flip_p(np.log(y1[k] / y0[k]))
        result['bank_changes'][LABELS[k]] = {'increased': up, 'unchanged': same, 'decreased': down,
                                             'median_change': float(diff.median()), 'median_pct': float(pct.median()),
                                             'log_change_sign_flip_p': p}
        print(f'  {LABELS[k]}: 증가 {up}곳 / 변화 없음 {same}곳 / 감소 {down}곳, 은행별 중앙 변화 {diff.median():+,.0f} ({pct.median():+.1f}%), 방향 검정 p={p:.4f}')

    # ③ 집중도: 업권 순변화 중 상위 기여 은행 몫
    print('\n## ③ 업권 변화가 소수 은행에 몰렸나')
    result['concentration'] = {}
    for k in ('sb_staff_total', 'sb_branches', 'sb_customers'):
        diff = (y1[k] - y0[k]).rename('diff').to_frame().join(y0[['name', 'size_group_2023']])
        total = diff['diff'].sum()
        top = diff.reindex(diff['diff'].abs().sort_values(ascending=False).index).head(5)
        gains, losses = diff.loc[diff['diff'] > 0, 'diff'], diff.loc[diff['diff'] < 0, 'diff']
        top3_gain_share = float(gains.nlargest(3).sum() / gains.sum()) if len(gains) else None
        result['concentration'][LABELS[k]] = {'total_change': float(total), 'sum_increases': float(gains.sum()),
                                              'sum_decreases': float(losses.sum()), 'top3_share_of_increases': top3_gain_share,
                                              'top5': [{'name': r['name'], 'size_group_2023': r['size_group_2023'], 'change': float(r['diff'])}
                                                       for _, r in top.iterrows()],
                                              'top5_sum': float(top['diff'].sum())}
        print(f'  {LABELS[k]} 업권 순변화 {total:+,.0f} (증가분 합 {gains.sum():+,.0f}, 감소분 합 {losses.sum():+,.0f}). 변화 폭 상위 5곳: '
              + ', '.join(f"{r['name']}({r['size_group_2023']}) {r['diff']:+,.0f}" for _, r in top.iterrows())
              + (f'  | 증가분 중 상위 3곳 몫 {top3_gain_share:.0%}' if top3_gain_share is not None else ''))

    # ④ 규모 그룹별 (2023년 총자산 4분위 고정)
    print('\n## ④ 규모 그룹별 합계 변화 (2023년 총자산 4분위 고정)')
    result['by_size_group'] = {}
    for k in ('sb_staff_total', 'sb_branches', 'sb_customers'):
        g = df.groupby(['size_group_2023', 'fiscal_year'])[k].sum().unstack().reindex(GROUPS)
        result['by_size_group'][LABELS[k]] = {grp: {int(y): float(v) for y, v in row.items()} for grp, row in g.iterrows()}
        print(f'  {LABELS[k]}: ' + ' / '.join(f'{grp} {row[2023]:,.0f}→{row[2025]:,.0f} ({(row[2025] / row[2023] - 1) * 100:+.1f}%)' for grp, row in g.iterrows()))

    # ⑤ 구조 지표 (은행별 중앙값과 방향 검정)
    print('\n## ⑤ 영업 구조 지표 (은행별 중앙값)')
    result['structure'] = {}
    for k, label in (('staff_per_branch', '점포당 임직원(명)'), ('customers_per_staff', '임직원 1인당 거래자(명)'),
                     ('assets_per_staff', '임직원 1인당 총자산(억원)')):
        med = df.groupby('fiscal_year')[k].median()
        p = sign_flip_p(np.log(y1[k] / y0[k]))
        up = int((y1[k] > y0[k]).sum())
        result['structure'][label] = {'median_by_year': {int(y): float(v) for y, v in med.items()},
                                      'banks_increased': up, 'sign_flip_p': p}
        print(f'  {label}: ' + ' → '.join(f'{v:,.1f}' for v in med) + f'  (증가한 은행 {up}/79, 방향 검정 p={p:.4f})')

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
