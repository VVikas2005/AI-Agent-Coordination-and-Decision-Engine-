import { useState } from "react";
import { apiRequest } from "./api";

function AuthPanel({ onAuthenticated, initialMessage = "", onBack }) {
  const [accountType, setAccountType] = useState("user");
  const [mode, setMode] = useState("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState(initialMessage);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const isSignup = accountType === "user" && mode === "signup";

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setMessage("");
    setIsSubmitting(true);

    try {
      const path = isSignup ? "/api/auth/signup" : "/api/auth/login";
      const response = await apiRequest(path, null, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });

      if (isSignup) {
        setMode("login");
        setPassword("");
        setMessage("Account created. Sign in with your new username and password.");
      } else {
        onAuthenticated(response);
      }
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to complete sign in.",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  function chooseAccountType(type) {
    setAccountType(type);
    setMode("login");
    setError("");
    setMessage("");
  }

  return (
    <main className="auth-page">
      <section className="auth-card">
        {onBack && (
          <button type="button" className="auth-back" onClick={onBack}>
            <span aria-hidden="true">←</span> Back to overview
          </button>
        )}
        <a className="brand auth-brand" href="#" aria-label="Decision Engine home">
          <span className="brand-mark" aria-hidden="true">
            D
          </span>
          <span className="brand-name">
            <strong>Decision Engine</strong>
            <span>AI coordination platform</span>
          </span>
        </a>
        <span className="step-label">SECURE WORKSPACE</span>
        <h1>Welcome back.</h1>
        <p className="auth-description">
          Sign in to submit a decision scenario or review requests as an
          administrator.
        </p>

        <div className="auth-tabs" role="tablist" aria-label="Account type">
          <button
            type="button"
            role="tab"
            aria-selected={accountType === "user"}
            className={accountType === "user" ? "is-selected" : ""}
            onClick={() => chooseAccountType("user")}
          >
            User
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={accountType === "admin"}
            className={accountType === "admin" ? "is-selected" : ""}
            onClick={() => chooseAccountType("admin")}
          >
            Admin
          </button>
        </div>

        <h2>
          {isSignup
            ? "Create your account"
            : `${accountType === "admin" ? "Admin" : "User"} sign in`}
        </h2>
        <form className="auth-form" onSubmit={handleSubmit}>
          <label htmlFor="auth-username">Username</label>
          <input
            id="auth-username"
            name="username"
            type="text"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            required
            maxLength={32}
          />
          <label htmlFor="auth-password">Password</label>
          <input
            id="auth-password"
            name="password"
            type="password"
            autoComplete={isSignup ? "new-password" : "current-password"}
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            minLength={isSignup ? 8 : 1}
            maxLength={128}
          />
          {accountType === "admin" && (
            <p className="auth-hint">
              Local default: <code>Admin</code> / <code>Admin@123</code>
            </p>
          )}
          {error && (
            <p className="auth-error" role="alert">
              {error}
            </p>
          )}
          {message && (
            <p className="auth-message" role="status">
              {message}
            </p>
          )}
          <button className="submit-button auth-submit" disabled={isSubmitting}>
            {isSubmitting
              ? "Please wait..."
              : isSignup
                ? "Create account"
                : "Sign in"}
          </button>
        </form>

        {accountType === "user" && (
          <p className="auth-switch">
            {isSignup ? "Already registered?" : "New here?"}{" "}
            <button
              type="button"
              onClick={() => {
                setMode(isSignup ? "login" : "signup");
                setError("");
                setMessage("");
              }}
            >
              {isSignup ? "Sign in" : "Create an account"}
            </button>
          </p>
        )}
        <p className="auth-note">
          Recommendations flagged for review stay private until an admin
          publishes them.
        </p>
      </section>
    </main>
  );
}

export default AuthPanel;
