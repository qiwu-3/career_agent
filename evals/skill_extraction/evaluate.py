import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from app.domain.skill_registry import (
    get_skill_registry,
)
from job_data_pipeline.skill_extraction import (
    SkillExtractor,
)

PIPELINE_ROOT = PROJECT_ROOT / "job_data_pipeline"


VALID_TYPES = {
    "必须",
    "优先",
    "职责涉及",
    "背景介绍",
    "否定",
    "不明确",
}


def read_jsonl(path):
    with path.open(encoding="utf-8-sig") as file:
        return [
            json.loads(line)
            for line in file
            if line.strip()
        ]


def safe_divide(numerator, denominator):
    return (
        numerator / denominator
        if denominator
        else None
    )


def calculate_metrics(predicted, expected):
    true_positive = len(predicted & expected)
    false_positive = len(predicted - expected)
    false_negative = len(expected - predicted)

    precision = safe_divide(
        true_positive,
        len(predicted),
    )
    recall = safe_divide(
        true_positive,
        len(expected),
    )

    f1 = safe_divide(
        2 * true_positive,
        2 * true_positive + false_positive + false_negative,
    )

    return {
        "tp": true_positive,
        "fp": false_positive,
        "fn": false_negative,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-dir", required=True)
    parser.add_argument(
        "--split",
        choices=["dev", "test"],
        default="dev",
    )
    parser.add_argument(
        "--allow-test",
        action="store_true",
    )
    args = parser.parse_args()

    if args.split == "test" and not args.allow_test:
        raise ValueError(
            "独立测试集仅在方案冻结后使用；"
            "确认后显式传入--allow-test。"
        )

    dataset_dir = Path(args.dataset_dir)

    jobs = read_jsonl(
        dataset_dir / f"{args.split}_jobs.jsonl"
    )
    labels = read_jsonl(
        dataset_dir / f"{args.split}_labels.jsonl"
    )

    job_map = {item["job_id"]: item for item in jobs}
    label_map = {
        item["job_id"]: item for item in labels
    }

    if len(job_map) != len(jobs):
        raise ValueError("岗位文件存在重复job_id。")

    if len(label_map) != len(labels):
        raise ValueError("标签文件存在重复job_id。")

    if set(job_map) != set(label_map):
        raise ValueError("岗位和标签的job_id不一致。")

    unfinished = [
        item["job_id"]
        for item in labels
        if item["annotation_status"] != "complete"
    ]

    if unfinished:
        raise ValueError(
            f"仍有{len(unfinished)}条未完成标注，停止评测。"
        )

    config = json.loads(
        (
            PIPELINE_ROOT / "rules/processing_rules.json"
        ).read_text(encoding="utf-8-sig")
    )
    dictionary = json.loads(
        (
            PIPELINE_ROOT / "rules/skill_dictionary.json"
        ).read_text(encoding="utf-8-sig")
    )

    extractor = SkillExtractor(dictionary, config)

    # 首次开发集评测时冻结比较用别名。
    # 后续不随提取器的别名变化而悄悄改变人工答案口径。
    alias_file = dataset_dir / "evaluation_aliases.json"

    if not alias_file.exists():
        if args.split != "dev":
            raise ValueError("请先在开发集建立评测别名快照。")

        registry = get_skill_registry()

        aliases = {
            alias: identity.name
            for alias, identity
            in registry.by_alias.items()
        }

        alias_file.write_text(
            json.dumps(
                aliases,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    aliases = json.loads(
        alias_file.read_text(encoding="utf-8")
    )

    def skill_key(value):
        cleaned = " ".join(value.split())
        canonical = aliases.get(
            cleaned.casefold(),
            cleaned,
        )
        return canonical.casefold()

    predicted = set()
    gold_mentions = set()
    gold_requirements = set()
    details = []

    for job_id, job in job_map.items():
        label = label_map[job_id]

        for annotation in label["annotations"]:
            name = annotation["skill"].strip()
            requirement_type = annotation["requirement_type"]
            quotes = annotation["evidence"]

            if not name:
                raise ValueError(f"{job_id}存在空技能。")

            if requirement_type not in VALID_TYPES:
                raise ValueError(
                    f"{job_id}存在无效要求类型。"
                )

            if not quotes:
                raise ValueError(
                    f"{job_id}存在没有原文依据的技能。"
                )

            if any(
                not isinstance(quote, str)
                or not quote.strip()
                or quote not in job["text"]
                for quote in quotes
            ):
                raise ValueError(
                    f"{job_id}的人工证据无法在冻结原文找到。"
                )

            pair = (job_id, skill_key(name))
            gold_mentions.add(pair)

            if requirement_type in {"必须", "优先"}:
                gold_requirements.add(pair)

        _, evidence = extractor.extract(
            job["title"],
            job["description"],
        )

        job_predictions = set()

        for item in evidence:
            # 学历与专业背景不计入技术技能评测。
            if item["维度"] in {
                "A1_学历层次",
                "A2_专业领域",
            }:
                continue

            pair = (
                job_id,
                skill_key(item["技能名称"]),
            )

            predicted.add(pair)
            job_predictions.add(pair)

        gold_for_job = {
            pair
            for pair in gold_mentions
            if pair[0] == job_id
        }

        details.append({
            "job_id": job_id,
            "direction": job["direction"],
            "extra_skills": sorted(
                skill
                for _, skill
                in job_predictions - gold_for_job
            ),
            "missing_skills": sorted(
                skill
                for _, skill
                in gold_for_job - job_predictions
            ),
        })

    report = {
        "split": args.split,
        "job_count": len(jobs),
        "extraction_rule_version": config["version"],
        "skill_mention_metrics": calculate_metrics(
            predicted,
            gold_mentions,
        ),
        "application_requirement_metrics": calculate_metrics(
            predicted,
            gold_requirements,
        ),
        "requirement_type_accuracy": None,
        "requirement_type_note": (
            "当前提取器不输出要求类型，尚不能评测。"
        ),
        "notes": [
            "计数单位是岗位+规范技能，同一岗位重复提及只计一次。",
            "申请要求指标将必须、优先作为正例。",
            "当前提取器未区分要求类型，"
            "因此背景、职责等提及可能降低申请要求精确率。",
            "人工证据已检查能否在冻结原文找到，"
            "但这不能代替人工判断证据是否语义支持标签。",
        ],
        "details": details,
    }

    report_file = (
        dataset_dir / f"{args.split}_evaluation.json"
    )

    report_file.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print(json.dumps(
        {
            key: value
            for key, value in report.items()
            if key != "details"
        },
        ensure_ascii=False,
        indent=2,
    ))

    print(f"详细报告：{report_file}")


if __name__ == "__main__":
    main()