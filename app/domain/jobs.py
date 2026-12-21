from dataclasses import dataclass, field
from typing import Protocol
from app.domain.job_quality import summarize_job_quality
from app.domain.skills import parse_skill_list
from app.domain.job_eligibility import (
    assess_undergraduate_eligibility,
)

@dataclass(frozen=True)
class Job:
    """一条岗位记录及其来源。"""

    title: str
    category: str
    description: str
    skills: dict[str, str]
    source: str
    sheet: str
    row: int
    original_skills: dict[str, str] = field(
        default_factory=dict
    )
    excluded_skills: dict[str, list[str]] = field(
        default_factory=dict
    )
    skill_rule_version: str = "legacy"
    source_sha256: str = ""
    city: str = ""
    location: str = ""

    company_name: str = ""
    company_size: str = ""
    employer_type: str = ""

    salary_text: str = ""
    education_text: str = ""
    experience_text: str = ""

    detail_url: str = ""
    collected_at: str = ""

class JobRepository(Protocol):
    """业务层需要的岗位数据访问能力。"""

    def list_jobs(self) -> list[Job]:
        ...

class JobFilterError(ValueError):
    """岗位筛选条件不符合要求。"""

    def __init__(
        self,
        status: str,
        message: str,
        available_categories: list[str],
    ):
        super().__init__(message)
        self.status = status
        self.available_categories = available_categories

def normalize_city(value: str) -> str:
    """处理城市名称首尾空白和末尾的“市”字。"""
    city = value.strip()

    if city.endswith("市"):
        city = city[:-1]

    return city.casefold()

def filter_jobs(
    jobs: list[Job],
    title_keyword: str = "",
    category: str = "",
    city: str = "",
    eligibility_status: str = "",
) -> list[Job]:
    """统一筛选岗位，所有提供的条件取交集。"""

    title_keyword = title_keyword.strip()
    category = category.strip()
    city_key = normalize_city(city)
    eligibility_status = eligibility_status.strip()

    available_categories = sorted({
        job.category
        for job in jobs
        if job.category
    })

    if not title_keyword and not category:
        raise JobFilterError(
            status="invalid_input",
            message="请提供职位标题关键词或岗位类别。",
            available_categories=available_categories,
        )

    if category and category not in available_categories:
        raise JobFilterError(
            status="invalid_category",
            message="岗位类别必须与数据中的完整名称一致。",
            available_categories=available_categories,
        )

    allowed_statuses = {
        "",
        "eligible",
        "needs_review",
        "ineligible",
    }

    if eligibility_status not in allowed_statuses:
        raise JobFilterError(
            status="invalid_input",
            message=(
                "适用性条件只能为空、eligible、"
                "needs_review或ineligible。"
            ),
            available_categories=available_categories,
        )

    matched = []

    for job in jobs:
        if (
            title_keyword
            and title_keyword.casefold()
            not in job.title.casefold()
        ):
            continue

        if category and category != job.category:
            continue

        if (
            city_key
            and city_key != normalize_city(job.city)
        ):
            continue

        if eligibility_status:
            assessment = assess_undergraduate_eligibility(
                education_text=job.education_text,
                experience_text=job.experience_text,
            )

            if assessment["status"] != eligibility_status:
                continue

        matched.append(job)

    return matched

