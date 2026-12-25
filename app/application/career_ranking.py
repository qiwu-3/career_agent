"""根据用户目标排列职业方向，不计算个人适合度。"""

# 产品展示门槛，不代表达到统计学上的可靠样本量。
MIN_SALARY_SAMPLES = 3


def rank_career_directions(
    directions: list[dict],
    *,
    priority: str = "sample_count",
) -> dict:
    if priority not in {"sample_count", "salary"}:
        raise ValueError("不支持的职业方向展示偏好。")

    # 不修改调用方的原始分析结果。
    items = [dict(item) for item in directions]

    for item in items:
        item["salary_rank"] = None
        salary = item["groups"]["eligible"]["salary"]
        valid_count = salary["valid_count"]

        if valid_count == 0:
            item["salary_evidence_level"] = "unavailable"
        elif valid_count < MIN_SALARY_SAMPLES:
            item["salary_evidence_level"] = "limited"
        else:
            item["salary_evidence_level"] = "comparable"

    if priority == "sample_count":
        items.sort(
            key=lambda item: (
                -item["groups"]["eligible"]["count"],
                item["category"],
            )
        )

        return {
            "directions": items,
            "priority": priority,
            "salary_ranked_direction_count": 0,
            "minimum_salary_samples": MIN_SALARY_SAMPLES,
            "display_order": (
                "按初筛符合样本数降序展示，不是薪资或适合度排名。"
            ),
        }

    comparable = [
        item for item in items
        if item["salary_evidence_level"] == "comparable"
    ]

    # 优先比较招聘区间下限，避免仅靠夸张的最高薪吸引排序。
    comparable.sort(
        key=lambda item: (
            -item["groups"]["eligible"]["salary"]["lower_median_yuan"],
            -item["groups"]["eligible"]["salary"]["valid_count"],
            item["category"],
        )
    )

    for index, item in enumerate(comparable, start=1):
        item["salary_rank"] = index

    # 少量样本只列为参考，不按高薪排位。
    limited = sorted(
        [
            item for item in items
            if item["salary_evidence_level"] == "limited"
        ],
        key=lambda item: (
            -item["groups"]["eligible"]["salary"]["valid_count"],
            item["category"],
        ),
    )

    unavailable = sorted(
        [
            item for item in items
            if item["salary_evidence_level"] == "unavailable"
        ],
        key=lambda item: (
            -item["groups"]["eligible"]["count"],
            item["category"],
        ),
    )

    return {
        "directions": comparable + limited + unavailable,
        "priority": priority,
        "salary_ranked_direction_count": len(comparable),
        "minimum_salary_samples": MIN_SALARY_SAMPLES,
        "display_order": (
            "优先展示至少3条有效月薪样本的方向，"
            "按初筛符合组招聘月薪下限中位数降序排列；"
            "同值按有效样本量降序、类别名称升序展示。"
            "1至2条样本仅供参考，无有效薪资不参与薪资排名。"
            "排序仅针对当前历史样本，不代表个人适合度或实际录用待遇。"
        ),
    }