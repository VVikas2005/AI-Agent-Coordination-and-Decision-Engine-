
from typing import Any, Optional

from pydantic import BaseModel


class ToolResponse(BaseModel):
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None

    @classmethod
    def ok(cls, data: Any) -> "ToolResponse":
        return cls(success=True, data=data, error=None)

    @classmethod
    def fail(cls, error: str) -> "ToolResponse":
        return cls(success=False, data=None, error=error)
