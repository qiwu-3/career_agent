from collections import Counter
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.domain.jobs import Job


def job_title_quality(title: str) -> str:
    """文件名和链接不作为可靠职位名称；保留记录供核查。"""
    if re.search(r"\.(?:html?|pdf|docx?|xlsx?)(?:[?#].*)?$", title, re.I):
        return "needs_review"
    if re.match(r"https?://", title, re.I):
        return "needs_review"
    return "not_flagged"

def summarize_job_quality(jobs: list["Job"]) -> dict:
    """汇总当前岗位样本的技能处理情况。"""

    versions = sorted({
        job.skill_rule_version
        for job in jobs
    })

    affected_job_count = 0
    excluded_counts = Counter()

    for job in jobs:
        # 同一岗位的同一个技能即使在多个维度被排除，
        # 这里也只统计一次。
        excluded_in_job = {
            skill
            for skills in job.excluded_skills.values()
            for skill in skills
        }

        if excluded_in_job:
            affected_job_count += 1
            excluded_counts.update(excluded_in_job)

    return {
        "sample_count": len(jobs),
        "skill_rule_versions": versions,
        "affected_job_count": affected_job_count,
        "excluded_skill_counts": dict(
            sorted(excluded_counts.items())
        ),
        "counting_method": (
            "按岗位计数；同一技能在同一岗位中"
            "跨维度重复排除只计一次。"
        ),
        "validation_scope": (
            "当前规则仅检查已有提取结果中的R、C、PR"
            "是否具有基本文字边界支持。"
        ),
        "limitations": [
            "过滤不代表已完成人工或语义核验。",
            "保留的技能不一定都是明确的招聘要求。",
            "规则版本不是岗位数据快照版本。",
        ],
    }
