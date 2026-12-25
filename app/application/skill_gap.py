from app.domain.courses import CourseRepository
from app.domain.jobs import (
    JobFilterError,
    JobRepository,
    filter_jobs,
)
from app.domain.skills import parse_skill_list
from app.domain.job_quality import summarize_job_quality


class SkillGapAnalysisService:
    """对照目标岗位样本与学校课程的技能覆盖依据。"""

    def __init__(
        self,
        job_repository: JobRepository,
        course_repository: CourseRepository,
        school: str,
    ):
        self.job_repository = job_repository
        self.course_repository = course_repository
        self.school = school

    def analyze(
        self,
        title_keyword: str = "",
        include_all: bool = False,
        *,
        category: str = "",
        city: str = "",
        eligibility_status: str = "",
    ) -> dict:
        eligibility_status = eligibility_status.strip()
        city = city.strip()
        title_keyword = title_keyword.strip()
        category = category.strip()

        jobs = self.job_repository.list_jobs()

        try:
            matched_jobs = filter_jobs(
                jobs=jobs,
                title_keyword=title_keyword,
                category=category,
                city=city,
                eligibility_status=eligibility_status,
            )
        except JobFilterError as exc:
            return {
                "status": exc.status,
                "message": str(exc),
                "filters": {
                    "title_keyword": title_keyword,
                    "category": category,
                    "city": city,
                    "eligibility_status": eligibility_status,
                },
                "available_categories": exc.available_categories,
            }

        if not matched_jobs:
            return {
                "status": "no_match",
                "message": "当前数据按这些条件未找到岗位。",
                "filters": {
                    "title_keyword": title_keyword,
                    "category": category,
                    "city": city,
                    "eligibility_status": eligibility_status,
                },
            }

        courses = self.course_repository.list_courses()

        if not courses:
            return {
                "status": "insufficient_data",
                "message": "课程表没有课程记录，无法进行覆盖对照。",
            }

        # 建立索引：标准技能键 → 对应课程。
        course_index = {}

        for course in courses:
            for skill_key in parse_skill_list(course.skills):
                course_index.setdefault(
                    skill_key, []
                ).append(course)

        # 汇总岗位技能。
        # 同一岗位即使在多个维度提到同一技能，也只计一次。
        requirements = {}

        for job in matched_jobs:
            job_skills = {}

            for text in job.skills.values():
                job_skills.update(parse_skill_list(text))

            for skill_key, skill_name in job_skills.items():
                item = requirements.setdefault(
                    skill_key,
                    {
                        "skill": skill_name,
                        "job_count": 0,
                        "job_evidence": [],
                    },
                )

                item["job_count"] += 1

                if len(item["job_evidence"]) < 2:
                    item["job_evidence"].append({
                        "title": job.title,
                        "source": job.source,
                        "sheet": job.sheet,
                        "row": job.row,
                        "source_sha256": job.source_sha256,
                    })

        if not requirements:
            return {
                "status": "insufficient_data",
                "message": (
                    "找到了岗位，但已有技能字段均未解析出技能，"
                    "不能判断这些岗位没有技能要求。"
                ),
                "sample_count": len(matched_jobs),
            }

        results = []

        for skill_key, requirement in requirements.items():
            supporting_courses = course_index.get(skill_key, [])
            required_count = sum(
                course.is_required is True
                for course in supporting_courses
            )

            elective_count = sum(
                course.is_required is False
                for course in supporting_courses
            )

            unknown_count = sum(
                course.is_required is None
                for course in supporting_courses
            )

            if required_count:
                coverage_basis = "required_course"
            elif unknown_count:
                coverage_basis = "nature_unconfirmed"
            elif elective_count:
                coverage_basis = "elective_only"
            else:
                coverage_basis = "no_evidence_found"

            # 展示证据时优先保留必修课程。
            supporting_courses = sorted(
                supporting_courses,
                key=lambda course: (
                    0 if course.is_required is True
                    else 1 if course.is_required is False
                    else 2,
                    course.row,
                ),
            )
            results.append({
                **requirement,
                "mention_rate": round(
                    requirement["job_count"] / len(matched_jobs),
                    4,
                ),
                "coverage_status": (
                    "evidence_found"
                    if supporting_courses
                    else "no_evidence_found"
                ),
                "supporting_course_count": len(supporting_courses),
                "required_course_count": required_count,
                "elective_course_count": elective_count,
                "unknown_nature_count": unknown_count,
                "coverage_basis": coverage_basis,
                "course_evidence": [
                    {
                        "course_code": course.course_code,
                        "name": course.name,
                        "is_required": course.is_required,
                        "major": course.major,
                        "plan_version": course.plan_version,
                        "mapping_status": course.mapping_status,
                        "source": course.source,
                        "sheet": course.sheet,
                        "row": course.row,
                        "source_sha256": course.source_sha256,
                        "pdf_source": course.pdf_source,
                        "pdf_page": course.pdf_page,
                        "pdf_source_sha256": (
                            course.pdf_source_sha256
                        ),
                    }
                    for course in supporting_courses[:3]
                ],
            })

        results.sort(
            key=lambda item: (-item["job_count"], item["skill"])
        )

        with_evidence = [
            item
            for item in results
            if item["coverage_status"] == "evidence_found"
        ]

        without_evidence = [
            item
            for item in results
            if item["coverage_status"] == "no_evidence_found"
        ]

        # 为控制工具输出，每组最多展示20项。
        # 统计数量仍基于完整技能集合。
        display_limit = None if include_all else 20

        displayed_with = with_evidence[:display_limit]
        displayed_without = without_evidence[:display_limit]

        return {
            "unmapped_course_count": sum(
                not parse_skill_list(course.skills)
                for course in courses
            ),
            "status": "success",
            "school": self.school,
            "data_snapshots": {
                "jobs": [
                    {
                        "source": source,
                        "sha256": digest,
                    }
                    for source, digest in sorted({
                        (job.source, job.source_sha256)
                        for job in matched_jobs
                    })
                ],
                "courses": [
                    {
                        "source": source,
                        "sha256": digest,
                    }
                    for source, digest in sorted({
                        (course.source, course.source_sha256)
                        for course in courses
                    })
                ],
            },
            "filters": {
                "title_keyword": title_keyword,
                "category": category,
                "match_method": (
                    "标题包含匹配、类别完整名称匹配、"
                    "城市规范化后精确匹配；"
                    "提供适用性条件时按学历经验字段初筛结果匹配；"
                    "所有已提供条件取交集"
                ),
                "city": city,
                "eligibility_status": eligibility_status,
            },
            "sample_count": len(matched_jobs),
            "data_quality": summarize_job_quality(matched_jobs),
            "unique_skill_count": len(results),
            "with_course_evidence": {
                "total": len(with_evidence),
                "items": displayed_with,
                "truncated": len(displayed_with) < len(with_evidence),
            },
            "without_course_evidence": {
                "total": len(without_evidence),
                "items": displayed_without,
                "truncated": len(displayed_without) < len(without_evidence),
            },
            "limitations": [
                "岗位技能来自历史数据的已有提取字段。",
                "尚未逐条核验技能提取结果与招聘原文。",
                "提及频率不等于必需要求或学习优先级。",
                "课程覆盖采用标准技能名称匹配，未评价教学深度。",
                "未找到课程证据不等于学校没有教授该技能。",
                "课程覆盖不代表学生已经修读或掌握。",
                "本分析评价培养方案覆盖依据，不评价学生个人能力。",
                "每项技能最多展示2条岗位及3条课程来源。",
                "城市仅按工作城市字段匹配；指定城市时不纳入城市缺失的记录。",
                "适用性筛选仅检查结构化学历与经验字段，"
                "未核验招聘原文中的补充或冲突条件。",
            ],
        }
