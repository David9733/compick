"""xAI Grok 예비 클라이언트 (2026-11-03, 승연: Gemini가 바쁠 때 Grok으로).

- OpenAI 호환 /v1/chat/completions에 JSON 스키마 구조화 출력으로 부른다. 표준 라이브러리(urllib)만 쓴다.
- rag_service가 Gemini·Claude와 같은 모양(parse → stop_reason, parsed_output / judge → MeaningVerdicts)으로 쓴다.
- 키는 XAI_API_KEY. 키 값은 로그·예외 문구에 넣지 않는다.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from types import SimpleNamespace

import net_tls

API_URL = 'https://api.x.ai/v1/chat/completions'
GROK_MODEL = os.environ.get('COMPICK_GROK_MODEL', 'grok-4.7')
# Groq(gsk_로 시작하는 키, xAI Grok과 다른 회사)도 같은 OpenAI 호환 방식이라 주소·모델만 바꿔 쓴다(11/03)
GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'
GROQ_MODEL = os.environ.get('COMPICK_GROQ_MODEL', 'openai/gpt-oss-120b')
TIMEOUT_S = 30.0


def endpoint_for(key):
    """키 모양으로 (주소, 기본 모델). gsk_ → Groq, 그 밖 → xAI."""
    return (GROQ_URL, GROQ_MODEL) if str(key).startswith('gsk_') else (API_URL, GROK_MODEL)


class GrokError(Exception):
    """호출 실패. code는 HTTP 상태(연결 실패는 None)."""

    def __init__(self, code, kind='http', detail=''):
        super().__init__(f'grok {kind} error code={code}')
        self.code = code
        self.kind = kind
        self.detail = detail   # xAI가 준 오류 설명(앞 200자). 키는 들어 있지 않다


def _post(key, body, timeout, opener=net_tls.urlopen, url=API_URL):
    req = urllib.request.Request(url, data=json.dumps(body, ensure_ascii=False).encode(), method='POST',
                                 headers={'Authorization': f'Bearer {key}', 'Content-Type': 'application/json',
                                          # Groq 앞 Cloudflare가 urllib 기본 User-Agent를 403(1010)으로 막는다
                                          'User-Agent': 'compick-rag/1.0'})
    try:
        with opener(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        try:
            detail = exc.read().decode('utf-8', 'replace')[:200].replace(key, '***')
        except Exception:
            detail = ''
        raise GrokError(exc.code, detail=detail) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise GrokError(None, 'network') from None
    except ValueError:
        raise GrokError(None, 'format') from None


class GrokClient:
    provider = 'grok'

    def __init__(self, key, answer_model, verdict_model, system, judge_system, max_tokens,
                 model=None, timeout=TIMEOUT_S, opener=net_tls.urlopen):
        self._url, default_model = endpoint_for(key)
        self._key, self._model, self._timeout, self._opener = key, model or default_model, timeout, opener
        self._answer_model, self._verdict_model = answer_model, verdict_model
        self._system, self._judge_system, self._max_tokens = system, judge_system, max_tokens

    def _chat(self, system, messages, schema_model, name, max_tokens):
        body = {'model': self._model, 'max_tokens': max_tokens, 'temperature': 0.2,
                'messages': [{'role': 'system', 'content': system}] + [
                    {'role': 'assistant' if m['role'] == 'assistant' else 'user', 'content': m['content']} for m in messages],
                'response_format': {'type': 'json_schema',
                                    'json_schema': {'name': name, 'schema': schema_model.model_json_schema()}}}
        data = _post(self._key, body, self._timeout, self._opener, self._url)
        choice = ((data or {}).get('choices') or [{}])[0]
        finish = str(choice.get('finish_reason') or '')
        text = ((choice.get('message') or {}).get('content') or '').strip()
        try:
            parsed = schema_model(**json.loads(text)) if text else None
        except (ValueError, TypeError):
            parsed = None
        return finish, parsed

    def parse(self, messages):
        """rag 답변 1회. → SimpleNamespace(stop_reason, parsed_output)"""
        finish, parsed = self._chat(self._system, messages, self._answer_model, 'rag_answer', self._max_tokens)
        stop = 'max_tokens' if finish == 'length' else 'refusal' if finish == 'content_filter' else 'end_turn'
        return SimpleNamespace(stop_reason=stop, parsed_output=parsed)

    def judge(self, text):
        """의미 판정 1회. MeaningVerdicts 또는 None."""
        _, parsed = self._chat(self._judge_system, [{'role': 'user', 'content': text}], self._verdict_model,
                               'meaning_verdicts', 600)
        return parsed
