"""Year-stacked DuckDB store for the P2 general cohort, normalized to 3NF (schema p2-store-v2).

Every load is one base_year (the 사업보고서 기준연도 that produced it). Rows from different loads never
overwrite each other: metrics are keyed by (corp_code, base_year, fiscal_year, metric_key, axis), so a 2024 value
reported as a comparative in the FY2025 report and again in the FY2026 report are kept apart.
Scores, employees, nps and flags are keyed by fiscal_year (= base_year); percentiles only exist inside one base_year.

Normalization (each non-key fact is stored once, where its key determines it):
  companies         corp_code -> name, market, industry ... (newest base_year wins)
  company_years     (corp_code, base_year) -> fs_div
  filings           rcept_no -> url        metrics/employees keep (rcept_no, source_name): which filing, which part
  metric_defs       metric_key -> unit
  score_rules       rule_version -> weights_note
  score_runs        (fiscal_year, criterion) -> rule_version
  scores            (corp_code, fiscal_year, criterion) -> score, status
  score_components  (corp_code, fiscal_year, criterion, kind, component) -> value     kind = axis | metric | e70_t | e70_g | e70_r
  score_calibration (fiscal_year, rule_version, metric_key) -> median, s, h             E70 연도별 고정 보정값 (참조 회사 수 n = score_ref_n)
  flag_texts        (fiscal_year, flag) -> message;  flags keep (corp_code, fiscal_year, flag)
  meta              (base_year, key) -> value; also holds ref_group, salary_note, nps_note of that year
  employees.contract holds only the disclosed count; a count derived as staff_total - regular is computed in the view
  employee_headcount_sources  (corp_code, fiscal_year) -> the DART HTML 합계 row behind employees.regular/contract
                    (employee_headcount_v1); aggregation_method -> reason lives in headcount_methods,
                    the kind of source (same for the whole load) in meta.headcount_source
Counts that can be counted (scored companies, percentile denominators) are views (score_ref_n, score_component_n), not
stored. loads keeps the row counts of each load as a log of that moment.
The value-level source key on metrics is intentional: corrected filings and note-based values can give metrics of
one company-year different sources. The contract is checked for every dependency above before anything is written,
so a violating contract is refused instead of being silently collapsed.

load_year() is atomic: it writes into a copy of the target file, checks the copy, and only then replaces the
target. A base_year that is already loaded is refused unless replace=True (then only that year is swapped).
latest_* views give each company its newest loaded base_year, so the app never hard-codes a year.
"""
import datetime
import hashlib
import json
import os
import shutil
from pathlib import Path

SCHEMA_VERSION = 'p2-store-v6'  # v3: employees.avg_tenure_method; v4: declared foreign keys; v5: employee_headcount_sources; v6: E70 score_calibration

