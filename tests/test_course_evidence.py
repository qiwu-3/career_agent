import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from app.infrastructure.course_evidence_repository import (
    ExcelCourseEvidenceRepository,
)


class CourseEvidenceTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.file_path = (
            Path(self.temp_dir.name) / "测试课程.xlsx"
        )

        records = [
            {
                "专业": "人工智能",
                "课程代码": "ARIN2006",
                "课程名称": "神经网络与深度学习",
                "技能名称": "PyTorch",
                "证据类型": "教学目标或教学内容",
                "大纲文件": "测试大纲.docx",
                "位置": "正文含表格段落23",
                "原文": "学习使用PyTorch进行模型训练。",
                "适用性说明": "测试数据。",
            },
            {
                "专业": "机器人工程",
                "课程代码": "TEST1001",
                "课程名称": "测试机器人课程",
                "技能名称": "PyTorch",
                "证据类型": "教学目标或教学内容",
                "大纲文件": "测试机器人大纲.docx",
                "位置": "正文含表格段落10",
                "原文": "使用PyTorch完成实验。",
                "适用性说明": "测试数据。",
            },
            {
                "专业": "人工智能",
                "课程代码": "DSBD8402",
                "课程名称": "数据科学导论",
                "技能名称": "数据科学",
                "证据类型": "培养方案课程名称（弱于大纲）",
                "大纲文件": "",
                "位置": "培养方案PDF第8页",
                "原文": "数据科学导论",
                "适用性说明": "仅课程名称提供主题线索。",
            },
        ]

        with pd.ExcelWriter(
            self.file_path,
            engine="openpyxl",
        ) as writer:
            pd.DataFrame(records).to_excel(
                writer,
                sheet_name="技能映射证据",
                index=False,
            )

        self.repository = ExcelCourseEvidenceRepository(
            self.file_path
        )

    def test_skill_matching_and_major_isolation(self):
        """大小写不同仍能匹配，但不能混入其他专业。"""
        result = self.repository.query(
            skill="pytorch",
            major="人工智能",
        )

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["evidence_count"], 1)

        evidence = result["matches"][0]

        self.assertEqual(
            evidence["course_code"],
            "ARIN2006",
        )
        self.assertEqual(evidence["skill"], "PyTorch")
        self.assertIn("PyTorch", evidence["quote"])

        self.assertEqual(
            evidence["table_source"]["row"],
            2,
        )

    def test_course_code_must_match(self):
        """即使技能相同，也不能返回其他课程的证据。"""
        result = self.repository.query(
            skill="PyTorch",
            major="人工智能",
            course_code="DSBD8402",
        )

        self.assertEqual(result["status"], "no_match")
        self.assertEqual(result["matches"], [])

    def test_title_evidence_keeps_its_type(self):
        """课程名依据不能被转换成教学大纲依据。"""
        result = self.repository.query(
            skill="数据科学",
            major="人工智能",
            course_code="DSBD8402",
        )

        self.assertEqual(result["status"], "success")

        evidence = result["matches"][0]

        self.assertEqual(
            evidence["evidence_type"],
            "培养方案课程名称（弱于大纲）",
        )
        self.assertEqual(evidence["source_file"], "")
        self.assertEqual(
            evidence["quote"],
            "数据科学导论",
        )

    def test_missing_evidence_sheet_is_not_no_match(self):
        """缺少证据表与查不到技能是不同情况。"""
        other_file = (
            Path(self.temp_dir.name) / "无证据表.xlsx"
        )

        pd.DataFrame({
            "课程名称": ["测试课程"],
        }).to_excel(
            other_file,
            index=False,
        )

        repository = ExcelCourseEvidenceRepository(
            other_file
        )

        result = repository.query(
            skill="Python",
            major="人工智能",
        )

        self.assertEqual(
            result["status"],
            "evidence_unavailable",
        )


if __name__ == "__main__":
    unittest.main()