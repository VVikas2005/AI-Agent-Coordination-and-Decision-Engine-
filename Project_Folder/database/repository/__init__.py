"""Repository package: one module per entity, used by the agents.

MongoDB-backed : ``customers``, ``customer_history``, ``orders``, ``payments``
PostgreSQL-backed : ``trace``, ``workflowruns``

Modules are not imported eagerly here; use e.g.
``from database.repository import orders`` or
``from database.repository import workflowruns``.
"""

__all__ = [
    "customers",
    "customer_history",
    "orders",
    "payments",
    "trace",
    "workflowruns",
]
