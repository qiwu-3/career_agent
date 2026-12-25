"""职业方向、历史薪资和培养方案覆盖对比工具。"""

from langchain.tools import tool

from app.bootstrap import job_repository
from app.application.curriculum_services import (
    build_career_comparison_service,
)
from app.infrastructure.course_repository import CourseDataError
from app.infrastructure.job_repository import JobDataError
from app.infrastructure.job_dataset import (
    SALARY_ASSUME_CNY,
    SALARY_ASSUME_MONTHLY,
    SALARY_POLICY_NOTE,
)
from typing import Literal

from app.application.career_ranking import rank_career_directions

def brief_direction(direction: dict) -> dict:
    """压缩展示内容，保留完整统计口径和必要来源。"""
    groups = direction["groups"]
    salary = groups["eligible"]["salary"]

    salary_summary = {
        key: value
        for key, value in salary.items()
        if key not in {"evidence", "evidence_truncated"}
    }
    salary_summary["evidence"] = salary["evidence"][:1]
    salary_summary["evidence_truncated"] = (
        len(salary_summary["evidence"]) < salary["valid_count"]
    )

    coverage = direction["course_coverage"]

    if coverage["status"] == "success":
        course_examples = []

        for group in coverage["groups"].values():
            for item in group["items"]:
                if len(course_examples) >= 2:
                    break

                if item["course_evidence"]:
                    course_examples.append({
                        "skill": item["skill"],
                        "course": item["course_evidence"][0],
                    })

        coverage_summary = {
            "status": "success",
            "sample_count": coverage["sample_count"],
            "scope": coverage["scope"],
            "registered_skill_count": coverage["registered_skill_count"],
            "extracted_skill_count": coverage["extracted_skill_count"],
            "interpretation": coverage["interpretation"],
            "skill_registry_version": coverage["skill_registry_version"],
            "groups": {
                name: {
                    "total": group["total"],
                    "skills": [
                        item["skill"]
                        for item in group["items"][:3]
                    ],
                    "truncated": group["total"] > 3,
                }
                for name, group in coverage["groups"].items()
            },
            "unregistered_item_count": coverage["unregistered_items"]["total"],
            "course_examples": course_examples,
            "data_snapshots": coverage["data_snapshots"],
        }
    else:
        coverage_summary = coverage

    return {
        "category": direction["category"],
        "salary_rank": direction["salary_rank"],
        "salary_evidence_level": direction["salary_evidence_level"],
        "sample_count": direction["sample_count"],
        "comparison_group": "eligible",
        "eligibility_counts": {
            name: group["count"]
            for name, group in groups.items()
        },
        "has_eligible_samples": direction["has_eligible_samples"],
        "eligible_salary": salary_summary,
        "course_coverage": coverage_summary,
    }


@tool
def compare_career_directions(
    school: str = "苏州大学",
    major: str = "",
    version: str = "",
    city: str = "",
    categories: list[str] | None = None,
    limit: int = 4,
    priority: Literal["sample_count", "salary"] = "sample_count",
) -> dict:
    """比较职业方向的初筛数量、历史月薪和课程覆盖依据。

    用户询问适合了解哪些职业方向、希望补充技能较少、
    或希望同时比较薪资与培养方案时使用。

    必须明确专业和入学年级，不把专业名称当职位关键词。
    类别未指定时，从当前数据的真实类别中发现候选方向。
    不计算个人适合度、学习时长、录用概率或综合推荐分。

    Args:
        school: 学校完整名称，当前仅支持苏州大学。
        major: 完整专业名称，例如人工智能。
        version: 入学年份字符串，例如2025。
        city: 工作城市；用户未指定时留空。
        categories: 用户指定的完整岗位类别列表；
            未指定时留空，不自行猜测类别名称。
        limit: 展示的方向数量，1到6，默认4。
        priority: 用户明确强调高薪时传salary；
            未明确排序偏好时传sample_count。
            不根据专业或岗位名称猜测薪资偏好。
    """
    if school.strip() != "苏州大学":
        return {
            "status": "unsupported_school",
            "message": "当前仅支持苏州大学。",
        }

    if not major.strip():
        return {
            "status": "needs_major",
            "message": "请先明确专业。",
        }

    if not version.strip():
        return {
            "status": "needs_version",
            "message": "请先明确入学年级。",
        }

    if type(limit) is not int or not 1 <= limit <= 6:
        return {
            "status": "invalid_input",
            "message": "展示方向数量必须是1到6的整数。",
        }

    try:
        config, service = build_career_comparison_service(
            major=major,
            version=version,
            job_repository=job_repository,
        )
    except ValueError:
        return {
            "status": "unsupported_curriculum",
            "message": "当前未登记该专业和入学年级的培养方案。",
        }

    try:
        result = service.compare(
            city=city,
            categories=categories,
            assume_cny=SALARY_ASSUME_CNY,
            assume_monthly=SALARY_ASSUME_MONTHLY,
        )
    except (JobDataError, CourseDataError) as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }

    if result["status"] != "success":
        return result

    # 先完成统计，再截断展示。
    # 这里只优先展示可供比较的初筛符合样本较多的方向。
    ranking = rank_career_directions(
        result["directions"],
        priority=priority,
    )
    ordered = ranking["directions"]

    return {
        **result,
        "priority": ranking["priority"],
        "salary_ranked_direction_count": ranking["salary_ranked_direction_count"],
        "minimum_salary_samples": ranking["minimum_salary_samples"],
        "salary_policy": SALARY_POLICY_NOTE,
        "answer_guidance": {
            "task": (
                "直接回应用户的职业选择与偏好，"
                "比较候选方向，不把输出写成JSON说明书。"
            ),
            "salary": (
                "valid_count为0表示没有符合当前解析规则的薪资样本，"
                "不是原始薪资错误或该方向低薪。"
                "此时不能据此进行高薪排序。"
            ),
            "coverage": (
                "skills和course_examples是部分展示，"
                "未展示不等于未覆盖。"
                "未找到课程依据不等于学生必须额外自学。"
            ),
            "evidence": (
                "只能引用实际返回的课程代码、来源和统计；"
                "不得编造学习链接、校内项目或工资。"
            ),
        },
        "directions": [
            brief_direction(item)
            for item in ordered[:limit]
        ],
        "displayed_direction_count": min(limit, len(ordered)),
        "directions_truncated": len(ordered) > limit,
        "display_order": ranking["display_order"],
        "mapping_note": config.mapping_note,
    }