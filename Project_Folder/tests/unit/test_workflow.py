import unittest
from unittest.mock import patch

from pydantic import ValidationError

from backend.api.schemas.workflow import WorkflowRequest
from backend.llm.ollama import OllamaWorkflowOutput
from backend.workflow.engine import run_workflow


class WorkflowTests(unittest.TestCase):
    @patch.dict("os.environ", {"LLM_PROVIDER": "ollama"})
    @patch("backend.workflow.engine.generate_workflow_output")
    def test_workflow_uses_ollama_output_for_each_agent_stage(
        self, generate_workflow_output
    ) -> None:
        generate_workflow_output.return_value = OllamaWorkflowOutput(
            plan=["Map the current onboarding steps", "Pilot an improved checklist", "Measure completion time"],
            analysis="A checklist pilot is low-cost, but should be reviewed for customer drop-off.",
            decision="Pilot a checklist first because it tests a process change without hiring.",
            recommendation="Pilot a checklist with one customer cohort and compare completion time.",
        )

        result = run_workflow(
            WorkflowRequest(
                request="Reduce onboarding time without hiring additional staff"
            )
        )

        self.assertEqual(result.status, "completed")
        self.assertEqual(result.mode, "ollama")
        self.assertEqual(result.model, "qwen2.5:3b")
        self.assertEqual(
            [step.agent for step in result.steps],
            [
                "Planning Agent",
                "Research Agent",
                "Analysis Agent",
                "Decision Agent",
            ],
        )
        self.assertIn("No external sources", result.steps[1].detail)
        self.assertEqual(
            result.recommendation,
            "Pilot a checklist with one customer cohort and compare completion time.",
        )
        self.assertEqual(
            result.steps[3].detail,
            "Pilot a checklist first because it tests a process change without hiring.",
        )
        self.assertNotEqual(result.steps[3].detail, result.recommendation)
        self.assertIn("one model call", result.limitations)
        self.assertIn("does not access web sources", result.limitations)
        generate_workflow_output.assert_called_once()

    def test_request_is_trimmed_and_blank_input_is_rejected(self) -> None:
        self.assertEqual(WorkflowRequest(request="  Review risk  ").request, "Review risk")

        with self.assertRaises(ValidationError):
            WorkflowRequest(request="   ")

    def test_request_longer_than_contract_limit_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            WorkflowRequest(request="x" * 2001)


if __name__ == "__main__":
    unittest.main()