class JobQueryService:
    """查询岗位样本，并统计各技能维度的关键词出现情况。"""

    def __init__(self, repository: JobRepository):
        self.repository = repository

    def query(
        self,
        title_keyword: str = "",
        category: str = "",
        city: str = "",
        eligibility_status: str = "",
    ) -> dict:
        eligibility_status = eligibility_status.strip()
        city = city.strip()
        title_keyword = title_keyword.strip()
        category = category.strip()

        jobs = self.repository.list_jobs()

        try:
            matched = filter_jobs(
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

        if not matched:
            return {
                "status": "no_match",
                "message": "当前数据按这些条件未找到岗位。",
                "filters": {
                    "title_keyword": title_keyword,
                    "category": category,
                    "city": city,
                    "eligibility_status": eligibility_status,
                },
                "available_categories": sorted({
                    job.category
                    for job in jobs
                    if job.category
                }),
            }
        
        # 按维度保存：
        # 技能名称 → 提及该技能的岗位数量及来源。
        statistics = {}
        empty_counts = {}

        for job in matched:
            for dimension, text in job.skills.items():
                statistics.setdefault(dimension, {})
                empty_counts.setdefault(dimension, 0)

                # 保留 C++、CI/CD 等词内部的符号，
                # 这里只按常见列表分隔符切分。
                skills = parse_skill_list(text)

                if not skills:
                    empty_counts[dimension] += 1
                    continue

                for skill_key, skill_name in skills.items():
                    item = statistics[dimension].setdefault(
                        skill_key,
                        {
                            "skill": skill_name,
                            "job_count": 0,
                            "evidence": [],
                        },
                    )

                    # skills 是集合，同一岗位的重复词只计一次。
                    item["job_count"] += 1

                    if len(item["evidence"]) < 3:
                        item["evidence"].append({
                            "title": job.title,
                            "source": job.source,
                            "sheet": job.sheet,
                            "row": job.row,
                            "dimension": dimension,
                            "extracted_skills": text,
                            "source_sha256": job.source_sha256,
                        })

        profiles = {}

        for dimension, skill_items in statistics.items():
            ranked = sorted(
                skill_items.values(),
                key=lambda item: (-item["job_count"], item["skill"]),
            )

            profiles[dimension] = {
                "sample_count": len(matched),
                "empty_skill_field_count": empty_counts[dimension],
                "top_skills": [
                    {
                        **item,
                        "mention_rate": round(
                            item["job_count"] / len(matched),
                            4,
                        ),
                    }
                    for item in ranked[:10]
                ],
            }

        return {
            "status": "success",
            "filters": {
                "title_keyword": title_keyword,
                "category": category,
                "city": city,
                "eligibility_status": eligibility_status,
            },
            "sample_count": len(matched),
            "sources": sorted({job.source for job in matched}),
            "skill_profiles": profiles,
            "limitations": [
                "仅描述当前历史数据中符合筛选条件的岗位样本。",
                "技能来自已有提取字段，尚未逐条重新核验招聘原文。",
                "提及比例不是技能重要程度，也不是必需要求比例。",
                "空字段不能直接解释为岗位没有技能要求。",
                "统一大小写和明确配置的别名，不推断技能上下位关系。",
                "每个维度展示前10项技能，每项最多3条来源。",
            ],
            "data_quality": summarize_job_quality(matched),
        }
       
    def get_detail(self, row: int) -> dict:
        """按 Excel 行号读取一条岗位记录。"""

        if row < 2:
            return {
                "status": "invalid_input",
                "message": "岗位数据从 Excel 第2行开始。",
            }

        jobs = self.repository.list_jobs()

        job = next(
            (
                item
                for item in jobs
                if item.row == row
            ),
            None,
        )

        if job is None:
            return {
                "status": "no_match",
                "message": f"当前岗位文件中未找到第 {row} 行。",
            }

        return {
            "status": "success",
            "title": job.title,
            "category": job.category,
            "city": job.city,
            "location": job.location,
            "company_name": job.company_name,
            "company_size": job.company_size,
            "employer_type": job.employer_type,
            "salary_text": job.salary_text,
            "education_text": job.education_text,
            "experience_text": job.experience_text,
            "undergraduate_eligibility": (
                assess_undergraduate_eligibility(
                    education_text=job.education_text,
                    experience_text=job.experience_text,
                )
            ),
            "detail_url": job.detail_url,
            "collected_at": job.collected_at,
            "description": job.description,
            "description_available": bool(job.description.strip()),
            "extracted_skills": job.skills,
            "original_extracted_skills": job.original_skills,
            "excluded_skills": job.excluded_skills,
            "skill_rule_version": job.skill_rule_version,
            "evidence": {
                "source": job.source,
                "sheet": job.sheet,
                "row": job.row,
                "source_sha256": job.source_sha256,
            },
            "limitations": [
                "原文来自当前历史岗位数据文件。",
                "技能字段是已有提取结果，可能与原文存在偏差。",
                "原文中的必须、优先、职责描述等应分别理解。",
                "单条岗位要求不能直接推广到全部同类岗位。",
                "空白字段表示资料缺失，不能推断为没有要求。",
                "学历与经验仅做字段初筛，完整申请条件仍需核查招聘原文。",
                "薪资为招聘原文标注，不代表实际录用待遇。",
                "历史岗位链接不保证当前仍可访问或仍在招聘。",
                "城市仅按工作城市字段匹配；指定城市时不纳入城市缺失的记录。",
                "适用性仅根据结构化学历与经验字段判断，"
                "初筛符合不代表满足全部招聘条件。",
            ],
        }