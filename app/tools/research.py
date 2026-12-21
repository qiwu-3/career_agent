"""研究论文检索工具。"""

from langchain.tools import tool

from app.bootstrap import get_document_retrieval

@tool
def search_research_paper(question: str) -> dict:
    """检索研究论文中的方法、定义、结论和研究局限。

    返回相关原文片段与来源，不直接生成答案。
    不用于查询当前岗位数量或计算课程覆盖。
    检索命中不代表论文一定能够回答问题。

    Args:
        question: 能独立理解的研究问题，应补全上下文中的指代。
    """
    question = question.strip()

    if not question:
        return {
            "status": "invalid_input",
            "message": "论文检索问题不能为空。",
        }

    try:
        retrieval = get_document_retrieval()

        matches = retrieval.search(
            question=question,
            top_k=3,
            rerank=True,
        )
    
    except Exception as exc:
        # 不将可能包含请求细节的原始异常直接交给模型。
        return {
            "status": "retrieval_error",
            "error_type": type(exc).__name__,
            "message": (
                "论文检索失败。请检查文档、"
                "Embedding配置、网络和本地索引。"
            ),
        }

    return {
        "status": "success" if matches else "no_match",
        "question": question,
        "matches": matches,
        "limitations": [
            "返回的是语义相近片段，不保证足以回答问题。",
            "相似度不是答案正确概率。",
            "只覆盖当前DOCX读取器成功提取的内容。",
            "可能缺少图片、公式或文本框中的信息。",
            "论文方法说明不能代替当前岗位和课程数据查询。",
        ],
    }
