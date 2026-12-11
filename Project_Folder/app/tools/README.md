# Tool Layer (`app/tools/`)

The reusable tools that agents and workflow components use to read and change project data
(orders, payments, approvals, notifications). Every tool is validated, logged and safe to call twice.

> **All tools are simulated.** No real money moves, no courier is booked, and no email or SMS is sent.

Owner: Tool Developer

## 1. Quick start

```python
from app.tools.registry import call_tool, describe_tools

describe_tools()                    # list every tool: name, description, parameters, read_only
describe_tools(read_only=True)      # only the read-only tools (get_order, get_payment_log)

result = call_tool("get_order", order_id="ORD-5092")
if result.success:
    order = result.data
else:
    print(result.error)             # a safe, human-readable message
```

`call_tool` rejects unknown tools, unexpected arguments and missing arguments, and always returns a `ToolResponse`.
Agents should use `call_tool` rather than importing the tool functions directly.

## 2. Response format

Every tool returns `ToolResponse` (`app/schemas/common.py`), the format agreed by the team:

| Field | On success | On failure |
|---|---|---|
| `success` | `True` | `False` |
| `data` | The result | `None` |
| `error` | `None` | A safe error message |

`ToolResponse` is a Pydantic model. Use `.model_dump()` (Pydantic v2) or `.dict()` (v1) to get a plain dict.
The exact `data` fields of every tool are in `docs/scenario/json_formats.md`.

## 3. The 8 tools

| Tool | Arguments | Type | What it does |
|---|---|---|---|
| `get_order` | `order_id` | Read-only | Returns the order, or an error if it does not exist |
| `get_payment_log` | `order_id` | Read-only | Returns the payment records of an order. Nothing is invented. |
| `process_refund` | `order_id`, `amount`, `run_id` (optional) | Write | Simulates a refund (see section 5) |
| `retry_order` | `order_id` | Write | Simulates retrying a failed order |
| `create_replacement_order` | `order_id` | Write | Creates `REP-<order_id>` copying customer, amount, currency and items |
| `book_courier_pickup` | `order_id` | Write | Records a simulated pickup (`PICKUP-<order_id>`) |
| `send_notification` | `customer_id`, `message`, `run_id` (optional) | Write | Records a simulated notification in the customer's history |
| `escalate_to_finance` | `run_id`, `reason`, `order_id` (optional) | Write | Creates a **pending** Finance approval request |

## 4. Files

| File | Purpose |
|---|---|
| `order_api.py` | `get_order`, `create_replacement_order`, `book_courier_pickup` |
| `payment_api.py` | `get_payment_log`, `process_refund`, `retry_order` |
| `finance_escalation.py` | `escalate_to_finance` |
| `notification.py` | `send_notification` |
| `tool_wrapper.py` | Shared input validation, safe error handling and logging (`@safe_tool`) |
| `registry.py` | Tool discovery (`describe_tools`) and safe invocation (`call_tool`) |

Related files outside this folder:

| File | Purpose |
|---|---|
| `app/schemas/common.py` | `ToolResponse` |
| `app/common/exceptions.py` | Shared exceptions: `ToolError`, `RuleViolation`, `ApprovalRequired` (owned by the Tech Lead) |
| `app/monitoring/logging_config.py` | Structured JSON logging with `request_id` and `run_id` |
| `docs/scenario/json_formats.md` | Agreed JSON formats and the `data` of every tool |
| `scripts/seed_data.py` | Loads the Rahul Verma data and scenario variants |
| `tests/unit/test_tools.py` | Unit tests (databases are mocked; no live database needed) |

## 5. Rules enforced in Python

| Rule | Tool | Enforced by |
|---|---|---|
| Inputs are validated (type, format, length, positive finite amount) | All | `tool_wrapper.py` |
| Refund never exceeds the amount actually debited | `process_refund` | `RuleViolation` |
| The same payment is never refunded twice | `process_refund` | Payment status check |
| Finance approval is required before a refund when the debited amount is above the limit, there is a duplicate charge, or the customer is flagged | `process_refund` | `ApprovalRequired` |
| An approval counts only if it is `approved`, of type `finance_escalation`, for the same run and for the same order (or a run-level approval with no order) | `process_refund` | `_has_finance_approval` |
| Escalation only records a request. It never approves or rejects. | `escalate_to_finance` | Design |
| Retry is blocked once money was debited (use a refund instead) | `retry_order` | `RuleViolation` |
| Replacement and pickup only within the return window of delivery | `create_replacement_order`, `book_courier_pickup` | `RuleViolation` |
| One replacement, one pickup, one retry per order | Order and payment tools | Deterministic IDs and history notes |
| One combined notification per run (when `run_id` is given) | `send_notification` | Customer history check |
| Errors never expose stack traces, secrets or database details | All | `@safe_tool` |

Not enforced here: the 3-returns-in-6-months risk rule and the confidence threshold. They belong to the decision and workflow layer.

## 6. Refund flow for the workflow

1. Call `process_refund(order_id, amount, run_id)`.
2. If it fails with an error starting `Finance approval is required`, call `escalate_to_finance(run_id, reason, order_id)` and pause the run.
3. A human approves or rejects in the approval workflow (outside the tools).
4. After approval, call `process_refund` again with the same `run_id`. It then runs once.

