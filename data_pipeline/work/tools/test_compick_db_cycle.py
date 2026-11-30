import json
import shutil

import duckdb

import compick_db_cycle as cyc

DB_DIR = cyc.WORK / 'db'


def _copy_dbs(tmp_path):
    for name in cyc.DBS:
        shutil.copy2(DB_DIR / name, tmp_path / name)
    return tmp_path


def test_current_dbs_pass_normalization():
    rep = cyc.normalize_step(DB_DIR)
    for name, r in rep.items():
        assert r['no_primary_key'] == [] and r['orphans'] == [] and r['new_fd_candidates'] == [], name
        assert r['foreign_keys'] > 0


def test_unreviewed_candidate_blocks_denormalize(tmp_path, monkeypatch):
    base = tmp_path / 'baseline.json'
    data = json.loads(cyc.BASELINE.read_text(encoding='utf-8'))
    name = 'compick_finance_fsb_3y.duckdb'
    forgotten = data[name][0]
    data[name] = data[name][1:]  # one reviewed finding forgotten -> must come back as new
    base.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    monkeypatch.setattr(cyc, 'BASELINE', base)
    rep = cyc.normalize_step(DB_DIR)
    assert rep[name]['new_fd_candidates'] == [forgotten]


def test_apply_keeps_content_and_keys(tmp_path):
    d = _copy_dbs(tmp_path)
    before = {n: duckdb.connect(str(d / n), read_only=True).execute(
        "SELECT count(*) FROM duckdb_constraints() WHERE constraint_type='FOREIGN KEY'").fetchone()[0] for n in cyc.DBS}
    out = cyc.denormalize_step(d, apply=True)
    for n in cyc.DBS:
        assert out[n]['applied'] and out[n]['rows_changed'] == {}
        con = duckdb.connect(str(d / n), read_only=True)
        assert con.execute("SELECT count(*) FROM duckdb_constraints() WHERE constraint_type='FOREIGN KEY'").fetchone()[0] == before[n]
        con.close()
        assert cyc.set_db_version.same_content(str(d / n), str(DB_DIR / n))


def test_rules_catch_missing_reason_and_value_status_mismatch(tmp_path):
    d = _copy_dbs(tmp_path)
    name = 'compick_finance_fsb_3y.duckdb'
    con = duckdb.connect(str(d / name))
    con.execute("UPDATE metrics SET status_reason='' WHERE status_ko='공란' AND corp_code=(SELECT min(corp_code) FROM metrics WHERE status_ko='공란')")
    con.close()
    con = duckdb.connect(str(d / name), read_only=True)
    assert cyc.rules_report(con, name)['r7_missing_reason'] >= 1
    con.close()
    p2 = 'compick_general_p2_fy2025.duckdb'
    con = duckdb.connect(str(d / p2))
    con.execute("UPDATE metrics SET value=0 WHERE status='not_confirmed'")  # a blank turned into 0 is exactly what R6 forbids
    con.close()
    con = duckdb.connect(str(d / p2), read_only=True)
    assert cyc.rules_report(con, p2)['r6_value_status_mismatch'] == 1
    con.close()
