import unittest
from process_jobs import deduplicate, SkillExtractor, classify, ROOT
import json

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
        fields,ev=self.extract.extract('大模型工程师','使用RAG、C++、C#、Prompt、Spring开发；使用PyTorch。')
        words=set('、'.join(fields.values()).split('、'))
        self.assertNotIn('R',words);self.assertNotIn('C',words);self.assertNotIn('PR',words);self.assertNotIn('R语言',words)
        self.assertIn('C++',words);self.assertIn('C#',words);self.assertIn('PyTorch',words)
        text='大模型工程师\n使用RAG、C++、C#、Prompt、Spring开发;使用PyTorch。'
        from process_jobs import normalized
        text=normalized('大模型工程师')+'\n'+normalized('使用RAG、C++、C#、Prompt、Spring开发；使用PyTorch。')
        for e in ev:self.assertEqual(text[e['起始位置']:e['结束位置']],e['原文命中'])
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
