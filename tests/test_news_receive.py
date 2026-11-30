"""브라우저 뉴스 응답 순서·페이지 보정 회귀 검사."""
from pathlib import Path
import subprocess


def test_news_response_state():
    result = subprocess.run(['node', str(Path(__file__).with_suffix('.mjs'))], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
