import unittest

from app.domain.skills import (
    normalize_skill,
    parse_skill_list,
)
from app.domain.skill_registry import (
    get_skill_registry,
)


class SkillRegistryTests(unittest.TestCase):

    def test_kubernetes_aliases(self):
        self.assertEqual(
            normalize_skill("K8s"),
            ("kubernetes", "Kubernetes"),
        )

        self.assertEqual(
            len(parse_skill_list("K8s、Kubernetes")),
            1,
        )

    def test_related_skills_are_different(self):
        machine_learning = normalize_skill(
            "机器学习"
        )[0]

        pytorch = normalize_skill("PyTorch")[0]

        self.assertNotEqual(
            machine_learning,
            pytorch,
        )

    def test_database_is_not_query_language(self):
        self.assertNotEqual(
            normalize_skill("SQL")[0],
            normalize_skill("MySQL")[0],
        )

    def test_robot_versions_are_separate(self):
        self.assertEqual(
            normalize_skill("ROS 2")[0],
            normalize_skill("ROS2")[0],
        )

        self.assertNotEqual(
            normalize_skill("ROS")[0],
            normalize_skill("ROS2")[0],
        )

    def test_unknown_skill_is_preserved(self):
        registry = get_skill_registry()

        result = registry.resolve(
            "一个尚未登记的测试技能"
        )

        self.assertFalse(result.registered)
        self.assertTrue(result.skill_id)
        self.assertEqual(
            result.name,
            "一个尚未登记的测试技能",
        )


if __name__ == "__main__":
    unittest.main()