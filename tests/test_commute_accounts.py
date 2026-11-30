"""출퇴근 계정별 로컬 캐시·전환·지연 응답 검사."""
from pathlib import Path
import subprocess


def test_commute_account_isolation():
    result = subprocess.run(['node', str(Path(__file__).with_suffix('.mjs'))], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
