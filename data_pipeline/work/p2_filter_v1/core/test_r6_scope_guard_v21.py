from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT/'filter'))
import r6_scope_guard_v21 as s
BASE=ROOT/'supplemental_v20/cash';MAN=json.loads((BASE/'manifest.json').read_text())
def notes(cc):
    e=next(r for r in MAN['reports'] if r['corp_code']==cc)
    return (BASE/e['notes']['file']).read_text()
def test_actual_dimoa_numbered_separate_section_has_CFS_comparatives():
    r=s.review(notes('00125725'),2025,2024)
    assert r['status']=='REJECT' and r['reason']=='actual_note_declares_comparative_CFS_not_requested_OFS'
def test_actual_hecto_admitted_source_has_explicit_separate_basis():
    assert s.review(notes('00763701'),2025,2023)['status']=='OFS_SCOPE_WITNESS'
def test_generic_future_standard_is_not_a_scope_declaration():
    assert s.review('<P>2027년 제1110호 연결재무제표 기준 변경을 검토합니다.</P>',2025,2024)['status']=='HOLD'
def test_nested_script_and_correction_cannot_become_a_scope_witness():
    sentence='회사의 재무제표는 기업회계기준서 제1027호 별도재무제표에 따른 별도재무제표입니다.'
    for tag in ['SCRIPT','STYLE','CORRECTION']:
        assert s.review('<P><'+tag+'>'+sentence+'</'+tag+'></P>',2025,2024)['status']=='HOLD'
        assert s.review('<'+tag+'><P>'+sentence+'</P></'+tag+'>',2025,2024)['status']=='HOLD'
def test_historical_CFS_declaration_overrides_current_separate_words():
    p='<P>회사의 재무제표는 기업회계기준서 제1027호 별도재무제표에 따른 별도재무제표입니다.</P>'
    assert s.review(notes('00125725')+p,2025,2024)['status']=='REJECT'
