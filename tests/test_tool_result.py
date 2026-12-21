import unittest

from langchain_core.messages import ToolMessage

from app.infrastructure.tool_result import inspect_tool_result


class ToolResultTests(unittest.TestCase):

    def test_local_dictionary(self):
        result = inspect_tool_result({
            "status": "success",
        })

        self.assertEqual(
            result["business_status"],
            "success",
        )

    def test_mcp_structured_result(self):
        message = ToolMessage(
            content="工具已返回",
            tool_call_id="test-1",
            artifact={
                "structured_content": {
                    "status": "no_match",
                }
            },
        )

        result = inspect_tool_result(message)

        self.assertEqual(
            result["business_status"],
            "no_match",
        )

    def test_mcp_text_block(self):
        message = ToolMessage(
            content=[
                {
                    "type": "text",
                    "text": '{"status": "data_error"}',
                }
            ],
            tool_call_id="test-2",
        )

        result = inspect_tool_result(message)

        self.assertEqual(
            result["business_status"],
            "data_error",
        )

    def test_error_message(self):
        message = ToolMessage(
            content="执行失败",
            tool_call_id="test-3",
            status="error",
        )

        result = inspect_tool_result(message)

        self.assertEqual(
            result["execution_status"],
            "error",
        )

    def test_plain_text_is_not_assumed_success(self):
        result = inspect_tool_result("普通文字")

        self.assertIsNone(
            result["business_status"],
        )

    def test_conflicting_statuses_are_unknown(self):
        result = inspect_tool_result([
            {
                "type": "text",
                "text": '{"status": "success"}',
            },
            {
                "type": "text",
                "text": '{"status": "data_error"}',
            },
        ])

        self.assertIsNone(
            result["business_status"],
        )


if __name__ == "__main__":
    unittest.main()