"""NPS workplace matching keys (보조): corp_name_full and bizr_no for the fixed 49.

Spec: r6_sources/slack_20261026/nonfin_map_추가2행_slack_F0CBWR9EBUK.csv (two rows). By the
user's decision these are auxiliary extraction fields for 국민연금 매칭, not part of the 45
required completeness fields and not score inputs. Values are copied verbatim as strings from
raw company.json; each source file is bound to the raw SHA pinned in the reviewed v27
admission contract. A blank, untrimmed or non-10-digit value blocks the export.
No database operations.
"""
import csv,hashlib,io,json,re
from pathlib import Path
VERSION='nps-match-keys-v28'
FIELDS=['corp_code','corp_name_full','bizr_no','bizr_no_prefix6','source_file','source_sha256']
SPEC='r6_sources/slack_20261026/nonfin_map_추가2행_slack_F0CBWR9EBUK.csv'
SPEC_KEYS=[('corp_name_full','company.json','corp_name'),('bizr_no','company.json','bizr_no')]
sha=lambda b:hashlib.sha256(b).hexdigest()

def require(ok,reason):
 if not ok:raise ValueError('nps_keys_v28_'+reason)

def spec_rows(root):
 rows=list(csv.DictReader(io.StringIO((Path(root)/SPEC).read_text(encoding='utf-8-sig'))))
 require([(r['key'],r['API'],r['응답필드']) for r in rows]==SPEC_KEYS,'spec_rows_changed')
 return rows

def fixed_codes(root):
 u=json.loads((Path(root)/'expected_universe_v18.json').read_text())
 codes=[p['company_codes'] for p in u['panels'] if p['fiscal_year']==2024 and p['scope']=='OFS'];require(len(codes)==1 and len(codes[0])==49,'fixed49_universe')
 return sorted(codes[0])

def pinned_raw_hashes(root):
 m=json.loads((Path(root)/'targeted_recovery_manifest_v27.json').read_text());h=m.get('original_raw_files_sha256')
 require(isinstance(h,dict) and len(h)==1080,'pinned_raw_manifest_missing');return h

def extract(raw,root):
 raw=Path(raw);spec_rows(root);pinned=pinned_raw_hashes(root);rows=[]
 for co in fixed_codes(root):
  rel=f'company/{co}.json';blob=(raw/rel).read_bytes()
  require(pinned.get(rel)==sha(blob),'raw_company_file_hash_mismatch:'+co)
  d=json.loads(blob);require(d.get('status')=='000' and d.get('corp_code')==co,'company_identity_mismatch:'+co)
  name=d.get('corp_name');bizr=d.get('bizr_no')
  require(isinstance(name,str) and name!='' and name.strip()==name,'corp_name_full_missing_or_untrimmed:'+co)
  require(isinstance(bizr,str) and re.fullmatch(r'[0-9]{10}',bizr) is not None,'bizr_no_missing_or_not_10_digits:'+co)
  rows.append({'corp_code':co,'corp_name_full':name,'bizr_no':bizr,'bizr_no_prefix6':bizr[:6],'source_file':rel,'source_sha256':sha(blob)})
 require(len(rows)==49 and len({r['corp_code'] for r in rows})==49,'fixed49_rows')
 return rows

def summary(rows):
 return {'version':VERSION,'company_count':len(rows),'fields':['corp_name_full','bizr_no'],'missing_values':sum(1 for r in rows for k in ('corp_name_full','bizr_no') if not r[k]),
  'classification':'auxiliary_NPS_matching_keys_not_in_45_required_fields','score_input':False,'database_created':False}

def write(out,rows):
 out=Path(out);(out/'nps_match_keys_v28.json').write_text(json.dumps({'summary':summary(rows),'rows':rows},ensure_ascii=False,indent=2))
 with (out/'nps_match_keys_v28.csv').open('w',encoding='utf-8-sig',newline='') as fp:
  w=csv.DictWriter(fp,FIELDS);w.writeheader();w.writerows(rows)

def compare(out,rows):
 out=Path(out);issues=[]
 try:
  if json.loads((out/'nps_match_keys_v28.json').read_text())!={'summary':summary(rows),'rows':rows}:issues.append({'code':'v28_nps_keys_json_fresh_mismatch'})
 except (OSError,ValueError):issues.append({'code':'v28_nps_keys_json_missing_or_invalid'})
 try:
  with (out/'nps_match_keys_v28.csv').open(encoding='utf-8-sig',newline='') as fp:
   r=csv.DictReader(fp)
   if r.fieldnames!=FIELDS or list(r)!=[{k:str(x[k]) for k in FIELDS} for x in rows]:issues.append({'code':'v28_nps_keys_csv_fresh_mismatch'})
 except (OSError,ValueError,UnicodeError,csv.Error):issues.append({'code':'v28_nps_keys_csv_missing_or_invalid'})
 return issues
