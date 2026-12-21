from app.infrastructure.model_client import (
    create_chat_model,
    load_model_settings,
)
from app.infrastructure.model_errors import (
    show_model_error,
)


def main():
    try:
        settings = load_model_settings()
    except ValueError as exc:
        print(f"配置错误：{exc}")
        raise SystemExit(1)

    try:
        model = create_chat_model(settings)

        print(f"检查模型：{settings.model_name}")
        print("正在请求模型……")

        response = model.invoke([
            (
                "system",
                "请使用中文简短回答。",
            ),
            (
                "human",
                "请回复：模型连接成功。",
            ),
        ])

    except Exception as exc:
        show_model_error(
            exc,
            settings.api_key,
        )
        raise SystemExit(1)

    print("\n模型返回：")
    print(response.content)


if __name__ == "__main__":
    main()