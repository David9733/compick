"""Windows 호환 (2026-11-04): 한국어 Windows 기본 인코딩은 cp949라 UTF-8 파일을 인코딩 없이 읽으면 앱이 켜지다 죽는다."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_CODE = [ROOT / 'app.py', ROOT / 'launcher.py', *(ROOT / 'backend').rglob('*.py'), *(ROOT / 'company_report').rglob('*.py'), *(ROOT / 'api').rglob('*.py')]


def _without_encoding(path):
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', '')
        names = {k.arg for k in node.keywords}
        if name == 'read_text' and not node.args and 'encoding' not in names:
            yield f'{path.name}:{node.lineno}'
        if name == 'write_text' and len(node.args) < 2 and 'encoding' not in names:
            yield f'{path.name}:{node.lineno}'
        if name == 'open' and isinstance(node.func, ast.Name) and 'encoding' not in names:
            mode = node.args[1].value if len(node.args) > 1 and isinstance(node.args[1], ast.Constant) else 'r'
            if 'b' not in str(mode):
                yield f'{path.name}:{node.lineno}'


def test_app_code_names_encoding_for_every_text_file():
    assert [hit for path in APP_CODE for hit in _without_encoding(path)] == []


def test_windows_batch_files_use_crlf():
    for name in ('START_WINDOWS.bat', 'tools/set_api_keys.bat'):
        raw = (ROOT / name).read_bytes()
        assert raw.count(b'\n') == raw.count(b'\r\n') > 0, name


def test_launcher_never_lets_streamlit_ask_for_email():
    # headless가 아니면 처음 쓰는 컴퓨터에서 Streamlit이 Email을 묻고 멈춘다. 브라우저는 실행기가 연다
    source = (ROOT / 'launcher.py').read_text(encoding='utf-8')
    assert "'--server.headless','true'" in source and 'webbrowser.open' in source
