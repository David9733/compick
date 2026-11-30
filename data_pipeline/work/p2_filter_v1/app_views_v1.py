"""Screen-ready tables and views for the front end (규진). Installed into both DuckDB files.

General DB (핀테크 34사), all built on the latest_* views so the screen never hard-codes a year:
  labels            metric_key -> Korean name, unit, display rule, help text, score points
  criteria          the 7 score criteria (data-contract v1 §0)
  status_labels     status -> screen text
  app_company_card  one row per company: profile, 3 criterion scores, 4 axis scores, staff/pay/tenure, NPS, flags
  app_metrics       long table with display text ("12.3%", "1,234.5억원", "확인 안 됨")
  app_trend         size metrics by year for charts (base_year = latest report)
Finance DB (저축은행 79곳, no scores):
  labels, status_labels, app_bank_card (latest year, wide), app_bank_metrics (all years, display text)

Display text is built here once so every screen shows the same wording; numbers stay available raw.
The app_* objects are materialized tables (denormalized for the screen); their definitions are the v_app_* views.
"""
import sys

STATUS_LABELS = [
    ('observed', '값', None), ('explicit_zero', '0', None), ('not_confirmed', '확인 안 됨', 'status_reason을 툴팁으로'),
    ('exempt', '공시 면제', None), ('presumed_exempt', '확인 안 됨(면제 가능)', None),
    ('policy_applied', '값', '팀 정책으로 계산: status_reason을 툴팁으로'),
    ('capital_impaired', '계산 불가(자본잠식)', '자본총계가 0 이하라 비율이 의미 없음'),
    ('scored', '점수', None), ('scored_partial', '부분 점수', '지표 일부로만 계산'), ('withheld', '확인 안 됨', '근거 부족으로 점수 보류'),
]
# metric_key, label, axis, axis_ko, display ('pct' | 'eok' | 'x' | 'count'), higher_is_better, points, help
GENERAL_LABELS = [
    ('revenue_growth', '매출액증가율', 'growth', '성장성', 'pct', True, 9, '(올해 매출 ÷ 작년 매출) − 1'),
    ('asset_growth', '총자산증가율', 'growth', '성장성', 'pct', True, 6, '(올해 자산 ÷ 작년 자산) − 1'),
    ('op_margin', '영업이익률', 'profit', '수익성', 'pct', True, 15, '영업이익 ÷ 매출'),
    ('roa', 'ROA', 'profit', '수익성', 'pct', True, 16, '당기순이익 ÷ 평균총자산'),
    ('equity_ratio', '자기자본비율', 'balance', '재무구조와 유동성', 'pct', True, 19, '자본총계 ÷ 자산총계'),
    ('current_ratio', '유동비율', 'balance', '재무구조와 유동성', 'pct', True, 12, '유동자산 ÷ 유동부채'),
    ('cash_generation', '현금창출력', 'cash', '현금창출력', 'pct', True, 23, '영업활동현금흐름 ÷ 평균총자산 (지급이자 정책 반영)'),
    ('debt_ratio', '부채비율', 'balance', '재무구조와 유동성', 'pct', False, None, '부채총계 ÷ 자본총계. 표시만, 점수 아님'),
    ('equity_ratio_ex_settlement', '자기자본비율(정산금 제외 참고)', 'display', '참고', 'pct', True, None, '자본총계 ÷ (자산총계 − 고객 정산금). 주석으로 정산금이 확인된 결제사만, 점수 아님'),
    ('revenue', '매출액', 'size', '규모', 'eok', True, None, None),
    ('op_income', '영업이익', 'size', '규모', 'eok', True, None, None),
    ('net_income', '당기순이익', 'size', '규모', 'eok', True, None, None),
    ('total_assets', '자산총계', 'size', '규모', 'eok', True, None, None),
    ('total_liabilities', '부채총계', 'size', '규모', 'eok', False, None, None),
    ('total_equity', '자본총계', 'size', '규모', 'eok', True, None, None),
    ('operating_cf', '영업활동현금흐름', 'size', '규모', 'eok', True, None, None),
]
# flag, level ('risk' | 'caution' | 'info'), rule, provisional (threshold not yet confirmed by the team)
FLAG_RULES = [
    ('capital_impairment', 'risk', '자본총계 ≤ 0', False),
    ('operating_loss', 'caution', '기준연도 영업이익 < 0', True),
    ('current_ratio_below_100', 'caution', '유동비율 < 100%', True),
    ('net_loss', 'info', '기준연도 ROA < 0 (E70 적자 표시, 점수 변경 없음)', False),
    ('cash_outflow', 'info', '부분보정 현금창출력 < 0 (E70 현금유출 표시, 점수 변경 없음)', False),
    ('revenue_decline_2y', 'caution', '매출 t-2 > t-1 > t (3개년 모두 값이 있을 때만)', True),
    ('settlement_caution', 'info', '결제, PG, VAN, 송금 분류: 고객 정산금이 부채에 포함', False),
    ('finance_model', 'info', '금융업 모델 회사', False),
    ('nps_small_sample', 'info', '국민연금 12개월 평균 가입자 < 50명: 고용 점수에서 상실률 제외(팀 가정)', True),
    ('nps_workplace_mismatch', 'info', '국민연금 가입자 / 직원 수가 0.8~1.2 밖: 고용 점수에서 상실률 제외(팀 가정)', True),
]
# employees.avg_tenure_method -> screen note (team decisions 2026-10-27)
TENURE_METHODS = [
    ('disclosed', None),
    ('derived_headcount_weighted', '계산값: 회사 합계가 공시되지 않아 남녀 직원 수로 가중평균함'),
    ('disclosed_conflicting_rows', '원문 충돌: 회사가 공시한 합계이지만 남녀별 평균근속으로는 나올 수 없는 값'),
]
# employee_headcount_sources.aggregation_method -> reason (employee_headcount_v1, 승연 approved 2026-10-29)
import employee_headcount_v1
HEADCOUNT_METHODS = sorted(employee_headcount_v1.REASONS.items())
# commute (점수설계서 v3 4.1, 승연 2026-10-28): t = 카카오 대중교통 길찾기 편도 분, score = 100*(zero-t)/(zero-full) clipped 0~100.
# 30/90분 경계와 직선 감점은 팀 가정. 점수는 사용자 출발지로 화면에서 계산하고 DB에는 저장하지 않는다(출발지는 개인정보).
# 고용 v2 화면 표시 규칙 (윤호 확정 패키지 7.5절). 같은 12개월 평균 가입자를 분모로 쓰는 국민연금 숫자 셋은 함께 처리한다
NPS_HIDDEN_TEXT = '국민연금 자료가 회사 전체 인원과 맞지 않아 표시하지 않아요'
NPS_SMALL_TEXT = '명 기준 — 인원이 적어 비교에는 쓰지 않아요'
ONE_PART_TEXT = '한 지표만으로 계산된 점수'
COMMUTE_RULES = [('commute-v3-30-90', 30, 90, '대중교통 편도 30분 이하 100점, 60분 50점, 90분 이상 0점 (직선). '
                  '30분은 2020년 전국 평균 통근 30.8분, 60분 초과는 열악 통근(한국의 사회동향 2025), 90분은 이직의향 연구 경계를 빌린 팀 가정')]
