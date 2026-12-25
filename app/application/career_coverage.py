"""组合职业方向统计和指定培养方案的课程覆盖。"""

from dataclasses import replace

from pydantic import ValidationError

from app.application.career_comparison import (
    CareerComparisonService,
)
from app.application.skill_gap import SkillGapAnalysisService
from app.domain.skill_registry import get_skill_registry
from app.schemas.coverage_report import CoverageReport


class SnapshotRepository:
    """在一次比较中复用相同数据，避免重复读取文件。"""

    def __init__(self, records):
        self.records = records

    def list_jobs(self):
        return self.records

    def list_courses(self):
        return self.records


def summarize_coverage(report: dict) -> dict:
    """对完整报告分组统计，只截断展示内容。"""
    registry = get_skill_registry()

    groups = {
        "required_course": [],
        "elective_only": [],
        "nature_unconfirmed": [],
        "no_evidence_found": [],
    }

    unregistered = []

    for source_group in (
        "with_course_evidence",
        "without_course_evidence",
    ):
        for item in report[source_group]["items"]:
            identity = registry.resolve(item["skill"])

            if not identity.registered:
                unregistered.append(item["skill"])
                continue

            groups[item["coverage_basis"]].append(item)

    registered_count = sum(
        len(items) for items in groups.values()
    )
    extracted_count = registered_count + len(unregistered)

    if registered_count == 0:
        interpretation = {
            "scope_status": "no_registered_skills",
            "message": (
                "当前提取项中没有已登记技能，"
                "不能据此比较课程覆盖或推断无需额外学习。"
            ),
        }
    elif unregistered:
        interpretation = {
            "scope_status": "registered_subset_only",
            "message": (
                f"本次共得到{extracted_count}个技能提取项，"
                f"其中{registered_count}项进入标准技能覆盖统计，"
                f"其余{len(unregistered)}项尚需核查。"
                "未找到依据的已登记技能较少，"
                "不能证明该方向实际需要补充的内容较少。"
            ),
        }
    else:
        interpretation = {
            "scope_status": "all_extracted_items_registered",
            "message": (
                "本次已有技能提取项均已登记，"
                "但提取结果本身可能遗漏技能。"
                "课程匹配仍不能证明学生已掌握或无需额外学习。"
            ),
        }

    return {
        "status": "success",
        "sample_count": report["sample_count"],
        "comparison_group": "eligible",
        "scope": "当前标准技能表已登记的技能子集",
        "skill_registry_version": registry.version,
        "extracted_skill_count": extracted_count,
        "registered_skill_count": registered_count,
        "interpretation": interpretation,
        "groups": {
            name: {
                "total": len(items),
                "items": items[:5],
                "truncated": len(items) > 5,
            }
            for name, items in groups.items()
        },
        "unregistered_items": {
            "total": len(unregistered),
            "examples": unregistered[:10],
            "truncated": len(unregistered) > 10,
            "note": (
                "这些提取项尚未登记，可能包含真实技能或宽泛称谓。"
                "暂不计入标准技能覆盖数量，不能解释为无需学习。"
            ),
        },
        "data_snapshots": report["data_snapshots"],
        "limitations": report["limitations"],
    }


class CareerCoverageService:
    def __init__(
        self,
        *,
        job_repository,
        course_repository,
        major: str,
        version: str,
    ):
        self.job_repository = job_repository
        self.course_repository = course_repository
        self.major = major.strip()
        self.version = version.strip()

    def compare(
        self,
        *,
        city: str = "",
        categories: list[str] | None = None,
        assume_cny: bool = False,
        assume_monthly: bool = False,
    ) -> dict:
        if not self.major or not self.version:
            return {
                "status": "invalid_input",
                "message": "课程对照必须明确专业和入学年级。",
            }

        # 岗位快照只读取一次。
        jobs = [
            replace(job, category=job.category.strip())
            for job in self.job_repository.list_jobs()
        ]
        job_snapshot = SnapshotRepository(jobs)

        result = CareerComparisonService(
            job_snapshot
        ).summarize_jobs(
            city=city,
            categories=categories,
            assume_cny=assume_cny,
            assume_monthly=assume_monthly,
        )

        if result["status"] != "success":
            return result

        courses = []

        if any(
            item["has_eligible_samples"]
            for item in result["directions"]
        ):
            courses = self.course_repository.list_courses()

            if not courses:
                return {
                    "status": "insufficient_data",
                    "message": "培养方案没有课程记录，不能完成课程对照。",
                }

            if any(
                course.major != self.major
                or course.plan_version != self.version
                for course in courses
            ):
                return {
                    "status": "data_error",
                    "message": "课程记录的专业或入学年级与本次条件不一致。",
                }

        coverage_service = SkillGapAnalysisService(
            job_repository=job_snapshot,
            course_repository=SnapshotRepository(courses),
            school="苏州大学",
        )

        for direction in result["directions"]:
            eligible_count = direction["groups"]["eligible"]["count"]

            if eligible_count == 0:
                direction["course_coverage"] = {
                    "status": "no_eligible_samples",
                    "sample_count": 0,
                    "message": (
                        "当前范围没有学历经验字段初筛符合的样本，"
                        "未改用高级岗位代替课程对照。"
                    ),
                }
                continue

            report = coverage_service.analyze(
                category=direction["category"],
                city=city,
                eligibility_status="eligible",
                include_all=True,
            )

            if report["status"] != "success":
                direction["course_coverage"] = report
                continue

            try:
                report = CoverageReport.model_validate(
                    report
                ).model_dump()
            except ValidationError:
                return {
                    "status": "invalid_result",
                    "message": "课程覆盖报告未通过一致性校验。",
                }

            if report["sample_count"] != eligible_count:
                return {
                    "status": "invalid_result",
                    "message": "课程覆盖与岗位统计使用的样本数量不一致。",
                }

            direction["course_coverage"] = summarize_coverage(
                report
            )

        result.update({
            "analysis_scope": "职业方向、字段初筛、历史月薪与课程覆盖",
            "school": "苏州大学",
            "major": self.major,
            "plan_version": self.version,
            "learning_cost_calculated": False,
            "personal_suitability_scored": False,
        })

        result["limitations"] = [
            item
            for item in result["limitations"]
            if item != "当前尚未计算课程覆盖、个人适合度或学习成本。"
        ]

        result["limitations"].extend([
            "课程对照仅统计当前标准技能表已登记的技能子集。",
            "未登记项需要核查，不能直接作为额外学习清单。",
            "未找到课程依据的技能数不等于个人学习时长。",
            "薪资统计仅使用同一初筛分组中可解析的薪资记录。",
            "课程覆盖不证明学生已经修读或掌握。",
        ])

        return result