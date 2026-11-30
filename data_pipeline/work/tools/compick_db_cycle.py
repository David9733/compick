"""COMPICK DB 정규화 점검 → 비정규화(app_* 다시 채우기)를 한 번에 돈다. 스킬 compick-db-cycle이 부른다.

  python3 tools/compick_db_cycle.py                 # 점검만 (파일을 바꾸지 않음)
  python3 tools/compick_db_cycle.py --apply         # 점검 통과 시 app_*를 다시 채운 복사본으로 원본을 바꾼다
  python3 tools/compick_db_cycle.py --accept-baseline   # 사람이 검토한 새 종속 후보를 기준선에 넣는다

1단계 정규화: 원본 테이블마다 기본키, 선언된 외래키와 고아 행 0, 데이터로 찾은 부분·이행 종속 후보,
   적재 규정(db/DB_적재규정_20261028.md) R6 값-상태 일치와 R7 이유 필수.
   종속 후보는 tools/normal_form_baseline.json(검토 끝난 우연·의도된 예외)과 비교해서 새 것만 보여 준다.
   새 후보가 있으면 사람이 뜻을 확인해야 하므로 멈춘다(--apply 하지 않음).
2단계 비정규화: 각 DB의 복사본에서 app_*를 정의 뷰(v_app_*)로 다시 채우고 행 단위로 대조한다(app_views_v1.materialize).
   --apply이면 복사본으로 원본을 바꾼다. 원본과 달라진 app_* 행 수를 보고한다.
결과는 JSON 한 덩어리로 출력한다. 종료 코드 0 = 통과, 1 = 사람 확인 필요.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import duckdb

WORK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORK / 'p2_filter_v1'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import app_views_v1  # noqa: E402
import audit_normal_forms  # noqa: E402
import set_db_version  # noqa: E402

DBS = {  # file -> how its app_* tables are rebuilt
    'compick_general_p2_fy2025.duckdb': app_views_v1.install_general,
    'compick_finance_fsb_3y.duckdb': app_views_v1.install_finance,
    'compick_fsb_fisis_v1.duckdb': lambda con: app_views_v1.materialize(con, ('app_fisis_raw',)),
}
BASELINE = Path(__file__).resolve().parent / 'normal_form_baseline.json'
FD_KINDS = ('partial', 'transitive?', 'constant', 'key not minimal')


def keys_report(con) -> dict:
    base = [t for (t,) in con.execute("SELECT table_name FROM information_schema.tables WHERE table_type='BASE TABLE' ORDER BY 1").fetchall()]
    pk = {t for (t,) in con.execute("SELECT table_name FROM duckdb_constraints() WHERE constraint_type='PRIMARY KEY'").fetchall()}
    fks = con.execute("SELECT table_name, constraint_column_names, referenced_table, referenced_column_names FROM duckdb_constraints() "
                      "WHERE constraint_type='FOREIGN KEY'").fetchall()
    orphans = []
    for t, cols, rt, rc in fks:
        on = ' AND '.join(f'r."{b}"=x."{a}"' for a, b in zip(cols, rc))
        nn = ' AND '.join(f'x."{a}" IS NOT NULL' for a in cols)
        n = con.execute(f'SELECT count(*) FROM "{t}" x WHERE {nn} AND NOT EXISTS (SELECT 1 FROM "{rt}" r WHERE {on})').fetchone()[0]
        if n:
            orphans.append([t, list(cols), rt, n])
    return {'tables': len([t for t in base if not t.startswith('app_')]),
            'no_primary_key': [t for t in base if t not in pk and not t.startswith('app_')],
            'foreign_keys': len(fks), 'orphans': orphans}


NULL_STATUSES = ('not_confirmed', 'exempt', 'presumed_exempt', 'capital_impaired')  # 적재 규정 3장
REASON_FREE = ('observed', 'explicit_zero')
VALUE_ROWS = {  # DB -> SQL giving (value, status, status_reason) for every value row
    'compick_general_p2_fy2025.duckdb': 'SELECT value, status, status_reason FROM metrics',
    'compick_finance_fsb_3y.duckdb': 'SELECT m.value, s.status, m.status_reason FROM metrics m JOIN status_map s USING(status_ko)',
}


def rules_report(con, name: str) -> dict:
    """적재 규정 R6 (NULL value <=> NULL status) and R7 (a status other than observed/explicit_zero needs a reason)."""
    sql = VALUE_ROWS.get(name)
    if sql is None:  # FISIS keeps raw text: a non-empty cell must parse to a number
        n = con.execute("SELECT count(*) FROM app_fisis_raw WHERE col_a IS NOT NULL AND trim(col_a)<>'' AND col_a_num IS NULL").fetchone()[0]
        return {'r6_value_status_mismatch': 0, 'r7_missing_reason': 0, 'unparsed_cells': n}
    nulls = ', '.join(f"'{s}'" for s in NULL_STATUSES)
    free = ', '.join(f"'{s}'" for s in REASON_FREE)
    r6 = con.execute(f'SELECT count(*) FROM ({sql}) WHERE (value IS NULL) <> (status IN ({nulls}))').fetchone()[0]
    r7 = con.execute(f"SELECT count(*) FROM ({sql}) WHERE status NOT IN ({free}) AND coalesce(trim(status_reason), '')=''").fetchone()[0]
    return {'r6_value_status_mismatch': r6, 'r7_missing_reason': r7, 'unparsed_cells': 0}


def normalize_step(db_dir: Path) -> dict:
    baseline = json.loads(BASELINE.read_text(encoding='utf-8')) if BASELINE.exists() else {}
    out = {}
    for name in DBS:
        con = duckdb.connect(str(db_dir / name), read_only=True)
        try:
            rep = keys_report(con)
            rep['rules'] = rules_report(con, name)
        finally:
            con.close()
        audit = audit_normal_forms.run(str(db_dir / name))
        found = sorted({' | '.join(map(str, r)) for r in audit if r[1] in FD_KINDS})
        known = set(baseline.get(name, []))
        rep['fd_candidates'] = len(found)
        rep['new_fd_candidates'] = [f for f in found if f not in known]
        rep['gone_from_baseline'] = sorted(known - set(found))
        rep['denorm_before'] = [r[0] + ': ' + r[2] for r in audit if r[1] == 'denorm' and r[2] != 'OK']
        out[name] = rep
    return out


def app_tables(con) -> list:
    return [t for (t,) in con.execute("SELECT table_name FROM information_schema.tables WHERE table_type='BASE TABLE' "
                                      "AND table_name LIKE 'app\\_%' ESCAPE '\\' ORDER BY 1").fetchall()]


def denormalize_step(db_dir: Path, apply: bool) -> dict:
    out = {}
    with tempfile.TemporaryDirectory() as d:
        for name, rebuild in DBS.items():
            src = db_dir / name
            tmp = Path(d) / name
            shutil.copy2(src, tmp)
            con = duckdb.connect(str(tmp))
            try:
                before = {t: con.execute(f'SELECT * FROM {t}').fetchall() for t in app_tables(con)}
                rebuild(con)  # materialize() refuses when a table differs from its v_ definition
                changed = {}
                for t in app_tables(con):
                    new = con.execute(f'SELECT * FROM {t}').fetchall()
                    old = before.get(t, [])
                    n = len(set(map(str, new)) ^ set(map(str, old)))
                    if n:
                        changed[t] = n
                con.execute('CHECKPOINT')
            finally:
                con.close()
            out[name] = {'app_tables': len(before), 'rows_changed': changed, 'applied': False}
            if apply:
                # rewriting tables leaves freed pages; a fresh copy (keys kept) is checked against the rebuilt file first
                compact = Path(d) / ('compact_' + name)
                m = duckdb.connect(':memory:')
                m.execute(f"ATTACH '{tmp}' AS s (READ_ONLY)")
                m.execute(f"ATTACH '{compact}' AS t")
                m.execute('COPY FROM DATABASE s TO t')
                m.close()
                if not set_db_version.same_content(str(tmp), str(compact)):
                    raise SystemExit(f'{name}: 압축본 내용이 달라 원본을 바꾸지 않음')
                staged = src.with_name(src.name + '.cycle')  # same folder, so the final rename is atomic
                shutil.copyfile(compact, staged)
                os.replace(staged, src)
                out[name]['applied'] = True
    return out


def accept_baseline(db_dir: Path) -> dict:
    data = {name: sorted({' | '.join(map(str, r)) for r in audit_normal_forms.run(str(db_dir / name)) if r[1] in FD_KINDS}) for name in DBS}
    BASELINE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
    return {k: len(v) for k, v in data.items()}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--db-dir', type=Path, default=WORK / 'db')
    p.add_argument('--apply', action='store_true', help='점검 통과 시 app_*를 다시 채운 파일로 원본을 바꾼다')
    p.add_argument('--accept-baseline', action='store_true', help='현재 종속 후보를 검토 완료로 기준선에 저장')
    a = p.parse_args()
    if a.accept_baseline:
        print(json.dumps({'baseline_saved': accept_baseline(a.db_dir)}, ensure_ascii=False))
        return 0
    norm = normalize_step(a.db_dir)
    blocked = {n: r for n, r in norm.items() if r['no_primary_key'] or r['orphans'] or r['new_fd_candidates'] or any(r['rules'].values())}
    report = {'normalize': norm, 'normalize_ok': not blocked}
    if blocked:
        report['denormalize'] = '건너뜀: 정규화 점검에서 사람 확인이 필요한 항목이 있음'
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return 1
    report['denormalize'] = denormalize_step(a.db_dir, a.apply)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == '__main__':
    sys.exit(main())
