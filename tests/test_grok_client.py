"""Grok 예비 클라이언트 (2026-11-03): 요청 모양, 응답 해석, 오류 분류, Gemini 실패 때 Grok으로 답하기."""
import io
import json
import sys
import urllib.error
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import grok_client as gc  # noqa: E402
import rag_service as rs  # noqa: E402
from test_rag_service import _FakeGemini, _FakeTypes, ask  # noqa: E402,F401  (autouse 픽스처도 같이 쓴다)
from test_rag_service import _no_real_backup, fixture_index  # noqa: E402,F401


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _opener(content, finish='stop', seen=None):
    def open_(req, timeout):
        if seen is not None:
            seen.append((req, timeout))
        body = {'choices': [{'finish_reason': finish, 'message': {'content': json.dumps(content, ensure_ascii=False)}}]}
        return _Resp(json.dumps(body).encode())
    return open_


def _client(opener):
    return gc.GrokClient('secret-key', rs.RagAnswer, rs.MeaningVerdicts, 'sys', 'judge', 500, opener=opener)


def test_parse_sends_schema_and_bearer_key_and_reads_json():
    seen = []
    c = _client(_opener({'answer': '수수료예요[1].', 'used': [1], 'status': 'answered'}, seen=seen))
    out = c.parse([{'role': 'user', 'content': 'q'}])
    assert out.stop_reason == 'end_turn' and out.parsed_output.answer == '수수료예요[1].'
    req, _ = seen[0]
    body = json.loads(req.data)
    assert req.get_header('Authorization') == 'Bearer secret-key'
    assert body['response_format']['type'] == 'json_schema' and body['messages'][0] == {'role': 'system', 'content': 'sys'}


def test_parse_marks_length_and_bad_json():
    out = _client(_opener({'answer': 'x'}, finish='length')).parse([{'role': 'user', 'content': 'q'}])
    assert out.stop_reason == 'max_tokens' and out.parsed_output is None


def test_http_and_network_errors_hide_key():
    def http_err(req, timeout):
        raise urllib.error.HTTPError(gc.API_URL, 503, 'busy', {}, None)

    def net_err(req, timeout):
        raise urllib.error.URLError('down')
    for opener, code, kind in ((http_err, 503, 'http'), (net_err, None, 'network')):
        try:
            _client(opener).parse([{'role': 'user', 'content': 'q'}])
        except gc.GrokError as exc:
            assert exc.code == code and exc.kind == kind and 'secret-key' not in str(exc)
        else:
            raise AssertionError('no error')


def test_gemini_busy_without_claude_answers_with_grok(monkeypatch):
    err = type('ServerError', (Exception,), {})('overloaded'); err.code = 503
    gemini = rs.GeminiClient('k', sdk=SimpleNamespace(client=_FakeGemini(err, err), types=_FakeTypes), sleep=lambda s: None)
    grok = _client(_opener({'answer': '이 회사는 결제 수수료로 매출을 내요[1].', 'used': [1], 'status': 'answered'}))
    monkeypatch.setattr(rs, 'get_grok_client', lambda: grok)
    data = ask(gemini)['data']
    assert data['status'] == 'answered' and '수수료' in data['answer']


def test_groq_key_uses_groq_endpoint_and_model():
    seen = []
    c = gc.GrokClient('gsk_test', rs.RagAnswer, rs.MeaningVerdicts, 'sys', 'judge', 500,
                      opener=_opener({'answer': 'a', 'used': [], 'status': 'not_found'}, seen=seen))
    c.parse([{'role': 'user', 'content': 'q'}])
    req, _ = seen[0]
    assert req.full_url == gc.GROQ_URL and json.loads(req.data)['model'] == gc.GROQ_MODEL
    assert gc.endpoint_for('xai-abc')[0] == gc.API_URL


def test_grok_key_alone_is_enough_for_chatbot(monkeypatch):
    # README 약속: Gemini·Claude 키가 모두 없으면 Grok/Groq 키로 답한다
    grok = _client(_opener({'answer': 'a', 'used': [], 'status': 'not_found'}))
    monkeypatch.setattr(rs, 'load_gemini_key', lambda: '')
    monkeypatch.setattr(rs, 'load_key', lambda: '')
    monkeypatch.setattr(rs, 'get_grok_client', lambda: grok)
    assert rs.get_client() is grok
