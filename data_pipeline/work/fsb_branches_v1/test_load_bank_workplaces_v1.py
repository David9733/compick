"""bank_workplaces.fetched_at을 한국시간 TIMESTAMP로 넣는지 (v2.12.0)."""
import datetime

import pytest

from load_bank_workplaces_v1 import kst_time


def test_kst_offset_kept_as_local_time():
    assert kst_time('2026-10-31T18:12:54+09:00') == datetime.datetime(2026, 10, 31, 18, 12, 54)


def test_other_offset_converted_to_kst():
    assert kst_time('2026-10-31T09:12:54+00:00') == datetime.datetime(2026, 10, 31, 18, 12, 54)


def test_missing_timezone_rejected():
    with pytest.raises(ValueError):
        kst_time('2026-10-31T18:12:54')