WORKPLACE_DDL = ('CREATE TABLE IF NOT EXISTS workplaces(corp_code VARCHAR PRIMARY KEY, address_raw VARCHAR, address_clean VARCHAR, '
                 'address_status VARCHAR, address_problem VARCHAR, raw_sha256 VARCHAR, FOREIGN KEY(corp_code) REFERENCES companies(corp_code))')
# 저축은행 본점 주소 (v2.10.0, 2026-10-31): 저축은행중앙회 「저축은행 찾기」의 '본점' 점포. 은행당 1행.
# 본점이 정확히 하나로 정해지지 않으면 주소를 NULL로 두고 address_status='missing'과 이유를 남긴다.
# fetched_at은 한국시간(KST) TIMESTAMP (v2.12.0, 2026-11-02 이시욱 검토: VARCHAR였음).
BANK_WORKPLACE_DDL = ('CREATE TABLE IF NOT EXISTS bank_workplaces(corp_code VARCHAR PRIMARY KEY, branch_name VARCHAR, address_raw VARCHAR, '
                      'address_jibun VARCHAR, zip_code VARCHAR, address_status VARCHAR NOT NULL, address_problem VARCHAR, '
                      'source_url VARCHAR, fetched_at TIMESTAMP, raw_sha256 VARCHAR, FOREIGN KEY(corp_code) REFERENCES companies(corp_code))')
CRITERIA = [('company', '회사와 사업 현황', 'quant', 1), ('employment', '고용 안정과 채용 조건', 'quant', 2), ('pay', '급여와 복리후생', 'quant', 3),
            ('commute', '근무지와 출퇴근', 'quant_user_input', 4), ('culture', '조직문화', 'qual', 5), ('worklife', '워라밸', 'qual', 6),
            ('growth_opp', '성장 기회', 'qual', 7)]
MARKET = "CASE c.market WHEN '유가' THEN '코스피' ELSE c.market END"


def display_sql(v, kind, status):
    """SQL expression for the screen text of one value."""
    return f"""CASE WHEN {v} IS NULL THEN coalesce(sl.screen_text, '확인 안 됨')
        WHEN {kind}='pct' THEN printf('%.1f%%', {v}*100)
        WHEN {kind}='eok' THEN format('{{:,.1f}}억원', {v}/1e8)
        WHEN {kind}='eok_raw' THEN format('{{:,.0f}}억원', {v})
        WHEN {kind}='pct_raw' THEN printf('%.2f%%', {v})
        WHEN {kind}='count' THEN format('{{:,.0f}}', {v})
        WHEN starts_with({kind}, 'count_') THEN format('{{:,.0f}}', {v}) || substr({kind}, 7)
        ELSE CAST({v} AS VARCHAR) END"""


