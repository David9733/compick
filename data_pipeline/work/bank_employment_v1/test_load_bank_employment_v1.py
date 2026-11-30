"""load_bank_employment_v1: 79곳 매핑, 공개 규칙 75/4, 뷰 재계산 = JSON, 다시 돌려도 같음, 매핑 빠지면 거부."""
import shutil
import sys
from pathlib import Path

import duckdb
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import load_bank_employment_v1 as lb  # noqa: E402

DB = HERE.parents[0] / 'db' / 'compick_finance_fsb_3y.duckdb'


@pytest.fixture()
def db_copy(tmp_path):
    out = tmp_path / 'fin.duckdb'
    shutil.copy2(DB, out)
    return out


def test_load_counts_rule_and_rerun(db_copy):
    first = lb.load(str(db_copy))
    second = lb.load(str(db_copy))
    assert first == second
    assert first['mapped'] == 79 and first['view_checked'] == 79
    assert first['employment_status'] == {'scored': 75, 'held': 4}
    assert sorted(n for n, _ in first['held']) == ['HB', '대백', '신한', '영진']
    assert first['rows']['app_bank_employment'] == first['rows']['bank_pay_scores'] == 79


def test_refuses_when_a_bank_is_unmapped(db_copy):
    data = lb.read_inputs(lb.DEFAULT_INPUTS)
    data['h4'][0] = dict(data['h4'][0], bank_code='9999999')
    con = duckdb.connect(str(db_copy), read_only=True)
    try:
        with pytest.raises(lb.BankEmploymentError):
            lb.bank_map(con, data)
    finally:
        con.close()