DDL = [
    "CREATE TABLE IF NOT EXISTS loads(base_year INTEGER PRIMARY KEY, loaded_at VARCHAR, schema_version VARCHAR, "
    "n_companies INTEGER, n_metrics INTEGER, n_missing_metrics INTEGER, contract_sha256 VARCHAR)",
    "CREATE TABLE IF NOT EXISTS meta(base_year INTEGER, key VARCHAR, value VARCHAR, PRIMARY KEY(base_year, key))",
    "CREATE TABLE IF NOT EXISTS companies(corp_code VARCHAR PRIMARY KEY, stock_code VARCHAR, name VARCHAR, persona VARCHAR, model VARCHAR, "
    "industry_code VARCHAR, industry_name VARCHAR, market VARCHAR, products VARCHAR)",
    "CREATE TABLE IF NOT EXISTS company_years(corp_code VARCHAR, base_year INTEGER, fs_div VARCHAR, PRIMARY KEY(corp_code, base_year), "
    "FOREIGN KEY(corp_code) REFERENCES companies(corp_code))",
    "CREATE TABLE IF NOT EXISTS filings(rcept_no VARCHAR PRIMARY KEY, url VARCHAR)",
    "CREATE TABLE IF NOT EXISTS metric_defs(metric_key VARCHAR PRIMARY KEY, unit VARCHAR, FOREIGN KEY(metric_key) REFERENCES metric_labels(metric_key))",
    "CREATE TABLE IF NOT EXISTS metrics(corp_code VARCHAR, base_year INTEGER, fiscal_year INTEGER, metric_key VARCHAR, axis VARCHAR, value DOUBLE, "
    "status VARCHAR, status_reason VARCHAR, rcept_no VARCHAR, source_name VARCHAR, PRIMARY KEY(corp_code, base_year, fiscal_year, metric_key, axis), "
    "FOREIGN KEY(corp_code) REFERENCES companies(corp_code), FOREIGN KEY(metric_key) REFERENCES metric_defs(metric_key), "
    "FOREIGN KEY(metric_key, axis) REFERENCES metric_roles(metric_key, axis), FOREIGN KEY(status) REFERENCES status_labels(status), "
    "FOREIGN KEY(rcept_no) REFERENCES filings(rcept_no))",
    "CREATE TABLE IF NOT EXISTS score_rules(rule_version VARCHAR PRIMARY KEY, weights_note VARCHAR)",
    "CREATE TABLE IF NOT EXISTS score_runs(fiscal_year INTEGER, criterion VARCHAR, rule_version VARCHAR, PRIMARY KEY(fiscal_year, criterion), "
    "FOREIGN KEY(criterion) REFERENCES criteria(criterion), FOREIGN KEY(rule_version) REFERENCES score_rules(rule_version))",
    "CREATE TABLE IF NOT EXISTS scores(corp_code VARCHAR, fiscal_year INTEGER, criterion VARCHAR, score DOUBLE, status VARCHAR, "
    "PRIMARY KEY(corp_code, fiscal_year, criterion), FOREIGN KEY(corp_code) REFERENCES companies(corp_code), "
    "FOREIGN KEY(fiscal_year, criterion) REFERENCES score_runs(fiscal_year, criterion), FOREIGN KEY(status) REFERENCES status_labels(status))",
    "CREATE TABLE IF NOT EXISTS score_calibration(fiscal_year INTEGER, rule_version VARCHAR, metric_key VARCHAR, median DOUBLE, "
    "s DOUBLE, h DOUBLE, PRIMARY KEY(fiscal_year, rule_version, metric_key), FOREIGN KEY(rule_version) REFERENCES score_rules(rule_version), "
    "FOREIGN KEY(metric_key) REFERENCES metric_defs(metric_key))",
    "CREATE TABLE IF NOT EXISTS score_components(corp_code VARCHAR, fiscal_year INTEGER, criterion VARCHAR, kind VARCHAR, component VARCHAR, "
    "value DOUBLE, PRIMARY KEY(corp_code, fiscal_year, criterion, kind, component), "
    "FOREIGN KEY(corp_code, fiscal_year, criterion) REFERENCES scores(corp_code, fiscal_year, criterion))",
    "CREATE TABLE IF NOT EXISTS employees(corp_code VARCHAR, fiscal_year INTEGER, staff_total DOUBLE, regular DOUBLE, contract DOUBLE, "
    "contract_derived INTEGER, avg_tenure_years DOUBLE, avg_tenure_method VARCHAR, avg_salary DOUBLE, status VARCHAR, rcept_no VARCHAR, source_name VARCHAR, "
    "PRIMARY KEY(corp_code, fiscal_year), FOREIGN KEY(corp_code) REFERENCES companies(corp_code), FOREIGN KEY(rcept_no) REFERENCES filings(rcept_no), "
    "FOREIGN KEY(avg_tenure_method) REFERENCES tenure_methods(method), FOREIGN KEY(status) REFERENCES status_labels(status))",
    "CREATE TABLE IF NOT EXISTS employee_headcount_sources(corp_code VARCHAR, fiscal_year INTEGER, rgllbr_co DOUBLE, rgllbr_abacpt_labrr_co DOUBLE, "
    "cnttk_co DOUBLE, cnttk_abacpt_labrr_co DOUBLE, sm DOUBLE, raw_total_row VARCHAR, aggregation_method VARCHAR, source_url VARCHAR, "
    "source_sha256 VARCHAR, PRIMARY KEY(corp_code, fiscal_year), "
    "FOREIGN KEY(corp_code, fiscal_year) REFERENCES employees(corp_code, fiscal_year), "
    "FOREIGN KEY(aggregation_method) REFERENCES headcount_methods(method))",
    "CREATE TABLE IF NOT EXISTS nps(corp_code VARCHAR, fiscal_year INTEGER, nps_match_status VARCHAR, wkpl_nm VARCHAR, latest_ym VARCHAR, "
    "oldest_ym VARCHAR, avg_members_12m DOUBLE, loss_rate_12m DOUBLE, new_rate_12m DOUBLE, net_growth_12m DOUBLE, status VARCHAR, "
    "status_reason VARCHAR, PRIMARY KEY(corp_code, fiscal_year), FOREIGN KEY(corp_code) REFERENCES companies(corp_code), "
    "FOREIGN KEY(status) REFERENCES status_labels(status))",
    "CREATE TABLE IF NOT EXISTS flag_texts(fiscal_year INTEGER, flag VARCHAR, message VARCHAR, PRIMARY KEY(fiscal_year, flag), "
    "FOREIGN KEY(flag) REFERENCES flag_rules(flag))",
    "CREATE TABLE IF NOT EXISTS flags(corp_code VARCHAR, fiscal_year INTEGER, flag VARCHAR, PRIMARY KEY(corp_code, fiscal_year, flag), "
    "FOREIGN KEY(corp_code) REFERENCES companies(corp_code), FOREIGN KEY(fiscal_year, flag) REFERENCES flag_texts(fiscal_year, flag))",
]
# each company's newest loaded base_year; a company absent from a new load keeps showing its older year
LATEST = "(SELECT corp_code, max({col}) AS y FROM {t} GROUP BY corp_code)"
VIEWS = {
    'latest_metrics': ('metrics', 'base_year'),
    'latest_scores': ('scores', 'fiscal_year'),
    'latest_employees': ('employees', 'fiscal_year'),
    'latest_nps': ('nps', 'fiscal_year'),
    'latest_flags': ('flags', 'fiscal_year'),
}
COUNT_VIEWS = {
    'score_ref_n': "SELECT fiscal_year, criterion, count(score) AS ref_n FROM scores GROUP BY ALL",
    'score_component_n': "SELECT fiscal_year, criterion, kind, component, count(value) AS ref_n FROM score_components GROUP BY ALL",
}
YEAR_TABLES = {'metrics': 'base_year', 'company_years': 'base_year', 'meta': 'base_year', 'scores': 'fiscal_year',
               'score_components': 'fiscal_year', 'score_runs': 'fiscal_year', 'score_calibration': 'fiscal_year',
               'employees': 'fiscal_year', 'employee_headcount_sources': 'fiscal_year', 'nps': 'fiscal_year', 'flags': 'fiscal_year',
               'flag_texts': 'fiscal_year'}
