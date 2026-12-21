import unittest

from app.domain.job_eligibility import (
    assess_undergraduate_eligibility,
)


class JobEligibilityTests(unittest.TestCase):

    def test_requirement_cases(self):
        cases = [
            ("本科及以上", "应届生", "eligible"),
            ("本科以上", "经验不限", "eligible"),
            ("大专及以上", "不限", "eligible"),
            ("硕士及以上", "应届生", "ineligible"),
            ("本科", "3-5年", "ineligible"),
            ("本科", "2年以上", "ineligible"),
            ("本科", "1-3年", "needs_review"),
            ("本科", "1年以内", "needs_review"),
            ("本科", "3年经验优先", "needs_review"),
            ("本科，硕士优先", "不限", "needs_review"),
            ("本科", "5-3年", "needs_review"),
            ("", "不限", "needs_review"),
            ("本科", "", "needs_review"),
        ]

        for education, experience, expected in cases:
            with self.subTest(
                education=education,
                experience=experience,
            ):
                result = assess_undergraduate_eligibility(
                    education_text=education,
                    experience_text=experience,
                )

                self.assertEqual(
                    result["status"],
                    expected,
                )


if __name__ == "__main__":
    unittest.main()