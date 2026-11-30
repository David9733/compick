"""질문 8에서 쓰는 저축은행 자료 읽기. DB는 읽기 전용으로 연다."""
import duckdb
import pandas as pd

from analysis_common import YEARS


def fisis_table(path):
    with duckdb.connect(str(path), read_only=True) as c:
        return c.execute("""select finance_cd, list_no, account_cd, base_month,
            try_cast(col_a as double) a, try_cast(col_b as double) b from fisis_values
            where (list_no='SE003' and account_cd in ('A','A1','A2','A33','A335','A336','A33A'))
               or (list_no='SE006' and account_cd in ('A13','A2'))
               or (list_no='SE010' and account_cd='E')
               or (list_no='SE019' and account_cd='C')""").fetchdf()


def bank_years(root):
    v = fisis_table(root / 'db/compick_fsb_fisis_v1.duckdb')
    with duckdb.connect(str(root / 'db/compick_finance_fsb_3y.duckdb'), read_only=True) as c:
        names = c.execute('select m.corp_code, m.finance_cd, b.name from bank_fisis_map m join companies b using(corp_code)').fetchdf()
        card = c.execute("""select corp_code, fiscal_year, metric_key, value from metrics
            where metric_key in ('sb_total_assets','sb_staff_total','sb_substandard_ratio','sb_bis_ratio','sb_roa')""").fetchdf()
        status = c.execute('select corp_code, fiscal_year, status from bank_scores').fetchdf()
    def get(list_no, acc, month, col='a'):
        z = v[(v.list_no == list_no) & (v.account_cd == acc) & (v.base_month == month)]
        return z.set_index('finance_cd')[col]
    rows = []
    for y in YEARS:
        m, prev = f'{y}12', f'{y - 1}12'
        d = pd.DataFrame({
            'assets': get('SE003', 'A', m), 'assets_prev': get('SE003', 'A', prev),
            'securities': get('SE003', 'A2', m), 'cash': get('SE003', 'A1', m),
            'loans': get('SE003', 'A33', m), 'loans_prev': get('SE003', 'A33', prev),
            'general_loans': get('SE003', 'A335', m), 'overdraft': get('SE003', 'A336', m), 'other_loans': get('SE003', 'A33A', m),
            'loan_interest': get('SE006', 'A13', m, 'b'), 'fee': get('SE006', 'A2', m, 'b'),
            'exp_ratio': get('SE010', 'E', m), 'delinq': get('SE019', 'C', m)})
        d['year'] = y
        rows.append(d.reset_index().rename(columns={'index': 'finance_cd'}))
    d = pd.concat(rows, ignore_index=True).merge(names, on='finance_cd', how='inner')
    pos = lambda s: s.where(s > 0)
    d['loan_share'] = d.loans / pos(d.assets) * 100
    d['securities_share'] = d.securities / pos(d.assets) * 100
    d['cash_share'] = d.cash / pos(d.assets) * 100
    d['overdraft_share'] = d.overdraft / pos(d.loans) * 100
    d['general_loan_share'] = d.general_loans / pos(d.loans) * 100
    d['other_loan_share'] = d.other_loans / pos(d.loans) * 100
    d['loan_yield'] = d.loan_interest / pos((d.loans + d.loans_prev) / 2) * 100
    d['fee_to_assets'] = d.fee / pos((d.assets + d.assets_prev) / 2) * 100
    wide = card.pivot_table(index=['corp_code', 'fiscal_year'], columns='metric_key', values='value').reset_index()
    d = d.merge(wide, left_on=['corp_code', 'year'], right_on=['corp_code', 'fiscal_year'], how='left')
    d = d.merge(status, left_on=['corp_code', 'year'], right_on=['corp_code', 'fiscal_year'], how='left', suffixes=('', '_s'))
    return d


def load(root):
    yearly = bank_years(root)
    with duckdb.connect(str(root / 'db/compick_finance_fsb_3y.duckdb'), read_only=True) as c:
        w = c.execute("""select corp_code, fiscal_year, metric_key, value from metrics where metric_key in
            ('sb_branches','sb_customers','sb_deposits_total','sb_loans_total','sb_loan_deposit_ratio','sb_small_loan_amount')""").fetchdf()
        small_status = c.execute("select corp_code, fiscal_year, status_ko from metrics where metric_key='sb_small_loan_amount'").fetchdf()
    wide = w.pivot_table(index=['corp_code', 'fiscal_year'], columns='metric_key', values='value').reset_index()
    y = yearly.merge(wide, left_on=['corp_code', 'year'], right_on=['corp_code', 'fiscal_year'], how='left', suffixes=('', '_w'))
    y = y.merge(small_status, left_on=['corp_code', 'year'], right_on=['corp_code', 'fiscal_year'], how='left', suffixes=('', '_st'))
    y['small_loan_share'] = y.sb_small_loan_amount / y.sb_loans_total.where(y.sb_loans_total > 0) * 100
    y['cust_per_branch'] = y.sb_customers / y.sb_branches
    y['cust_per_staff'] = y.sb_customers / y.sb_staff_total
    y['staff_per_branch'] = y.sb_staff_total / y.sb_branches
    y['assets_per_staff'] = y.sb_total_assets / y.sb_staff_total
    return y
