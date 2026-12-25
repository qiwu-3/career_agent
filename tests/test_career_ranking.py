import unittest

from app.application.career_ranking import rank_career_directions


def direction(name, count, valid_count, lower):
    return {
        "category": name,
        "groups": {
            "eligible": {
                "count": count,
                "salary": {
                    "valid_count": valid_count,
                    "lower_median_yuan": lower,
                },
            },
        },
    }


class CareerRankingTests(unittest.TestCase):
    def setUp(self):
        self.directions = [
            direction("样本较多方向", 20, 10, 12000),
            direction("薪资较高方向", 5, 5, 15000),
            direction("单条高薪方向", 1, 1, 50000),
            direction("薪资缺失方向", 8, 0, None),
        ]

    def test_salary_priority_uses_evidence_threshold(self):
        result = rank_career_directions(
            self.directions,
            priority="salary",
        )

        items = result["directions"]

        self.assertEqual(items[0]["category"], "薪资较高方向")
        self.assertEqual(items[1]["category"], "样本较多方向")
        self.assertEqual(items[2]["category"], "单条高薪方向")
        self.assertEqual(result["salary_ranked_direction_count"], 2)

        self.assertEqual(items[0]["salary_rank"], 1)
        self.assertIsNone(items[2]["salary_rank"])
        self.assertEqual(items[2]["salary_evidence_level"], "limited")
        self.assertIsNone(items[3]["salary_rank"])

    def test_default_preserves_sample_count_order(self):
        result = rank_career_directions(self.directions)

        self.assertEqual(
            result["directions"][0]["category"],
            "样本较多方向",
        )
        self.assertEqual(result["salary_ranked_direction_count"], 0)

    def test_input_is_not_modified(self):
        rank_career_directions(self.directions, priority="salary")

        self.assertNotIn("salary_rank", self.directions[0])

    def test_no_comparable_salary_is_not_forced_into_ranking(self):
        result = rank_career_directions(
            [direction("参考方向", 1, 1, 50000)],
            priority="salary",
        )

        self.assertEqual(result["salary_ranked_direction_count"], 0)
        self.assertIsNone(result["directions"][0]["salary_rank"])


if __name__ == "__main__":
    unittest.main()