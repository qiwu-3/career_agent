from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app.application.skill_gap import SkillGapAnalysisService

from pydantic import ValidationError

from app.schemas.coverage_report import CoverageReport


class CoverageState(TypedDict, total=False):
    """一次覆盖分析在节点之间传递的数据。"""

    school: str
    title_keyword: str
    category: str
    status: str
    result: dict
    city: str
    eligibility_status: str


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
        eligibility_status = state.get(
            "eligibility_status", ""
        ).strip()
        school = state.get("school", "").strip()
        title_keyword = state.get("title_keyword", "").strip()
        category = state.get("category", "").strip()
        city = state.get("city", "").strip()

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

        if eligibility_status not in {"", "eligible", "needs_review", "ineligible"}:
            return {
                "status": "invalid_input",
                "result": {
                    "status": "invalid_input",
                    "message": "适用性条件只能为空、eligible、needs_review或ineligible。",
                },
            }

        return {
            "school": school,
            "title_keyword": title_keyword,
            "category": category,
            "status": "ready",
            "city": city,
            "eligibility_status": eligibility_status,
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
            city=state.get("city", ""),
            eligibility_status=state.get(
                "eligibility_status", ""
            ),
        )

        return {
            "status": result["status"],
            "result": result,
        }

    def check_result(self, state: CoverageState) -> dict:
        """按照统一报告结构校验成功结果。"""

        result = state["result"]

        # 无匹配、无效条件等结果不是成功报告，原样保留。
        if result.get("status") != "success":
            return {}

        try:
            report = CoverageReport.model_validate(result)

        except ValidationError as exc:
            issues = [
                {
                    "field": ".".join(
                        str(part) for part in error["loc"]
                    ),
                    "type": error["type"],
                    "message": error["msg"],
                }
                for error in exc.errors(
                    include_input=False,
                    include_context=False,
                    include_url=False,
                )
            ]

            return {
                "status": "invalid_result",
                "result": {
                    "status": "invalid_result",
                    "message": "分析结果未通过结构和一致性校验。",
                    "issues": issues,
                },
            }

        validated_result = report.model_dump()

        return {
            "status": "success",
            "result": {
                **validated_result,
                "workflow": {
                    "name": "curriculum_coverage",
                    "version": "1.1",
                    "consistency_check": "passed",
                    "report_schema_version": "1.0",
                },
            },
        }

    def run(
        self,
        school: str,
        title_keyword: str = "",
        category: str = "",
        city: str = "",
        eligibility_status: str = "",
    ) -> dict:
        """执行完整流程并返回最终业务结果。"""

        state = self.graph.invoke({
            "school": school,
            "title_keyword": title_keyword,
            "category": category,
            "city": city,
            "eligibility_status": eligibility_status,
        })

        return state["result"]
