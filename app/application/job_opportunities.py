from app.domain.jobs import (
    JobFilterError,
    JobRepository,
    filter_jobs,
)
from app.domain.job_eligibility import (
    assess_undergraduate_eligibility,
)
from app.domain.job_quality import job_title_quality


class JobOpportunityService:
    """查询岗位，并解释本科应届生学历与经验初筛结果。"""

    def __init__(self, repository: JobRepository):
        self.repository = repository

    def query(
        self,
        *,
        title_keyword: str = "",
        category: str = "",
        city: str = "",
        limit_per_group: int = 5,
    ) -> dict:
        if (
            isinstance(limit_per_group, bool)
            or not isinstance(limit_per_group, int)
            or not 1 <= limit_per_group <= 20
        ):
            return {
                "status": "invalid_input",
                "message": "每组展示数量必须是1到20的整数。",
            }

        title_keyword = title_keyword.strip()
        category = category.strip()
        city = city.strip()

        filters = {
            "title_keyword": title_keyword,
            "category": category,
            "city": city,
        }

        jobs = self.repository.list_jobs()

        try:
            matched = filter_jobs(
                jobs=jobs,
                title_keyword=title_keyword,
                category=category,
                city=city,
            )
        except JobFilterError as exc:
            return {
                "status": exc.status,
                "message": str(exc),
                "filters": filters,
                "available_categories": (
                    exc.available_categories
                ),
            }

        groups = {
            "eligible": {
                "total": 0,
                "items": [],
            },
            "needs_review": {
                "total": 0,
                "items": [],
            },
            "ineligible": {
                "total": 0,
                "items": [],
            },
        }

        for job in matched:
            assessment = assess_undergraduate_eligibility(
                education_text=job.education_text,
                experience_text=job.experience_text,
            )

            group = groups[assessment["status"]]
            group["total"] += 1

            if len(group["items"]) >= limit_per_group:
                continue

            group["items"].append({
                "title": job.title,
                "title_quality": job_title_quality(job.title),
                "category": job.category,
                "city": job.city,
                "location": job.location,
                "company_name": job.company_name,
                "company_size": job.company_size,
                "employer_type": job.employer_type,
                "salary_text": job.salary_text,
                "education_text": job.education_text,
                "experience_text": job.experience_text,
                "detail_url": job.detail_url,
                "collected_at": job.collected_at,
                "eligibility": assessment,
                "evidence": {
                    "source": job.source,
                    "sheet": job.sheet,
                    "row": job.row,
                    "source_sha256": (
                        job.source_sha256
                    ),
                },
            })

        for group in groups.values():
            group["displayed_count"] = len(group["items"])
            group["truncated"] = (
                len(group["items"]) < group["total"]
            )

        return {
            "status": "success" if matched else "no_match",
            "filters": filters,
            "sample_count": len(matched),
            "summary": {
                "eligible_count": groups["eligible"]["total"],
                "needs_review_count": groups["needs_review"]["total"],
                "ineligible_count": groups["ineligible"]["total"],
                "scope": "仅针对filters指定范围内的历史岗位样本",
                "assessment": "学历与经验字段初筛，不评价学生个人职业适合度",
                "career_ranking_performed": False,
                "salary_ranking_performed": False,
                "learning_cost_calculated": False,
            },
            "groups": groups,
            "display_order": "保留数据文件原始顺序",
            "limit_per_group": limit_per_group,
            "limitations": [
                "来源为历史岗位样本，不保证当前仍在招聘。",
                "仅对结构化学历与经验字段进行初筛。",
                "初筛符合不代表满足全部申请条件。",
                "尚未检查招聘原文中的补充或冲突条件。",
                "展示顺序不代表岗位推荐排名。",
                "薪资和公司规模仅展示，尚未参与筛选。",
                "分组总量以total为准，items只是按原始顺序展示的部分记录。",
                "字段初筛不符不能推导出学生不适合某个职业方向或所有职业。",
                "本工具展示全部适用性分组；"
                "课程对照的样本范围由eligibility_status条件决定。",
            ],
        }
