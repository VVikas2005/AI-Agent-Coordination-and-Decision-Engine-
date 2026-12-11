"""Project-wide exceptions."""


class EngineError(Exception):
    """Base class for all engine errors."""


class ToolError(EngineError):
    """A tool call failed."""


class RuleViolation(EngineError):
    """A business or security rule was violated."""


class ApprovalRequired(EngineError):
    """Workflow must pause for human approval."""