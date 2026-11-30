"""Actual49 auxiliary NPS matching keys: verbatim, complete, hash-bound, no new required cells."""
import json,shutil
from pathlib import Path
import pytest
import filter.nps_match_keys_v28 as n
ROOT=Path(__file__).resolve().parent;RAW=ROOT/'data/sample49_raw'

@pytest.fixture(scope='module')
def rows():return n.extract(RAW,ROOT)

@pytest.fixture
def sandbox(tmp_path):
 raw=tmp_path/'raw';(raw/'company').mkdir(parents=True)
 for p in (RAW/'company').glob('*.json'):shutil.copy2(p,raw/'company'/p.name)
 return raw

def test_actual49_complete_verbatim(rows):
 assert len(rows)==49 and n.summary(rows)['missing_values']==0
 for r in rows:
  d=json.loads((RAW/r['source_file']).read_text());assert r['corp_name_full']==d['corp_name'] and r['bizr_no']==d['bizr_no'] and len(r['bizr_no'])==10 and r['bizr_no_prefix6']==r['bizr_no'][:6]
 assert next(r for r in rows if r['corp_code']=='00540571')['corp_name_full']=='(주)엘디티'

def test_auxiliary_classification_not_score_or_required(rows):
 s=n.summary(rows);assert s['score_input'] is False and 'not_in_45_required' in s['classification']

def test_spec_rows_bound():
 assert [r['key'] for r in n.spec_rows(ROOT)]==['corp_name_full','bizr_no']

@pytest.mark.parametrize('field,value,reason',[('bizr_no','','bizr_no_missing_or_not_10_digits'),('bizr_no','12345','bizr_no_missing_or_not_10_digits'),('bizr_no',1068112972,'bizr_no_missing_or_not_10_digits'),('bizr_no','１０６８１５０１１３','bizr_no_missing_or_not_10_digits'),('bizr_no','106815011３','bizr_no_missing_or_not_10_digits'),
 ('corp_name',' (주)디모아','corp_name_full_missing_or_untrimmed'),('corp_name','','corp_name_full_missing_or_untrimmed'),('corp_code','00000000','company_identity_mismatch')])
def test_invalid_values_block_even_with_rebound_hash(sandbox,monkeypatch,field,value,reason):
 p=sandbox/'company/00125725.json';d=json.loads(p.read_text());d[field]=value;p.write_text(json.dumps(d,ensure_ascii=False))
 pinned=n.pinned_raw_hashes(ROOT);pinned=dict(pinned,**{'company/00125725.json':n.sha(p.read_bytes())});monkeypatch.setattr(n,'pinned_raw_hashes',lambda root:pinned)
 with pytest.raises(ValueError,match=reason):n.extract(sandbox,ROOT)

def test_unpinned_raw_change_blocks(sandbox):
 p=sandbox/'company/00125725.json';p.write_text(p.read_text().replace('1068150113','1068150114'))
 with pytest.raises(ValueError,match='raw_company_file_hash_mismatch'):n.extract(sandbox,ROOT)

def test_deleted_company_file_blocks(sandbox):
 (sandbox/'company/00125725.json').unlink()
 with pytest.raises(FileNotFoundError):n.extract(sandbox,ROOT)

def test_spec_change_blocks(monkeypatch,tmp_path):
 q=tmp_path/n.SPEC;q.parent.mkdir(parents=True);q.write_text((ROOT/n.SPEC).read_text().replace('bizr_no,company.json','bizr_no,list.json'))
 with pytest.raises(ValueError,match='spec_rows_changed'):n.spec_rows(tmp_path)

def test_export_roundtrip_and_tamper(tmp_path,rows):
 n.write(tmp_path,rows);assert n.compare(tmp_path,rows)==[]
 p=tmp_path/'nps_match_keys_v28.csv';p.write_text(p.read_text(encoding='utf-8-sig').replace(rows[0]['bizr_no'],'',1),encoding='utf-8-sig')
 assert {'code':'v28_nps_keys_csv_fresh_mismatch'} in n.compare(tmp_path,rows)
 (tmp_path/'nps_match_keys_v28.json').unlink();assert {'code':'v28_nps_keys_json_missing_or_invalid'} in n.compare(tmp_path,rows)

def test_csv_keeps_leading_zero_strings(tmp_path,rows):
 n.write(tmp_path,rows);text=(tmp_path/'nps_match_keys_v28.csv').read_text(encoding='utf-8-sig');assert '00114765' in text and rows[0]['bizr_no'] in text
