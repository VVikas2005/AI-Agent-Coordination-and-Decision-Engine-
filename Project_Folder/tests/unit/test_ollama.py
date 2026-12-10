import unittest
from unittest.mock import patch

import httpx

from backend.llm.ollama import (
    DEFAULT_MODEL,
    OllamaConfigurationError,
    OllamaWorkflowOutput,
    generate_workflow_output,
    get_ollama_status,
)


class OllamaClientTests(unittest.TestCase):
    @patch.dict("os.environ", {"OLLAMA_BASE_URL": "http://example.com:11434"})
    def test_remote_ollama_url_is_rejected(self) -> None:
        with self.assertRaisesRegex(OllamaConfigurationError, "local Ollama"):
            generate_workflow_output("Review onboarding", "system instructions")

    @patch("backend.llm.ollama.httpx.Client")
    @patch.dict("os.environ", {"OLLAMA_BASE_URL": "http://127.0.0.1:11434"})
    def test_structured_local_model_response_is_returned(self, client_factory) -> None:
        expected = OllamaWorkflowOutput(
            plan=["Review the process", "Pilot a change", "Measure results"],
            analysis="A limited pilot can test the idea with low operational risk.",
            recommendation="Run a two-week pilot and compare completion time.",
            decision="Choose the limited pilot to test the change with low risk.",
        )
        client = client_factory.return_value.__enter__.return_value
        response = client.post.return_value
        response.json.return_value = {
            "message": {"content": expected.model_dump_json()}
        }

        result = generate_workflow_output("Reduce onboarding time", "Instructions")

        self.assertEqual(result, expected)
        client.post.assert_called_once()
        request_body = client.post.call_args.kwargs["json"]
        self.assertEqual(request_body["model"], DEFAULT_MODEL)
        self.assertFalse(request_body["stream"])
        self.assertEqual(request_body["format"]["type"], "object")
        self.assertEqual(request_body["options"]["num_predict"], 768)

    @patch("backend.llm.ollama.httpx.Client")
    @patch.dict("os.environ", {"OLLAMA_BASE_URL": "http://127.0.0.1:11434"})
    def test_health_reports_when_ollama_is_not_running(self, client_factory) -> None:
        client = client_factory.return_value.__enter__.return_value
        client.get.side_effect = httpx.ConnectError("connection refused")

        ready, message = get_ollama_status()

        self.assertFalse(ready)
        self.assertIn("Start Ollama", message)


if __name__ == "__main__":
    unittest.main()
