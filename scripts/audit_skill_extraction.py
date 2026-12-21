import re
from pathlib import Path

from app.domain.skills import parse_skill_list
from app.infrastructure.job_repository import ExcelJobRepository


PROJECT_ROOT = Path(__file__).resolve().parents[1]

JOB_FILE = (
    PROJECT_ROOT
    / "data"
    / "private"
    / "jobs"
    / "统计.xlsx"
)

# 只检查三种异常高频短词。
# 这些规则用于发现疑点，不是完整的技能提取器。
PATTERNS = {
    "R": re.compile(
        r"(?<![A-Za-z0-9_])R(?![A-Za-z0-9_])",
        re.IGNORECASE,
    ),
    "C": re.compile(
        r"(?<![A-Za-z0-9_])C(?![A-Za-z0-9_+#])",
        re.IGNORECASE,
    ),
    "PR": re.compile(
        r"(?<![A-Za-z0-9_])PR(?![A-Za-z0-9_])",
        re.IGNORECASE,
    ),
}


def main():
    repository = ExcelJobRepository(JOB_FILE)
    jobs = repository.list_jobs()

    # 与之前的分析范围保持一致。
    matched_jobs = [
        job
        for job in jobs
        if "大模型" in job.title
    ]

    print(f"标题包含“大模型”的岗位数：{len(matched_jobs)}")

    for skill_name, pattern in PATTERNS.items():
        skill_key = skill_name.casefold()

        extracted_count = 0
        boundary_match_count = 0
        suspicious_examples = []

        for job in matched_jobs:
            extracted_skills = {}

            original_fields = job.original_skills or job.skills

            for text in original_fields.values():
                extracted_skills.update(parse_skill_list(text))

            if skill_key not in extracted_skills:
                continue

            extracted_count += 1

            # 原研究的提取范围是职位标题与描述。
            original_text = f"{job.title}\n{job.description}"

            if pattern.search(original_text):
                boundary_match_count += 1
                continue

            # 展示一次子字符串命中附近的文字，帮助人工检查。
            substring_match = re.search(
                re.escape(skill_name),
                original_text,
                flags=re.IGNORECASE,
            )

            if substring_match:
                start = max(0, substring_match.start() - 35)
                end = min(
                    len(original_text),
                    substring_match.end() + 55,
                )
                snippet = original_text[start:end]
                snippet = snippet.replace("\n", " ")
            else:
                snippet = "标题和描述中连子字符串也未找到。"

            if len(suspicious_examples) < 3:
                suspicious_examples.append({
                    "title": job.title,
                    "row": job.row,
                    "snippet": snippet,
                })

        print(f"\n技能：{skill_name}")
        print(f"已有字段提及岗位数：{extracted_count}")
        print(f"其中原文满足边界匹配：{boundary_match_count}")
        print(
            "待人工核查："
            f"{extracted_count - boundary_match_count}"
        )

        for example in suspicious_examples:
            print(
                f"- 第{example['row']}行 "
                f"{example['title']}"
            )
            print(f"  原文片段：{example['snippet']}")

    print(
        "\n注意：边界匹配只帮助发现疑点，"
        "不能自动证明技能要求真实存在或不存在。"
    )


if __name__ == "__main__":
    main()