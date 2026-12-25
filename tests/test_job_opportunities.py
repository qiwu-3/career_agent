import unittest

from app.application.job_opportunities import JobOpportunityService
from app.domain.jobs import Job


class MemoryJobs:
    def __init__(self, jobs):
        self.jobs = jobs

    def list_jobs(self):
        return self.jobs


def make_job(row, education="本科", experience="不限", title="开发工程师"):
    return Job(
        title=title, category="开发", description="Python", skills={"编程": "Python"},
        source="fixture.xlsx", sheet="岗位数据", row=row,
        education_text=education, experience_text=experience,
    )


class JobOpportunitiesTests(unittest.TestCase):
    def test_display_limit_does_not_change_group_totals(self):
        jobs = [make_job(row) for row in range(2, 10)]
        jobs += [make_job(10, experience="1-3年"), make_job(11, experience="5-10年")]
        result = JobOpportunityService(MemoryJobs(jobs)).query(category="开发", limit_per_group=2)
        self.assertEqual(result["sample_count"], 10)
        self.assertEqual(result["summary"]["eligible_count"], 8)
        self.assertEqual(result["summary"]["needs_review_count"], 1)
        self.assertEqual(result["summary"]["ineligible_count"], 1)
        self.assertEqual(result["groups"]["eligible"]["displayed_count"], 2)
        self.assertTrue(result["groups"]["eligible"]["truncated"])
        self.assertFalse(result["summary"]["career_ranking_performed"])
        self.assertFalse(result["summary"]["salary_ranking_performed"])

    def test_major_is_not_used_as_title_filter_and_unknown_title_is_flagged(self):
        result = JobOpportunityService(MemoryJobs([
            make_job(2, title="8bde0nB82ti8FVVS.html"),
            make_job(3, title="Python开发工程师"),
        ])).query(category="开发")
        self.assertEqual(result["sample_count"], 2)
        items = result["groups"]["eligible"]["items"]
        self.assertEqual(items[0]["title_quality"], "needs_review")
        self.assertEqual(items[1]["title_quality"], "not_flagged")

    def test_no_match_does_not_claim_no_career_is_suitable(self):
        result = JobOpportunityService(MemoryJobs([make_job(2)])).query(title_keyword="不存在")
        self.assertEqual(result["status"], "no_match")
        self.assertEqual(result["sample_count"], 0)
        self.assertEqual(result["summary"]["eligible_count"], 0)


if __name__ == "__main__":
    unittest.main()
