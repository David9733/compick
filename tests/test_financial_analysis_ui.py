"""금융 분석 프론트의 결측·보류·선택 상태 회귀 검사."""
from pathlib import Path
import subprocess


def test_financial_analysis_ui():
    result = subprocess.run(['node', str(Path(__file__).with_suffix('.mjs'))], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
