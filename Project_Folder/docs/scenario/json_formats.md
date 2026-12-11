# Agreed JSON formats

Tool response: `{success, data, error}`. Shared state: see `app/orchestration/state.py`.

## Tool response

Every tool returns the same three fields. On success `error` is `null`; on failure `data` is `null`.

```json
{"success": true,  "data": {"...": "..."}, "error": null}
{"success": false, "data": null, "error": "Order not found."}
```

`ToolResponse` (`app/schemas/common.py`) is a Pydantic model. Use `.model_dump()` to get this dict.
Error messages are safe to show: they never contain stack traces, secrets or database details.

## `data` by tool (on success)

| Tool | `data` fields |
|---|---|
| `get_order` | The order document: `order_id, customer_id, status, amount, currency, items, payment_id, delivered_at, created_at, updated_at, status_history` |
| `get_payment_log` | `order_id`, `payments[]` (each: `payment_id, order_id, customer_id, amount, currency, status, method, created_at, updated_at, status_history`) |
| `process_refund` | `order_id, payment_id, refund_id, amount, currency, refunded, simulated, message`. If already refunded: `order_id, payment_id, refunded: false, simulated, message` |
| `retry_order` | `order_id, retry_reference, retried, simulated, message` |
| `create_replacement_order` | `replacement` (the new order document), `created`, `simulated`, `message` |
| `book_courier_pickup` | `order_id, pickup_reference, status, booked, simulated, message` (`status` is absent if the pickup was already booked) |
| `send_notification` | `customer_id, notification_id, sent, simulated, message` |
| `escalate_to_finance` | `approval_id, run_id, status, created, message` |

`simulated: true` means no real money, courier or message was involved.
Repeating a write tool is safe: it returns success with `created`/`booked`/`refunded`/`retried`/`sent` set to `false`.

## Example: refund

```json
{
  "success": true,
  "data": {
    "order_id": "ORD-5092",
    "payment_id": "PAY-5092",
    "refund_id": "REF-PAY-5092",
    "amount": 1499.0,
    "currency": "INR",
    "refunded": true,
    "simulated": true,
    "message": "Refund simulated. No real money was moved."
  },
  "error": null
}
```

## Failure messages the workflow should react to

| Error text starts with | Meaning | Workflow action |
|---|---|---|
| `Finance approval is required` | A rule needs a human decision | Call `escalate_to_finance`, pause the run, retry the tool after approval |
| `Refund amount cannot exceed` | Rule violation | Do not retry; use the debited amount from `get_payment_log` |
| `Delivered more than` | Return window passed | Do not create a replacement or pickup |
| Anything else | Validation or lookup problem | Do not retry blindly |

## Log line format (JSON, one per line)

```json
{"timestamp": "2026-12-06T10:15:30.123+00:00", "level": "INFO", "logger": "app.tools.tool_wrapper",
 "message": "tool=process_refund status=success", "request_id": "REQ-3F9A1C2B7D4E", "run_id": "RUN-DEMO-001",
 "tool": "process_refund", "status": "success"}
```

Failures also carry `failure_category`: `tool_error`, `rule_violation`, `approval_required` or `internal_error`.