"""职业方向的岗位分组与历史月薪统计。"""

from collections import Counter
from statistics import median

from app.domain.job_eligibility import (
    assess_undergraduate_eligibility,
)
from app.domain.jobs import JobRepository, normalize_city
from app.domain.salary import parse_monthly_salary


GROUP_NAMES = (
    "eligible",
    "needs_review",
    "ineligible",
)


def summarize_salary(
    jobs,
    *,
    assume_cny=False,
    assume_monthly=False,
):
    """仅统计传入的同一组岗位，不自行混入其他初筛分组。"""
    lower_values = []
    upper_values = []
    excluded_reasons = Counter()
    evidence = []
    assumed_currency_count = 0

    for job in jobs:
        result = parse_monthly_salary(
            job.salary_text,
            assume_cny=assume_cny,
            assume_monthly=assume_monthly,
        )

        if result.status != "parsed":
            excluded_reasons[result.reason] += 1
            continue

        lower_values.append(result.lower_yuan)
        upper_values.append(result.upper_yuan)

        if result.currency_basis == "dataset_default":
            assumed_currency_count += 1

        # 只截断展示证据，统计仍然使用全部有效记录。
        if len(evidence) < 3:
            evidence.append({
                "title": job.title,
                "salary_text": job.salary_text,
                "lower_yuan": result.lower_yuan,
                "upper_yuan": result.upper_yuan,
                "currency_basis": result.currency_basis,
                "period_basis": result.period_basis,
                "salary_months": result.salary_months,
                "source": job.source,
                "sheet": job.sheet,
                "row": job.row,
                "source_sha256": job.source_sha256,
            })

    valid_count = len(lower_values)

    return {
        "sample_count": len(jobs),
        "valid_count": valid_count,
        "excluded_count": sum(excluded_reasons.values()),
        "excluded_reasons": dict(sorted(excluded_reasons.items())),
        "assumed_currency_count": assumed_currency_count,
        "currency": "CNY",
        "period": "month",
        "lower_median_yuan": (
            float(median(lower_values))
            if valid_count
            else None
        ),
        "upper_median_yuan": (
            float(median(upper_values))
            if valid_count
            else None
        ),
        "evidence": evidence,
        "evidence_truncated": len(evidence) < valid_count,
    }


class CareerComparisonService:
    """先计算各方向的岗位、初筛和薪资，后续再接课程覆盖。"""

    def __init__(self, repository: JobRepository):
        self.repository = repository

    def summarize_jobs(
        self,
        *,
        city: str = "",
        categories: list[str] | None = None,
        assume_cny: bool = False,
        assume_monthly: bool = False,
    ) -> dict:
        if categories is not None and (
            not isinstance(categories, list)
            or any(
                not isinstance(name, str) or not name.strip()
                for name in categories
            )
        ):
            return {
                "status": "invalid_input",
                "message": "categories必须是完整岗位类别名称的列表。",
            }

        # 一次统计只读取一次岗位快照。
        jobs = self.repository.list_jobs()

        available_categories = sorted({
            job.category.strip()
            for job in jobs
            if job.category.strip()
        })

        selected_categories = sorted({
            name.strip()
            for name in (categories or [])
        })

        invalid_categories = sorted(
            set(selected_categories) - set(available_categories)
        )

        if invalid_categories:
            return {
                "status": "invalid_category",
                "message": "存在当前数据未登记的岗位类别。",
                "invalid_categories": invalid_categories,
                "available_categories": available_categories,
            }

        city_key = normalize_city(city)

        scoped_jobs = [
            job
            for job in jobs
            if (
                not city_key
                or normalize_city(job.city) == city_key
            )
            and (
                not selected_categories
                or job.category.strip() in selected_categories
            )
        ]

        by_category = {}
        uncategorized_count = 0

        for job in scoped_jobs:
            category = job.category.strip()

            if not category:
                uncategorized_count += 1
                continue

            by_category.setdefault(category, []).append(job)

        directions = []

        for category in sorted(by_category):
            direction_jobs = by_category[category]
            grouped_jobs = {
                name: [] for name in GROUP_NAMES
            }

            for job in direction_jobs:
                assessment = assess_undergraduate_eligibility(
                    education_text=job.education_text,
                    experience_text=job.experience_text,
                )

                grouped_jobs[assessment["status"]].append(job)

            directions.append({
                "category": category,
                "sample_count": len(direction_jobs),
                "comparison_group": "eligible",
                "groups": {
                    name: {
                        "count": len(grouped_jobs[name]),
                        "salary": summarize_salary(
                            grouped_jobs[name],
                            assume_cny=assume_cny,
                            assume_monthly=assume_monthly,
                        ),
                    }
                    for name in GROUP_NAMES
                },
                "has_eligible_samples": bool(
                    grouped_jobs["eligible"]
                ),
            })

        return {
            "status": "success" if directions else "no_match",
            "analysis_scope": "岗位初筛与历史月薪统计，尚未对照课程",
            "filters": {
                "city": city.strip(),
                "categories": selected_categories,
            },
            "currency_assumption": (
                "未标币种的记录按当前数据集人民币口径处理"
                if assume_cny
                else "未标币种的记录不参与薪资统计"
            ),
            "period_assumption": (
                "符合解析格式但未标周期的记录按当前数据集月薪口径处理"
                if assume_monthly
                else "未标周期的记录不参与月薪统计"
            ),
            "scoped_job_count": len(scoped_jobs),
            "categorized_job_count": sum(
                item["sample_count"]
                for item in directions
            ),
            "uncategorized_job_count": uncategorized_count,
            "direction_count": len(directions),
            "directions": directions,
            "display_order": "按类别名称排序，不是推荐排名",
            "limitations": [
                "岗位来自历史样本，不保证当前仍在招聘。",
                "初筛只检查学历和经验字段。",
                "三个初筛分组分别统计，不混用薪资。",
                "未解析的薪资不是零，不参与中位数计算。",
                "上下限分别取中位数，不是实际工资中位数。",
                "薪资有效样本很少时，不能代表整个职业方向。",
                "暂无初筛符合样本，不等于学生不适合该职业。",
                "当前尚未计算课程覆盖、个人适合度或学习成本。",
                "证据最多展示3条，统计使用全部有效记录。",
            ],
        }