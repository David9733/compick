"""Read-only report snapshots; each request owns and closes its DuckDB connections."""
from pathlib import Path
import os
from compick_data import CompickDB
from employment_reference import for_finance_code

ROOT = Path(__file__).resolve().parents[1]  # 앱 루트 (backend/ 한 단계 위)


def open_db():
    root = Path(os.getenv('COMPICK_DB_DIR', ROOT / 'db')).expanduser()
    return CompickDB(root / 'compick_general_p2_fy2025.duckdb', root / 'compick_finance_fsb_3y.duckdb')



def display_card(card):
    """Honor v2.5 NPS display guards while preserving the source values separately."""
    card = dict(card)
    for key in ('loss_rate_12m', 'new_rate_12m', 'net_growth_12m'):
        guarded = 'nps_show_' + key
        if guarded in card:
            card['nps_raw_' + key] = card.get('nps_' + key)
            card['nps_' + key] = card[guarded]
    return card


def load_catalog(kind):
    db = open_db()
    try:
        return db.banks() if kind == 'finance' else [display_card(c) for c in db.companies(order_by='name')]
    finally:
        db.close()


def load_all_reports(kind):
    """2026-11-03 속도: 회사마다 DB를 새로 열던 것을 한 번만 열어 113곳을 읽는다(첫 화면 약 8초 → 1초). 결과는 load_report와 같다."""
    db = open_db()
    try:
        catalog = db.banks() if kind == 'finance' else db.companies(order_by='name')
        return {c['corp_code']: load_report(kind, c['corp_code'], db=db) for c in catalog}
    finally:
        db.close()


def load_report(kind, code, db=None):
    if kind not in ('general', 'finance'):
        raise ValueError('Unknown report model')
    own = db is None
    if own:
        db = open_db()
    try:
        if kind == 'finance':
            mapping = db.f.execute('SELECT finance_cd FROM bank_fisis_map WHERE corp_code=?', [code]).fetchone()
            card = dict(db.bank(code), employment_score=None, employment_status='withheld')
            return {'kind': kind, 'card': card, 'trend': db.bank_trend(code), 'metrics': [], 'flags': [],
                    'employment_reference': for_finance_code(mapping[0] if mapping else None)}
        card = display_card(db.card(code))
        # The app_trend view intentionally omits provenance; retrieve it from latest_metrics.
        source_rows = db.g.execute("SELECT metric_key, fiscal_year, source_name, rcept_no, CASE WHEN rcept_no IS NOT NULL THEN 'https://dart.fss.or.kr/dsaf001/main.do?rcpNo=' || rcept_no ELSE NULL END AS source_url FROM latest_metrics WHERE corp_code=?", [code]).fetchall()
        sources = {(r[0], r[1]): dict(zip(('source_name', 'rcept_no', 'source_url'), r[2:])) for r in source_rows}
        trend = [dict(row, **sources.get((row['metric_key'], row['fiscal_year']), {})) for row in db.trend(code)]
        raw_flags = db.g.execute('SELECT * FROM latest_flags WHERE corp_code=?', [code])
        names = [c[0] for c in raw_flags.description]
        flags = [dict(zip(names, r)) for r in raw_flags.fetchall()]
        employee = db.g.execute('SELECT rcept_no FROM employees WHERE corp_code=? AND fiscal_year=?', [code,card['fiscal_year']]).fetchone()
        employee_receipt=employee[0] if employee else None
        employee_source={'rcept_no': employee_receipt, 'source_url': f'https://dart.fss.or.kr/dsaf001/main.do?rcpNo={employee_receipt}' if employee_receipt else ''}
        return {'kind': kind, 'card': card, 'trend': trend, 'metrics': db.metrics(code), 'flags': flags, 'employee_source': employee_source}
    finally:
        if own:
            db.close()


def show_number(value, suffix='', scale=1, decimals=0):
    return '확인 안 됨' if value is None else f'{value / scale:,.{decimals}f}{suffix}'


def latest_rows(report):
    rows = report['trend']
    year = report['card']['fiscal_year']
    return {r['metric_key']: r for r in rows if r['fiscal_year'] == year}


def source_frame(rows):
    return [{'항목': r['label'], '기준 연도': str(r['fiscal_year']), '값': r['display_text'],
             '상태': r['status_text'], '확인 사항': r.get('status_reason') or '-',
             '출처': r.get('source_name') or r.get('source_file') or '첨부 DB',
             '접수번호': r.get('rcept_no') or '-', '원문': r.get('source_url') or ''} for r in rows]


def database_info():
    """Installed versions, raw FISIS availability and whether the bank score v0.2 tables are loaded."""
    root = Path(os.getenv('COMPICK_DB_DIR', ROOT / 'db')).expanduser()
    import analytics_db
    result = {}
    for kind, name in [('general', 'compick_general_p2_fy2025.duckdb'),
                       ('finance', 'compick_finance_fsb_3y.duckdb'),
                       ('fisis', 'compick_fsb_fisis_v1.duckdb')]:
        with analytics_db.connect(root / name) as db:
            result[kind] = {'version': db.execute('SELECT package_version FROM db_version').fetchone()[0]}
            if kind == 'fisis':
                result[kind].update(companies=db.execute('SELECT count(*) FROM fisis_companies').fetchone()[0],
                                    rows=db.execute('SELECT count(*) FROM app_fisis_raw').fetchone()[0])
            if kind == 'finance':
                # 저축은행 점수 v0.2 (FISIS로 계산, 중앙회 코드로 적재, 2026-10-29): 테이블이 있을 때만 True
                has = db.execute("SELECT count(*) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name IN ('bank_scores','bank_fisis_map')").fetchone()[0] == 2
                result['fisis_scores'] = {'scores_available': has,
                                          'bank_mapping_confirmed': has and db.execute('SELECT count(*) FROM bank_fisis_map').fetchone()[0] == 79}
    return result


def load_fisis_rows(finance_cd, base_month, list_no):
    """Read actual FISIS records by its own code, period and table; preserve raw units/status."""
    import analytics_db
    root = Path(os.getenv('COMPICK_DB_DIR', ROOT / 'db')).expanduser()
    with analytics_db.connect(root / 'compick_fsb_fisis_v1.duckdb') as db:
        cur = db.execute('SELECT * FROM app_fisis_raw WHERE finance_cd=? AND base_month=? AND list_no=? ORDER BY account_cd',
                         [finance_cd, base_month, list_no])
        cols = [c[0] for c in cur.description]
        return [dict(zip(cols, row)) for row in cur.fetchall()]