GLOBAL_KEYS = {'filings': 1, 'metric_defs': 1, 'score_rules': 1}  # not tied to one year: merged, a changed value is refused
# Foreign keys are declared in DDL. DuckDB checks them eagerly: a parent row cannot be deleted in the transaction that
# deleted its children, and a parent table cannot be replaced. So a load deletes children first, one committed
# statement per table, and inserts parents first. Atomicity comes from load_year writing into a staging copy.
INSERT_ORDER = ('meta', 'company_years', 'flag_texts', 'flags', 'score_runs', 'score_calibration', 'scores', 'score_components', 'metrics', 'employees', 'employee_headcount_sources', 'nps')
assert set(INSERT_ORDER) == set(YEAR_TABLES)


class LoadError(Exception):
    pass


def contract_sha(contract):
    return hashlib.sha256(json.dumps(contract, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _determined(pairs, what):
    """pairs: iterable of (key, value). Returns {key: value}; raises when one key maps to two values."""
    out = {}
    for k, v in pairs:
        if k in out and out[k] != v:
            raise LoadError(f'{what}: {k} has two values ({out[k]!r}, {v!r})')
        out[k] = v
    return out


def _one(values, what):
    vals = set(values)
    if len(vals) > 1:
        raise LoadError(f'{what} is not constant within the load: {sorted(map(str, vals))[:3]}')
    return next(iter(vals), None)


def rows(contract, y):
    js = lambda v: v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    filings = _determined(((r['source']['rcept_no'], r['source']['url']) for r in contract['metrics'] + contract['employees']), 'filing url')
    units = _determined(((m['metric_key'], m['unit']) for m in contract['metrics']), 'metric unit')
    rules = _determined(((s['rule_version'], s['weights_note']) for s in contract['scores']), 'rule weights_note')
    runs = _determined(((s['criterion'], s['rule_version']) for s in contract['scores']), 'criterion rule')
    for crit in {s['criterion'] for s in contract['scores']}:  # ref_n is stored nowhere: it must equal the count it describes
        rs = [s for s in contract['scores'] if s['criterion'] == crit]
        if _one((s['ref_n'] for s in rs), f'{crit} ref_n') != sum(s['score'] is not None for s in rs):
            raise LoadError(f'{crit} ref_n differs from the number of scored companies')
    texts = _determined(((f['flag'], f['message']) for f in contract['flags']), 'flag message')
    meta = dict(contract['meta'])
    meta['ref_group'] = _one((s['ref_group'] for s in contract['scores']), 'ref_group') or meta.get('ref_group')
    meta['salary_note'] = _one((e['salary_note'] for e in contract['employees']), 'salary_note')
    meta['nps_note'] = _one((n['note'] for n in contract.get('nps', [])), 'nps note')
    if _one((e['unit'] for e in contract['employees']), 'employees unit') not in (None, '원'):
        raise LoadError('employees avg_salary unit must be 원')
    comps = [(s['corp_code'], y, s['criterion'], kind, k, v)
             for s in contract['scores'] for kind, field in (('axis', 'axis_scores'), ('metric', 'metric_scores'),
                                                            ('e70_t', 'e70_t'), ('e70_g', 'e70_g'), ('e70_r', 'e70_r'))
             for k, v in (s.get(field) or {}).items()]
    return {
        'meta': [(y, k, js(v)) for k, v in meta.items() if v is not None],
        'company_years': [(c['corp_code'], y, c['fs_div']) for c in contract['companies']],
        'filings': list(filings.items()),
        'metric_defs': list(units.items()),
        'metrics': [(m['corp_code'], y, m['fiscal_year'], m['metric_key'], m['axis'], m['value'], m['status'], m['status_reason'],
                     m['source']['rcept_no'], m['source']['name']) for m in contract['metrics']],
        'score_rules': list(rules.items()),
        'score_runs': [(y, c, rv) for c, rv in runs.items()],
        'scores': [(s['corp_code'], y, s['criterion'], s['score'], s['status']) for s in contract['scores']],
        'score_components': comps,
        'score_calibration': [(y, k['rule_version'], k['metric_key'], k['median'], k['s'], k['h']) for k in contract.get('score_calibration', [])],
        'employees': [(e['corp_code'], e['fiscal_year'], e['staff_total'], e['regular'], None if e['contract_derived'] else e['contract'],
                       int(e['contract_derived']), e['avg_tenure_years'], e.get('avg_tenure_method'),
                       e['avg_salary'], e['status'], e['source']['rcept_no'], e['source']['name']) for e in contract['employees']],
        'employee_headcount_sources': [(h['corp_code'], h['fiscal_year'], h['rgllbr_co'], h['rgllbr_abacpt_labrr_co'], h['cnttk_co'],
                                        h['cnttk_abacpt_labrr_co'], h['sm'], h['raw_total_row'], h['aggregation_method'], h['source_url'],
                                        h['source_sha256']) for h in contract.get('employee_headcount_sources', [])],
        'nps': [(n['corp_code'], y, n['nps_match_status'], n['wkpl_nm'], n['latest_ym'], n['oldest_ym'], n['avg_members_12m'], n['loss_rate_12m'],
                 n['new_rate_12m'], n['net_growth_12m'], n['status'], n['status_reason']) for n in contract.get('nps', [])],
        'flag_texts': [(y, f, m) for f, m in texts.items()],
        'flags': [(f['corp_code'], y, f['flag']) for f in contract['flags']],
    }


def check_contract(contract, y):
    if contract['meta'].get('fiscal_year') != y:
        raise LoadError(f"contract fiscal_year {contract['meta'].get('fiscal_year')} != base_year {y}")
    codes = {c['corp_code'] for c in contract['companies']}
    if len(codes) != len(contract['companies']):
        raise LoadError('duplicate corp_code in companies')
    for t in ('metrics', 'scores', 'employees', 'flags'):
        stray = {r['corp_code'] for r in contract[t]} - codes
        if stray:
            raise LoadError(f'{t} rows for unknown companies: {sorted(stray)[:5]}')
    if any(e['fiscal_year'] != y for e in contract['employees']):
        raise LoadError('employees fiscal_year differs from base_year')
    emp_keys = {(e['corp_code'], e['fiscal_year']) for e in contract['employees']}
    hc = [(h['corp_code'], h['fiscal_year']) for h in contract.get('employee_headcount_sources', [])]
    if len(set(hc)) != len(hc) or set(hc) - emp_keys:
        raise LoadError('employee_headcount_sources rows must be unique and each match an employees row')
    if any(m['fiscal_year'] > y for m in contract['metrics']):
        raise LoadError('metric fiscal_year later than base_year')
    if any((m['value'] is None) != (m['status'] in ('not_confirmed', 'capital_impaired')) for m in contract['metrics']):
        raise LoadError('value/status mismatch: NULL value needs not_confirmed or capital_impaired, and only then')
    if any(not (r.get('source') or {}).get('rcept_no') for r in contract['metrics'] + contract['employees']):
        raise LoadError('metric or employee row without a source rcept_no')


def _merge_global(con, data):
    """filings / metric_defs / score_rules: insert new keys, refuse a key whose stored value differs."""
    for t, nk in GLOBAL_KEYS.items():
        cols = [r[0] for r in con.execute(f"SELECT column_name FROM information_schema.columns WHERE table_name='{t}' ORDER BY ordinal_position").fetchall()]
        for r in data[t]:
            where = ' AND '.join(f'{c}=?' for c in cols[:nk])
            old = con.execute(f'SELECT * FROM {t} WHERE {where}', list(r[:nk])).fetchone()
            if old is None:
                con.execute(f"INSERT INTO {t} VALUES ({','.join('?' * len(r))})", list(r))
            elif tuple(old) != tuple(r):
                raise LoadError(f'{t}: stored {tuple(old)} differs from new {tuple(r)}')


def _write(con, contract, y, replace):
    import app_views_v1
    app_views_v1.install_codes_general(con)  # code tables are FK parents of the store tables
    for d in DDL:
        con.execute(d)
    other = con.execute('SELECT DISTINCT schema_version FROM loads WHERE schema_version<>?', [SCHEMA_VERSION]).fetchall()
    if other:
        raise LoadError(f'DB holds loads of schema {other[0][0]}; rebuild the file for {SCHEMA_VERSION}')
    have = con.execute('SELECT count(*) FROM loads WHERE base_year=?', [y]).fetchone()[0]
    if have and not replace:
        raise LoadError(f'base_year {y} already loaded; pass replace=True to swap only that year')
    newest = con.execute('SELECT max(base_year) FROM loads').fetchone()[0]
    for t in reversed(INSERT_ORDER):  # children first; autocommit per statement (see INSERT_ORDER)
        con.execute(f'DELETE FROM {t} WHERE {YEAR_TABLES[t]}=?', [y])
    con.execute('DELETE FROM loads WHERE base_year=?', [y])
    data = rows(contract, y)
    # companies is the master list: the newest base_year decides name/market/industry
    cols = ['corp_code', 'stock_code', 'name', 'persona', 'model', 'industry_code', 'industry_name', 'market', 'products']
    if newest is None or y >= newest:
        upd = ', '.join(f'{c}=excluded.{c}' for c in cols[1:])
        con.executemany(f"INSERT INTO companies VALUES ({','.join('?' * len(cols))}) ON CONFLICT (corp_code) DO UPDATE SET {upd}",
                        [tuple(c[k] for k in cols) for c in contract['companies']])
    else:
        known = {r[0] for r in con.execute('SELECT corp_code FROM companies').fetchall()}
        missing = [c for c in contract['companies'] if c['corp_code'] not in known]
        if missing:
            raise LoadError('older base_year brings companies not in the master list: ' + ','.join(c['corp_code'] for c in missing[:5]))
    _merge_global(con, data)
    con.execute('BEGIN')
    for t in INSERT_ORDER:
        if data[t]:
            con.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(data[t][0]))})", data[t])
    con.execute('COMMIT')
    con.execute('DELETE FROM filings f WHERE NOT EXISTS (SELECT 1 FROM metrics m WHERE m.rcept_no=f.rcept_no) '
                'AND NOT EXISTS (SELECT 1 FROM employees e WHERE e.rcept_no=f.rcept_no)')
    con.execute('INSERT INTO loads VALUES (?,?,?,?,?,?,?)', [y, datetime.datetime.now().astimezone().isoformat(timespec='seconds'), SCHEMA_VERSION,
                len(contract['companies']), len(data['metrics']), sum(1 for m in contract['metrics'] if m['value'] is None), contract_sha(contract)])
    for v, (t, col) in VIEWS.items():
        con.execute(f"CREATE OR REPLACE VIEW {v} AS SELECT x.* FROM {t} x JOIN {LATEST.format(col=col, t=t)} l ON x.corp_code=l.corp_code AND x.{col}=l.y")
    for v, sql in COUNT_VIEWS.items():
        con.execute(f'CREATE OR REPLACE VIEW {v} AS {sql}')
    import app_views_v1
    app_views_v1.install_general(con)  # screen views sit on latest_*, so they follow every load
    return data


