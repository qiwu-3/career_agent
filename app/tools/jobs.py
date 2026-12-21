"""岗位查询、岗位详情和应届生岗位列表工具。"""
from collections import Counter

from langchain.tools import tool

from app.bootstrap import (
    job_service,
    job_opportunity_service,
    job_repository,
)
from app.infrastructure.job_dataset import JOB_FILE
from app.infrastructure.job_repository import JobDataError

@tool
def query_job_requirements(
    title_keyword: str = "",
    category: str = "",
    city: str = "",
    eligibility_status: str = "",
) -> dict:
    """查询历史岗位样本，并统计已有技能字段中的提及情况。

    职位标题按关键词做不区分大小写的字面包含匹配。
    岗位类别必须使用数据中的完整类别名称。
    两项至少提供一项，同时提供时需要同时满足。
    返回样本量、分维度技能统计和来源位置。

    Args:
        title_keyword: 职位标题关键词，例如“大模型”。
        category: 完整岗位类别名称；不明确时可以先留空。
        city: 工作城市；不明确时可以先留空。
        eligibility_status: 学历经验字段初筛条件。
            eligible表示初筛符合，needs_review表示待核查，
            ineligible表示明确不符，留空表示不限制。
    """
    try:
        return job_service.query(
            title_keyword=title_keyword,
            category=category,
            city=city,
            eligibility_status=eligibility_status,
        )
    except JobDataError as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }

@tool
def get_job_detail(
    row: int,
    source: str = "",
    source_sha256: str = "",
) -> dict:
    """根据本次查询提供的来源信息查看岗位原文。

    必须使用岗位查询、岗位列表或课程对照结果中的
    source、source_sha256和row。
    不能只凭旧会话中的行号读取新数据。
    不用于查询课程文件。

    Args:
        row: 岗位来源中的Excel行号，从2开始。
        source: 岗位查询返回的来源文件名。
        source_sha256: 岗位查询返回的文件内容哈希。
    """
    source = source.strip()
    source_sha256 = source_sha256.strip()

    if not source or not source_sha256:
        return {
            "status": "needs_source",
            "message": (
                "请先查询岗位，使用查询结果中的"
                "文件名、文件哈希和行号查看详情。"
            ),
        }

    if source != JOB_FILE.name:
        return {
            "status": "data_snapshot_changed",
            "message": (
                "该来源不是当前岗位数据文件，"
                "请按原条件重新查询岗位后再查看详情。"
            ),
            "requested_source": source,
            "current_source": JOB_FILE.name,
        }

    try:
        result = job_service.get_detail(row=row)
    except JobDataError as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }

    if result.get("status") != "success":
        return result

    actual_sha256 = result["evidence"]["source_sha256"]

    if actual_sha256 != source_sha256:
        return {
            "status": "data_snapshot_changed",
            "message": (
                "岗位文件内容已变化，旧行号不能直接沿用。"
                "请按原条件重新查询后再查看详情。"
            ),
        }

    return result

@tool
def query_undergraduate_jobs(
    title_keyword: str = "",
    category: str = "",
    city: str = "",
    limit_per_group: int = 5,
) -> dict:
    """查询岗位并按本科应届生学历经验初筛分组。

    用于用户询问可申请岗位、应届生岗位或申请门槛。
    返回字段初筛符合、待核查、明确不符三组结果。
    不代表完成全部申请资格审核，也不是推荐排名。
    至少提供职位标题关键词或岗位类别。

    Args:
        title_keyword: 职位标题关键词，例如大模型。
        category: 数据中的完整岗位类别名称。
        city: 工作城市，留空表示不限制。
        limit_per_group: 每组展示数量，1到20，默认5。
    """
    try:
        return job_opportunity_service.query(
            title_keyword=title_keyword,
            category=category,
            city=city,
            limit_per_group=limit_per_group,
        )
    except JobDataError as exc:
        return {
            "status": "data_error",
            "error_type": type(exc).__name__,
            "message": str(exc),
        }

@tool
def list_job_filters() -> dict:
    """查询当前历史岗位样本中的岗位类别和工作城市。

    用户询问有哪些岗位类别、哪些城市，
    或需要确认完整类别名称时使用。
    数量仅代表当前数据中的记录数，不代表实时市场需求。
    """
    try:
        jobs = job_repository.list_jobs()
    except JobDataError as exc:
        return {
            "status": "data_error",
            "message": str(exc),
        }

    categories = Counter(
        job.category for job in jobs if job.category
    )
    cities = Counter(
        job.city for job in jobs if job.city
    )

    return {
        "status": "success",
        "total": len(jobs),
        "categories": [
            {"name": name, "count": count}
            for name, count in categories.most_common()
        ],
        "cities": [
            {"name": name, "count": count}
            for name, count in cities.most_common()
        ],
        "limitations": [
            "仅描述当前读取的历史岗位样本。",
            "类别为已有分类，不代表人工全部核验。",
            "记录数量不是实时招聘数量或推荐排名。",
        ],
    }