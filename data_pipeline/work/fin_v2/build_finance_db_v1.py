"""Build db/compick_finance_fsb_latest.duckdb (P1, 저축은행, no scores)."""
import math
import sys
from collections import Counter
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
sys.path.insert(0, str(HERE / "filter"))
import fsb_adapter_v2 as adapter  # noqa: E402

DB_PATH = WORK / "db" / "compick_finance_fsb_latest.duckdb"
STATUS_MAP = {
    "관측": "observed", "명시적0": "explicit_zero", "공시면제": "exempt",
    "면제추정": "presumed_exempt", "공란": "not_confirmed", "미공시": "not_confirmed",
    "충돌": "not_confirmed", "파싱실패": "not_confirmed", "출처없음": "not_confirmed",
}
VALUE_STATUSES = {"observed", "explicit_zero"}
EXPECTED_KO = {"관측": 1182, "명시적0": 11, "공란": 1, "공시면제": 8, "면제추정": 62}
META = {
    "source": "저축은행중앙회 경영공시 결산공시 (latest period)",
    "note": "수치는 각 저축은행이 직접 입력한 값이며 금감원/중앙회가 검증하지 않음",
    "scores": "none",
    "missing_policy": "결측은 NULL + status로 표기 (0/평균 대입 없음)",
    "persona": "p1",
    "model": "finance",
}


def build():
    cells = adapter.classify(str(HERE))
    unknown = {c["status"] for c in cells} - set(STATUS_MAP)
    if unknown:
        raise ValueError(f"unmapped statuses: {unknown}")
    companies, metrics = {}, []
    for c in cells:
        prov = c["provenance"]
        st = STATUS_MAP[c["status"]]
        val = float(c["value"]) if st in VALUE_STATUSES and c["value"] is not None else None
        code = c["bank_code"]
        companies.setdefault(code, (code, c["bank_name"], "p1", "finance", "저축은행", prov["period_title"]))
        metrics.append((code, c["key"], prov["label"], val, prov["unit"], st, c["status"],
                        c["reason"] or "", prov["source_sha256"], prov["period_title"]))
    DB_PATH.parent.mkdir(exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))
    con.execute("CREATE TABLE meta(key VARCHAR, value VARCHAR)")
    con.executemany("INSERT INTO meta VALUES (?,?)", list(META.items()))
    con.execute("CREATE TABLE companies(corp_code VARCHAR PRIMARY KEY, name VARCHAR, persona VARCHAR, model VARCHAR, sector VARCHAR, period_title VARCHAR)")
    con.executemany("INSERT INTO companies VALUES (?,?,?,?,?,?)", list(companies.values()))
    con.execute("CREATE TABLE metrics(corp_code VARCHAR, metric_key VARCHAR, label VARCHAR, value DOUBLE, unit VARCHAR, status VARCHAR, status_ko VARCHAR, status_reason VARCHAR, source_sha256 VARCHAR, period_title VARCHAR)")
    con.executemany("INSERT INTO metrics VALUES (?,?,?,?,?,?,?,?,?,?)", metrics)
    con.execute("CREATE TABLE flags(corp_code VARCHAR, flag VARCHAR, message VARCHAR)")
    return con, cells


def verify(con, cells):
    q = lambda s: con.execute(s).fetchall()
    assert q("SELECT count(*) FROM companies")[0][0] == 79
    assert q("SELECT count(*) FROM metrics")[0][0] == 1264
    assert dict(Counter(c["status"] for c in cells)) == EXPECTED_KO
    assert dict(q("SELECT status_ko, count(*) FROM metrics GROUP BY 1")) == EXPECTED_KO
    vals = [r[0] for r in q("SELECT value FROM metrics WHERE value IS NOT NULL")]
    assert not any(math.isnan(v) for v in vals), "NaN"
    assert q("SELECT count(*) FROM metrics WHERE status NOT IN ('observed','explicit_zero') AND value IS NOT NULL")[0][0] == 0
    assert q("SELECT count(*) FROM metrics WHERE status IN ('observed','explicit_zero') AND value IS NULL")[0][0] == 0
    assert q("SELECT count(*) FROM (SELECT corp_code,metric_key FROM metrics GROUP BY 1,2 HAVING count(*)>1)")[0][0] == 0
    return {
        "rows": {t: q(f"SELECT count(*) FROM {t}")[0][0] for t in ("meta", "companies", "metrics", "flags")},
        "status": q("SELECT status, status_ko, count(*), count(*) FILTER (value IS NULL) FROM metrics GROUP BY 1,2 ORDER BY 3 DESC"),
    }


if __name__ == "__main__":
    con, cells = build()
    print(verify(con, cells))
    con.close()
    print("ALL CHECKS PASS", DB_PATH)
