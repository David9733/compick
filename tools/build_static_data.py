"""Vercel 배포용 정적 자료를 만든다 (2026-11-03).

  .venv/bin/python tools/build_static_data.py

- frontend/data/snapshot.json : 기업 자료 전체(app.py snapshot()과 같은 내용). 화면과 API(api/index.py)가 함께 읽는다.
- frontend/data/news_cache.json : 지금까지 모은 회사 뉴스(runtime/news_cache.json 복사). 서버리스에서는 새로 받지 않는다.
DB나 뉴스가 바뀌면 다시 실행한 뒤 커밋·배포한다.
"""
from pathlib import Path
import hashlib
import json
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'backend'))

import data_reports   # noqa: E402
from financial_analysis import load_financial_analysis   # noqa: E402
from runtime_paths import runtime_file   # noqa: E402

OUT = ROOT / 'frontend' / 'data'


def main():
    result = {'general': {}, 'finance': {}, 'database_info': data_reports.database_info(),
              'financial_analysis': load_financial_analysis()}
    for kind in ('general', 'finance'):
        result[kind] = data_reports.load_all_reports(kind)
    body = json.dumps(result, ensure_ascii=False, default=str, sort_keys=True)
    result = json.loads(body)
    result['version'] = hashlib.sha256(body.encode()).hexdigest()[:16]
    OUT.mkdir(exist_ok=True)
    (OUT / 'snapshot.json').write_text(json.dumps(result, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    # host.html이 서버(첫 켜짐 10~20초)를 기다리지 않고 기업 자료부터 띄우게 버전만 따로 둔다(11/03)
    (OUT / 'version.json').write_text(json.dumps({'version': result['version']}), encoding='utf-8')
    news = runtime_file('news_cache.json')
    if news.exists():
        shutil.copyfile(news, OUT / 'news_cache.json')
    print('snapshot', result['version'], (OUT / 'snapshot.json').stat().st_size, 'bytes',
          '| news', (OUT / 'news_cache.json').stat().st_size if (OUT / 'news_cache.json').exists() else 0, 'bytes')


if __name__ == '__main__':
    main()
