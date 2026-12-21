from dataclasses import dataclass, field
from typing import Protocol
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
