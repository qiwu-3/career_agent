from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

JOB_FILE = (
    PROJECT_ROOT
    / "data"
    / "private"
    / "jobs"
    / "processed"
    / "merged_v1"
    / "outputs"
    / "merged_v1"
    / "岗位合并_处理后.xlsx"
)

# 已由项目维护者确认当前数据来源的薪资展示口径。
# 更换或混入其他来源时，需要重新核验。
SALARY_ASSUME_CNY = True
SALARY_ASSUME_MONTHLY = True

SALARY_POLICY_NOTE = (
    "当前数据来源已确认：未另标币种和周期的薪资按人民币月薪解析；"
    "明确日薪、时薪、年薪不混入月薪统计；"
    "13薪等标注单独保留，不折算为月薪。"
)