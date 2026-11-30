"""실행 데이터 폴더 (2026-10-29 승연: 회원 DB가 frontend 안에 있는 게 어색함).

앱이 돌면서 쓰는 파일(회원 DB community.sqlite, 출퇴근 캐시 commute_cache.sqlite, 뉴스 캐시 news_cache.json)은
코드(frontend)나 버전 붙은 분석 DB(db)와 따로 runtime 폴더에 둔다. 배포 zip과 깃에는 넣지 않는다.

찾는 순서: 환경변수 COMPICK_RUNTIME_DIR → 앱 폴더 옆의 runtime/(이 프로젝트) → 앱 폴더 안 runtime/(zip으로 받은 경우).
예전 위치(data/)에 파일이 있고 새 위치에 없으면 처음 한 번 옮긴다.
"""
import os
import shutil
from pathlib import Path

APP = Path(__file__).resolve().parents[1]  # 앱 루트 (backend/ 한 단계 위)


def runtime_dir(app=APP):
    raw = os.environ.get('COMPICK_RUNTIME_DIR')
    if raw:
        path = Path(raw).expanduser()
    elif (Path(app).parent / 'runtime').is_dir():
        path = Path(app).parent / 'runtime'
    else:
        path = Path(app) / 'runtime'
    path.mkdir(parents=True, exist_ok=True)
    return path


def runtime_file(name, app=APP):
    target = runtime_dir(app) / name
    old = Path(app) / 'data' / name
    if not target.exists() and old.exists():
        shutil.move(str(old), str(target))
    return target
