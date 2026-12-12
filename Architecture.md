# AI Agent Coordination & Decision Engine

**Proposed Architecture**

## 1. Overview

We are building an AI Agent Coordination & Decision Engine. Several AI agents work together to automate multi-step business tasks and support decisions.

Our use case is a customer support workflow that solves a payment failure and a product defect in one ticket, with Finance approval for flagged cases.

**Main scenario:** Rahul Verma was charged ₹1,499 for order #ORD-5092, but the order shows Failed. The left earbud from order #ORD-4871, delivered 4 days ago, is not charging.

**Expected result:** refund ₹1,499, create replacement order #REP-104, book a reverse pickup and send one combined message.

## 2. Architecture diagram

```mermaid
flowchart TD
    UI[React Dashboard] <-->|REST and live events| API[FastAPI Backend]
    API --> P

    subgraph LG[LangGraph Workflow]
        P[Planning Agent] --> PAY[Payment branch<br/>Research, Analysis, Decision]
        P --> DEF[Defect branch<br/>Research, Analysis, Decision]
        PAY --> A{Approval needed?}
        DEF --> A
        A -->|No| E[Execution Agent]
        A -->|Yes| H[Human review]
        H -->|Approved| E
        H -->|Rejected| M[Notify customer]
    end

    E --> T[Mock Payment and Order APIs]
    LG --> DB[(MongoDB and Chroma)]
    LG --> PG[(PostgreSQL trace)]
```

## 3. Technology layers

| Layer | Technology | Job |
| --- | --- | --- |
| User interface | React | Ticket input, live timeline, decisions, approvals, charts |
| API | FastAPI | Validation, authentication, endpoints, live events (SSE) |
| Orchestration | LangGraph | Runs agents, branches, pauses and retries |
| Agents | LangChain with a configurable LLM | Plan, research, analyse, decide, execute |
| Tools | Python mock APIs | Payment, orders, notification, Finance escalation |
| Data | MongoDB, Chroma, PostgreSQL | Business data, memory, policies, decision trace |

## 4. Agents

| Agent | Input | Work | Output |
| --- | --- | --- | --- |
| Planning | Ticket text | Splits it into payment and defect workflows | Two plans |
| Research | Plan | Reads payment log, order, policy and customer history | Findings |
| Analysis | Findings | Finds the root cause and checks policy | Cause, risk, confidence score |
| Decision Support | Analysis | Applies business rules | Action and approval flag |
| Execution | Approved action | Calls tools, logs steps, notifies the customer | Result and message |

## 5. Workflow

1. The dashboard sends the ticket to the API.
2. The Planning Agent creates two linked branches.
3. Each branch runs Research, Analysis and Decision Support.
4. If approval is needed, the run waits for a person to approve or reject.
5. The Execution Agent carries out the allowed actions.
6. The customer gets one combined message.

## 6. Business rules

These rules are written in Python. The LLM reads the ticket and explains decisions, but it does not set limits.

| Case | Rule |
| --- | --- |
| Payment or defect value above ₹2,000 | Human approval |
| Duplicate or suspected fraud | Finance approval |
| Low confidence | Human approval |
| Defect replacement | Within 7 days, covered defect, fewer than 3 returns in 6 months |
| Refund amount | Taken from the payment log, never more than the debited amount |
| Repeat request | The same refund cannot run twice |

## 7. Tools

| Tool | Purpose |
| --- | --- |
| `get_payment_log` | Read the transaction |
| `process_refund` | Refund the debited amount |
| `retry_order` | Place the failed order again |
| `get_order` | Read order details |
| `create_replacement_order` | Create the replacement |
| `book_courier_pickup` | Arrange reverse pickup |
| `send_notification` | Message the customer |
| `escalate_to_finance` | Send a case for review |

Every tool returns the same JSON format: `success`, `data`, `error`.

## 8. Data and memory

| Store | Contents |
| --- | --- |
| MongoDB | `customers`, `orders`, `payments`, `customer_history`, `policies` |
| MongoDB (memory) | `chat_history` (short-term), `past_cases` (long-term) |
| Chroma | Policy search, with keyword search as fallback |
| PostgreSQL | `decision_trace`: run_id, step, agent, input, output, status, time |

Run status is one of `running`, `waiting_approval`, `completed` or `failed`.

## 9. API

| Endpoint | Purpose |
| --- | --- |
| `POST /workflows/run` | Start a run |
| `GET /workflows/{run_id}` | Get status and result |
| `GET /workflows/{run_id}/events` | Stream live steps |
| `GET /decisions` | List decisions |
| `GET /decisions/{id}` | View one decision |
| `POST /decisions/{id}/approve` | Approve a case |
| `POST /decisions/{id}/reject` | Reject a case |
| `GET /health` | Check the service |

## 10. Security and failure handling

- All endpoints except `/health` need an API key. Only the Finance key can approve or reject.
- Ticket text is kept separate from agent instructions, to defend against prompt injection.
- Messages are checked so that no other customer's data is shared.
- A failed tool is retried twice, then the case goes to a human.
- If one branch fails, the customer is still told what was completed.

## 11. Testing, monitoring and scalability

**Testing**

- 40 test scenarios covering payments, defects, bad input, tool failures, memory, security and the API.
- `pytest` for tools and Postman for APIs.
- Results are measured by decision accuracy, speed and success rate.

**Monitoring**

- Logs carry request IDs, and every agent step is saved in `decision_trace`.
- The dashboard shows success rate, average time and auto-resolved versus escalated cases.
- `/health` checks that the service is running.

**Scalability and performance**

- Run status is stored in the database, so the backend can later run in more than one container.
- Repeated or slow LLM calls are reduced.
- A load test sends 20 requests at once.

## 12. Deployment

The backend runs in Docker on Azure, AWS or GCP. The React app is also deployed to the cloud. MongoDB uses Atlas, PostgreSQL is managed or containerised, and keys are kept in cloud secrets. The system can also run locally for demos.

## 13. References

**Project documents**

- AI Agent Coordination & Decision Engine: project statement, outcomes and modules
- Multi-Department Customer Resolution Workflow: scenario document
- Project Execution Plan v4

**Technology documentation**

- [LangChain](https://docs.langchain.com/oss/python/langchain/overview)
- [LangGraph](https://docs.langchain.com/oss/python/langgraph/overview)
- [FastAPI](https://fastapi.tiangolo.com/)
- [React](https://react.dev/)
- [MongoDB](https://www.mongodb.com/docs/)
- [Chroma](https://docs.trychroma.com/)
- [PostgreSQL](https://www.postgresql.org/docs/)
- [Docker](https://docs.docker.com/)
- [pytest](https://docs.pytest.org/)