Tools do not raise to the caller. `@safe_tool` turns every exception into a failed `ToolResponse`.

## 7. Errors and logging

| Exception | Used for | Failure category in logs |
|---|---|---|
| `ToolError` | Validation or lookup problems (bad input, not found) | `tool_error` |
| `RuleViolation` | A business or security rule was broken | `rule_violation` |
| `ApprovalRequired` | A human decision is needed first | `approval_required` |
| Any other exception | Unexpected failure | `internal_error` (only the error type is logged) |

- The caller sees only a safe message. Unexpected errors become "`<tool>` failed due to an internal error."
- Each tool call logs `tool`, `status` (`success` or `failed`) and, on failure, `failure_category`.
- Logs use `request_id` and `run_id` once the API Developer calls `configure_logging()` and `set_log_context(...)` (see `app/monitoring/logging_config.py`).
- Secrets are redacted by the logger. Tools never log payment details.

## 8. Settings and safe defaults

These values are assumptions until the Tech Lead confirms them. Each is defined in one place.

| Topic | Default | Where to change it |
|---|---|---|
| INR 2,000 boundary | Above 2,000 needs Finance. Exactly 2,000 does not. | `PAYMENT_APPROVAL_LIMIT` in `.env`, or `_approval_limit()` in `payment_api.py` |
| Return window | 7 days from delivery. Day 7 is allowed, day 8 is blocked. A missing delivery date is blocked. | `RETURN_WINDOW_DAYS` in `.env`, or `_return_window_days()` in `order_api.py` |
| Debited and refunded statuses | Debited: `deducted, debited, paid, success, captured`. Refunded: `Refunded` | Top of `payment_api.py` |
| Order status guards | Replacement and pickup need `delivered`. Retry needs `failed`. | Top of `order_api.py` and `payment_api.py` |
| ID format | Letters, digits, `-`, `_`; maximum 64 characters | `ID_PATTERN` in `tool_wrapper.py` |
| Extra arguments added | `run_id` on `process_refund` and `send_notification`; `order_id` on `escalate_to_finance` | Function signatures |

`.env.example` also defines `DEFECT_AUTO_APPROVE_LIMIT`, `MAX_RETURNS_6_MONTHS`, `CONFIDENCE_THRESHOLD` and `TOOL_MAX_RETRIES`. The tools do not use them.

## 9. How the tools use the database

Tools call the repositories and never duplicate their logic.

| Repository (`db.repository`) | Used for |
|---|---|
| `orders` | Order lookup, status updates, replacement orders |
| `payments` | Payment lookup and status updates |
| `customers` | Customer lookup and the `abuse_flag` check |
| `customer_history` | Recording and checking notifications |
| `approval` | Creating and reading Finance approval requests |
| `Workflowruns` | Validating a `run_id` |

Both spellings of the workflow and customer modules (`Workflowruns`/`workflowruns`, `customers`/`coustomers`) are handled at import.

## 10. Testing

```bash
python -m pytest tests/unit/test_tools.py -v
```

All repositories are replaced by mocks, so no MongoDB or PostgreSQL is needed. Expected result: all tests pass (64 at the time of writing).

To try the tools against real data, run `python scripts/seed_data.py` with MongoDB running. It loads the baseline Rahul Verma scenario and these variants:

| Order | Tests |
|---|---|
| `ORD-5092`, `ORD-4871` | Baseline: 1,499 INR deducted; earbuds delivered 4 days ago |
| `ORD-6001` | 2,500 INR: refund needs Finance approval |
| `ORD-6002` | Exactly 2,000 INR: refund allowed |
| `ORD-6003` | Two debits: duplicate charge, Finance approval |
| `ORD-6004` | Delivered 10 days ago: replacement and pickup blocked |
| `ORD-6005` | Flagged customer: refund needs Finance approval |
| `ORD-6006` | Customer with 3 returns in 6 months |

## 11. Adding a new tool

1. Write the function with the `@safe_tool("name")` decorator and validate inputs with `require_id`, `require_amount` or `require_text`.
2. Raise `ToolError`, `RuleViolation` or `ApprovalRequired` for expected failures. Return `ToolResponse.ok(...)` on success.
3. Add a `ToolSpec` to `_SPECS` in `registry.py`. Set `read_only` correctly.
4. Add tests to `tests/unit/test_tools.py`, including bad input and a repeated call.

## 12. Dependencies

`pymongo`, `pydantic`, the PostgreSQL driver used by `db/postgre.py`, and `pytest` for tests.

## 13. Known limitations

- Duplicate checks for refunds, notifications and retries are check-then-write. Two simultaneous calls could both pass. Replacement orders are protected by the unique `order_id` index.
- That index exists only after `init_collections()` has run.
- A refund marks the whole payment `Refunded`: one refund per payment, including partial amounts.
- The notification text is stored in customer history. Use mock data only.
- `.env.example` uses `MONGODB_URI` and `MONGODB_DATABASE`, but `db/mongo.py` reads `MONGO_URI` and `MONGO_DB_NAME`. The Memory & Database and Security developers must align them.
- `process_refund` reads the approval status from the `details` field of the approval record. If the database layer returns `details` as text instead of a dictionary, approvals will not match and refunds above the limit stay blocked.