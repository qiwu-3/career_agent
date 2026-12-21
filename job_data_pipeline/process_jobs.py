"""Reproducible, offline job merge/deduplication/extraction/classification pipeline.
Inputs are never overwritten. XLSX export is delegated to export_workbook.mjs.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import unicodedata
from urllib.parse import unquote, urlsplit
import pandas as pd

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parent
sys.path.insert(0,str(PROJECT))
from app.domain.job_eligibility import assess_undergraduate_eligibility
from app.domain.skills import normalize_skill, parse_skill_list
from app.domain.skill_registry import (
    get_skill_registry,
)

RAW_COLUMNS=['序号','数据采集时间','职位状态','职位标题','薪资','工作城市','工作区域','工作地点','经验要求','学历要求','岗位标签','职位描述','职位详情链接','职位唯一ID','公司名称','融资情况','公司规模','所属行业','公司详情链接','招聘负责人','活跃状态','招聘者职位']

def normalized(text):
    return unicodedata.normalize('NFKC',str(text or '')).replace('\u200b','').strip()

def key(text):
    return re.sub(r'\s+','',normalized(text)).casefold()

def digest(text):
    return hashlib.sha256(text.encode('utf8')).hexdigest()

def file_sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def city_key(text):
    return key(text).removesuffix('市')

def job_identifier(row):
    explicit=normalized(row.get('职位唯一ID',''))
    url=normalized(row.get('职位详情链接',''))
    m=re.search(r'/job_detail/([^/?#]+)',url)
    from_url=unquote(m[1]).removesuffix('.html') if m else ''
    explicit=explicit.removesuffix('.html')
    return explicit or from_url, bool(explicit and from_url and explicit!=from_url)

def parse_time(row):
    t=pd.to_datetime(row.get('数据采集时间',''),errors='coerce',utc=True)
    if pd.notna(t):return int(t.value)
    m=re.search(r'(20\d{6})_(\d{6})',row['_file'])
    if m:
        t=pd.to_datetime(''.join(m.groups()),format='%Y%m%d%H%M%S',errors='coerce',utc=True)
        if pd.notna(t):return int(t.value)
    return -1

def deduplicate(records):
    """Exact strong job ID first. No fuzzy merging or merging different IDs."""
    groups=defaultdict(list)
    for index,row in enumerate(records):
        identity,conflict=job_identifier(row)
        row['_id_conflict']=conflict
        fallback_fields=[row.get(c,'') for c in ['公司名称','职位标题','工作城市','职位描述']]
        if identity:
            identity_key='id:'+identity
        elif all(key(x) for x in fallback_fields):
            identity_key='exact:'+digest('|'.join(key(x) for x in fallback_fields))
        else:
            identity_key='unkeyed:'+str(index)
        groups[identity_key].append(row)
    merged=[];provenance=[];changes=[];suspects=[]
    for identity_key,snapshots in sorted(groups.items()):
        ordered=sorted(snapshots,key=lambda r:(parse_time(r),sum(bool(r.get(c,'')) for c in RAW_COLUMNS),r['_file'],r['_row']),reverse=True)
        newest=ordered[0]
        result={c:newest.get(c,'') for c in RAW_COLUMNS}
        uid=digest(identity_key)[:24]
        filled=[]
        for c in RAW_COLUMNS:
            if not result[c]:
                donor=next((r for r in ordered if r.get(c,'')),None)
                if donor:
                    result[c]=donor[c];filled.append(c)
                    changes.append({'记录ID':uid,'字段':c,'处理':'最新快照缺失，回填历史非空值','来源文件':donor['_file'],'来源行号':donor['_row']})
        result.update({'处理记录ID':uid,'去重键类型':identity_key.split(':')[0],'快照数':len(snapshots),
          '采用来源文件':newest['_file'],'采用来源工作表':newest['_sheet'],'采用来源行号':newest['_row'],
          '原始来源数':len(snapshots),'回填字段':'、'.join(filled),'ID与链接冲突':any(r['_id_conflict'] for r in snapshots)})
        for r in snapshots:
            provenance.append({'处理记录ID':uid,'来源文件':r['_file'],'工作表':r['_sheet'],'来源行号':r['_row'],
              '采集时间':r.get('数据采集时间',''),'采用为主快照':r is newest,'文件SHA256':r['_sha'],
              '旧岗位类别':r.get('AI岗位类别名称',''),'旧筛选状态':r.get('筛选状态','')})
        conflicts=[]
        for c in ['公司名称','职位标题','工作城市','薪资','学历要求','经验要求','职位描述']:
            values={key(r.get(c,'')) for r in snapshots if r.get(c,'')}
            if len(values)>1:conflicts.append(c)
        result['快照变化字段']='、'.join(conflicts)
        hard_conflict=result['ID与链接冲突'] or any(len({key(r.get(c,'')) for r in snapshots if r.get(c,'')})>1 for c in ['公司名称'])
        result['身份冲突待核查']=hard_conflict
        old_labels=sorted({r.get('AI岗位类别名称','') for r in snapshots if r.get('AI岗位类别名称','')})
        result['历史类别名称']='、'.join(old_labels)
        result['历史技能字段']=json.dumps({r['_file']+':'+str(r['_row']):{c:v for c,v in r.items() if c.startswith('技能_') and v} for r in snapshots if any(c.startswith('技能_') for c in r)},ensure_ascii=False)
        result['_identity']=identity_key
        merged.append(result)
    # Same content under different IDs is a review candidate, never silently collapsed.
    contentgroups=defaultdict(list)
    for r in merged:
        if all(r.get(c,'') for c in ['公司名称','职位标题','职位描述']):
            contentgroups[digest('|'.join(key(r[c]) for c in ['公司名称','职位标题','工作城市','职位描述']))].append(r)
    for group in contentgroups.values():
        if len(group)>1:
            for r in group:suspects.append({'处理记录ID':r['处理记录ID'],'同内容不同身份记录数':len(group),'处理':'保留各职位ID，不自动合并','职位标题':r['职位标题'],'公司名称':r['公司名称']})
    return merged,provenance,changes,suspects

def term_pattern(term):
    escaped=re.escape(normalized(term))
    if re.search(r'[A-Za-z]',term):
        return re.compile(r'(?<![A-Za-z0-9_])'+escaped+r'(?![A-Za-z0-9_+#])',re.I)
    return re.compile(escaped,re.I)

class SkillExtractor:

    def __init__(self, keywords, config):
        self.registry = get_skill_registry()

        excluded = {
            key(item)
            for item in config[
                "ambiguous_skills_excluded"
            ]
        }

        self.entries = {}

        for dimension, terms in keywords.items():
            entries = []
            seen = set()

            for term in terms:
                if key(term) in excluded:
                    continue

                identity = self.registry.resolve(term)

                # 当前维度已经收录该技能时，
                # 同时识别它在注册表中的明确别名。
                spellings = self.registry.names_for(term)

                for spelling in spellings:
                    if key(spelling) in excluded:
                        continue

                    entry_key = (
                        spelling.casefold(),
                        identity.skill_id,
                    )

                    if entry_key in seen:
                        continue

                    seen.add(entry_key)

                    entries.append((
                        spelling,
                        identity,
                        term_pattern(spelling),
                    ))

            self.entries[dimension] = entries

    def extract(self, title, description):
        text = (
            normalized(title)
            + "\n"
            + normalized(description)
        )

        fields = {}
        evidence = []

        for dimension, entries in self.entries.items():
            candidates = []

            for term, identity, pattern in entries:
                for match in pattern.finditer(text):
                    candidates.append((
                        match.start(),
                        match.end(),
                        identity,
                        term,
                    ))

            accepted = []
            names = {}

            for start, end, identity, term in sorted(
                candidates,
                key=lambda item: (
                    -(item[1] - item[0]),
                    item[0],
                    item[2].skill_id,
                ),
            ):
                if any(
                    start >= previous_start
                    and end <= previous_end
                    for previous_start, previous_end
                    in accepted
                ):
                    continue

                accepted.append((start, end))

                if identity.skill_id in names:
                    continue

                names[identity.skill_id] = identity.name

                evidence.append({
                    "维度": dimension,
                    "技能编号": identity.skill_id,
                    "技能名称": identity.name,
                    "技能类别": identity.category,
                    "是否正式登记": identity.registered,
                    "注册表版本": self.registry.version,
                    "命中词": term,
                    "原文命中": text[start:end],
                    "起始位置": start,
                    "结束位置": end,
                    "原文片段": text[
                        max(0, start - 65):
                        min(len(text), end + 100)
                    ],
                    "文本口径": (
                        "NFKC规范化标题+换行+描述；"
                        "仅字面提及，不判断要求强度"
                    ),
                })

            fields["技能_" + dimension] = "、".join(
                sorted(
                    names.values(),
                    key=str.casefold,
                )
            )

        return fields, evidence

def classify(title,description,config):
    title=normalized(title);description=normalized(description)
    primary_title=re.split(r'[（(]',title,maxsplit=1)[0]
    neg=[t for t in config['nontechnical_titles'] if term_pattern(t).search(primary_title)]
    # A business department in parentheses is not the occupation itself.
    if neg and not any(x in primary_title for x in ['销售','客服','运营','产品经理','会计','出纳']):
        if re.search(r'软件|开发|算法|硬件|机械|电气|嵌入式|工程师',primary_title,re.I):
            neg=[]
    scores=[]
    for code,rule in config['categories'].items():
        hits_title=[w for w in rule['title'] if term_pattern(w).search(title)]
        hits_body=[w for w in rule['body'] if term_pattern(w).search(description)]
        score=min(len(hits_title),3)*config['title_weight']+min(len(hits_body),6)*config['body_weight']
        scores.append((score,len(hits_title),code,hits_title,hits_body))
    scores.sort(key=lambda x:(-x[0],-x[1],int(x[2])))
    best=scores[0];second=scores[1]
    # Domain-specific title beats generic development/algorithm keyword when supported.
    bycode={s[2]:s for s in scores}
    specific=[s for s in scores if s[2] in {'2','3','5','6','7','8'} and s[1]>0]
    if specific and best[2] in {'1','4'}:
        first=specific[0]
        if first[0]>=best[0]-config['title_weight']:best=first
    if neg:
        return '-1','非技术或业务岗位','标题非技术方向，待复核','标题命中：'+'、'.join(neg),json.dumps(scores,ensure_ascii=False)
    if best[1]==0 and best[0]<config['min_body_score']:
        return '0','待分类','证据不足','现有规则未找到充分职业方向依据',json.dumps(scores,ensure_ascii=False)
    tied=[s for s in scores if s[2]!=best[2] and s[0]==best[0] and s[1]==best[1] and s[2] not in {'1','4'}]
    if tied and best[2] not in {'1','4'}:
        return '0','待分类','多类别冲突','候选：'+config['categories'][best[2]]['name']+'、'+'、'.join(config['categories'][s[2]]['name'] for s in tied),json.dumps(scores,ensure_ascii=False)
    return best[2],config['categories'][best[2]]['name'],'规则初分待复核','标题：'+'、'.join(best[3])+'；描述：'+'、'.join(best[4]),json.dumps(scores,ensure_ascii=False)

def write_csv(path,rows,columns=None):
    columns=columns or list(dict.fromkeys(c for r in rows for c in r))
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore');w.writeheader();w.writerows(rows)

def load_course_maps():
    from app.infrastructure.curriculum_registry import CURRICULA
    from app.infrastructure.course_repository import ExcelCourseRepository
    coursemaps=[]
    for config in CURRICULA.values():
        if not config.path.is_file():continue
        courses=ExcelCourseRepository(config.path,config.major,config.version).list_courses()
        index=defaultdict(list)
        for c in courses:
            for skill in parse_skill_list(c.skills):index[skill].append(c)
        coursemaps.append((config,index,file_sha(config.path)))
    return coursemaps

def run(args):
    source=Path(args.input_dir).resolve();out=Path(args.output_dir).resolve()
    assert source!=out and not out.is_relative_to(ROOT/'rules')
    out.mkdir(parents=True,exist_ok=True)
    config=json.loads((ROOT/'rules/processing_rules.json').read_text(encoding='utf8'))
    keywords=json.loads((ROOT/'rules/skill_dictionary.json').read_text(encoding='utf8'))
    extractor=SkillExtractor(keywords,config)
    records=[];inputs=[]
    # Explicit pattern prevents generated XLSX/backups from becoming future raw inputs.
    files=sorted({*source.glob('boss_jobs_*.xlsx'),*([source/'统计.xlsx'] if (source/'统计.xlsx').exists() else [])})
    if not files:raise ValueError('没有找到统计.xlsx或boss_jobs_*.xlsx输入文件')
    for p in files:
        if p.name.startswith('~$'):continue
        h=file_sha(p)
        with pd.ExcelFile(p) as x:
            sheet=x.sheet_names[0];df=pd.read_excel(x,sheet_name=sheet,dtype=str,keep_default_na=False)
        for c in ['职位标题','职位描述']:
            if c not in df:raise ValueError(p.name+'缺少列：'+c)
        inputs.append({'文件':p.name,'工作表':sheet,'记录数':len(df),'SHA256':h})
        for i,row in enumerate(df.to_dict('records'),2):
            row={str(k):str(v) for k,v in row.items()}
            records.append({**row,'_file':p.name,'_sheet':sheet,'_row':i,'_sha':h})
    print('输入',len(records),'条，开始按职位身份去重',flush=True)
    merged,provenance,fills,suspects=deduplicate(records)
    merged.sort(key=lambda r:(r['采用来源文件'],r['采用来源行号'],r['处理记录ID']))
    skill_evidence=[];classified=[];pending=[];nontarget=[];gaps=[];changes=[]
    coursemaps=load_course_maps()
    for i,row in enumerate(merged,1):
        title=row['职位标题'];desc=row['职位描述'];uid=row['处理记录ID']
        fields,ev=extractor.extract(title,desc)
        row.update(fields)
        code,name,state,reason,scores=classify(title,desc,config)
        if row['身份冲突待核查'] or not key(title) or not key(desc):
            code,name,state,reason='0','待分类','身份或文本缺失待核查','职位身份冲突或标题/描述缺失'
        row.update({'AI岗位类别代码':code,'AI岗位类别名称':name,'岗位分类状态':state,'岗位分类依据':reason,
          '岗位分类候选分数':scores,'处理规则版本':config['version'],'技能提取方法':'同一离线词典；英文边界匹配；最长重叠词优先；保留证据',
          '原文SHA256':digest(normalized(title)+'\n'+normalized(desc)),
          '筛选状态':'保留' if code not in {'0','-1'} else '待核查' if code=='0' else '非技术待复核',
          '剔除原因':'' if code not in {'0','-1'} else reason})
        eligibility=assess_undergraduate_eligibility(education_text=row['学历要求'],experience_text=row['经验要求'])
        row['应届生字段初筛']=eligibility['status']
        row['应届生初筛原因']=eligibility['education']['reason']+'；'+eligibility['experience']['reason']
        if '薪资' in row and not re.search(r'\d',row['薪资']):row['薪资质量']='缺少可识别数值，保留原文'
        else:row['薪资质量']='未解析，仅保留原文'
        if code=='0':pending.append(row)
        elif code=='-1':nontarget.append(row)
        else:classified.append(row)
        for e in ev:skill_evidence.append({'处理记录ID':uid,**e})
        if row['历史类别名称'] and row['历史类别名称']!=name:
            changes.append({'处理记录ID':uid,'职位标题':title,'旧类别':row['历史类别名称'],'新类别':name,'说明':'历史分类非金标准；新规则统一初分，保留差异供复核'})
        if code not in {'0','-1'}:
            allskills={}
            for c,v in fields.items():
                if c.startswith(('技能_A1','技能_A2')):continue
                allskills.update(parse_skill_list(v))
            for cfg,index,sha in coursemaps:
                required=[];elective=[];uncovered=[]
                for sk,display in allskills.items():
                    matches=index.get(sk,[])
                    if any(c.is_required for c in matches):required.append(display)
                    elif matches:elective.append(display)
                    else:uncovered.append(display)
                gaps.append({'处理记录ID':uid,'职位标题':title,'专业':cfg.major,'入学年级':cfg.version,
                  '岗位技能数':len(allskills),'必修课程覆盖技能数':len(required),'仅选修课程覆盖技能数':len(elective),'未找到覆盖技能数':len(uncovered),
                  '必修覆盖技能':'、'.join(sorted(required)),'仅选修覆盖技能':'、'.join(sorted(elective)),
                  '未找到覆盖技能':'、'.join(sorted(uncovered)),'课程文件':cfg.filename,'课程文件SHA256':sha,
                  '口径':'规范化技能名称精确匹配；不是学生能力评分；未找到不代表未教授'})
        if i%500==0:print('处理',i,'/',len(merged),flush=True)
    # Record-to-row map for the exact workbook used by the Agent.
    for i,r in enumerate(classified,2):r['输出Excel行号']=i
    rawclean=[{k:v for k,v in r.items() if not k.startswith('_')} for r in merged]
    clean=lambda rows:[{k:v for k,v in r.items() if not k.startswith('_')} for r in rows]
    write_csv(out/'全部岗位_去重后.csv',rawclean)
    write_csv(out/'技术岗位_供Agent读取.csv',clean(classified))
    write_csv(out/'技能命中证据.csv',skill_evidence)
    write_csv(out/'课程技能对照.csv',gaps)
    write_csv(out/'去重来源映射.csv',provenance)
    write_csv(out/'历史回填记录.csv',fills,columns=['处理记录ID','字段','处理','来源文件','来源行号'])
    write_csv(out/'同内容不同ID待核查.csv',suspects,columns=['处理记录ID','同内容不同身份记录数','处理','职位标题','公司名称'])
    # Full raw snapshots remain in private JSONL; no private data in the code folder.
    with (out/'原始快照.jsonl').open('w',encoding='utf8') as f:
        for r in records:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    stats={'input_rows':len(records),'input_files':len(files),'deduplicated_rows':len(merged),
      'duplicates_removed':len(records)-len(merged),'technical_rows':len(classified),'pending_rows':len(pending),
      'nontechnical_review_rows':len(nontarget),'skill_evidence_rows':len(skill_evidence),'course_comparisons':len(gaps),
      'course_versions':len(coursemaps),'possible_duplicate_records':len(suspects),
      'categories':dict(Counter(r['AI岗位类别名称'] for r in merged)),
      'cities':dict(Counter(r['工作城市'] or '未知' for r in merged)),
      'eligibility':dict(Counter(r['应届生字段初筛'] for r in classified)),
      'historical_category_changes':len(changes),'rules_version':config['version'],
      'processor_sha256':file_sha(Path(__file__)),
      'eligibility_rules_sha256':file_sha(PROJECT/'app/domain/job_eligibility.py'),
      'skill_normalization_sha256':file_sha(PROJECT/'app/domain/skills.py'),
      'course_sources':[{'major':c.major,'version':c.version,'file':c.filename,'sha256':h} for c,idx,h in coursemaps],
      'rules_sha256':file_sha(ROOT/'rules/processing_rules.json'),'dictionary_sha256':file_sha(ROOT/'rules/skill_dictionary.json'),
      'inputs':inputs,'historical_scope':'旧分类、技能不当金标准；全部重算；保留所有快照及旧字段以审计',
      'classification_method':'离线规则候选分类，未调用LLM、未人工全量核验',
      'created_at_utc':datetime.now(timezone.utc).isoformat()}
    assert len(records)==len(merged)+stats['duplicates_removed']
    assert len(merged)==len(classified)+len(pending)+len(nontarget)
    assert len({r['处理记录ID'] for r in merged})==len(merged)
    assert len(provenance)==len(records)
    for p in files:assert file_sha(p)==next(i['SHA256'] for i in inputs if i['文件']==p.name)
    (out/'处理报告.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding='utf8')
    # Small audit workbook rather than dumping the large evidence ledger into XLSX.
    labels={'input_rows':'输入记录数','deduplicated_rows':'去重后岗位数','duplicates_removed':'合并重复快照数','technical_rows':'技术岗位初分数','pending_rows':'待分类岗位数','nontechnical_review_rows':'非技术待复核数','skill_evidence_rows':'技能命中证据数','course_comparisons':'专业年级对照数'}
    summary=[{'指标':label,'数量':stats[k]} for k,label in labels.items()]
    front=['处理记录ID','职位标题','AI岗位类别名称','岗位分类状态','工作城市','薪资','学历要求','经验要求','应届生字段初筛','公司名称','公司规模']
    details=front+['职位描述','职位详情链接','职位唯一ID','数据采集时间','岗位分类依据','原文SHA256','采用来源文件','采用来源行号','快照数','回填字段','快照变化字段','历史类别名称']+list(fields)
    extras=[c for c in RAW_COLUMNS if c not in details]+['处理规则版本','应届生初筛原因','薪资质量','筛选状态','剔除原因','输出Excel行号','身份冲突待核查','ID与链接冲突','技能提取方法']
    details+=extras
    pack=lambda rows:[{c:r.get(c,'') for c in details} for r in rows]
    payload={'sheets':[{'name':'岗位数据','rows':pack(classified),'columns':details},
      {'name':'处理汇总','rows':summary},{'name':'待分类','rows':pack(pending),'columns':details},
      {'name':'非技术待复核','rows':pack(nontarget),'columns':details},
      {'name':'输入清单','rows':inputs},{'name':'分类变化','rows':changes,'columns':['处理记录ID','职位标题','旧类别','新类别','说明']}],
      'expected_first_rows':len(classified),'output_file':'岗位合并_处理后.xlsx'}
    (out/'workbook_payload.json').write_text(json.dumps(payload,ensure_ascii=False),encoding='utf8')
    print(json.dumps(stats,ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input-dir',default=str(PROJECT/'data/private/jobs'))
    parser.add_argument('--output-dir',required=True)
    run(parser.parse_args())
