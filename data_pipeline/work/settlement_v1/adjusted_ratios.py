"""Reference ratios with confirmed customer settlement money removed (not used for scoring).

Assumption: settlement money S sits in current liabilities and the matching funds sit in current assets,
so S is removed from assets, current assets, liabilities and current liabilities alike:
  equity ratio'  = E / (A - S)        current ratio' = (CA - S) / (CL - S)
Removing the same S from both sides of the current ratio pulls it away from 1: a ratio below 100% gets lower.
So settlement money flatters a sub-100% current ratio; it cannot explain a current-ratio warning.
Only cells with status 'confirmed' are adjusted; others keep the reported ratio.
Re-ranks the 34 firms with the adjusted values and reports how the balance-area gap changes.
Usage: python3 adjusted_ratios.py <db> <raw_dir>
"""
import json
import sys
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'p2_filter_v1'))
from p2_scores_v1 import midrank, POINTS  # noqa: E402

METRIC = {'g': 'revenue_growth', 'a': 'asset_growth', 'p': 'op_margin', 'r': 'roa', 'e': 'equity_ratio', 'q': 'current_ratio', 'c': 'cash_generation'}
IDS = {'A': 'ifrs-full_Assets', 'E': 'ifrs-full_Equity', 'CA': 'ifrs-full_CurrentAssets', 'CL': 'ifrs-full_CurrentLiabilities'}


def bs_values(raw, cc, year):
    rows = json.loads((Path(raw) / 'fs' / f'{cc}_{year}_OFS.json').read_text())['list']
    out = {}
    for k, aid in IDS.items():
        vals = {int(r['thstrm_amount'].replace(',', '')) for r in rows if r.get('sj_div') == 'BS' and r['account_id'] == aid and r.get('thstrm_amount')}
        if len(vals) != 1:
            raise ValueError(f'{cc}: {aid} has {len(vals)} distinct values')
        out[k] = vals.pop()
    return out


def scores(values):
    """values: {cc: {metric_key: value}} -> {cc: (score, balance_axis)} using the production midrank and points."""
    per = {m: midrank({cc: v.get(m) for cc, v in values.items()}) for m in METRIC.values()}
    out = {}
    for cc in values:
        pts = {METRIC[k]: POINTS[k] for k in METRIC}
        if any(per[m][cc] is None for m in pts):
            out[cc] = (None, None)
            continue
        bal = (per['equity_ratio'][cc] * pts['equity_ratio'] + per['current_ratio'][cc] * pts['current_ratio']) / (pts['equity_ratio'] + pts['current_ratio'])
        out[cc] = (sum(per[m][cc] * p for m, p in pts.items()) / 100, bal)
    return out


def median(xs):
    xs = sorted(x for x in xs if x is not None)
    return (xs[(len(xs) - 1) // 2] + xs[len(xs) // 2]) / 2


def main(db, raw):
    cells = json.loads((HERE / 'settlement_cells_v1.json').read_text())
    con = duckdb.connect(db, read_only=True)
    names = dict(con.execute('select corp_code, name from companies').fetchall())
    year = con.execute('select max(base_year) from loads').fetchone()[0]
    vals = {}
    for cc, mk, v in con.execute("select corp_code, metric_key, value from metrics where fiscal_year=base_year and axis in ('growth','profit','balance','cash')").fetchall():
        vals.setdefault(cc, {})[mk] = v
    settle = {cc for (cc,) in con.execute("select corp_code from flags where flag='settlement_caution'").fetchall()}
    adjusted = {cc: dict(v) for cc, v in vals.items()}
    rows = []
    for c in cells['cells']:
        if c['status'] != 'confirmed':
            continue
        cc, s = c['corp_code'], c['amount'] * 1000
        b = bs_values(raw, cc, year)
        check_e, check_q = b['E'] / b['A'], b['CA'] / b['CL']
        if abs(check_e - vals[cc]['equity_ratio']) > 1e-9 or abs(check_q - vals[cc]['current_ratio']) > 1e-9:
            raise ValueError(f'{cc}: API balance sheet does not reproduce the DB ratios')
        if not (s < b['CL'] and s < b['CA']):
            raise ValueError(f'{cc}: settlement money exceeds current assets or liabilities')
        e2, q2 = b['E'] / (b['A'] - s), (b['CA'] - s) / (b['CL'] - s)
        adjusted[cc]['equity_ratio'], adjusted[cc]['current_ratio'] = e2, q2
        rows.append({'corp_code': cc, 'name': names[cc], 'settlement_eok': round(s / 1e8), 'share_of_liabilities': round(s / (b['A'] - b['E']), 3),
                     'equity_ratio': round(check_e, 4), 'equity_ratio_adj': round(e2, 4), 'current_ratio': round(check_q, 4), 'current_ratio_adj': round(q2, 4)})
    before, after = scores(vals), scores(adjusted)
    # variant: equity ratio only (needs no assumption about where the matching funds sit)
    eq_only = {cc: {**v, 'current_ratio': vals[cc]['current_ratio']} for cc, v in adjusted.items()}
    after_eq = scores(eq_only)
    for r in rows:
        cc = r['corp_code']
        r.update(balance_before=round(before[cc][1], 1), balance_after=round(after[cc][1], 1), balance_after_equity_only=round(after_eq[cc][1], 1),
                 score_before=round(before[cc][0], 1), score_after=round(after[cc][0], 1), score_after_equity_only=round(after_eq[cc][0], 1))
    def rank(sc):
        order = sorted(((v[0], k) for k, v in sc.items() if v[0] is not None), reverse=True)
        return {k: i + 1 for i, (_, k) in enumerate(order)}
    rb, ra, re_ = rank(before), rank(after), rank(after_eq)
    for r in rows:
        r.update(rank_before=rb[r['corp_code']], rank_after=ra[r['corp_code']], rank_after_equity_only=re_[r['corp_code']])
    groups = []
    for label, members in (('결제와 정산 14', [k for k in vals if k in settle]), (f'정산금 확인 {len(rows)}', [r['corp_code'] for r in rows]), ('그 외 20', [k for k in vals if k not in settle])):
        groups.append({'group': label, 'n': len(members),
                       'balance_before': round(median(before[k][1] for k in members), 1), 'balance_after': round(median(after[k][1] for k in members), 1),
                       'balance_after_equity_only': round(median(after_eq[k][1] for k in members), 1),
                       'score_before': round(median(before[k][0] for k in members), 1), 'score_after': round(median(after[k][0] for k in members), 1),
                       'score_after_equity_only': round(median(after_eq[k][0] for k in members), 1)})
    moved = sorted(((ra[k] - rb[k], names[k], rb[k], ra[k]) for k in rb if k in ra and ra[k] != rb[k]), key=lambda t: abs(t[0]), reverse=True)
    out = {'meta': {'rule': __doc__.splitlines()[0], 'fiscal_year': year, 'confirmed': len(rows),
                    'not_confirmed': sum(c['status'] == 'not_confirmed' for c in cells['cells']), 'not_found': sum(c['status'] == 'not_found' for c in cells['cells'])},
           'firms': rows, 'groups': groups, 'rank_moves': [{'name': n, 'before': b_, 'after': a_, 'move': -m} for m, n, b_, a_ in moved]}
    (HERE / 'adjusted_results_v1.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