# Denormalization: each screen object exists twice. v_app_* is the definition over the normalized tables (source of
# truth); app_* is a real table filled from it at every load, so the screen reads one table with ranks and display text
# already computed. materialize() refuses to finish when a table and its definition differ in any row.
GENERAL_SCREENS = ('app_metrics', 'app_trend', 'app_company_card')
FINANCE_SCREENS = ('app_bank_metrics', 'app_bank_card', 'app_bank_score', 'app_bank_score_items')


def materialize(con, names):
    for name in names:
        kind = con.execute('SELECT table_type FROM information_schema.tables WHERE table_name=?', [name]).fetchone()
        if kind and kind[0] == 'VIEW':
            con.execute(f'DROP VIEW {name}')
        con.execute(f'CREATE OR REPLACE TABLE {name} AS SELECT * FROM v_{name}')
        n_view, n_table = (con.execute(f'SELECT count(*) FROM {x}').fetchone()[0] for x in (f'v_{name}', name))
        diff = con.execute(f'SELECT count(*) FROM ((SELECT * FROM {name} EXCEPT ALL SELECT * FROM v_{name}) '
                           f'UNION ALL (SELECT * FROM v_{name} EXCEPT ALL SELECT * FROM {name}))').fetchone()[0]
        if n_view != n_table or diff:
            raise ValueError(f'{name}: materialized table differs from v_{name} ({n_table} vs {n_view} rows, {diff} differing)')


# Code tables are parents of declared foreign keys (db_store_v1, fin_v2), so they are never dropped or replaced:
# CODE_DDL creates them once, sync_code_table() upserts the rows and removes only rows nothing refers to any more.
CODE_DDL = {
    'status_labels': ('CREATE TABLE IF NOT EXISTS status_labels(status VARCHAR PRIMARY KEY, screen_text VARCHAR, tooltip VARCHAR)', 1),
    'metric_labels': ('CREATE TABLE IF NOT EXISTS metric_labels(metric_key VARCHAR PRIMARY KEY, label VARCHAR, display VARCHAR, higher_is_better BOOLEAN)', 1),
    'metric_roles': ('CREATE TABLE IF NOT EXISTS metric_roles(metric_key VARCHAR, axis VARCHAR, axis_ko VARCHAR, points INTEGER, help VARCHAR, '
                     'PRIMARY KEY(metric_key, axis), FOREIGN KEY(metric_key) REFERENCES metric_labels(metric_key))', 2),
    'flag_rules': ('CREATE TABLE IF NOT EXISTS flag_rules(flag VARCHAR PRIMARY KEY, level VARCHAR, rule VARCHAR, provisional BOOLEAN)', 1),
    'tenure_methods': ('CREATE TABLE IF NOT EXISTS tenure_methods(method VARCHAR PRIMARY KEY, note VARCHAR)', 1),
    'headcount_methods': ('CREATE TABLE IF NOT EXISTS headcount_methods(method VARCHAR PRIMARY KEY, reason VARCHAR)', 1),
    'commute_rules': ('CREATE TABLE IF NOT EXISTS commute_rules(rule_version VARCHAR PRIMARY KEY, full_min INTEGER, zero_min INTEGER, note VARCHAR)', 1),
    'criteria': ('CREATE TABLE IF NOT EXISTS criteria(criterion VARCHAR PRIMARY KEY, name VARCHAR, kind VARCHAR, sort_order INTEGER)', 1),
}


def sync_code_table(con, name, rows):
    """Make code table `name` hold exactly `rows`, in place. A removed row that data still refers to raises (FK)."""
    ddl, nk = CODE_DDL[name]
    con.execute(ddl)
    cols = [r[0] for r in con.execute(f"SELECT column_name FROM information_schema.columns WHERE table_name='{name}' ORDER BY ordinal_position").fetchall()]
    if rows and len(cols) != len(rows[0]):
        raise ValueError(f'{name}: stored table has columns {cols}; rebuild the DB file for this code version')
    keys, rest = cols[:nk], cols[nk:]
    upd = ', '.join(f'{c}=excluded.{c}' for c in rest)
    con.executemany(f"INSERT INTO {name} VALUES ({','.join('?' * len(cols))}) ON CONFLICT ({', '.join(keys)}) DO UPDATE SET {upd}", rows)
    want = {tuple(r[:nk]) for r in rows}
    for old in con.execute(f"SELECT {', '.join(keys)} FROM {name}").fetchall():
        if tuple(old) not in want:
            con.execute(f"DELETE FROM {name} WHERE {' AND '.join(f'{k}=?' for k in keys)}", list(old))


