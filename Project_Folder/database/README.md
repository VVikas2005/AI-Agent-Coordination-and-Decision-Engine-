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
