import unittest

from app.domain.salary import parse_monthly_salary


class SalaryTests(unittest.TestCase):
    def test_supported_monthly_amounts(self):
        cases = [
            ("10000-15000元/月", 10000, 15000),
            ("月薪10000元", 10000, 10000),
            ("人民币月薪10000", 10000, 10000),
            ("月薪人民币10000", 10000, 10000),
            ("1.2-1.8万元/月", None, None),
            ("1.2-1.8万/月", 12000, 18000),
            ("１０－１５Ｋ／月", 10000, 15000),
            ("10K-15K/月", 10000, 15000),
            ("10至15千/月", 10000, 15000),
        ]

        for text, lower, upper in cases:
            with self.subTest(text=text):
                result = parse_monthly_salary(
                    text,
                    assume_cny=True,
                )

                if lower is None:
                    # 第一版不支持的组合写法，保留原文。
                    self.assertEqual(result.status, "excluded")
                    continue

                self.assertEqual(result.status, "parsed")
                self.assertEqual(result.lower_yuan, lower)
                self.assertEqual(result.upper_yuan, upper)
                self.assertEqual(result.period, "month")
                self.assertEqual(result.raw_text, text)

    def test_currency_assumption_is_explicit(self):
        result = parse_monthly_salary("10-15K/月")

        self.assertEqual(result.status, "excluded")
        self.assertEqual(result.reason, "currency_unspecified")

        result = parse_monthly_salary(
            "10-15K/月",
            assume_cny=True,
        )

        self.assertEqual(result.status, "parsed")
        self.assertEqual(result.currency_basis, "dataset_default")

        result = parse_monthly_salary("10000元/月")

        self.assertEqual(result.currency_basis, "explicit")

    def test_excluded_formats(self):
        cases = [
            ("", "empty"),
            ("面议", "negotiable"),
            ("20-30万/年", "annual_salary"),
            ("200元/天", "daily_salary"),
            ("50元/小时", "hourly_salary"),
            ("10-15K", "missing_monthly_unit"),
            ("10-15K·13薪", "missing_monthly_unit"),
            ("3000美元/月", "unsupported_currency"),
            ("3000港元/月", "unsupported_currency"),
            ("10K-15/月", "ambiguous_amount_unit"),
            ("15-10K/月", "reversed_range"),
            ("0元/月", "non_positive_amount"),
            ("10000元/月以上", "missing_monthly_unit"),
            ("月薪10000元起", "unsupported_format"),
        ]

        for text, reason in cases:
            with self.subTest(text=text):
                result = parse_monthly_salary(
                    text,
                    assume_cny=True,
                )

                self.assertEqual(result.status, "excluded")
                self.assertEqual(result.reason, reason)
                self.assertIsNone(result.lower_yuan)
                self.assertIsNone(result.upper_yuan)
                self.assertEqual(result.raw_text, text)
    def test_dataset_monthly_format_and_salary_months(self):
        cases = [
            ("10-15K", 10000, 15000, None),
            ("10-15K·13薪", 10000, 15000, 13),
            ("15-30K·14薪", 15000, 30000, 14),
        ]

        for text, lower, upper, months in cases:
            with self.subTest(text=text):
                result = parse_monthly_salary(
                    text,
                    assume_cny=True,
                    assume_monthly=True,
                )

                self.assertEqual(result.status, "parsed")
                self.assertEqual(result.lower_yuan, lower)
                self.assertEqual(result.upper_yuan, upper)
                self.assertEqual(result.salary_months, months)
                self.assertEqual(
                    result.period_basis,
                    "dataset_default",
                )
                self.assertEqual(result.raw_text, text)

        # 明确的日薪和年薪始终排除，不受默认月薪影响。
        for text in ("200元/天", "20-30万/年"):
            result = parse_monthly_salary(
                text,
                assume_cny=True,
                assume_monthly=True,
            )
            self.assertEqual(result.status, "excluded")

if __name__ == "__main__":
    unittest.main()