def _general_label_rows():
    rows = [r for r in GENERAL_LABELS] + [('op_margin', '영업이익률', 'display', '추이', 'pct', True, None, '영업이익 ÷ 매출 (지난 연도)'),
                                          ('debt_ratio', '부채비율', 'display', '추이', 'pct', False, None, '부채총계 ÷ 자본총계 (지난 연도)')]
    # metric_key -> name, display rule, direction;  (metric_key, axis) -> group name, points, help.  labels is their join.
    names = {}
    for k, label, _a, _ako, disp, hib, _pts, _h in rows:
        if names.setdefault(k, (label, disp, hib)) != (label, disp, hib):
            raise ValueError(f'label table: {k} has two names/display rules')
    return [(k,) + v for k, v in names.items()], [(k, a, ako, pts, h) for k, _l, a, ako, _d, _hb, pts, h in rows]


def install_codes_finance(con):
    """Code tables the finance data tables refer to. Call before creating those tables."""
    sync_code_table(con, 'status_labels', STATUS_LABELS)


def install_codes_general(con):
    """Code tables the general store tables refer to (db_store_v1.DDL). Call before creating those tables."""
    install_codes_finance(con)
    names, roles = _general_label_rows()
    con.execute(CODE_DDL['metric_labels'][0])
    con.execute(CODE_DDL['metric_roles'][0])
    # parents first for inserts; a removed label goes only after its roles are gone
    keep = {r[0] for r in names}
    sync_code_table(con, 'metric_labels', names + [r for r in con.execute('SELECT * FROM metric_labels').fetchall() if r[0] not in keep])
    sync_code_table(con, 'metric_roles', roles)
    sync_code_table(con, 'metric_labels', names)
    for name, rows in (('flag_rules', FLAG_RULES), ('tenure_methods', TENURE_METHODS), ('headcount_methods', HEADCOUNT_METHODS), ('commute_rules', COMMUTE_RULES), ('criteria', CRITERIA)):
        sync_code_table(con, name, rows)


