import unittest

from app.application.career_coverage import CareerCoverageService
from app.domain.courses import Course
from app.domain.jobs import Job


class MemoryRepository:
    def __init__(self, records):
        self.records = records
        self.read_count = 0

    def list_jobs(self):
        self.read_count += 1
        return self.records

    def list_courses(self):
        self.read_count += 1
        return self.records


def job(row, skills, experience="不限"):
    return Job(
        title="测试开发工程师",
        category="软件开发",
        description=skills,
        skills={"测试维度": skills},
        source="测试岗位.xlsx",
        sheet="岗位数据",
        row=row,
        salary_text="10000元/月",
        education_text="本科",
        experience_text=experience,
    )


class CareerCoverageTests(unittest.TestCase):
    def setUp(self):
        self.jobs = MemoryRepository([
            job(2, "Python、开发工程师"),
            job(3, "Docker", experience="5-10年"),
        ])

        self.courses = MemoryRepository([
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
            job_repository=self.jobs,
            course_repository=self.courses,
            major="人工智能",
            version="2025",
        )

    def test_uses_same_eligible_cohort_and_keeps_evidence(self):
        result = self.service.compare()

        self.assertEqual(result["status"], "success")
        self.assertEqual(self.jobs.read_count, 1)
        self.assertEqual(self.courses.read_count, 1)

        coverage = result["directions"][0]["course_coverage"]

        self.assertEqual(coverage["sample_count"], 1)
        self.assertEqual(coverage["registered_skill_count"], 1)
        self.assertEqual(coverage["unregistered_items"]["total"], 1)

        required = coverage["groups"]["required_course"]

        self.assertEqual(required["total"], 1)
        self.assertEqual(required["items"][0]["skill"], "Python")
        self.assertEqual(
            required["items"][0]["course_evidence"][0]["course_code"],
            "TEST1001",
        )

        # 高年限岗位中的Docker不能混入应届生组。
        self.assertEqual(
            coverage["groups"]["no_evidence_found"]["total"],
            0,
        )

    def test_wrong_curriculum_is_rejected(self):
        from dataclasses import replace

        self.courses.records = [
            replace(
                self.courses.records[0],
                plan_version="2024",
            )
        ]

        result = self.service.compare()

        self.assertEqual(result["status"], "data_error")

    def test_no_eligible_jobs_does_not_use_senior_jobs(self):
        self.jobs.records = [
            job(2, "Docker", experience="5-10年"),
        ]

        result = self.service.compare()

        coverage = result["directions"][0]["course_coverage"]

        self.assertEqual(coverage["status"], "no_eligible_samples")
        self.assertEqual(self.courses.read_count, 0)

    def test_unregistered_items_limit_coverage_conclusion(self):
        result = self.service.compare()
        coverage = result["directions"][0]["course_coverage"]

        # 原测试数据有Python和“开发工程师”两个提取项。
        self.assertEqual(coverage["extracted_skill_count"], 2)
        self.assertEqual(coverage["registered_skill_count"], 1)
        self.assertEqual(
            coverage["interpretation"]["scope_status"],
            "registered_subset_only",
        )

    def test_no_registered_skills_is_not_called_full_coverage(self):
        from dataclasses import replace

        self.jobs.records = [
            replace(
                self.jobs.records[0],
                skills={"测试维度": "开发工程师"},
            )
        ]

        result = self.service.compare()
        coverage = result["directions"][0]["course_coverage"]

        self.assertEqual(coverage["registered_skill_count"], 0)
        self.assertEqual(
            coverage["interpretation"]["scope_status"],
            "no_registered_skills",
        )


if __name__ == "__main__":
    unittest.main()