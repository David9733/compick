"""운영팀용: 회원 한 명에게 새 복구 코드를 발급한다 (2026-11-03).

복구 코드가 없는 회원(11/03 이전 가입)이 비밀번호를 잊었을 때, 본인 확인을 마친 뒤 이 명령으로 코드를 만들어 전달한다.
예전 코드는 더 쓸 수 없게 된다. 코드 원문은 화면에만 한 번 출력하고 어디에도 저장하지 않는다.

  .venv/bin/python tools/issue_recovery_code.py <아이디>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import community_service as cs  # noqa: E402


def main(argv):
    if len(argv) != 2:
        raise SystemExit('사용법: tools/issue_recovery_code.py <아이디>')
    con = cs._connect()
    try:
        row = con.execute('SELECT id FROM users WHERE username=?', (argv[1].strip(),)).fetchone()
        if row is None or argv[1].strip() == cs.SYSTEM_USERNAME:
            raise SystemExit('그 아이디의 회원이 없어요.')
        code = cs._issue_recovery(con, row['id'])
        con.commit()
    finally:
        con.close()
    print(code)


if __name__ == '__main__':
    main(sys.argv)
