import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.application.career_coverage import CareerCoverageService
from app.domain.courses import Course
from app.domain.jobs import Job
from app.infrastructure.job_repository import JobDataError
from app.tools.careers import compare_career_directions


class MemoryRepository:
    def __init__(self, records):
        self.records = records

    def list_jobs(self):
        return self.records

    def list_courses(self):
        return self.records


def make_job(row, category, experience="不限"):
    return Job(
        title="测试工程师",
        category=category,
        description="Python",
        skills={"编程语言": "Python"},
        source="测试岗位.xlsx",
        sheet="岗位数据",
        row=row,
        city="苏州",
        salary_text="10000-15000元/月",
        education_text="本科",
        experience_text=experience,
    )


class CareerToolTests(unittest.TestCase):
    def setUp(self):
        jobs = MemoryRepository([
            make_job(2, "软件开发"),
            make_job(3, "软件开发"),
            make_job(4, "算法研发", experience="5-10年"),
        ])

        courses = MemoryRepository([
            Course(
                name="Python程序设计",
                credits=4,
                skills="Python",
                source="测试课程.xlsx",
                sheet="课程技能匹配",
                row=2,
                major="人工智能",
                plan_version="2025",
                is_required=True,
                course_code="TEST1001",
            ),
        ])

        self.service = CareerCoverageService(
            job_repository=jobs,
            course_repository=courses,
            major="人工智能",
            version="2025",
        )

        factory_patch = patch(
            "app.tools.careers.build_career_comparison_service",
            return_value=(
                SimpleNamespace(mapping_note="合成测试数据"),
                self.service,
            ),
        )

        self.factory = factory_patch.start()
        self.addCleanup(factory_patch.stop)

    def invoke(self, **kwargs):
        arguments = {
            "major": "人工智能",
            "version": "2025",
            "city": "苏州",
        }
        arguments.update(kwargs)
        return compare_career_directions.invoke(arguments)

    def test_missing_conditions_stop_before_service_creation(self):
        result = compare_career_directions.invoke({})
        self.assertEqual(result["status"], "needs_major")

        result = compare_career_directions.invoke({
            "major": "人工智能",
        })
        self.assertEqual(result["status"], "needs_version")
        self.factory.assert_not_called()

    def test_unsupported_curriculum_is_not_replaced(self):
        self.factory.side_effect = ValueError("未登记")

        result = self.invoke(version="2099")

        self.assertEqual(result["status"], "unsupported_curriculum")
        self.factory.assert_called_once()
        self.assertEqual(
            self.factory.call_args.kwargs["version"],
            "2099",
        )

    def test_invalid_display_limit_stops_early(self):
        result = self.invoke(limit=7)

        self.assertEqual(result["status"], "invalid_input")
        self.factory.assert_not_called()

    def test_unknown_category_is_not_silently_expanded(self):
        result = self.invoke(categories=["不存在的类别"])

        self.assertEqual(result["status"], "invalid_category")

    def test_display_limit_preserves_full_statistics(self):
        result = self.invoke(limit=1)

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["scoped_job_count"], 3)
        self.assertEqual(result["direction_count"], 2)
        self.assertEqual(result["displayed_direction_count"], 1)
        self.assertTrue(result["directions_truncated"])

        direction = result["directions"][0]

        self.assertEqual(direction["category"], "软件开发")
        self.assertEqual(direction["eligibility_counts"]["eligible"], 2)
        self.assertEqual(direction["eligible_salary"]["valid_count"], 2)

        # 展示一条薪资证据，不影响两条有效样本的统计。
        self.assertEqual(
            len(direction["eligible_salary"]["evidence"]),
            1,
        )
        self.assertTrue(
            direction["eligible_salary"]["evidence_truncated"]
        )

        coverage = direction["course_coverage"]

        self.assertEqual(coverage["sample_count"], 2)
        self.assertEqual(
            coverage["groups"]["required_course"]["total"],
            1,
        )
        self.assertEqual(
            coverage["course_examples"][0]["course"]["course_code"],
            "TEST1001",
        )

    def test_data_failure_is_not_presented_as_normal_result(self):
        with patch.object(
            self.service,
            "compare",
            side_effect=JobDataError("测试数据不可读取"),
        ):
            result = self.invoke()

        self.assertEqual(result["status"], "data_error")
        self.assertNotIn("directions", result)


if __name__ == "__main__":
    unittest.main()