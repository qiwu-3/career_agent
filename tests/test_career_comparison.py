import unittest

from app.application.career_comparison import (
    CareerComparisonService,
)
from app.domain.jobs import Job


class MemoryRepository:
    def __init__(self, jobs):
        self.jobs = jobs
        self.read_count = 0

    def list_jobs(self):
        self.read_count += 1
        return self.jobs


def make_job(
    row,
    salary,
    *,
    experience="不限",
    category="软件开发",
    city="苏州",
):
    return Job(
        title="测试开发工程师",
        category=category,
        description="使用Python。",
        skills={"编程语言": "Python"},
        source="测试岗位.xlsx",
        sheet="岗位数据",
        row=row,
        city=city,
        salary_text=salary,
        education_text="本科",
        experience_text=experience,
    )


class CareerComparisonTests(unittest.TestCase):
    def test_groups_do_not_mix_salary(self):
        repository = MemoryRepository([
            make_job(2, "10000-15000元/月"),
            make_job(3, "14000-17000元/月"),
            make_job(
                4,
                "80000-100000元/月",
                experience="5-10年",
            ),
            make_job(
                5,
                "50000元/月",
                experience="1-3年",
            ),
        ])

        result = CareerComparisonService(
            repository
        ).summarize_jobs(city="苏州市")

        self.assertEqual(result["status"], "success")
        self.assertEqual(repository.read_count, 1)

        direction = result["directions"][0]
        groups = direction["groups"]

        self.assertEqual(groups["eligible"]["count"], 2)
        self.assertEqual(groups["needs_review"]["count"], 1)
        self.assertEqual(groups["ineligible"]["count"], 1)

        salary = groups["eligible"]["salary"]

        self.assertEqual(salary["valid_count"], 2)
        self.assertEqual(salary["lower_median_yuan"], 12000)
        self.assertEqual(salary["upper_median_yuan"], 16000)

    def test_unparsed_salary_is_not_zero(self):
        repository = MemoryRepository([
            make_job(2, "面议"),
            make_job(3, "20-30万/年"),
        ])

        result = CareerComparisonService(
            repository
        ).summarize_jobs()

        salary = result["directions"][0]["groups"]["eligible"]["salary"]

        self.assertEqual(salary["valid_count"], 0)
        self.assertEqual(salary["excluded_count"], 2)
        self.assertIsNone(salary["lower_median_yuan"])
        self.assertIsNone(salary["upper_median_yuan"])

    def test_display_limit_does_not_change_statistics(self):
        repository = MemoryRepository([
            make_job(row, "10000元/月")
            for row in range(2, 10)
        ])

        result = CareerComparisonService(
            repository
        ).summarize_jobs()

        salary = result["directions"][0]["groups"]["eligible"]["salary"]

        self.assertEqual(salary["valid_count"], 8)
        self.assertEqual(len(salary["evidence"]), 3)
        self.assertTrue(salary["evidence_truncated"])

    def test_unknown_category_is_rejected(self):
        repository = MemoryRepository([
            make_job(2, "10000元/月"),
        ])

        result = CareerComparisonService(
            repository
        ).summarize_jobs(categories=["不存在的类别"])

        self.assertEqual(result["status"], "invalid_category")

    def test_city_filter_does_not_expand_silently(self):
        repository = MemoryRepository([
            make_job(2, "10000元/月", city="上海"),
        ])

        result = CareerComparisonService(
            repository
        ).summarize_jobs(city="苏州")

        self.assertEqual(result["status"], "no_match")
        self.assertEqual(result["scoped_job_count"], 0)

    def test_no_eligible_samples_keeps_direction(self):
        repository = MemoryRepository([
            make_job(
                2,
                "30000元/月",
                experience="5-10年",
            ),
        ])

        result = CareerComparisonService(
            repository
        ).summarize_jobs()

        direction = result["directions"][0]

        self.assertFalse(direction["has_eligible_samples"])
        self.assertEqual(direction["groups"]["ineligible"]["count"], 1)
        self.assertIsNone(
            direction["groups"]["eligible"]["salary"]["lower_median_yuan"]
        )

    def test_confirmed_monthly_policy_preserves_salary_months(self):
        repository = MemoryRepository([
            make_job(2, "10-15K·13薪"),
            make_job(3, "200元/天"),
        ])

        result = CareerComparisonService(
            repository
        ).summarize_jobs(
            assume_cny=True,
            assume_monthly=True,
        )

        salary = result["directions"][0]["groups"]["eligible"]["salary"]

        self.assertEqual(salary["valid_count"], 1)
        self.assertEqual(salary["excluded_count"], 1)

        # 13薪不改变月薪区间。
        self.assertEqual(salary["lower_median_yuan"], 10000)
        self.assertEqual(salary["upper_median_yuan"], 15000)
        self.assertEqual(
            salary["evidence"][0]["salary_months"],
            13,
        )
        self.assertEqual(
            salary["evidence"][0]["period_basis"],
            "dataset_default",
        )

if __name__ == "__main__":
    unittest.main()