def install_general(con):
    install_codes_general(con)
    con.execute('DROP VIEW IF EXISTS labels')
    con.execute('''CREATE OR REPLACE VIEW labels AS SELECT r.metric_key, n.label, r.axis, r.axis_ko, n.display, n.higher_is_better, r.points, r.help
                   FROM metric_roles r JOIN metric_labels n USING(metric_key)''')
    # workplaces survives reloads (filled by commute_v1/load_workplaces_v1.py)
    con.execute(WORKPLACE_DDL)
    con.execute(f"""CREATE OR REPLACE VIEW v_app_metrics AS
        SELECT m.corp_code, c.name, m.base_year, m.fiscal_year, m.metric_key, l.label, m.axis, l.axis_ko, l.points, l.higher_is_better,
               m.value, d.unit, {display_sql('m.value', 'l.display', 'm.status')} AS display_text,
               m.status, sl.screen_text AS status_text, m.status_reason, l.help, m.source_name, m.rcept_no, src.url AS source_url
        FROM latest_metrics m JOIN companies c USING(corp_code)
        JOIN labels l ON l.metric_key=m.metric_key AND l.axis=m.axis
        JOIN metric_defs d ON d.metric_key=m.metric_key
        LEFT JOIN filings src ON src.rcept_no=m.rcept_no
        LEFT JOIN status_labels sl ON sl.status=m.status""")
    con.execute("""CREATE OR REPLACE VIEW v_app_trend AS
        SELECT corp_code, name, fiscal_year, metric_key, label, value, display_text, status, status_text, status_reason
        FROM v_app_metrics WHERE axis IN ('size','display') OR (axis IN ('profit','balance') AND metric_key IN ('op_margin','debt_ratio'))
        ORDER BY corp_code, metric_key, fiscal_year""")
    con.execute(f"""CREATE OR REPLACE VIEW v_app_company_card AS
        WITH s AS (SELECT x.corp_code, x.fiscal_year,
                     max(x.score) FILTER (WHERE x.criterion='company') AS company_score, max(x.status) FILTER (WHERE x.criterion='company') AS company_status,
                     max(x.score) FILTER (WHERE x.criterion='employment') AS employment_score, max(x.status) FILTER (WHERE x.criterion='employment') AS employment_status,
                     max(x.score) FILTER (WHERE x.criterion='pay') AS pay_score, max(x.status) FILTER (WHERE x.criterion='pay') AS pay_status,
                     max(k.ref_n) FILTER (WHERE x.criterion='company') AS company_ref_n,
                     max(u.rule_version) FILTER (WHERE x.criterion='company') AS rule_version
                   FROM latest_scores x LEFT JOIN score_runs u USING(fiscal_year, criterion) LEFT JOIN score_ref_n k USING(fiscal_year, criterion)
                   GROUP BY x.corp_code, x.fiscal_year),
             ax AS (SELECT corp_code, fiscal_year,
                     max(value) FILTER (WHERE component='growth') AS axis_growth, max(value) FILTER (WHERE component='profit') AS axis_profit,
                     max(value) FILTER (WHERE component='balance') AS axis_balance, max(value) FILTER (WHERE component='cash') AS axis_cash
                   FROM score_components WHERE criterion='company' AND kind='axis' GROUP BY corp_code, fiscal_year),
             mt AS (SELECT base_year AS fiscal_year, max(value) FILTER (WHERE key='ref_group') AS ref_group,
                     max(value) FILTER (WHERE key='salary_note') AS salary_note, max(value) FILTER (WHERE key='nps_note') AS nps_note
                   FROM meta GROUP BY base_year),
             f AS (SELECT x.corp_code, list(x.flag ORDER BY CASE r.level WHEN 'risk' THEN 0 WHEN 'caution' THEN 1 ELSE 2 END, x.flag) AS flags, list(t.message ORDER BY CASE r.level WHEN 'risk' THEN 0 WHEN 'caution' THEN 1 ELSE 2 END, x.flag) AS flag_messages,
                          list(r.level ORDER BY CASE r.level WHEN 'risk' THEN 0 WHEN 'caution' THEN 1 ELSE 2 END, x.flag) AS flag_levels, count(*) FILTER (WHERE r.level IN ('risk','caution')) AS n_warnings
                   FROM latest_flags x LEFT JOIN flag_rules r USING(flag) LEFT JOIN flag_texts t USING(fiscal_year, flag) GROUP BY x.corp_code),
             rk AS (SELECT corp_code, criterion, rank() OVER (PARTITION BY fiscal_year, criterion ORDER BY score DESC) AS rnk,
                          count(score) OVER (PARTITION BY fiscal_year, criterion) AS n
                   FROM latest_scores WHERE score IS NOT NULL AND status='scored'),  -- a partial score is shown but not ranked
             ec AS (SELECT corp_code, fiscal_year, count(value) AS n_parts FROM score_components
                   WHERE criterion='employment' AND kind='axis' GROUP BY corp_code, fiscal_year),
             r AS (SELECT m.corp_code, max(m.rcept_no) AS rcept_no, max(src.url) AS source_url FROM latest_metrics m
                   LEFT JOIN filings src ON src.rcept_no=m.rcept_no WHERE m.axis<>'size' GROUP BY m.corp_code)
        SELECT c.corp_code, c.stock_code, c.name, c.persona, c.model, {MARKET} AS market, c.industry_name, c.products, mt.ref_group,
               s.fiscal_year,
               s.company_score, s.company_status, s.employment_score, s.employment_status, s.pay_score, s.pay_status, s.company_ref_n, s.rule_version,
               ax.axis_growth, ax.axis_profit, ax.axis_balance, ax.axis_cash,
               e.staff_total, e.regular, CASE WHEN e.contract_derived=1 THEN e.staff_total - e.regular ELSE e.contract END AS contract, e.contract_derived, e.avg_tenure_years, e.avg_salary, mt.salary_note,
               n.nps_match_status, n.avg_members_12m AS nps_avg_members_12m, n.loss_rate_12m AS nps_loss_rate_12m,
               n.new_rate_12m AS nps_new_rate_12m, n.net_growth_12m AS nps_net_growth_12m, n.latest_ym AS nps_latest_ym, n.status AS nps_status, mt.nps_note,
(SELECT rnk FROM rk WHERE rk.corp_code=c.corp_code AND criterion='company') AS company_rank,
               (SELECT n FROM rk WHERE rk.corp_code=c.corp_code AND criterion='company') AS company_rank_n,
               CASE WHEN s.company_score IS NULL THEN '확인 안 됨'
                    ELSE (SELECT printf('핀테크 %d곳 중 %d위 (%s %d%%)', n, rnk, CASE WHEN 2*rnk <= n+1 THEN '상위' ELSE '하위' END,
                                CAST(ceil(100.0*CASE WHEN 2*rnk <= n+1 THEN rnk ELSE n-rnk+1 END/n) AS INTEGER))
                          FROM rk WHERE rk.corp_code=c.corp_code AND criterion='company') END AS company_rank_text,
               (SELECT rnk FROM rk WHERE rk.corp_code=c.corp_code AND criterion='employment') AS employment_rank,
               (SELECT n FROM rk WHERE rk.corp_code=c.corp_code AND criterion='employment') AS employment_rank_n,
               CASE WHEN s.employment_score IS NULL THEN '확인 안 됨'
                    WHEN s.employment_status='scored_partial' THEN printf('부분 점수(요소 %d개, 순위 제외)', ec.n_parts)
                    ELSE (SELECT printf('핀테크 %d곳 중 %d위 (%s %d%%)', n, rnk, CASE WHEN 2*rnk <= n+1 THEN '상위' ELSE '하위' END,
                                CAST(ceil(100.0*CASE WHEN 2*rnk <= n+1 THEN rnk ELSE n-rnk+1 END/n) AS INTEGER))
                          FROM rk WHERE rk.corp_code=c.corp_code AND criterion='employment') END AS employment_rank_text,
               (SELECT rnk FROM rk WHERE rk.corp_code=c.corp_code AND criterion='pay') AS pay_rank,
               (SELECT n FROM rk WHERE rk.corp_code=c.corp_code AND criterion='pay') AS pay_rank_n,
               CASE WHEN s.pay_score IS NULL THEN '확인 안 됨'
                    ELSE (SELECT printf('핀테크 %d곳 중 %d위 (%s %d%%)', n, rnk, CASE WHEN 2*rnk <= n+1 THEN '상위' ELSE '하위' END,
                                CAST(ceil(100.0*CASE WHEN 2*rnk <= n+1 THEN rnk ELSE n-rnk+1 END/n) AS INTEGER))
                          FROM rk WHERE rk.corp_code=c.corp_code AND criterion='pay') END AS pay_rank_text,
               coalesce(f.flags, []) AS flags, coalesce(f.flag_messages, []) AS flag_messages,
               coalesce(f.flag_levels, []) AS flag_levels, coalesce(f.n_warnings, 0) AS n_warnings,
               r.rcept_no, r.source_url, e.avg_tenure_method, tm.note AS avg_tenure_note,
               w.address_clean AS workplace_address, w.address_status AS workplace_address_status,
               CASE WHEN e.staff_total > 0 THEN coalesce(1 - (CASE WHEN e.contract_derived=1 THEN e.staff_total - e.regular ELSE e.contract END) / e.staff_total,
                                                       e.regular / e.staff_total) END AS employment_regular_ratio,
               ec.n_parts AS employment_n_parts, CASE WHEN ec.n_parts=1 THEN '{ONE_PART_TEXT}' END AS employment_parts_note,
               CASE WHEN list_contains(coalesce(f.flags, []), 'nps_workplace_mismatch') THEN '{NPS_HIDDEN_TEXT}'
                    WHEN list_contains(coalesce(f.flags, []), 'nps_small_sample') THEN '가입자 ' || CAST(round(n.avg_members_12m) AS INTEGER) || '{NPS_SMALL_TEXT}'
                    END AS nps_display_note,
               CASE WHEN NOT list_contains(coalesce(f.flags, []), 'nps_workplace_mismatch') THEN n.loss_rate_12m END AS nps_show_loss_rate_12m,
               CASE WHEN NOT list_contains(coalesce(f.flags, []), 'nps_workplace_mismatch') THEN n.new_rate_12m END AS nps_show_new_rate_12m,
               CASE WHEN NOT list_contains(coalesce(f.flags, []), 'nps_workplace_mismatch') THEN n.net_growth_12m END AS nps_show_net_growth_12m,
               CASE WHEN NOT list_contains(coalesce(f.flags, []), 'nps_workplace_mismatch') AND n.net_growth_12m IS NOT NULL THEN greatest(n.net_growth_12m, 0) END AS nps_show_hire_growth_12m,
               CASE WHEN NOT list_contains(coalesce(f.flags, []), 'nps_workplace_mismatch') AND n.new_rate_12m IS NOT NULL AND n.loss_rate_12m IS NOT NULL THEN least(n.new_rate_12m, n.loss_rate_12m) END AS nps_show_hire_replace_12m
        FROM companies c LEFT JOIN s USING(corp_code) LEFT JOIN ax ON ax.corp_code=c.corp_code AND ax.fiscal_year=s.fiscal_year
        LEFT JOIN mt ON mt.fiscal_year=s.fiscal_year LEFT JOIN latest_employees e USING(corp_code)
        LEFT JOIN latest_nps n USING(corp_code) LEFT JOIN f USING(corp_code) LEFT JOIN r USING(corp_code)
        LEFT JOIN tenure_methods tm ON tm.method=e.avg_tenure_method LEFT JOIN workplaces w ON w.corp_code=c.corp_code
        LEFT JOIN ec ON ec.corp_code=c.corp_code AND ec.fiscal_year=s.fiscal_year""")

    materialize(con, GENERAL_SCREENS)

