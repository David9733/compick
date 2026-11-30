"""보고서 v2가 읽는 비교 묶음(DB)과 뉴스 캐시. 읽기 전용이며 네트워크를 쓰지 않는다."""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import sys  # noqa: E402
if str(ROOT / 'backend') not in sys.path:
    sys.path.insert(0, str(ROOT / 'backend'))
from runtime_paths import runtime_file  # noqa: E402
NEWS_CACHE = runtime_file('news_cache.json')


def _db_root() -> Path:
    return Path(os.getenv('COMPICK_DB_DIR', ROOT / 'db')).expanduser()


def load_group(kind: str) -> dict:
    """{'cards': {code: card}, 'metrics': {code: {metric_key: row}}}. 일반은 최신 연도 지표, 은행은 카드값."""
    from data_reports import load_catalog, open_db
    cards = {c['corp_code']: c for c in load_catalog(kind)}
    metrics: dict[str, dict] = {}
    if kind == 'general':
        db = open_db()
        try:
            cur = db.g.execute('SELECT corp_code, fiscal_year, metric_key, label, axis, higher_is_better, value, display_text '
                               'FROM app_metrics')
            names = [c[0] for c in cur.description]
            for row in cur.fetchall():
                m = dict(zip(names, row))
                card = cards.get(m['corp_code'])
                if not card or m['fiscal_year'] != card.get('fiscal_year'):
                    continue
                slot = metrics.setdefault(m['corp_code'], {})
                if m['metric_key'] not in slot or slot[m['metric_key']].get('axis') == 'display':
                    slot[m['metric_key']] = m
        finally:
            db.close()
    return {'kind': kind, 'cards': cards, 'metrics': metrics}


def load_news(kind: str, code: str, path: Path | None = None) -> dict:
    """news_service.NewsStore가 저장한 캐시에서 이 회사 항목만. 없으면 ok=False."""
    try:
        data = json.loads((path or NEWS_CACHE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {'ok': False, 'fetched_at': None, 'items': []}
    entry = (data.get('companies') or {}).get(f'{kind}:{code}') or {}
    from news_service import topic_of  # 캐시에 저장된 주제 대신 지금 규칙으로 다시 나눈다
    items = [{**x, 'topic': topic_of(x.get('title') or '')} for x in (entry.get('items') or [])]
    return {'ok': bool(entry.get('ok')), 'fetched_at': entry.get('fetched_at'), 'items': items}
