# Backend issues found during Stage 6 testing

Documented only. No backend, database, authentication or agent code was changed.

1. **Business tool layer cannot import.** `app.common`, several `app/tools` and `db` modules are
   missing and no agent calls these tools. Stage 7 tracks the workflow's own calls only
   (see tool_execution_api.md).
2. **Two test files cannot load:** `tests/unit/test_tools.py` (`No module named 'app.common'`) and
   `backend/tests/test_memory_bridge.py` (`ImportError: cannot import name 'memory_bridge' from 'backend.workflow' (unknown location)`).
3. **Fixed in Stage 11:** reject, needs-clarification, hold, publish and reopen actions exist.
4. **Fixed in Stage 11:** comments and reviewer notes are returned by the review and run APIs.
5. **Missing confidence is filled with defaults** ("medium"/"low") for records that never stored it.
6. **Fixed in Stage 9:** agent progress is now stored in MongoDB (`workflow_executions`) and survives restarts.
7. **`recommendation` contains the whole report as text**; a separate short field would be clearer.
8. **`.env.example` contains a default admin password.** Change it before any shared deployment.
