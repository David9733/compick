"""Start the packaged COMPICK app; create its environment when needed."""
from __future__ import annotations
import argparse
import importlib.metadata
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import venv
import webbrowser

ROOT=Path(__file__).resolve().parent
VERSION='1.64.0'
REQUIRED={
    'streamlit':VERSION,
    'duckdb':'2.0.0',
    'reportlab':'5.1.0',
    'playwright':'1.64.1',
    'anthropic':'2.3.0',
    'google-genai':'1.47.0',
    'pydantic':'2.14.2',
}
CHECK="import importlib.metadata as m; packages="+repr(REQUIRED)+"; print(all(m.version(k)==v for k,v in packages.items()))"

def free_port(preferred=None,host='127.0.0.1'):
    bind_host='0.0.0.0' if host=='0.0.0.0' else '127.0.0.1'
    for port in ([preferred] if preferred else range(8501,8521)):
        with socket.socket() as probe:
            try:probe.bind((bind_host,port))
            except OSError:continue
            return port
    raise RuntimeError('No available local port. Close another app or specify --port NUMBER.')

def local_lan_ip():
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
            s.connect(('10.255.255.255',1))
            ip=s.getsockname()[0]
            if ip and not ip.startswith('127.'):return ip
    except OSError:
        pass
    try:
        ip=socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith('127.'):return ip
    except OSError:
        pass
    return None

def interpreter():
    env_python=ROOT/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if env_python.exists():
        result=subprocess.run([str(env_python),'-c',CHECK],capture_output=True,text=True)
        if result.returncode==0 and result.stdout.strip()=='True':return env_python
    try:
        if all(importlib.metadata.version(k)==v for k,v in REQUIRED.items()):return Path(sys.executable)
    except importlib.metadata.PackageNotFoundError:pass
    print('Preparing COMPICK. The first run downloads the required packages.',flush=True)
    if not env_python.exists():venv.EnvBuilder(with_pip=True).create(ROOT/'.venv')
    subprocess.check_call([str(env_python),'-m','pip','install','--disable-pip-version-check','-r',str(ROOT/'requirements-local.txt')])
    return env_python

def open_when_ready(port):
    """서버가 뜨면 브라우저를 연다. Streamlit이 직접 열게 두면 처음 쓰는 컴퓨터에서 Email 질문에 멈춘다."""
    url=f'http://127.0.0.1:{port}'
    for _ in range(120):
        try:
            with urllib.request.urlopen(url+'/_stcore/health',timeout=1) as res:
                if res.status==200:
                    webbrowser.open(url)
                    return
        except OSError:
            time.sleep(0.5)

def main():
    if sys.version_info<(3,10):raise RuntimeError('Python 3.10 or newer is required.')
    parser=argparse.ArgumentParser(description='Run COMPICK locally')
    parser.add_argument('--port',type=int,help='Port number to bind (default: 8501-8520)')
    parser.add_argument('--headless',action='store_true',help='Do not open a browser window automatically')
    parser.add_argument('--lan',action='store_true',help='Bind to 0.0.0.0 for access from other devices on the same Wi-Fi/LAN')
    args=parser.parse_args()
    env_host=os.environ.get('COMPICK_HOST','').strip()
    host='0.0.0.0' if args.lan else (env_host or '127.0.0.1')
    port=free_port(args.port,host=host)
    python=interpreter()
    chrome = Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    if not chrome.exists():
        probe = subprocess.run([str(python), '-c', 'from pathlib import Path; from playwright.sync_api import sync_playwright; p=sync_playwright().start(); ok=Path(p.chromium.executable_path).exists(); p.stop(); raise SystemExit(0 if ok else 1)'])
        if probe.returncode:
            print('PDF 생성을 위한 Chromium을 설치합니다. 최초 한 번만 필요합니다.', flush=True)
            subprocess.check_call([str(python), '-m', 'playwright', 'install', 'chromium'])
    print(f'COMPICK: http://127.0.0.1:{port}',flush=True)
    if host=='0.0.0.0':
        lan_ip=local_lan_ip()
        if lan_ip:
            print(f'COMPICK (같은 Wi-Fi 접속 주소): http://{lan_ip}:{port}',flush=True)
        else:
            print(f'COMPICK (같은 Wi-Fi 접속): http://<내_컴퓨터_IP>:{port}',flush=True)
    elif host!='127.0.0.1':
        print(f'COMPICK (바인딩 주소): http://{host}:{port}',flush=True)
    if not args.headless:threading.Thread(target=open_when_ready,args=(port,),daemon=True).start()
    return subprocess.call([str(python),'-m','streamlit','run',str(ROOT/'app.py'),
        '--server.address',host,'--server.port',str(port),
        '--server.headless','true','--server.fileWatcherType','none',
        '--browser.gatherUsageStats','false'],cwd=ROOT,
        env={**os.environ,'PYTHONUTF8':'1'})  # 한국어 Windows 기본 인코딩(cp949)으로 UTF-8 파일을 읽다 죽지 않게

if __name__=='__main__':
    try:sys.exit(main())
    except KeyboardInterrupt:pass
    except Exception as exc:
        print(f'COMPICK could not start: {exc}',file=sys.stderr)
        sys.exit(1)
