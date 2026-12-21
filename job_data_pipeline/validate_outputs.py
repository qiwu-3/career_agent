"""Validate saved pipeline outputs independently of export and classification."""
import argparse,csv,hashlib,json,sys
from collections import Counter,defaultdict
from pathlib import Path
import pandas as pd
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from job_data_pipeline.text import normalized

PROJECT = ROOT.parent

def readcsv(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def verify(out,require_excel=False):
    out=Path(out)
    report=json.loads((out/'处理报告.json').read_text(encoding='utf8'))
    allrows=readcsv(out/'全部岗位_去重后.csv');active=readcsv(out/'技术岗位_供Agent读取.csv')
    provenance=readcsv(out/'去重来源映射.csv');ev=readcsv(out/'技能命中证据.csv');gaps=readcsv(out/'课程技能对照.csv')
    ids={r['处理记录ID']:r for r in allrows}
    assert len(ids)==len(allrows)==report['deduplicated_rows']
    assert len(provenance)==report['input_rows']
    assert len(provenance)-len(ids)==report['duplicates_removed']
    assert len(active)==report['technical_rows']
    assert len(ev)==report['skill_evidence_rows']
    assert len(gaps)==len(active)*report['course_versions']
    assert report['input_rows']==sum(r['记录数'] for r in report['inputs'])
    assert Counter(r['AI岗位类别名称'] for r in allrows)==report['categories']
    for row in report['inputs']:
        p=PROJECT/'data/private/jobs'/row['文件']
        assert hashlib.sha256(p.read_bytes()).hexdigest()==row['SHA256'],p
    from app.domain.skills import parse_skill_list
    evidence_map=defaultdict(set)
    for e in ev:
        job=ids[e['处理记录ID']]
        text=normalized(job['职位标题'])+'\n'+normalized(job['职位描述'])
        assert text[int(e['起始位置']):int(e['结束位置'])]==e['原文命中']
        assert e['原文命中'] in e['原文片段']
        evidence_map[e['处理记录ID'],e['维度']].add(e['技能名称'])
    for job in allrows:
        for col,text in job.items():
            if col.startswith('技能_'):
                actual=set(x for x in text.split('、') if x)
                assert actual==evidence_map[job['处理记录ID'],col.removeprefix('技能_')],(job['处理记录ID'],col)
    for g in gaps:
        assert int(g['岗位技能数'])==int(g['必修课程覆盖技能数'])+int(g['仅选修课程覆盖技能数'])+int(g['未找到覆盖技能数'])
    # Runtime SkillValidation must not strip published extracted terms.
    from app.domain.skill_validation import validate_extracted_skills
    for job in active:
        fields={c.removeprefix('技能_'):v for c,v in job.items() if c.startswith('技能_')}
        cleaned,excluded=validate_extracted_skills(fields,job['职位标题']+'\n'+job['职位描述'])
        assert not excluded, (job['处理记录ID'],excluded)
    workbook=out/'outputs/merged_v1/岗位合并_处理后.xlsx'
    if require_excel:
        assert workbook.is_file()
        expected=json.loads((out/'workbook_payload.json').read_text(encoding='utf8'))
        with pd.ExcelFile(workbook) as x:
            assert x.sheet_names==[s['name'] for s in expected['sheets']]
            for s in expected['sheets']:
                df=pd.read_excel(x,sheet_name=s['name'],dtype=str,keep_default_na=False)
                assert len(df)==len(s['rows']),(s['name'],len(df),len(s['rows']))
                for index in range(len(df)):
                    if index<0:continue
                    for c in df:
                        value=s['rows'][index].get(c,'')
                        if isinstance(value,bool):
                            assert df.iloc[index][c].casefold()==str(value).casefold()
                        else:assert df.iloc[index][c]==str(value),(s['name'],index,c)
        from app.infrastructure.job_repository import ExcelJobRepository
        loaded=ExcelJobRepository(workbook).list_jobs()
        assert len(loaded)==len(active)
        assert [j.title for j in loaded]==[j['职位标题'] for j in active]
    result={'status':'passed','input_hashes_unchanged':True,'provenance_rows':len(provenance),'unique_jobs':len(ids),
      'skill_evidence_verified':len(ev),'course_comparisons_verified':len(gaps),'excel_verified':require_excel,
      'rules_sha256':hashlib.sha256((ROOT/'rules/processing_rules.json').read_bytes()).hexdigest(),
      'limits':'Classification is rule-based and requires review; no manually labelled accuracy estimate.'}
    (out/'validation_report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output_dir');p.add_argument('--require-excel',action='store_true');a=p.parse_args();verify(a.output_dir,a.require_excel)