def _verify(con, data, y):
    for t, col in YEAR_TABLES.items():
        n = con.execute(f'SELECT count(*) FROM {t} WHERE {col}=?', [y]).fetchone()[0]
        if n != len(data[t]):
            raise LoadError(f'{t}: {n} rows stored for {y}, expected {len(data[t])}')
    # foreign keys are checked here (DuckDB FKs would block the per-year delete-and-reload)
    fks = [('metrics', 'corp_code', 'companies', 'corp_code'), ('metrics', 'rcept_no', 'filings', 'rcept_no'),
           ('metrics', 'metric_key', 'metric_defs', 'metric_key'), ('employees', 'rcept_no', 'filings', 'rcept_no'),
           ('scores', 'corp_code', 'companies', 'corp_code'), ('scores', 'fiscal_year, criterion', 'score_runs', 'fiscal_year, criterion'),
           ('score_runs', 'rule_version', 'score_rules', 'rule_version'),
           ('score_components', 'corp_code, fiscal_year, criterion', 'scores', 'corp_code, fiscal_year, criterion'),
           ('flags', 'fiscal_year, flag', 'flag_texts', 'fiscal_year, flag'),
           ('employee_headcount_sources', 'corp_code, fiscal_year', 'employees', 'corp_code, fiscal_year'),
           ('score_calibration', 'rule_version', 'score_rules', 'rule_version'), ('score_calibration', 'metric_key', 'metric_defs', 'metric_key'), ('company_years', 'corp_code', 'companies', 'corp_code')]
    for child, ccols, parent, pcols in fks:
        n = con.execute(f'SELECT count(*) FROM {child} WHERE ({ccols}) NOT IN (SELECT ({pcols}) FROM {parent})').fetchone()[0]
        if n:
            raise LoadError(f'{n} {child} rows have no {parent} ({ccols})')


