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