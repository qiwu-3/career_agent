import os
import openai
from pathlib import Path

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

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

def main():
    # 明确读取当前脚本所在目录中的配置文件。
    env_path = Path(__file__).resolve().parent / ".env"
    load_dotenv(env_path)

    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "").strip()
    model_name = os.getenv("LLM_MODEL", "").strip()

    if not all([api_key, base_url, model_name]):
        raise ValueError(
            "请在 .env 中填写 LLM_API_KEY、LLM_BASE_URL 和 LLM_MODEL"
        )

    model = ChatOpenAI(
        model=model_name,
        api_key=api_key,
        base_url=base_url,
        timeout=60,
        max_retries=1,
    )

    messages = [
        (
            "system",
            "你是一名高校 AI 人才供需研究助手。"
            "请用中文简洁回答；缺少数据时不要编造。",
        ),
        (
            "human",
            "请介绍你可以如何协助分析高校课程与企业岗位需求，"
            "控制在100字以内。",
        ),
    ]

    print("正在请求模型……")

    try:
        response = model.invoke(messages)
    except Exception as exc:
        show_model_error(exc, api_key)
        raise SystemExit(1)
    else:
        print("\n模型回答：")
        print(response.content)

if __name__ == "__main__":
    main()