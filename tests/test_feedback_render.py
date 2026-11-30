"""저축은행 점수·보류, 비교 문구, 페이지 범위, 커뮤니티 장식 회귀 검사."""
from pathlib import Path
import subprocess


def test_feedback_render_regressions():
    result = subprocess.run(
        ['node', str(Path(__file__).with_suffix('.mjs'))],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
