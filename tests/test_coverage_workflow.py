import unittest

from app.application.skill_gap import SkillGapAnalysisService
from app.domain.courses import Course
from app.domain.jobs import Job
from app.workflows.coverage_workflow import CoverageWorkflow


class MemoryRepository:
    """测试用数据访问对象，不读取文件。"""

    def __init__(self, records):
        self.records = records
        self.read_count = 0

    def list_jobs(self):
        self.read_count += 1
        return self.records

    def list_courses(self):
        self.read_count += 1
        return self.records

class CoverageWorkflowTests(unittest.TestCase):

    def setUp(self):
        self.job_repository = MemoryRepository([
            Job(
                title="大模型应用工程师",
                category="应用开发",
                description="使用Python和Docker开发与部署应用。",
                skills={
                    "编程语言": "Python",
                    "工程化与部署": "Docker",
                },
                source="测试岗位.xlsx",
                sheet="Sheet1",
                row=2,
            ),
            Job(
                title="数据分析工程师",
                category="数据分析",
                description="使用SQL分析业务数据。",
                skills={
                    "编程语言": "SQL",
                },
                source="测试岗位.xlsx",
                sheet="Sheet1",
                row=3,
            ),
        ])

        self.course_repository = MemoryRepository([
            Course(
                name="Python程序设计",
                credits=3.0,
                skills="python",
                source="测试课程.xlsx",
                sheet="Sheet1",
                row=2,
            ),
        ])

        self.service = SkillGapAnalysisService(
            job_repository=self.job_repository,
            course_repository=self.course_repository,
            school="测试大学",
        )

        self.workflow = CoverageWorkflow(
            service=self.service,
        )

    def test_coverage_and_evidence(self):
        result = self.workflow.run(
            school="测试大学",
            title_keyword="大模型",
        )

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["sample_count"], 1)
        self.assertEqual(result["unique_skill_count"], 2)

        covered = result["with_course_evidence"]["items"]
        uncovered = result["without_course_evidence"]["items"]

        self.assertEqual(
            [item["skill"] for item in covered],
            ["Python"],
        )
        self.assertEqual(
            [item["skill"] for item in uncovered],
            ["Docker"],
        )

        self.assertEqual(
            covered[0]["course_evidence"][0]["row"],
            2,
        )
        self.assertEqual(
            uncovered[0]["job_evidence"][0]["row"],
            2,
        )

        self.assertEqual(
            result["workflow"]["consistency_check"],
            "passed",
        )

    def test_category_filter(self):
        result = self.workflow.run(
            school="测试大学",
            category="数据分析",
        )

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["sample_count"], 1)

        uncovered = result["without_course_evidence"]["items"]

        self.assertEqual(
            [item["skill"] for item in uncovered],
            ["SQL"],
        )

    def test_title_and_category_use_intersection(self):
        result = self.workflow.run(
            school="测试大学",
            title_keyword="大模型",
            category="数据分析",
        )

        self.assertEqual(result["status"], "no_match")

    def test_unsupported_school_stops_before_reading(self):
        result = self.workflow.run(
            school="其他大学",
            title_keyword="大模型",
        )

        self.assertEqual(
            result["status"],
            "unsupported_school",
        )
        self.assertEqual(self.job_repository.read_count, 0)
        self.assertEqual(self.course_repository.read_count, 0)

    def test_missing_filters_stops_before_reading(self):
        result = self.workflow.run(
            school="测试大学",
        )

        self.assertEqual(result["status"], "invalid_input")
        self.assertEqual(self.job_repository.read_count, 0)
        self.assertEqual(self.course_repository.read_count, 0)

    def test_invalid_category(self):
        result = self.workflow.run(
            school="测试大学",
            category="不存在的类别",
        )

        self.assertEqual(
            result["status"],
            "invalid_category",
        )
        self.assertIn(
            "应用开发",
            result["available_categories"],
        )
    
    def test_inconsistent_result_is_rejected(self):
        result = self.service.analyze(
            title_keyword="大模型",
        )

        # 人为破坏结果中的数量关系。
        result["unique_skill_count"] += 1

        update = self.workflow.check_result({
            "status": "success",
            "result": result,
        })

        self.assertEqual(
            update["status"],
            "invalid_result",
        )
        self.assertTrue(
            update["result"]["issues"]
        )

    def test_invalid_eligibility_stops_before_reading(self):
        result = self.workflow.run(
            school="测试大学", title_keyword="大模型", eligibility_status="推荐"
        )
        self.assertEqual(result["status"], "invalid_input")
        self.assertEqual(self.job_repository.read_count, 0)
        self.assertEqual(self.course_repository.read_count, 0)

    def test_inconsistent_course_nature_is_rejected(self):
        result = self.service.analyze(title_keyword="大模型")
        item = result["with_course_evidence"]["items"][0]
        item["required_course_count"] = item["supporting_course_count"] + 1
        update = self.workflow.check_result({"status": "success", "result": result})
        self.assertEqual(update["status"], "invalid_result")

    def test_inconsistent_coverage_basis_is_rejected(self):
        result = self.service.analyze(title_keyword="大模型")
        result["with_course_evidence"]["items"][0]["coverage_basis"] = "no_evidence_found"
        update = self.workflow.check_result({"status": "success", "result": result})
        self.assertEqual(update["status"], "invalid_result")

    def test_course_code_survives_workflow_validation(self):
        from dataclasses import replace

        self.course_repository.records = [
            replace(self.course_repository.records[0], course_code="PY1001")
        ]
        result = self.workflow.run(school="测试大学", title_keyword="大模型")
        self.assertEqual(
            result["with_course_evidence"]["items"][0]["course_evidence"][0]["course_code"],
            "PY1001",
        )

if __name__ == "__main__":
    unittest.main()