def compare_with_previous(con, y):
    """Plain report (not a gate): company count and missing-metric changes against the previous loaded year."""
    prev = con.execute('SELECT max(base_year) FROM loads WHERE base_year<?', [y]).fetchone()[0]
    if prev is None:
        return {'previous_year': None}
    q = lambda yy: set(r[0] for r in con.execute('SELECT DISTINCT corp_code FROM scores WHERE fiscal_year=?', [yy]).fetchall())
    a, b = q(prev), q(y)
    miss = lambda yy: con.execute('SELECT n_missing_metrics FROM loads WHERE base_year=?', [yy]).fetchone()[0]
    return {'previous_year': prev, 'companies_added': sorted(b - a), 'companies_dropped': sorted(a - b), 'missing_metrics_previous': miss(prev), 'missing_metrics_new': miss(y)}


def load_year(contract, db_path, replace=False):
    """Stack one base_year into db_path atomically. Returns the comparison with the previous loaded year."""
    import duckdb
    y = contract['meta']['fiscal_year']
    check_contract(contract, y)
    db_path = Path(db_path)
    tmp = db_path.with_name(db_path.name + '.staging')
    if tmp.exists():
        tmp.unlink()
    if db_path.exists():
        shutil.copy2(db_path, tmp)
    con = duckdb.connect(str(tmp))
    try:
        data = _write(con, contract, y, replace)  # commits in steps on the staging copy; the target is swapped only at the end
        _verify(con, data, y)
        report = compare_with_previous(con, y)
    except Exception:
        con.close()
        tmp.unlink(missing_ok=True)
        raise
    con.close()
    os.replace(tmp, db_path)
    return report
