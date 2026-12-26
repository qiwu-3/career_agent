import openai
class ModelOutputLimitError(RuntimeError):
    """模型达到输出长度上限，本轮没有完整结束。"""

def public_chat_error(exc: Exception) -> tuple[str, str]:
    """网页仅展示固定诊断文案，不转发可能含密钥或正文的原始异常。"""
    from langgraph.errors import GraphRecursionError
    if isinstance(exc, ModelOutputLimitError):
        return (
            "output_limit",
            "本轮输出达到长度上限，回答尚未完成。"
            "请缩小范围或拆分问题。",
        )    

    if isinstance(exc, GraphRecursionError):
        return "step_limit", "本轮分析达到步骤上限。请缩小比较范围或开始新对话。"
    if isinstance(exc, openai.APITimeoutError):
        return "model_timeout", "等待模型响应超时，请检查本地模型是否繁忙及通道是否稳定。"
    if isinstance(exc, openai.APIConnectionError):
        return "model_connection", "无法连接模型服务，请检查 Ollama、认证网关和公网通道是否运行。"
    if isinstance(exc, openai.NotFoundError):
        return "model_not_found", "模型入口返回404，请检查公网通道是否在线、模型地址和模型名称是否正确。"
    if isinstance(exc, openai.AuthenticationError):
        return "model_auth", "模型服务认证失败，请检查后端模型访问密钥。"
    if isinstance(exc, openai.RateLimitError):
        return "model_busy", "模型服务繁忙或请求受限，请等待当前任务结束。"
    if isinstance(exc, openai.BadRequestError):
        return "model_request", "模型拒绝了本轮请求，可能是上下文过长或工具调用格式不兼容。"
    if isinstance(exc, openai.APIStatusError):
        return "model_service", "模型服务返回异常，请检查本地网关与 Ollama 的运行日志。"
    return "chat_failed", "本轮工具处理或回答生成未完成，请保留已有内容。"

def show_model_error(exc: Exception, api_key: str):
    def safe_text(value):
        text = str(value)
        if api_key:
            text = text.replace(api_key, "[密钥已隐藏]")
        return text

    # 按异常类型提供排查建议。
    # 超时异常属于连接异常的一种，因此先判断超时。
    if isinstance(exc, openai.APITimeoutError):
        suggestion = (
            "请求超时。检查网络和代理，稍后重试；"
            "也可以适当增加 timeout。"
        )
    elif isinstance(exc, openai.APIConnectionError):
        suggestion = (
            "连接模型服务失败。检查网络、代理、"
            "LLM_BASE_URL 和服务是否可用。"
        )
    elif isinstance(exc, openai.AuthenticationError):
        suggestion = (
            "认证失败。检查 API Key 是否正确、"
            "是否已失效，以及是否属于当前服务商。"
        )
    elif isinstance(exc, openai.PermissionDeniedError):
        suggestion = (
            "访问被拒绝。检查账户、项目或模型的访问权限。"
        )
    elif isinstance(exc, openai.NotFoundError):
        suggestion = (
            "接口或模型不存在。检查 LLM_BASE_URL 和 LLM_MODEL。"
        )
    elif isinstance(exc, openai.RateLimitError):
        suggestion = (
            "请求受到限制。根据下方服务商信息判断："
            "可能是频率限制，也可能是余额或配额不足。"
        )
    elif isinstance(exc, openai.BadRequestError):
        suggestion = (
            "请求参数不符合要求。检查模型名称、"
            "消息格式，以及服务商支持的参数。"
        )
    elif isinstance(exc, openai.APIStatusError):
        status = exc.status_code
        if status >= 500:
            suggestion = "服务端异常。稍后重试，并查看服务商状态。"
        else:
            suggestion = "服务返回错误，请结合状态码和详细信息排查。"
    else:
        suggestion = (
            "未分类异常，可能来自本地代码或接口兼容问题，"
            "请根据错误类型和详细信息排查。"
        )

    # 优先提取服务商返回的错误内容。
    body = getattr(exc, "body", None)
    detail = str(exc)
    error_code = None

    if isinstance(body, dict):
        error = body.get("error", body)
        if isinstance(error, dict):
            detail = error.get("message") or detail
            error_code = error.get("code")

    print("\n模型调用失败")
    print(f"错误类型：{type(exc).__name__}")

    status_code = getattr(exc, "status_code", None)
    if status_code is not None:
        print(f"HTTP 状态码：{status_code}")

    if error_code is not None:
        print(f"服务商错误码：{safe_text(error_code)}")

    request_id = getattr(exc, "request_id", None)
    if request_id:
        print(f"请求 ID：{safe_text(request_id)}")

    print(f"详细信息：{safe_text(detail)}")
    print(f"排查建议：{suggestion}")
