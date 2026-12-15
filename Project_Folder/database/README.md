<<<<<<< HEAD
# Database

The backend uses the `ai_decision_engine` database by default. Configure the
connection with `MONGODB_URI` and the database name with `MONGODB_DATABASE`.
Keep credentials in environment variables, not source files.

Collections:

- `users` stores a normalized username, role, and salted password hash. Signup
  can only create the `user` role; the administrator account is bootstrapped
  when the backend starts.
- `sessions` stores hashed bearer tokens with an expiry date. MongoDB's TTL
  index removes expired sessions.
- `scenario_reviews` stores the submitted scenario, the user name, the agent
  outputs, and the draft recommendation. Pending drafts are only returned to
  admins; the user-facing recommendation is set when an admin publishes it.
=======
# Database and memory

The application keeps its existing MongoDB collections for users, sessions,
and scenario reviews. The database adapters also provide MongoDB repositories
for customers, orders, payments, policies, customer history, chat history, and
past cases. Short-term chat messages are persisted to MongoDB; workflow context
is held in process memory with a TTL.

Repeated scenario submissions from the same user reuse that user's saved
review. A separate `scenario_answer_cache` reuses approved, generic,
low-risk informational answers across users. It stores a model-specific hash,
the recommendation, and agent outputs, but no originating user or raw
scenario. Personalized, identifier-containing, and high-risk scenarios are
not shared across users; pending reviews are never returned as approved
answers.

PostgreSQL stores workflow runs and per-agent decision traces. It is optional
by default; set `POSTGRES_ENABLED=true` and configure `POSTGRES_DSN` or
`POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, and
`POSTGRES_PASSWORD` to enable it. If explicitly enabled, startup checks the
connection and creates the required schema. Run persistence is best-effort
during analysis; MongoDB remains required for the application.

MongoDB configuration uses `MONGODB_URI` and `MONGODB_DATABASE`, matching the
existing backend settings. Legacy `MONGO_URI` and `MONGO_DB_NAME` values are
accepted as fallbacks. Keep credentials in environment variables, not source
files.

`database/models/` contains shared document builders and persistence errors;
`database/mongo.py`, `database/postgre.py`, and `database/repository/` contain
the adapters and data access layer. `memory/` provides short-term,
long-term, and per-run shared memory. Only the authenticated user's own
workflow runs and traces are returned by `GET /api/runs/{run_id}`.
>>>>>>> Memory-&-Database-Developer
