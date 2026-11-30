"""커뮤니티 욕설 필터 (2026-10-29 팀 피드백: 욕필터 필요).

글 제목·본문, 댓글, 닉네임에 쓴다. 띄어쓰기·숫자·기호를 끼워 넣은 변형(시 1 발, 씨.발)도 잡는다.
'시발점'처럼 욕과 글자가 겹치는 보통 낱말은 ALLOW에서 먼저 지운다. 걸리면 저장하지 않고 이유만 돌려준다.
"""
import re

E_PROFANITY = '욕설이나 비하 표현이 있어 올릴 수 없어요. 고친 뒤 다시 올려 주세요.'

# 붙여 쓴 형태 기준(공백·숫자·기호는 지운 뒤 비교)
WORDS = (
    '시발', '씨발', '씨빨', '씨바', '시바알', '쓰발', '쒸발', '씹', 'ㅅㅂ', 'ㅆㅂ', 'ㅅ ㅂ',
    '병신', '븅신', '빙신', 'ㅂㅅ', '좆', '존나', '졸라', 'ㅈㄴ', '지랄', 'ㅈㄹ',
    '개새끼', '개새', '새끼야', '개색', '개쌔', '개같', '미친놈', '미친년', '미친새', '또라이', '돌아이',
    '닥쳐', '엠창', '애미', '느금', '니미', '좃', '썅', '염병', '육시랄',
    '창녀', '걸레년', '한남충', '김치녀', '맘충', '틀딱', '급식충', '장애인새', '찐따',
    'fuck', 'shit', 'bitch', 'asshole', 'motherfucker',
)
ALLOW = ('시발점', '시발역', '시발택시', '씹다', '씹어', '씹는', '씹고', '씹을', '새끼손가락', '새끼발가락')
_STRIP = re.compile(r'[\s\d\W_]+', re.UNICODE)


def _normal(text):
    t = (text or '').lower()
    for word in ALLOW:
        t = t.replace(word, '')
    return _STRIP.sub('', t)


def has_profanity(*texts):
    for text in texts:
        if not text:
            continue
        t = _normal(text)
        if any(w.replace(' ', '') in t for w in WORDS):
            return True
    return False
