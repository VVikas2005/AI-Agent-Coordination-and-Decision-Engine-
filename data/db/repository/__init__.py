"""Repository package: one module per entity, used by the agents.

MongoDB-backed : ``customers``, ``customer_history``, ``orders``, ``payments``
PostgreSQL-backed : ``approval``, ``trace``, ``workflowruns``

Modules are not imported eagerly here; use e.g.
``from db.repository import orders`` or ``from db.repository import workflowruns``.
"""

__all__ = [
    "approval",
    "customers",
    "customer_history",
    "orders",
    "payments",
    "trace",
    "workflowruns",
]
