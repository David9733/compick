"""HTTPS 연결 공통 설정 (2026-11-04).

python.org 맥 파이썬은 인증서 설치 명령을 돌리지 않으면 모든 HTTPS가 인증서 오류로 실패한다.
시스템 인증서를 그대로 쓰고 certifi 묶음을 더한다. 회사·학교 망의 시스템 루트 인증서도 계속 통한다.
"""
from functools import lru_cache
import ssl
import urllib.request


@lru_cache(maxsize=1)
def tls_context():
    context = ssl.create_default_context()
    try:
        import certifi
        context.load_verify_locations(cafile=certifi.where())
    except (ImportError, OSError):
        pass  # certifi가 없으면 시스템 인증서만 쓴다
    return context


def urlopen(request, timeout):
    return urllib.request.urlopen(request, timeout=timeout, context=tls_context())
