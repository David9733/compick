#!/bin/bash
set -e
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then
  PYTHON=.venv/bin/python
elif command -v python3 >/dev/null 2>&1; then
  PYTHON=python3
else
  echo "Python 3.10 이상을 설치한 뒤 다시 실행해 주세요."
  read -r -p "종료하려면 Enter 키를 누르세요. "
  exit 1
fi
"$PYTHON" launcher.py "$@" || {
  read -r -p "실행에 실패했습니다. 위 오류를 확인한 뒤 Enter 키를 누르세요. "
  exit 1
}
