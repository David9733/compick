"""HTTPS 인증서 설정과 카카오 연결 실패 안내. 실행: .venv/bin/python -m pytest tests/test_net_tls.py -q"""
from pathlib import Path
import ssl
import sys
import urllib.error

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import commute_transport as ct  # noqa: E402
import net_tls  # noqa: E402


def test_context_keeps_certificate_checks_on():
    context = net_tls.tls_context()

    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.cert_store_stats()['x509_ca'] > 0


def test_every_outbound_module_uses_shared_tls():
    backend = Path(__file__).resolve().parents[1] / 'backend'
    for name in ('commute_transport', 'fuel_price', 'grok_client', 'news_rss', 'news_service'):
        assert 'net_tls' in (backend / f'{name}.py').read_text(encoding='utf-8'), name


def _failing(error):
    def fake(request, timeout):
        raise error
    return fake


def test_certificate_failure_is_named_for_the_user(monkeypatch):
    monkeypatch.setattr(ct.net_tls, 'urlopen', _failing(urllib.error.URLError(ssl.SSLCertVerificationError('bad'))))

    code, body = ct.http_get('/v2/local/search/keyword.json', {'query': '공덕역'}, 'k')

    assert code == 0
    assert '인증서' in ct.reason(code, body)


def test_plain_connection_failure_keeps_internet_message(monkeypatch):
    monkeypatch.setattr(ct.net_tls, 'urlopen', _failing(urllib.error.URLError(OSError('down'))))

    code, body = ct.http_get('/v2/local/search/keyword.json', {'query': '공덕역'}, 'k')

    assert ct.reason(code, body) == '인터넷 연결 실패'


def test_background_commute_results_do_not_rebuild_open_report():
    """출퇴근 자동 계산 응답마다 화면을 다시 그리면 보고서 iframe이 다시 열려 깜박인다."""
    app_js = (Path(__file__).resolve().parents[1] / 'frontend' / 'app.js').read_text(encoding='utf-8')

    assert 'reportStaysOpen' in app_js


def test_notepad_saved_env_gives_chat_and_fuel_keys(monkeypatch, tmp_path):
    import fuel_price
    import rag_service
    monkeypatch.delenv('OPINET_API_KEY', raising=False)
    env_file = tmp_path / '.env'
    env_file.write_bytes('# 키 모음\nOPINET_API_KEY=o1\nANTHROPIC_API_KEY=a1\n'.encode('cp949'))

    assert fuel_price.load_key(env_file) == 'o1'
    assert rag_service._dotenv_key(env_file) == 'a1'
    monkeypatch.delenv('ANTHROPIC_API_KEY', raising=False)
    assert rag_service._named_key('ANTHROPIC_API_KEY', env_file) == 'a1'
