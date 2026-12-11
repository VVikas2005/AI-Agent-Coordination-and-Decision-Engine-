import os
import unittest
from unittest.mock import patch

from backend.llm.anthropic import (
    DEFAULT_MODEL,
    API_URL,
    API_VERSION,
    AnthropicConfigurationError,
    WorkflowModelOutput,
    generate_anthropic_workflow_output,
    get_anthropic_status,
)


class AnthropicClientTests(unittest.TestCase):
    @patch("backend.llm.anthropic.httpx.Client")
    @patch.dict(
        os.environ,
        {"ANTHROPIC_API_KEY": "test-key", "ANTHROPIC_MODEL": DEFAULT_MODEL},
        clear=True,
    )
    def test_structured_anthropic_response_is_returned(self, client_factory) -> None:
        expected = WorkflowModelOutput(
            plan=["Review the process", "Pilot a change", "Measure results"],
            analysis="A limited pilot can test the idea with low operational risk.",
            recommendation="Run a two-week pilot and compare completion time.",
            decision="Choose the limited pilot to test the change with low risk.",
        )
        client = client_factory.return_value.__enter__.return_value
        response = client.post.return_value
        response.json.return_value = {"content": [{"type": "text", "text": expected.model_dump_json()}]}

        result = generate_anthropic_workflow_output(
            "Review onboarding",
            "Return a structured analysis.",
        )

        self.assertEqual(result, expected)
        client.post.assert_called_once()
        call = client.post.call_args
        self.assertEqual(call.args[0], API_URL)
        self.assertEqual(call.kwargs["headers"]["x-api-key"], "test-key")
        self.assertEqual(call.kwargs["headers"]["anthropic-version"], API_VERSION)
        self.assertEqual(call.kwargs["json"]["model"], DEFAULT_MODEL)
        self.assertEqual(
            call.kwargs["json"]["output_config"]["format"]["type"],
            "json_schema",
        )
        schema = call.kwargs["json"]["output_config"]["format"]["schema"]
        self.assertFalse(schema["additionalProperties"])
        self.assertNotIn("minLength", schema["properties"]["analysis"])

    @patch.dict(os.environ, {}, clear=True)
    def test_status_reports_missing_api_key(self) -> None:
        ready, message = get_anthropic_status()

        self.assertFalse(ready)
        self.assertIn("ANTHROPIC_API_KEY", message)
        with self.assertRaises(AnthropicConfigurationError):
            generate_anthropic_workflow_output("Review onboarding", "Instructions")


if __name__ == "__main__":
    unittest.main()
