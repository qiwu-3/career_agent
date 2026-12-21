import argparse
import hashlib
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from job_data_pipeline.process_jobs import normalized


SEED = 2025

DIRECTIONS = [
    "软件开发",
    "算法与AI",
    "数据工程与分析",
    "机械设计与制造",
    "机器人与自动化",
    "电子与嵌入式",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def infer_direction(title: str, category: str) -> str:
    """只用于抽样分层，不作为岗位分类金标准。"""

    rules = [
        (
            "机器人与自动化",
            r"机器人|ROS|SLAM|具身|PLC|运动控制|自动化|电气",
        ),
        (
            "电子与嵌入式",
            r"嵌入式|硬件|FPGA|电路|电子|单片机|芯片|射频",
        ),
        (
            "机械设计与制造",
            r"机械|结构设计|工艺|模具|数控|CNC|CAE|有限元",
        ),
        (
            "数据工程与分析",
            r"数据开发|数据分析|数据工程|数据仓库|大数据|ETL|数仓",
        ),
        (
            "算法与AI",
            r"算法|机器学习|深度学习|自然语言|NLP|计算机视觉",
        ),
        (
            "软件开发",
            r"软件|开发|前端|后端|全栈|Java|Python|Agent|智能体|RAG",
        ),
    ]

    for direction, pattern in rules:
        if re.search(pattern, title, re.IGNORECASE):
            return direction

    fallback = {
        "信息技术类": "算法与AI",
        "软件与AI应用开发类": "软件开发",
        "大数据与云计算类": "数据工程与分析",
        "机械设计与制造类": "机械设计与制造",
        "智能制造与工业互联网类": "机器人与自动化",
        "电子与嵌入式硬件类": "电子与嵌入式",
    }

    return fallback.get(category, "")


def template_key(description: str) -> str:
    """保守识别重复模板，避免相同原文进入两个集合。"""

    text = normalized(description).casefold()
    text = re.sub(r"https?://\S+", "<url>", text)
    text = re.sub(r"\d+", "<number>", text)
    text = re.sub(r"\s+", "", text)

    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_jsonl(path: Path, records: list[dict]):
    with path.open("w", encoding="utf-8") as file:
        for record in records:
            file.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    input_dir = Path(args.input_dir).resolve()
    output_dir = Path(args.output_dir).resolve()

    if output_dir.exists():
        raise ValueError(
            "输出目录已存在。为保护人工标注，请使用新的目录。"
        )

    source_file = input_dir / "全部岗位_去重后.csv"
    provenance_file = input_dir / "去重来源映射.csv"

    df = pd.read_csv(
        source_file,
        dtype=str,
        keep_default_na=False,
    )

    provenance = pd.read_csv(
        provenance_file,
        dtype=str,
        keep_default_na=False,
    )

    origin_files = defaultdict(set)

    for record in provenance.to_dict("records"):
        origin_files[record["处理记录ID"]].add(
            record["来源文件"]
        )

    pools = defaultdict(list)

    for record in df.to_dict("records"):
        title = normalized(record["职位标题"])
        description = normalized(record["职位描述"])

        if not title or not description:
            continue

        direction = infer_direction(
            title,
            record["AI岗位类别名称"],
        )

        if not direction:
            continue

        source_names = origin_files[record["处理记录ID"]]

        has_old = "统计.xlsx" in source_names
        has_new = any(
            name.startswith("boss_jobs_")
            for name in source_names
        )

        origin = (
            "新旧均有"
            if has_old and has_new
            else "旧数据"
            if has_old
            else "新数据"
        )

        pools[direction].append({
            "job_id": record["处理记录ID"],
            "direction": direction,
            "origin": origin,
            "title": title,
            "description": description,
            "text": title + "\n" + description,
            "template_group": template_key(description),
        })

    rng = random.Random(SEED)
    selected_by_direction = {}
    used_templates = set()

    for direction in DIRECTIONS:
        # 尽量同时抽到新旧来源，具体分布写入manifest。
        origin_pools = defaultdict(list)

        for record in pools[direction]:
            origin_pools[record["origin"]].append(record)

        for records in origin_pools.values():
            records.sort(key=lambda item: item["job_id"])
            rng.shuffle(records)

        selected = []

        while len(selected) < 30:
            added = False

            for origin in sorted(origin_pools):
                records = origin_pools[origin]

                while records:
                    candidate = records.pop()

                    if candidate["template_group"] in used_templates:
                        continue

                    used_templates.add(
                        candidate["template_group"]
                    )
                    selected.append(candidate)
                    added = True
                    break

                if len(selected) == 30:
                    break

            if not added:
                raise ValueError(
                    f"{direction}去除重复模板后只有"
                    f"{len(selected)}条，未达到30条。"
                )

        rng.shuffle(selected)
        selected_by_direction[direction] = selected

    dev_jobs = []
    test_jobs = []

    for direction in DIRECTIONS:
        records = selected_by_direction[direction]
        dev_jobs.extend(records[:20])
        test_jobs.extend(records[20:])

    assert not (
        {r["template_group"] for r in dev_jobs}
        & {r["template_group"] for r in test_jobs}
    )

    output_dir.mkdir(parents=True)

    def make_labels(records):
        return [
            {
                "job_id": record["job_id"],
                "annotation_status": "not_started",
                "annotator": "",
                "annotations": [],
                "notes": "",
            }
            for record in records
        ]

    write_jsonl(output_dir / "dev_jobs.jsonl", dev_jobs)
    write_jsonl(
        output_dir / "test_jobs.jsonl",
        test_jobs,
    )
    write_jsonl(
        output_dir / "dev_labels.jsonl",
        make_labels(dev_jobs),
    )
    write_jsonl(
        output_dir / "test_labels.jsonl",
        make_labels(test_jobs),
    )

    manifest = {
        "dataset_version": "v1",
        "seed": SEED,
        "source_file": source_file.name,
        "source_sha256": sha256_file(source_file),
        "provenance_sha256": sha256_file(provenance_file),
        "dev_count": len(dev_jobs),
        "test_count": len(test_jobs),
        "dev_origins": dict(
            Counter(r["origin"] for r in dev_jobs)
        ),
        "test_origins": dict(
            Counter(r["origin"] for r in test_jobs)
        ),
        "text_normalization": (
            "NFKC标题+换行+NFKC岗位描述"
        ),
        "limitations": [
            "分层方向为自动辅助标签，需要人工确认。",
            "已排除相同规范化模板，近似模板仍需人工检查。",
            "平衡抽样不代表真实岗位方向分布。",
        ],
    }

    (output_dir / "dataset_manifest.json").write_text(
        json.dumps(
            manifest,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(
        f"完成：开发集{len(dev_jobs)}条，"
        f"测试集{len(test_jobs)}条。"
    )
    print(f"保存位置：{output_dir}")


if __name__ == "__main__":
    main()