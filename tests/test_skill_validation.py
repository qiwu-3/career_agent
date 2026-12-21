import unittest

from app.domain.skill_validation import validate_extracted_skills


class SkillValidationTests(unittest.TestCase):

    def test_substrings_are_excluded(self):
        """其他单词内部的字母不能作为独立技能依据。"""
        cleaned, excluded = validate_extracted_skills(
            fields={
                "编程语言": "R、C",
                "工程化与部署": "PR",
            },
            original_text="熟悉RAG、Docker和Prompt。",
        )

        self.assertEqual(cleaned["编程语言"], "")
        self.assertEqual(cleaned["工程化与部署"], "")
        self.assertEqual(
            set(excluded["编程语言"]),
            {"R", "C"},
        )
        self.assertEqual(
            set(excluded["工程化与部署"]),
            {"PR"},
        )

    def test_independent_terms_are_retained(self):
        """独立出现的技能应保留。"""
        cleaned, excluded = validate_extracted_skills(
            fields={
                "编程语言": "R、C",
                "工程化与部署": "PR",
            },
            original_text="掌握R语言、C语言，能够提交PR。",
        )

        self.assertEqual(cleaned["编程语言"], "R、C")
        self.assertEqual(cleaned["工程化与部署"], "PR")
        self.assertEqual(excluded, {})

    def test_cpp_and_csharp_do_not_prove_c(self):
        """只出现C++或C#，不能自动保留独立的C。"""
        for text in ("熟悉C++。", "熟悉C#。"):
            with self.subTest(text=text):
                cleaned, excluded = validate_extracted_skills(
                    fields={"编程语言": "C"},
                    original_text=text,
                )

                self.assertEqual(cleaned["编程语言"], "")
                self.assertEqual(
                    excluded["编程语言"],
                    ["C"],
                )

    def test_separate_c_is_retained(self):
        """虽然出现C++，但另有独立C时应保留。"""
        cleaned, excluded = validate_extracted_skills(
            fields={"编程语言": "C、C++"},
            original_text="掌握C语言，了解C++。",
        )

        self.assertEqual(cleaned["编程语言"], "C、C++")
        self.assertEqual(excluded, {})

    def test_matching_ignores_case(self):
        cleaned, excluded = validate_extracted_skills(
            fields={"编程语言": "R、C"},
            original_text="掌握r语言和c语言。",
        )

        self.assertEqual(cleaned["编程语言"], "R、C")
        self.assertEqual(excluded, {})

    def test_other_skills_are_not_filtered(self):
        """当前规则不对其他技能进行原文校验。"""
        cleaned, excluded = validate_extracted_skills(
            fields={"框架": "PyTorch、Docker"},
            original_text="岗位描述未提供。",
        )

        self.assertEqual(cleaned["框架"], "PyTorch、Docker")
        self.assertEqual(excluded, {})

    def test_original_fields_are_not_modified(self):
        """处理结果不能覆盖传入的原始字段。"""
        original = {"编程语言": "R、Python"}
        before = original.copy()

        cleaned, excluded = validate_extracted_skills(
            fields=original,
            original_text="熟悉Python和RAG。",
        )

        self.assertEqual(original, before)
        self.assertEqual(cleaned["编程语言"], "Python")
        self.assertEqual(excluded["编程语言"], ["R"])


if __name__ == "__main__":
    unittest.main()