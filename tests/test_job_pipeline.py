import json
import unittest

from job_data_pipeline.process_jobs import (
    ROOT,
    classify,
    deduplicate,
)
from job_data_pipeline.skill_extraction import SkillExtractor
from job_data_pipeline.text import normalized

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.cfg=json.loads((ROOT/'rules/processing_rules.json').read_text(encoding='utf8'))
        self.extract=SkillExtractor(json.loads((ROOT/'rules/skill_dictionary.json').read_text(encoding='utf8')),self.cfg)
    def row(self,ident,time,description='Python开发',**extra):
        return {'职位唯一ID':ident,'数据采集时间':time,'职位标题':'开发工程师','公司名称':'测试公司','工作城市':'苏州','职位描述':description,'_file':'test.xlsx','_row':2,'_sheet':'Sheet1','_sha':'test',**extra}
    def test_latest_snapshot_and_provenance(self):
        a=self.row('same','2026-01-01',薪资='10-15K')
        b=self.row('same','2026-02-01',薪资='15-20K');b['_row']=3
        merged,provenance,_,_=deduplicate([a,b])
        self.assertEqual(len(merged),1)
        self.assertEqual(merged[0]['薪资'],'15-20K')
        self.assertEqual(len(provenance),2)
    def test_same_content_different_ids_not_merged(self):
        merged,_,_,suspects=deduplicate([self.row('a','2026-01-01'),self.row('b','2026-01-01')])
        self.assertEqual(len(merged),2)
        self.assertEqual(len(suspects),2)
    def test_empty_identity_never_collapses(self):
        a=self.row('','');a['公司名称']=''
        self.assertEqual(len(deduplicate([a,dict(a)])[0]),2)
    def test_short_tokens_and_evidence(self):
        title = "大模型工程师"
        description = "使用RAG、C++、C#、Prompt、Spring开发；使用PyTorch。"

        fields, evidence = self.extract.extract(title, description)
        words = set("、".join(fields.values()).split("、"))

        # 其他词内部出现的短字符，不能作为独立技能。
        self.assertNotIn("R", words)
        self.assertNotIn("C", words)
        self.assertNotIn("PR", words)
        self.assertNotIn("R语言", words)

        # 明确出现的完整技能应当保留。
        self.assertIn("C++", words)
        self.assertIn("C#", words)
        self.assertIn("PyTorch", words)

        text = normalized(title) + "\n" + normalized(description)

        # 证据位置应能还原出实际命中的文本。
        for item in evidence:
            self.assertEqual(
                text[item["起始位置"]:item["结束位置"]],
                item["原文命中"],
            )
    def test_explicit_short_language(self):
        fields,_=self.extract.extract('软件工程师','熟悉C语言与R语言以及Python3。')
        words=set('、'.join(fields.values()).split('、'))
        self.assertIn('C',words);self.assertIn('Python',words)
    def test_sales_title_does_not_become_developer(self):
        result=classify('AI软件销售','了解Python、RAG及客户需求',self.cfg)
        self.assertEqual(result[0],'-1')
    def test_business_department_is_not_sales_occupation(self):
        self.assertEqual(classify('AI Agent工程师（营销内容中台）','使用Python开发Agent',self.cfg)[0],'4')
        self.assertEqual(classify('财务软件开发工程师','软件开发',self.cfg)[0],'4')
    def test_new_engineering_classes(self):
        self.assertEqual(classify('机械设计工程师','SolidWorks和机械制图',self.cfg)[0],'7')
        self.assertEqual(classify('FPGA硬件工程师','FPGA、PCB设计',self.cfg)[0],'8')

if __name__=='__main__':unittest.main()