BANK_CARD_TEXT = ('sb_small_loan_amount', 'sb_small_loan_delinquency')
# 셀 수 있는 값도 단위를 붙인다: 299명, 3개 (v2.4.0, 승연 결정). count_<단위>의 뒤가 그대로 붙는다
BANK_DISPLAY = {'억원': 'eok_raw', '%': 'pct_raw', '명': 'count_명', '개': 'count_개', '좌': 'count_좌'}


def install_finance(con):
    install_codes_finance(con)
    disp = ' '.join(f"WHEN '{u}' THEN '{d}'" for u, d in BANK_DISPLAY.items())
    con.execute(f"CREATE OR REPLACE VIEW labels AS SELECT metric_key, label, unit, CASE unit {disp} ELSE 'raw' END AS display FROM metric_defs")
    con.execute(f"""CREATE OR REPLACE VIEW v_app_bank_metrics AS
        SELECT m.corp_code, c.name, m.fiscal_year, m.metric_key, l.label, m.value, l.unit, {display_sql('m.value', 'l.display', 'sm.status')} AS display_text,
               sm.status, sl.screen_text AS status_text, m.status_reason, fl.period_title, src.source_file
        FROM metrics m JOIN companies c USING(corp_code) JOIN labels l USING(metric_key) JOIN status_map sm USING(status_ko)
        LEFT JOIN filings fl ON fl.corp_code=m.corp_code AND fl.fiscal_year=m.fiscal_year
        LEFT JOIN sources src ON src.fiscal_year=m.fiscal_year
        LEFT JOIN status_labels sl ON sl.status=sm.status""")
    keys = [k for k, in con.execute('SELECT metric_key FROM labels ORDER BY 1').fetchall()]
    # values only (규진 2026-10-28): the screen adds the unit in Python; a NULL's reason is status_text in app_bank_metrics.
    # The two small-loan metrics keep their text (승연 2026-10-28): their NULLs mean 공시 면제 or 확인 안 됨(면제 가능).
    cols = ',\n'.join(f"max(value) FILTER (WHERE metric_key='{k}') AS {k}"
                       + (f", max(display_text) FILTER (WHERE metric_key='{k}') AS {k}_text" if k in BANK_CARD_TEXT else '') for k in keys)
    install_bank_score(con)
    hr_screens = ('app_bank_employment',) if install_bank_hr(con) else ()
    con.execute(BANK_WORKPLACE_DDL)
    con.execute(f"""CREATE OR REPLACE VIEW v_app_bank_card AS
        WITH card AS (SELECT corp_code, name, fiscal_year, {cols}
                      FROM v_app_bank_metrics WHERE fiscal_year=(SELECT max(fiscal_year) FROM metrics) GROUP BY corp_code, name, fiscal_year)
        SELECT card.*, s.score AS bank_score, s.status AS bank_score_status, s.status_text AS bank_score_status_text,
               s.status_reason AS bank_score_reason, s.score_rank AS bank_score_rank, s.rank_n AS bank_score_rank_n,
               s.rank_text AS bank_score_rank_text, s.area_profitability AS bank_area_profitability, s.area_asset_quality AS bank_area_asset_quality,
               s.area_capital AS bank_area_capital, s.area_liquidity AS bank_area_liquidity, s.deficit AS bank_deficit, s.rule_version AS bank_rule_version,
               w.address_raw AS workplace_address, coalesce(w.address_status, 'missing') AS workplace_address_status, w.branch_name AS workplace_branch
        FROM card LEFT JOIN v_app_bank_score s ON s.corp_code=card.corp_code AND s.fiscal_year=card.fiscal_year
        LEFT JOIN bank_workplaces w ON w.corp_code=card.corp_code""")
    materialize(con, FINANCE_SCREENS + hr_screens)


