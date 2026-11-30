"""COMPICK 제출용 ZIP 만들기.

사용법 (앱 폴더에서):
    python3 make_submission_zip.py                  # 키 없는 공유용 ZIP
    python3 make_submission_zip.py --with-env       # .env(제출 전용 제한 키) 포함 ZIP
    python3 make_submission_zip.py --out 경로.zip    # 저장 위치 지정

빼는 것: .venv, 백업(*.bak*), __pycache__, 로그, runtime/(회원 DB·캐시), reference/·output/·analysis/ 작업 폴더.
.env는 --with-env일 때만 넣는다. 키 값은 화면에 출력하지 않는다.
"""
from __future__ import annotations
import argparse, datetime as dt, fnmatch, hashlib, json, os, sys, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOP = 'COMPICK'
INCLUDE_DIRS = ['.streamlit', 'backend', 'company_report', 'db', 'docs', 'frontend', 'report_inputs', 'tests', 'tools']
INCLUDE_FILES = ['.env.example', 'README.md', 'VERSION.json', 'START_COMPICK.command', 'START_MAC_LINUX.sh',
                 'START_WINDOWS.bat', 'app.py', 'launcher.py', 'requirements-local.txt', 'set_api_keys.bat',
                 'set_api_keys.sh', 'set_kakao_key.sh', 'make_submission_zip.py']
EXCLUDE = ['snapshot', 'pdf', '*.bak*', '*.pyc', '__pycache__', '.DS_Store', '*.log', '*.tmp', '*.tmp.*', '*.wal',
           '*.sqlite', '*.sqlite-*', 'runtime', '.venv', '.pytest_cache', 'node_modules', '.env', '.env.*.local']
KEY_NAMES = ['GEMINI_API_KEY', 'GOOGLE_API_KEY', 'KAKAO_REST_API_KEY', 'ANTHROPIC_API_KEY', 'OPINET_API_KEY']
EXEC = {'START_COMPICK.command', 'START_MAC_LINUX.sh', 'set_api_keys.sh', 'set_kakao_key.sh'}


def skipped(rel: Path) -> bool:
    return any(fnmatch.fnmatch(part, pat) for part in rel.parts for pat in EXCLUDE)


def collect():
    files = [ROOT / f for f in INCLUDE_FILES if (ROOT / f).is_file()]
    for d in INCLUDE_DIRS:
        base = ROOT / d
        if not base.is_dir():
            continue
        for p in sorted(base.rglob('*')):
            if p.is_file() and not skipped(p.relative_to(ROOT)):
                files.append(p)
    return files


def env_key_names(path: Path):
    names = []
    for line in path.read_text(encoding='utf-8').splitlines():
        if '=' in line and not line.lstrip().startswith('#'):
            k, v = line.split('=', 1)
            if k.strip() in KEY_NAMES and v.strip().strip('"').strip("'"):
                names.append(k.strip())
    return names


def main():
    ap = argparse.ArgumentParser(description='COMPICK 제출용 ZIP 만들기')
    ap.add_argument('--with-env', action='store_true', help='.env(제출 전용 제한 키)를 ZIP에 넣는다')
    ap.add_argument('--out', help='ZIP 저장 경로 (기본: 앱 폴더 옆)')
    a = ap.parse_args()
    today = dt.date.today().strftime('%Y%m%d')
    out = Path(a.out) if a.out else ROOT.parent / f'COMPICK_앱패키지_{today}{"_키포함" if a.with_env else ""}.zip'
    files = collect()
    if a.with_env:
        env = ROOT / '.env'
        if not env.is_file():
            sys.exit('.env가 없습니다. bash set_api_keys.sh(Windows는 set_api_keys.bat)로 제출 전용 키를 넣은 뒤 다시 실행하세요.')
        names = env_key_names(env)
        if not names:
            sys.exit('.env에 값이 들어 있는 키가 없습니다. 제출 전용 키를 넣은 뒤 다시 실행하세요.')
        files.append(env)
        print('포함할 키 이름(값은 표시 안 함):', ', '.join(names))
    manifest = {}
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix('.zip.part')
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in files:
            rel = p.relative_to(ROOT).as_posix()
            data = p.read_bytes()
            if rel != '.env':
                manifest[rel] = hashlib.sha256(data).hexdigest()
            info = zipfile.ZipInfo(f'{TOP}/{rel}', date_time=dt.datetime.fromtimestamp(p.stat().st_mtime).timetuple()[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = ((0o755 if p.name in EXEC else 0o644) | 0o100000) << 16
            z.writestr(info, data)
        z.writestr(f'{TOP}/manifest.sha256.json', json.dumps(dict(sorted(manifest.items())), ensure_ascii=False, indent=2))
    os.replace(tmp, out)
    print(f'완료: {out}  ({len(files) + 1}개 파일, {out.stat().st_size / 1e6:.1f} MB)')
    print('키 포함 여부:', '포함 (.env) — 발표 후 키 폐기 필요' if a.with_env else '미포함 (.env 제외)')


if __name__ == '__main__':
    main()
