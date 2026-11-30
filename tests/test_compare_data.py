"""자료·산정 기준 중복 및 은행 보류 표시의 JS 회귀 검사."""
from pathlib import Path
import subprocess


def test_compare_source_rows_and_bank_score_states():
    root = Path(__file__).resolve().parents[1]
    subprocess.run(['node', str(root / 'tests/test_compare_data.mjs')], cwd=root, check=True, capture_output=True, text=True)
