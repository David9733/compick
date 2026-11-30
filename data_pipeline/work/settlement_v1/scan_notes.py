"""Scan the separate-FS notes (재무제표 주석) of settlement-class firms for settlement-money rows.

Prints candidate rows only; deciding which row is customer settlement money is done by a person
per company and recorded in settlement_cells_v1.json. No value is promoted here.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'p2_filter_v1'))
sys.path.insert(0, str(HERE.parent / 'p2_filter_v1' / 'core'))
import doc_fs_v1 as d  # noqa: E402
from textdec import dec  # noqa: E402

NOTES_START = re.compile(r'<TITLE[^>]*>\s*(?:\d+\.\s*)?(?:재무제표\s*)?주\s*석\s*</TITLE>')  # _00760 '주석' or main '재무제표 주석'
NEXT_TITLE = re.compile(r'<TITLE[^>]*>')
KEY = re.compile(r'가맹점|정산|예수|예치|선불|충전금|고객|이용자|미지급금|별도관리|신탁')


def notes_tables(xml_path):
    s = dec(Path(xml_path).read_bytes())
    m = NOTES_START.search(s)
    if not m:
        raise ValueError('separate_notes_not_found')
    e = NEXT_TITLE.search(s, m.end())
    sec = s[m.end():e.start() if e else len(s)]
    unit = None
    out = []
    for chunk in re.split(r'(<TABLE[^>]*>.*?</TABLE>)', sec, flags=re.S):
        u = d.UNIT.search(d.cell_text(chunk))
        if u:
            unit = u.group(1)
        if not chunk.startswith('<TABLE'):
            continue
        for tr in re.findall(r'<TR[^>]*>(.*?)</TR>', chunk, flags=re.S):
            cells = [d.cell_text(c) for c in re.findall(r'<(?:TD|TE|TU|TH)[^>]*>(.*?)</(?:TD|TE|TU|TH)>', tr, flags=re.S)]
            if cells and KEY.search(cells[0]):
                out.append((unit, cells))
    return out


def main(raw, firms_json):
    firms = json.loads(Path(firms_json).read_text())
    for f in firms:
        base = Path(raw) / 'document' / f['rcept_no']
        xml = base / f"{f['rcept_no']}_00760.xml"  # separate audit report; main report when it is not attached
        if not xml.exists():
            xml = base / f"{f['rcept_no']}.xml"
        print(f"== {f['name']} {f['corp_code']} {f['rcept_no']}")
        try:
            rows = notes_tables(xml)
        except ValueError as exc:
            print('  ', exc)
            continue
        seen = set()
        for unit, cells in rows:
            key = (cells[0], tuple(cells[1:3]))
            if key in seen:
                continue
            seen.add(key)
            print(f"   [{unit}] {cells[0][:30]} | {' | '.join(cells[1:4])[:90]}")


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
