"""실행 데이터 폴더 (runtime_paths). 실행: .venv/bin/python -m pytest tests/test_runtime_paths.py -q"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))  # 서버 코드
import runtime_paths as rp  # noqa: E402


def test_env_wins(tmp_path, monkeypatch):
    monkeypatch.setenv('COMPICK_RUNTIME_DIR', str(tmp_path / 'rt'))
    assert rp.runtime_dir() == tmp_path / 'rt' and (tmp_path / 'rt').is_dir()


def test_sibling_runtime_folder_is_used_when_it_exists(tmp_path, monkeypatch):
    monkeypatch.delenv('COMPICK_RUNTIME_DIR', raising=False)
    app = tmp_path / 'frontend'; app.mkdir(); (tmp_path / 'runtime').mkdir()
    assert rp.runtime_dir(app) == tmp_path / 'runtime'


def test_package_runtime_folder_otherwise(tmp_path, monkeypatch):
    # zip으로 받은 사람: 위 폴더에 runtime이 없으면 패키지 안에 만든다(다운로드 폴더를 어지럽히지 않음)
    monkeypatch.delenv('COMPICK_RUNTIME_DIR', raising=False)
    app = tmp_path / 'COMPICK_v7'; app.mkdir()
    assert rp.runtime_dir(app) == app / 'runtime' and (app / 'runtime').is_dir()
    assert not (tmp_path / 'runtime').exists()


def test_file_moves_old_data_copy_once(tmp_path, monkeypatch):
    # 예전 위치(data/)에 파일이 있고 새 위치에 없으면 옮긴다. 둘 다 있으면 새 위치를 그대로 쓴다
    monkeypatch.setenv('COMPICK_RUNTIME_DIR', str(tmp_path / 'rt'))
    app = tmp_path / 'app'; (app / 'data').mkdir(parents=True)
    (app / 'data' / 'community.sqlite').write_bytes(b'old')
    p = rp.runtime_file('community.sqlite', app)
    assert p == tmp_path / 'rt' / 'community.sqlite' and p.read_bytes() == b'old'
    assert not (app / 'data' / 'community.sqlite').exists()
    (app / 'data' / 'community.sqlite').write_bytes(b'stale')
    assert rp.runtime_file('community.sqlite', app).read_bytes() == b'old'
