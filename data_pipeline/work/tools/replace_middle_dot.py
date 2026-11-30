"""Replace the middle dot (·) in our own documents and screen strings with Korean conjunctions.

Rules: spaced ' · ' -> ', ';  3+ items -> commas;  two items -> 와/과 by the final consonant of the first word,
' 및 ' after a Latin word, ', ' for numbers and code identifiers.  Usage: python3 replace_middle_dot.py [--write] FILE...
Source texts copied from filings are not in the file list and are never touched.
"""
import re
import sys
from pathlib import Path

TOKEN = r"[^\s·,()\[\]'\"`|:/]+"
CHAIN = re.compile(rf'{TOKEN}(?:·{TOKEN})+')


def is_code(t):
    return bool(re.fullmatch(r'[a-z0-9_]+[a-z0-9_]*', t)) or '_' in t


def joiner(a, b):
    last = a[-1]
    if '가' <= last <= '힣':
        return ('과 ' if (ord(last) - 0xAC00) % 28 else '와 ')
    if last.isdigit() or is_code(a) or is_code(b):
        return ', '
    return ' 및 '


def fix_chain(m):
    parts = m.group(0).split('·')
    if len(parts) >= 3:
        return ', '.join(parts)
    a, b = parts
    j = joiner(a, b)
    return a + (j if j != ', ' else ', ') + b


def transform(text):
    text = text.replace(' · ', ', ')
    return CHAIN.sub(fix_chain, text)


if __name__ == '__main__':
    write = '--write' in sys.argv
    for f in [a for a in sys.argv[1:] if a != '--write']:
        p = Path(f)
        old = p.read_text()
        new = transform(old)
        print(f'{old.count("·"):3d} -> {new.count("·"):3d}  {f}')
        if write and new != old:
            p.write_text(new)
