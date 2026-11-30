"""제출 폴더에 실제 Anthropic 키가 들어가지 않게 막는다(2026-11-01 결정: 카카오 키는 .env에 두고 Anthropic 키만 뺀다).
Anthropic 키는 각자 .env·환경 변수·키체인으로 넣는다(README 참고). 예시 문구 `sk-ant-...`는 허용."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REAL_KEY = re.compile(r'sk-ant-[A-Za-z0-9_\-]{20,}')
SKIP_DIRS = {'.venv', 'node_modules', '__pycache__', '.pytest_cache', '.git'}


def test_no_real_anthropic_key_in_submission_folder():
    hits = []
    for path in ROOT.rglob('*'):
        if not path.is_file() or SKIP_DIRS & set(path.relative_to(ROOT).parts) or path.stat().st_size > 20_000_000:
            continue
        try:
            text = path.read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        if REAL_KEY.search(text):
            hits.append(str(path.relative_to(ROOT)))
    assert hits == [], f'실제 Anthropic 키로 보이는 문자열: {hits}'


def test_env_file_has_no_anthropic_key():
    env = ROOT / '.env'
    if env.exists():
        names = [line.split('=', 1)[0].strip() for line in env.read_text(encoding='utf-8').splitlines() if '=' in line]
        assert 'ANTHROPIC_API_KEY' not in names
