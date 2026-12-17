from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.application.skill_gap import SkillGapAnalysisService


class CoverageState(TypedDict, total=False):
    """一次覆盖分析在节点之间传递的数据。"""

    school: str
    title_keyword: str
    category: str
    status: str
    result: dict


class CoverageWorkflow:
    """培养方案覆盖分析的固定执行流程。"""

    def __init__(self, service: SkillGapAnalysisService):
        self.service = service

        graph = StateGraph(CoverageState)

        graph.add_node("validate_request", self.validate_request)
        graph.add_node("analyze_coverage", self.analyze_coverage)
        graph.add_node("check_result", self.check_result)

        graph.add_edge(START, "validate_request")

        graph.add_conditional_edges(
            "validate_request",
            self.route_after_validation,
            {
                "continue": "analyze_coverage",
                "stop": END,
            },
        )

        graph.add_edge("analyze_coverage", "check_result")
        graph.add_edge("check_result", END)

        self.graph = graph.compile()

    def validate_request(self, state: CoverageState) -> dict:
        """检查学校和岗位条件。"""

        school = state.get("school", "").strip()
        title_keyword = state.get("title_keyword", "").strip()
        category = state.get("category", "").strip()

        if school != self.service.school:
            return {
                "status": "unsupported_school",
                "result": {
                    "status": "unsupported_school",
                    "message": (
                        f"当前流程仅支持{self.service.school}。"
                    ),
                },
            }

        if not title_keyword and not category:
            return {
                "status": "invalid_input",
                "result": {
                    "status": "invalid_input",
                    "message": "请提供职位标题关键词或岗位类别。",
                },
            }

        return {
            "school": school,
            "title_keyword": title_keyword,
            "category": category,
            "status": "ready",
        }

    def route_after_validation(self, state: CoverageState) -> str:
        """条件有效才进入分析。"""

        if state["status"] == "ready":
            return "continue"

        return "stop"

    def analyze_coverage(self, state: CoverageState) -> dict:
        """调用已经实现的业务服务。"""

        result = self.service.analyze(
            title_keyword=state["title_keyword"],
            category=state["category"],
        )

        return {
            "status": result["status"],
            "result": result,
        }

    def check_result(self, state: CoverageState) -> dict:
        """检查成功结果中的基本数量关系。"""

        result = state["result"]

        # 无匹配、条件错误等结果原样返回。
        if result.get("status") != "success":
            return {}

        with_evidence = result["with_course_evidence"]
        without_evidence = result["without_course_evidence"]

        issues = []

        if result["sample_count"] <= 0:
            issues.append("成功结果的岗位样本数必须大于0。")

        total = with_evidence["total"] + without_evidence["total"]

        if total != result["unique_skill_count"]:
            issues.append("两组技能数量之和与技能总数不一致。")

        for group in (with_evidence, without_evidence):
            if group["total"] < len(group["items"]):
                issues.append("展示技能数量超过该组总数。")

            expected_truncated = (
                len(group["items"]) < group["total"]
            )

            if group["truncated"] != expected_truncated:
                issues.append("技能列表截断标记与数量不一致。")

            for item in group["items"]:
                if not (
                    1 <= item["job_count"] <= result["sample_count"]
                ):
                    issues.append(
                        f"技能 {item['skill']} 的岗位计数异常。"
                    )

        if issues:
            return {
                "status": "invalid_result",
                "result": {
                    "status": "invalid_result",
                    "message": "分析结果未通过一致性检查。",
                    "issues": issues,
                },
            }

        return {
            "result": {
                **result,
                "workflow": {
                    "name": "curriculum_coverage",
                    "version": "1.0",
                    "consistency_check": "passed",
                },
            },
        }

    def run(
        self,
        school: str,
        title_keyword: str = "",
        category: str = "",
    ) -> dict:
        """执行完整流程并返回最终业务结果。"""

        state = self.graph.invoke({
            "school": school,
            "title_keyword": title_keyword,
            "category": category,
        })

        return state["result"]