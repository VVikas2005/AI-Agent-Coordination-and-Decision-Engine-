import { useEffect, useRef, useState } from "react";
import { apiRequest } from "./api";
import "./AuthPage.css";

const GOOGLE_CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID || "";

const AGENTS = [
  { id: "planning", step: "01", name: "Planning", cue: "Scope & constraints" },
  { id: "research", step: "02", name: "Research", cue: "Evidence & unknowns" },
  { id: "analysis", step: "03", name: "Analysis", cue: "Options & trade-offs" },
  { id: "decision", step: "04", name: "Decision", cue: "Recommendation" },
  { id: "response", step: "05", name: "Response", cue: "Decision brief" },
];

const USERNAME_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._ -]{2,31}$/;
const PASSWORD_MIN_LENGTH = 8;

const VIEW_COPY = {
  login: {
    eyebrow: "Secure workspace",
    title: "Welcome back.",
    sub: "Sign in to submit a decision scenario or review requests as an administrator.",
  },
  signup: {
    eyebrow: "Create account",
    title: "Create your account.",
    sub: "Set up access to run multi-agent scenarios and keep a record of every decision.",
  },
  forgot: {
    eyebrow: "Account recovery",
    title: "Forgot your password?",
    sub: "Enter your username and we'll show you how to restore access.",
  },
  reset: {
    eyebrow: "New password",
    title: "Choose a new password.",
    sub: "Passwords on this deployment are issued by an administrator.",
  },
};

const RECOVERY_COPY = {
  forgot: {
    title: "Recovery is handled by an administrator",
    body: "This deployment has no mail service, so reset requests are completed by the person who manages the workspace.",
  },
  reset: {
    title: "Reset links are issued by an administrator",
    body: "This deployment has no mail service, so new passwords are set directly by the person who manages the workspace.",
  },
};

function AlertIcon() {
  return (
    <svg className="au-alert-icon" viewBox="0 0 24 24" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 8v5M12 16h.01" />
    </svg>
  );
}

