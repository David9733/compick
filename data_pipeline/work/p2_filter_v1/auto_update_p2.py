"""Automatic yearly update for the P2 general DB (check -> collect -> filter -> verify -> stack).

1. Read the newest loaded base_year Y from the DB; the candidate is Y+1.
2. Ask DART list.json, per P2 company, whether a 사업보고서 for (Y+1).12 has been filed.
3. Decide:
   - every company filed                      -> update
   - some missing, before the filing deadline -> wait (nothing changes)
   - some missing, after the deadline         -> update only with --allow-missing (missing companies stay
                                                 '확인 안 됨' through the normal filter; they are listed in the log)
4. Update = collector (collect_split_v1, keychain DART_API_KEY) -> NPS 12 months (keychain NPS_API_KEY)
   -> run_p2_filter (filter, cash policy, scores) -> db_store_v1.load_year (staging copy, checks, atomic swap).
   Companies whose financials only exist in the report body (DART fs API 013, e.g. 머니무브·라피치) need a
   --recover receipt; the log lists them so a person can rerun with the receipts.

Dry run is the default (check and decide only). --execute performs collection and loading.
Keys are read from the macOS keychain by the child tools and never written to arguments, files or logs.
Suggested schedule: weekly from April 1 to May 31 (Dec year-end reports are due by March 31).
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
COLLECT = WORK / 'collect_20261027'
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(COLLECT))
DB = WORK / 'db' / 'compick_general_p2_fy2025.duckdb'
LOG_DIR = HERE / 'auto_update_log'
DEADLINE_MONTH_DAY = (4, 15)  # 사업보고서 due 90 days after a Dec year-end (March 31) + two weeks margin
REPORT_NAME = '사업보고서'


def latest_base_year(db):
    import duckdb
    con = duckdb.connect(str(db), read_only=True)
    try:
        return con.execute('SELECT max(base_year) FROM loads').fetchone()[0]
    finally:
        con.close()


def p2_corp_codes():
    resolved = COLLECT / 'raw_fy2025' / 'targets_resolved_v1.json'
    data = json.loads(resolved.read_text())
    return [c['corp_code'] for c in data['cohorts']['p2_process']['companies']]


def filing_request(cc, year, today):
    return {'endpoint': 'list.json', 'params': {'corp_code': cc, 'bgn_de': f'{year + 1}0101', 'end_de': today.strftime('%Y%m%d'),
                                                'pblntf_ty': 'A', 'page_count': '100'}}


def annual_report(payload, year):
    """rcept_no of the newest 사업보고서 for year.12 (corrections included), or None. Status 013 = nothing filed."""
    if payload.get('status') == '013':
        return None
    if payload.get('status') != '000':
        raise RuntimeError(f"DART list.json status {payload.get('status')}")
    hits = [r for r in payload.get('list', []) if REPORT_NAME in r.get('report_nm', '') and f'({year}.12)' in r.get('report_nm', '')]
    return max(hits, key=lambda r: r['rcept_no'])['rcept_no'] if hits else None


def check_filings(fetch, corp_codes, year, today):
    return {cc: annual_report(json.loads(fetch(filing_request(cc, year, today))), year) for cc in corp_codes}


def decide(filings, year, today, allow_missing=False):
    missing = sorted(cc for cc, r in filings.items() if r is None)
    deadline = datetime.date(year + 1, *DEADLINE_MONTH_DAY)
    if not missing:
        return {'action': 'update', 'missing': []}
    if not any(filings.values()):
        return {'action': 'wait', 'missing': missing, 'reason': f'{year} 사업보고서 아직 0곳 제출'}
    if today < deadline:
        return {'action': 'wait', 'missing': missing, 'reason': f'제출 마감 전({deadline}), {len(missing)}곳 미제출'}
    if allow_missing:
        return {'action': 'update', 'missing': missing, 'reason': '마감 후 미제출 회사는 확인 안 됨으로 적재'}
    return {'action': 'hold', 'missing': missing, 'reason': f'마감({deadline}) 지났는데 {len(missing)}곳 미제출. --allow-missing으로 진행 가능'}


def run_step(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f'step failed: {Path(cmd[1]).name} (exit {r.returncode}): {r.stderr.strip()[-400:]}')
    return r.stdout


def update(year, db, runner=run_step):
    raw_root = COLLECT / f'raw_fy{year}'
    raw = raw_root / 'p2_process' / 'raw'
    out = HERE / f'out_fy{year}'
    nps_out = WORK / 'nps_v1' / f'out_p2_fy{year}'
    resume = ['--resume'] if raw_root.exists() else []
    runner([sys.executable, str(COLLECT / 'collect_split_v1.py'), '--execute', '--only', 'p2_process', '--year', str(year),
            '--out', str(raw_root), '--keychain', 'DART_API_KEY', *resume], COLLECT)
    runner([sys.executable, str(WORK / 'nps_v1' / 'nps_collect_v1.py'), str(raw / 'company'), str(nps_out)], WORK / 'nps_v1')
    runner([sys.executable, str(HERE / 'run_p2_filter.py'), '--raw', str(raw), '--out', str(out), '--year', str(year),
            '--nps', str(nps_out / 'nps_p2_v1.json')], HERE)
    import db_store_v1
    contract = json.loads((out / 'p2_contract_v1.json').read_text())
    report = db_store_v1.load_year(contract, db)
    body_only = sorted(f.name.split('_')[0] for f in (raw / 'fs').glob(f'*_{year}_OFS.json')
                       if json.loads(f.read_text()).get('status') == '013')  # fs API has no statements: report body recovery needed
    return {'load': report, 'needs_document_recovery': body_only}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--db', type=Path, default=DB)
    p.add_argument('--year', type=int, help='candidate base_year (default: newest loaded + 1)')
    p.add_argument('--execute', action='store_true')
    p.add_argument('--allow-missing', action='store_true')
    a = p.parse_args(argv)
    import collect_split_v1 as cs
    from collection_v16 import Client
    year = a.year or latest_base_year(a.db) + 1
    today = datetime.date.today()
    LOG_DIR.mkdir(exist_ok=True)
    lock = LOG_DIR / 'auto_update.lock'
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        p.exit(2, f'another update is running (remove {lock} if it is stale)\n')
    os.close(fd)
    log = {'started': datetime.datetime.now().astimezone().isoformat(timespec='seconds'), 'year': year, 'execute': a.execute}
    try:
        if year <= (latest_base_year(a.db) or 0):
            raise SystemExit(_finish(log, today, year, {'action': 'skip', 'missing': [], 'reason': f'{year} 이미 적재됨(교체는 run_p2_filter --replace-year)'}))
        if today < datetime.date(year + 1, 1, 1):
            raise SystemExit(_finish(log, today, year, {'action': 'wait', 'missing': [], 'reason': f'{year}년 결산 전({year + 1}-01-01 이후 확인)'}))
        key = cs.keychain_secret('DART_API_KEY')
        client = Client(key, max_requests=200)
        key = None
        filings = check_filings(lambda req: client.fetch(req), p2_corp_codes(), year, today)
        client = None
        decision = decide(filings, year, today, a.allow_missing)
        log.update(filed=sum(1 for v in filings.values() if v), companies=len(filings), decision=decision)
        if decision['action'] == 'update' and a.execute:
            log['result'] = update(year, a.db)
        elif decision['action'] == 'update':
            log['result'] = 'dry run: add --execute to collect and load'
    except Exception as e:
        log['error'] = str(e)
    finally:
        lock.unlink(missing_ok=True)
    return _finish(log, today, year)


def _finish(log, today, year, decision=None):
    if decision:
        log['decision'] = decision
    (LOG_DIR / f"auto_update_{today:%Y%m%d}_{year}.json").write_text(json.dumps(log, ensure_ascii=False, indent=1))
    print(json.dumps(log, ensure_ascii=False, indent=1))
    return 1 if 'error' in log else 0


if __name__ == '__main__':
    sys.exit(main())