# 저축은행 고용 참고점수 H4와 급여 점수 (v2.11.0, 2026-11-01 팀 결정, 적재 bank_employment_v1/load_bank_employment_v1.py).
# H4: S = 100 × B × min(A×T, P). A·B·T·P·R·산식 점수·묶인 규칙과 급여 백분위 분모는 저장하지 않고 여기서 계산한다.
# employment_score는 공개 규칙(보류 이유 없음, history hold 아님)을 통과한 점수만 담는다. 급여는 공시 평균급여가 아니다.
BANK_HR_STATUS_TEXT = (('scored', '직원 현황 · H4 참고점수'), ('held', '직원 현황 · 점수 보류'))


def install_bank_hr(con):
    if not con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name='bank_employment_scores'").fetchone()[0]:
        return False
    st = ' '.join(f"WHEN '{k}' THEN '{v}'" for k, v in BANK_HR_STATUS_TEXT)
    con.execute(f"""CREATE OR REPLACE VIEW v_app_bank_employment AS
        WITH h AS (
            SELECT i.*, r.rule_version, r.alpha, r.half_rate,
                   1 - r.alpha * (1 - i.current_regular / i.current_staff) AS a_contract,
                   pow(2, -i.exit_rate / r.half_rate) AS b_exit,
                   least(i.current_staff / i.previous_staff, 1.0) AS t_staff,
                   1 - greatest(i.previous_regular - i.current_regular, 0) / i.previous_staff AS p_regular_loss,
                   i.current_regular / i.current_staff AS regular_ratio
            FROM bank_employment_inputs i JOIN bank_employment_scores s USING(corp_code) JOIN bank_employment_rules r USING(rule_version)),
        p AS (
            SELECT e.*, ps.rule_version AS pay_rule_version, pr.label AS pay_label, ps.status AS pay_status, ps.status_reason AS pay_status_reason,
                   ps.score AS pay_score,
                   CASE WHEN e.est_annual_pay_manwon IS NOT NULL THEN 100.0 * (
                        count(*) FILTER (WHERE true) OVER (PARTITION BY ps.rule_version ORDER BY e.est_annual_pay_manwon RANGE BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
                        + 0.5 * count(*) OVER (PARTITION BY ps.rule_version, e.est_annual_pay_manwon))
                        / count(e.est_annual_pay_manwon) OVER (PARTITION BY ps.rule_version) END AS pay_score_check,
                   count(e.est_annual_pay_manwon) OVER (PARTITION BY ps.rule_version) AS pay_ref_n
            FROM bank_pay_estimates e JOIN bank_pay_scores ps USING(corp_code) JOIN bank_pay_rules pr ON pr.rule_version=ps.rule_version)
        SELECT h.corp_code, c.name, m.finance_cd, h.period_previous, h.period_current, h.previous_staff, h.current_staff,
               h.previous_regular, h.current_regular, h.regular_ratio, h.exit_rate, h.raw_exit_text, h.hire_count, h.exit_count, h.exit_label,
               h.rule_version, h.alpha, h.half_rate, h.a_contract, h.b_exit, h.t_staff, h.p_regular_loss,
               least(h.a_contract * h.t_staff, h.p_regular_loss) AS stock_support,
               CASE WHEN h.a_contract * h.t_staff <= h.p_regular_loss THEN 'contract_and_total_staff' ELSE 'regular_count_ceiling' END AS binding_stock_rule,
               100 * h.b_exit * least(h.a_contract * h.t_staff, h.p_regular_loss) AS formula_score,
               s.status AS employment_status, CASE s.status {st} END AS employment_status_text, s.status_reason AS employment_status_reason,
               s.score AS employment_score, s.h3_score_reference,
               p.pay_rule_version, p.pay_label, p.est_annual_pay_manwon, p.nps_ym, p.nps_members, p.nps_workplace,
               p.pay_status, p.pay_status_reason, p.pay_score, p.pay_score_check, p.pay_ref_n
        FROM h JOIN bank_employment_scores s ON s.corp_code=h.corp_code AND s.rule_version=h.rule_version
        JOIN companies c ON c.corp_code=h.corp_code
        LEFT JOIN bank_fisis_map m ON m.corp_code=h.corp_code
        LEFT JOIN p ON p.corp_code=h.corp_code""")
    return True