function EyeIcon({ hidden }) {
  if (hidden) {
    return (
      <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
        <path d="M3 3l18 18" />
        <path d="M10.6 10.6a2 2 0 0 0 2.8 2.8" />
        <path d="M9.9 5.2A9.7 9.7 0 0 1 12 5c5 0 8.5 4.4 9.5 7-.3.8-.8 1.7-1.5 2.6" />
        <path d="M6.2 6.6C4.4 7.9 3.2 9.7 2.5 12c1 2.6 4.5 7 9.5 7 1.4 0 2.6-.3 3.7-.9" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <path d="M2.5 12C3.5 9.4 7 5 12 5s8.5 4.4 9.5 7c-1 2.6-4.5 7-9.5 7s-8.5-4.4-9.5-7Z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  );
}

function GoogleGlyph() {
  return (
    <svg
      className="au-google-icon"
      viewBox="0 0 24 24"
      aria-hidden="true"
      focusable="false"
    >
      <path
        d="M21.6 12.23c0-.68-.06-1.33-.18-1.96H12v3.71h5.38a4.6 4.6 0 0 1-2 3.02v2.5h3.23c1.89-1.74 2.99-4.3 2.99-7.27Z"
        opacity=".9"
      />
      <path
        d="M12 22c2.7 0 4.96-.9 6.61-2.43l-3.23-2.51c-.9.6-2.04.96-3.38.96-2.6 0-4.8-1.76-5.59-4.12H3.07v2.59A9.99 9.99 0 0 0 12 22Z"
        opacity=".75"
      />
      <path
        d="M6.41 13.9a6 6 0 0 1 0-3.8V7.51H3.07a10 10 0 0 0 0 8.98l3.34-2.59Z"
        opacity=".6"
      />
      <path
        d="M12 5.98c1.47 0 2.79.5 3.83 1.5l2.86-2.86C16.95 2.99 14.7 2 12 2 8.09 2 4.71 4.24 3.07 7.51l3.34 2.59C7.2 7.74 9.4 5.98 12 5.98Z"
        opacity=".85"
      />
    </svg>
  );
}

function BrandMark() {
  return (
    <a
      className="au-logo"
      href="#"
      aria-label="Decision Engine"
      onClick={(event) => event.preventDefault()}
    >
      <span className="au-logo-mark" aria-hidden="true">
        D
      </span>
      <span className="au-logo-text">
        <strong>Decision Engine</strong>
        <span>AI coordination platform</span>
      </span>
    </a>
  );
}

function AuthPanel({ onAuthenticated, initialMessage = "", onBack }) {
  const [view, setView] = useState("login");
  const [accountType, setAccountType] = useState("user");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState(initialMessage);
  const [notice, setNotice] = useState(null);
  const [fieldErrors, setFieldErrors] = useState({});
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [recoverySubmitted, setRecoverySubmitted] = useState(false);
  const [googleReady, setGoogleReady] = useState(false);
  const googleButtonRef = useRef(null);
  const rememberRef = useRef(remember);
  const onAuthenticatedRef = useRef(onAuthenticated);

  useEffect(() => {
    rememberRef.current = remember;
  }, [remember]);

  useEffect(() => {
    onAuthenticatedRef.current = onAuthenticated;
  }, [onAuthenticated]);

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID || view !== "login") {
      setGoogleReady(false);
      return undefined;
    }

    let cancelled = false;

    function handleCredential(response) {
      const credential = response?.credential;
      if (!credential) {
        setError("Google sign-in did not return a credential. Please try again.");
        return;
      }
      setError("");
      setNotice(null);
      setIsSubmitting(true);
      apiRequest("/api/auth/google", null, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ credential }),
      })
        .then((session) => {
          if (!cancelled) {
            onAuthenticatedRef.current(session, rememberRef.current);
          }
        })
        .catch((requestError) => {
          if (!cancelled) {
            setError(
              requestError instanceof Error
                ? requestError.message
                : "Unable to sign in with Google.",
            );
          }
        })
        .finally(() => {
          if (!cancelled) {
            setIsSubmitting(false);
          }
        });
    }

    function renderGoogleButton() {
      if (cancelled || !googleButtonRef.current || !window.google?.accounts?.id) {
        return;
      }
      googleButtonRef.current.innerHTML = "";
      window.google.accounts.id.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: handleCredential,
        ux_mode: "popup",
        auto_select: false,
        cancel_on_tap_outside: true,
      });
      const buttonWidth = Math.min(
        360,
        Math.max(280, Math.floor((googleButtonRef.current.parentElement?.clientWidth || 360))),
      );
      window.google.accounts.id.renderButton(googleButtonRef.current, {
        type: "standard",
        theme: "filled_black",
        size: "large",
        text: "continue_with",
        shape: "pill",
        width: buttonWidth,
        logo_alignment: "left",
      });
      setGoogleReady(true);
    }

    const existing = document.querySelector("script[data-google-gsi='true']");
    if (window.google?.accounts?.id) {
      renderGoogleButton();
      return () => {
        cancelled = true;
      };
    }

    if (existing) {
      existing.addEventListener("load", renderGoogleButton);
      return () => {
        cancelled = true;
        existing.removeEventListener("load", renderGoogleButton);
      };
    }

    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.dataset.googleGsi = "true";
    script.onload = renderGoogleButton;
    script.onerror = () => {
      if (!cancelled) {
        setGoogleReady(false);
      }
    };
    document.head.appendChild(script);

    return () => {
      cancelled = true;
      script.onload = null;
    };
  }, [view]);

  const isRecovery = view === "forgot" || view === "reset";
  const copy = VIEW_COPY[view];

  function clearFeedback() {
    setError("");
    setNotice(null);
    setFieldErrors({});
  }

  function go(nextView) {
    setView(nextView);
    clearFeedback();
    setPassword("");
    setConfirmPassword("");
    setShowPassword(false);
    // Reset is an informational, admin-issued-password view: show recovery
    // instructions immediately instead of asking for a password first.
    setRecoverySubmitted(nextView === "reset");
  }

  function chooseAccountType(type) {
    setAccountType(type);
    setView("login");
    clearFeedback();
    setRecoverySubmitted(false);
  }

  function updateField(field, value) {
    if (field === "username") setUsername(value);
    if (field === "password") setPassword(value);
    if (field === "confirmPassword") setConfirmPassword(value);
    if (fieldErrors[field]) {
      setFieldErrors((current) => {
        const next = { ...current };
        delete next[field];
        return next;
      });
    }
  }

  function validate() {
    const errors = {};
    const trimmedUsername = username.trim();

    if (view !== "reset") {
      if (!trimmedUsername) {
        errors.username = "Enter your username.";
      } else if (view === "signup" && !USERNAME_PATTERN.test(trimmedUsername)) {
        errors.username =
          "3–32 characters: letters, numbers, spaces, dots, underscores or hyphens.";
      }
    }

    if (view === "login" || view === "signup") {
      if (!password) {
        errors.password = "Enter your password.";
      } else if (
        view === "signup" &&
        password.length < PASSWORD_MIN_LENGTH
      ) {
        errors.password = `Use at least ${PASSWORD_MIN_LENGTH} characters.`;
      }
    }

    if (view === "signup") {
      if (!confirmPassword) {
        errors.confirmPassword = "Re-enter your password.";
      } else if (confirmPassword !== password) {
        errors.confirmPassword = "Passwords do not match.";
      }
    }

    return errors;
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setNotice(null);

    const errors = validate();
    setFieldErrors(errors);
    if (Object.keys(errors).length > 0) return;

    if (isRecovery) {
      setRecoverySubmitted(true);
      return;
    }

    setIsSubmitting(true);
    const trimmedUsername = username.trim();
    try {
      if (view === "signup") {
        await apiRequest("/api/auth/signup", null, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username: trimmedUsername, password }),
        });
        setView("login");
        setPassword("");
        setConfirmPassword("");
        setNotice({
          tone: "ok",
          text: "Account created. Sign in with your new username and password.",
        });
      } else {
        const session = await apiRequest("/api/auth/login", null, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username: trimmedUsername, password }),
        });
        onAuthenticated(session, remember);
      }
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Unable to complete the request.",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  function handleGoogle() {
    setError("");
    setNotice({
      tone: "info",
      text: "Google sign-in isn't configured for this deployment. Use your username and password instead.",
    });
  }

  const isSignup = view === "signup";
  const submitLabel = isSubmitting
    ? "Please wait…"
    : isSignup
      ? "Create account"
      : "Sign in";

  return (
    <div className="auth-shell">
      <aside className="au-brand">
        <div className="au-brand-head">
          {onBack && (
            <button type="button" className="au-back" onClick={onBack}>
              <span aria-hidden="true">←</span> Back to overview
            </button>
          )}
          <BrandMark />
        </div>

        <div className="au-brand-body">
          <span className="au-eyebrow">Multi-agent decision intelligence</span>
          <h2 className="au-brand-title">
            Think smarter.
            <br />
            <em>Decide better.</em>
          </h2>
          <p className="au-brand-lead">
            Five specialist agents plan, research, analyse and draft a
            recommendation — then a human approves it before anything is
            published.
          </p>

          <div className="au-visual" aria-hidden="true">
            <img
              className="au-visual-art"
              src="/images/auth-constellation.svg"
              alt=""
              width="900"
              height="900"
            />
            <div className="au-agents">
              {AGENTS.map((agent) => (
                <span className="au-agent" key={agent.id}>
                  <span className="au-agent-step">{agent.step}</span>
                  <span>
                    <strong>{agent.name}</strong>
                    <small>{agent.cue}</small>
                  </span>
                </span>
              ))}
            </div>
          </div>
        </div>

        <p className="au-brand-foot">
          Local-first · Ollama · MongoDB memory
        </p>
      </aside>

      <main className="au-panel">
        <section className="au-card" key={view}>
          <header className="au-head">
            <span className="au-eyebrow">{copy.eyebrow}</span>
            <h1>{copy.title}</h1>
            <p className="au-sub">{copy.sub}</p>
          </header>

          {!isRecovery && (
            <div className="au-tabs" role="tablist" aria-label="Account type">
              <button
                type="button"
                role="tab"
                aria-selected={accountType === "user"}
                className={accountType === "user" ? "is-active" : ""}
                onClick={() => chooseAccountType("user")}
              >
                User
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={accountType === "admin"}
                className={accountType === "admin" ? "is-active" : ""}
                onClick={() => chooseAccountType("admin")}
              >
                Administrator
              </button>
            </div>
          )}

          {recoverySubmitted ? (
            <div className="au-info-panel" role="status">
              <h2>{RECOVERY_COPY[view].title}</h2>
              <p>{RECOVERY_COPY[view].body}</p>
              <ol className="au-steps">
                <li>Contact the administrator who manages this workspace.</li>
                <li>Ask them to set a new password for your account.</li>
                <li>Return here and sign in with the new password.</li>
              </ol>
              <div className="au-info-actions">
                <button
                  type="button"
                  className="au-btn au-btn-primary"
                  onClick={() => go("login")}
                >
                  Back to sign in
                </button>
                {view === "forgot" && (
                  <button
                    type="button"
                    className="au-btn au-btn-ghost"
                    onClick={() => go("reset")}
                  >
                    Continue to reset password
                  </button>
                )}
              </div>
            </div>
          ) : (
            <form className="au-form" onSubmit={handleSubmit} noValidate>
              {view !== "reset" && (
                <div className="au-field">
                  <label className="au-label" htmlFor="au-username">
                    Username
                    {isSignup && (
                      <span className="au-label-note">3–32 characters</span>
                    )}
                  </label>
                  <div className="au-control">
                    <input
                      id="au-username"
                      name="username"
                      className="au-input"
                      type="text"
                      autoComplete="username"
                      placeholder={
                        accountType === "admin" ? "Administrator" : "Your username"
                      }
                      value={username}
                      onChange={(event) =>
                        updateField("username", event.target.value)
                      }
                      aria-invalid={fieldErrors.username ? "true" : undefined}
                      aria-describedby={
                        fieldErrors.username ? "au-username-error" : undefined
                      }
                      autoFocus={view === "login"}
                      maxLength={32}
                      required
                    />
                  </div>
                  {fieldErrors.username && (
                    <p className="au-field-error" id="au-username-error">
                      {fieldErrors.username}
                    </p>
                  )}
                </div>
              )}

              <div className="au-field">
                <label className="au-label" htmlFor="au-password">
                  {view === "reset" ? "New password" : "Password"}
                  {isSignup && (
                    <span className="au-label-note">8+ characters</span>
                  )}
                </label>
                <div className="au-control">
                  <input
                    id="au-password"
                    name="password"
                    className="au-input has-toggle"
                    type={showPassword ? "text" : "password"}
                    autoComplete={
                      isSignup || view === "reset"
                        ? "new-password"
                        : "current-password"
                    }
                    placeholder="••••••••"
                    value={password}
                    onChange={(event) =>
                      updateField("password", event.target.value)
                    }
                    aria-invalid={fieldErrors.password ? "true" : undefined}
                    aria-describedby={
                      fieldErrors.password ? "au-password-error" : undefined
                    }
                    maxLength={128}
                    required
                  />
                  <button
                    type="button"
                    className="au-toggle"
                    onClick={() => setShowPassword((value) => !value)}
                    aria-label={
                      showPassword ? "Hide password" : "Show password"
                    }
                    aria-pressed={showPassword}
                  >
                    <EyeIcon hidden={showPassword} />
                  </button>
                </div>
                {fieldErrors.password && (
                  <p className="au-field-error" id="au-password-error">
                    {fieldErrors.password}
                  </p>
                )}
              </div>

              {(isSignup || view === "reset") && (
                <div className="au-field">
                  <label className="au-label" htmlFor="au-confirm">
                    Confirm password
                  </label>
                  <div className="au-control">
                    <input
                      id="au-confirm"
                      name="confirmPassword"
                      className="au-input"
                      type={showPassword ? "text" : "password"}
                      autoComplete="new-password"
                      placeholder="Repeat your password"
                      value={confirmPassword}
                      onChange={(event) =>
                        updateField("confirmPassword", event.target.value)
                      }
                      aria-invalid={
                        fieldErrors.confirmPassword ? "true" : undefined
                      }
                      aria-describedby={
                        fieldErrors.confirmPassword
                          ? "au-confirm-error"
                          : undefined
                      }
                      maxLength={128}
                      required
                    />
                  </div>
                  {fieldErrors.confirmPassword && (
                    <p className="au-field-error" id="au-confirm-error">
                      {fieldErrors.confirmPassword}
                    </p>
                  )}
                </div>
              )}

              {view === "login" && (
                <div className="au-row">
                  <label className="au-check">
                    <input
                      type="checkbox"
                      checked={remember}
                      onChange={(event) => setRemember(event.target.checked)}
                    />
                    Remember me
                  </label>
                  <button
                    type="button"
                    className="au-link"
                    onClick={() => go("forgot")}
                  >
                    Forgot password?
                  </button>
                </div>
              )}

              {error && (
                <p className="au-alert au-alert-error" role="alert">
                  <AlertIcon />
                  <span>{error}</span>
                </p>
              )}

              {notice && (
                <p
                  className={`au-alert au-alert-${notice.tone}`}
                  role="status"
                  aria-live="polite"
                >
                  {notice.tone === "ok" || notice.tone === "info" ? (
                    <AlertIcon />
                  ) : null}
                  <span>{notice.text}</span>
                </p>
              )}

              <button
                type="submit"
                className="au-btn au-btn-primary"
                disabled={isSubmitting}
              >
                {isSubmitting && <span className="au-spinner" aria-hidden="true" />}
                {isRecovery
                  ? view === "reset"
                    ? "Update password"
                    : "Continue"
                  : submitLabel}
              </button>

              {view === "login" && (
                <>
                  <div className="au-divider">or continue with</div>
                  {GOOGLE_CLIENT_ID ? (
                    <div className="au-google-wrap">
                      <div ref={googleButtonRef} className="au-google-slot" />
                      {!googleReady && (
                        <p className="au-footnote" role="status">
                          Loading Google sign-in...
                        </p>
                      )}
                    </div>
                  ) : (
                    <button
                      type="button"
                      className="au-btn au-btn-ghost"
                      onClick={handleGoogle}
                      disabled={isSubmitting}
                    >
                      <GoogleGlyph />
                      Google
                    </button>
                  )}
                </>
              )}
            </form>
          )}

          {view === "login" && (
            <>
              <p className="au-switch">
                New here?{" "}
                <button
                  type="button"
                  className="au-link"
                  onClick={() => go("signup")}
                >
                  Create an account
                </button>
              </p>
              <p className="au-footnote">
                Recommendations flagged for review stay private until an
                administrator publishes them.
              </p>
            </>
          )}

          {view === "signup" && (
            <p className="au-switch">
              Already registered?{" "}
              <button
                type="button"
                className="au-link"
                onClick={() => go("login")}
              >
                Sign in
              </button>
            </p>
          )}

          {isRecovery && !recoverySubmitted && (
            <p className="au-switch">
              <button
                type="button"
                className="au-link"
                onClick={() => go("login")}
              >
                Back to sign in
              </button>
            </p>
          )}

          {view === "reset" && !recoverySubmitted && (
            <p className="au-footnote">
              Reset links are issued by an administrator on this deployment. No
              email service is configured.
            </p>
          )}
        </section>
      </main>
    </div>
  );
}

export default AuthPanel;
