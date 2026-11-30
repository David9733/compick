"""개인 총점 기여 표시가 기존 점수 엔진과 같은 값·상태를 사용하는지 검사."""
from pathlib import Path
import subprocess


def test_personal_contributions():
    result = subprocess.run(['node', str(Path(__file__).with_suffix('.mjs'))], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