# 저축은행 점수 v0.2 (savings-yunho-v0.2, 최종안 2026-10-29). 순위·적자·대출 비율·BIS 최저기준·문구는 여기서 계산한다.
BANK_STATUS_TEXT = (('scored', '점수 계산'), ('withheld', '비교 보류: 대출금이 총자산의 30% 미만이라 점수·순위 없이 값만 보여 줘요'),
                    ('held', '자료가 모자라 점수를 비워 뒀어요'))


def install_bank_score(con):
    if not con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name='bank_scores'").fetchone()[0]:
        return
    st = ' '.join(f"WHEN '{k}' THEN '{v}'" for k, v in BANK_STATUS_TEXT)
    con.execute(f"""CREATE OR REPLACE VIEW v_app_bank_score AS
        SELECT b.corp_code, c.name, b.fiscal_year, b.rule_version, b.status, CASE b.status {st} END AS status_text, b.status_reason, b.score,
               CASE WHEN b.status='scored' THEN rank() OVER (PARTITION BY b.fiscal_year, b.status='scored' ORDER BY round(b.score, 10) DESC) END AS score_rank,
               count(*) FILTER (WHERE b.status='scored') OVER (PARTITION BY b.fiscal_year) AS rank_n,
               CASE WHEN b.status='scored' THEN printf('같은 해 저축은행 %d곳 중 %d위', count(*) FILTER (WHERE b.status='scored') OVER (PARTITION BY b.fiscal_year),
                    rank() OVER (PARTITION BY b.fiscal_year, b.status='scored' ORDER BY round(b.score, 10) DESC)) END AS rank_text,
               b.area_profitability, b.area_asset_quality, b.area_capital, b.area_liquidity,
               coalesce(r.value < 0, false) AS deficit, b.loan_won / b.total_assets_won AS loan_ratio,
               CASE WHEN b.total_assets_won >= 1e12 THEN 8.0 ELSE 7.0 END AS bis_floor
        FROM bank_scores b JOIN companies c USING(corp_code)
        LEFT JOIN bank_score_components r ON r.corp_code=b.corp_code AND r.fiscal_year=b.fiscal_year AND r.component='roa'""")
    con.execute("""CREATE OR REPLACE VIEW v_app_bank_score_items AS
        SELECT x.corp_code, x.fiscal_year, x.component, i.kind, i.label, i.unit, w.area, a.area_label,
               a.area_weight / count(*) OVER (PARTITION BY x.corp_code, x.fiscal_year, w.area) AS weight, i.higher_is_better,
               x.value, x.percentile, x.missing_reason,
               CASE WHEN x.value IS NULL THEN NULL WHEN x.value < 0 THEN '△' || format('{:,.2f}', abs(x.value)) || i.unit
                    ELSE format('{:,.2f}', x.value) || i.unit END AS display_text
        FROM bank_score_components x JOIN bank_score_items i USING(component) JOIN bank_scores b USING(corp_code, fiscal_year)
        LEFT JOIN bank_score_weights w ON w.rule_version=b.rule_version AND w.component=x.component
        LEFT JOIN bank_score_areas a ON a.rule_version=w.rule_version AND a.area=w.area""")


if __name__ == '__main__':
    import duckdb
    kind, path = sys.argv[1], sys.argv[2]
    con = duckdb.connect(path)
    (install_general if kind == 'general' else install_finance)(con)
    con.close()
    print('installed', kind, path)
