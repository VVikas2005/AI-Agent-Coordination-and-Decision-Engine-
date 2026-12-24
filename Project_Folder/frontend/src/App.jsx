import { useEffect, useRef, useState } from "react";
import "./App.css";
import AdminDashboard from "./AdminDashboard";
import AuthPanel from "./AuthPanel";
import BriefExport from "./BriefExport";
import EvidencePanel from "./EvidencePanel";
import ReportDetails from "./ReportDetails";
import LandingPage from "./LandingPage";
import QualityDashboard from "./QualityDashboard";
import TemplateFields from "./ScenarioTemplates";
import { SCENARIO_TEMPLATES } from "./templateCatalog";
import { apiRequest, UNAUTHORIZED_EVENT } from "./api";

const AGENT_DETAILS = {
  planning: {
    step: "01",
    label: "Planning",
    receives: ["The scenario you submit"],
    produces: ["Objective", "Explicit facts", "Evaluation criteria", "Constraints"],
    note: "Frames the decision, extracts facts and constraints, and defines evaluation criteria without proposing a solution.",
  },
  research: {
    step: "02",
    label: "Research",
    receives: ["Scenario + Planning output"],
    produces: ["Known evidence", "Missing information", "Verification actions"],
    note: "Separates known facts from assumptions and identifies missing information to verify.",
  },
  analysis: {
    step: "03",
    label: "Analysis",
    receives: ["Scenario + outputs from Planning and Research"],
    produces: ["Options", "Decision matrix", "Risks & trade-offs"],
    note: "Compares realistic alternatives, builds the decision matrix, and evaluates material risks.",
  },
  decision: {
    step: "04",
    label: "Decision",
    receives: ["Scenario + outputs from Planning, Research, and Analysis"],
    produces: [
      "Decision",
      "Reason",
      "Trigger",
      "Next step",
      "Human review",
      "Review reason",
    ],
    note: "Chooses the safest justified next move and flags cases that need administrator review.",
  },
  response: {
    step: "05",
    label: "Response",
    receives: ["Scenario + outputs from all four upstream agents"],
    produces: ["Recommendation", "Do now", "Reassess if", "Full report"],
    note: "Turns the decision and supporting evidence into a clear brief for the user.",
  },
};

function errorMessage(error) {
  return error instanceof Error ? error.message : "An unexpected error occurred.";
}

function readStoredToken() {
  return (
    window.localStorage.getItem("accessToken") ||
    window.sessionStorage.getItem("accessToken") ||
    ""
  );
}

function clearStoredToken() {
  window.localStorage.removeItem("accessToken");
  window.sessionStorage.removeItem("accessToken");
}

function createRequestId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
  return `req-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function formatTimestamp(value) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleString(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      });
}

function cleanText(text) {
  return String(text || "")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/__(.+?)__/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\*\*/g, "")
    .replace(/__/g, "")
    .trim();
}

function shorten(text, limit = 150) {
  const value = cleanText(text).replace(/\s+/g, " ").trim();
  return value.length <= limit ? value : `${value.slice(0, limit - 1).trim()}…`;
}

function wordCount(text) {
  const value = cleanText(text).trim();
  return value ? value.split(/\s+/).length : 0;
}

function MiniBarChart({ items, ariaLabel, color = "#4f9376" }) {
  const max = Math.max(...items.map((item) => item.value), 1);
  const width = 560;
  const height = 220;
  const padX = 28;
  const padY = 20;
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;
  const gap = 14;
  const barW = (innerW - gap * (items.length - 1)) / Math.max(items.length, 1);

  return (
    <div className="mini-chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={ariaLabel}>
        <line x1={padX} y1={height - padY} x2={width - padX} y2={height - padY} className="chart-axis" />
        {items.map((item, index) => {
          const barH = Math.max((item.value / max) * (innerH - 18), item.value > 0 ? 4 : 0);
          const x = padX + index * (barW + gap);
          const y = height - padY - barH;
          return (
            <g key={item.label}>
              <rect x={x} y={y} width={barW} height={barH} rx="7" fill={item.color || color} opacity={item.muted ? 0.45 : 0.9} />
              <text x={x + barW / 2} y={Math.max(y - 6, 12)} textAnchor="middle" className="chart-value">
                {item.displayValue ?? item.value}
              </text>
              <text x={x + barW / 2} y={height - 4} textAnchor="middle" className="chart-label">
                {item.label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function BrandMark({ subtitle }) {
  return (
    <a className="brand" href="#" aria-label="Decision Engine home">
      <span className="brand-mark" aria-hidden="true">
        D
      </span>
      <span className="brand-name">
        <strong>Decision Engine</strong>
        <span>{subtitle}</span>
      </span>
    </a>
  );
}

function App() {
  const [token, setToken] = useState("");
  const [currentUser, setCurrentUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(() =>
    Boolean(readStoredToken()),
  );
  const [authMessage, setAuthMessage] = useState("");
  const [showAuth, setShowAuth] = useState(false);

  useEffect(() => {
    const savedToken = readStoredToken();
    if (!savedToken) return undefined;
    let isCurrent = true;

    apiRequest("/api/auth/me", savedToken)
      .then((user) => {
        if (isCurrent) {
          setToken(savedToken);
          setCurrentUser(user);
        }
      })
      .catch((authError) => {
        if (authError?.status === 401 || authError?.status === 403) {
          clearStoredToken();
        }
        if (isCurrent) setAuthMessage(errorMessage(authError));
      })
      .finally(() => {
        if (isCurrent) setAuthChecking(false);
      });

    return () => {
      isCurrent = false;
    };
  }, []);

  useEffect(() => {
    function handleUnauthorized() {
      clearStoredToken();
      setToken("");
      setCurrentUser(null);
      setAuthMessage("Your session has expired. Sign in again.");
      setShowAuth(true);
    }
    window.addEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
    return () => window.removeEventListener(UNAUTHORIZED_EVENT, handleUnauthorized);
  }, []);

  function handleAuthenticated(session, remember = true) {
    clearStoredToken();
    const storage = remember ? window.localStorage : window.sessionStorage;
    storage.setItem("accessToken", session.access_token);
    setToken(session.access_token);
    setCurrentUser(session.user);
    setAuthMessage("");
  }

  async function handleLogout() {
    try {
      await apiRequest("/api/auth/logout", token, { method: "POST" });
    } catch (logoutError) {
      setAuthMessage(errorMessage(logoutError));
    } finally {
      clearStoredToken();
      setToken("");
      setCurrentUser(null);
      setShowAuth(false);
    }
  }

  if (authChecking) {
    return (
      <main className="auth-loading">
        <p>Checking your session…</p>
      </main>
    );
  }
  if (!token || !currentUser) {
    if (!showAuth) {
      return <LandingPage onSignIn={() => setShowAuth(true)} />;
    }
    return (
      <AuthPanel
        onAuthenticated={handleAuthenticated}
        initialMessage={authMessage}
        onBack={() => setShowAuth(false)}
      />
    );
  }
  if (currentUser.role === "admin") {
    return (
      <AdminDashboard
        token={token}
        currentUser={currentUser}
        onLogout={handleLogout}
      />
    );
  }
  return (
    <UserWorkspace
      token={token}
      currentUser={currentUser}
      onLogout={handleLogout}
    />
  );
}

function UserWorkspace({ token, currentUser, onLogout }) {
  const [activePage, setActivePage] = useState("workspace");
  const [scenario, setScenario] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [templateValues, setTemplateValues] = useState({});
  const [agents, setAgents] = useState([]);
  const [result, setResult] = useState(null);
  const [showAllAgents, setShowAllAgents] = useState(false);
  const [selectedAgentOutput, setSelectedAgentOutput] = useState("");
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [analyzingSeconds, setAnalyzingSeconds] = useState(0);
  const [isEnhancing, setIsEnhancing] = useState(false);
  const [enhancementNote, setEnhancementNote] = useState("");
  const [error, setError] = useState("");
  const [pollError, setPollError] = useState("");
  const [backendStatus, setBackendStatus] = useState("checking");
  const [backendMessage, setBackendMessage] = useState("");
  const [history, setHistory] = useState([]);
  const [historyStatus, setHistoryStatus] = useState("loading");
  const [historyError, setHistoryError] = useState("");
  const [historyQuery, setHistoryQuery] = useState("");
  const [selectedRunId, setSelectedRunId] = useState(null);
  const [feedbackNote, setFeedbackNote] = useState("");
  const [feedbackBusy, setFeedbackBusy] = useState(false);
  const [feedbackMessage, setFeedbackMessage] = useState("");
  const [quality, setQuality] = useState(null);
  const [qualityStatus, setQualityStatus] = useState("loading");
  const [qualityError, setQualityError] = useState("");
  const analysisInFlight = useRef(false);
  const requestIdRef = useRef(null);
  const pendingScenarioId =
    result?.status === "pending_review" ? result.id : null;

  async function loadHistory(query = "") {
    setHistoryStatus("loading");
    setHistoryError("");
    try {
      const params = new URLSearchParams({ limit: "20" });
      if (query.trim()) {
        params.set("q", query.trim());
      }
      const runs = await apiRequest(`/api/runs?${params}`, token);
      setHistory(runs);
      setHistoryStatus("ready");
    } catch (loadError) {
      setHistoryStatus("error");
      setHistoryError(errorMessage(loadError));
    }
  }

  async function loadQuality() {
    setQualityStatus("loading");
    setQualityError("");
    try {
      const stats = await apiRequest("/api/runs/quality", token);
      setQuality(stats);
      setQualityStatus("ready");
    } catch (loadError) {
      setQualityError(errorMessage(loadError));
      setQualityStatus("error");
    }
  }

  async function openHistoryRun(runId) {
    setHistoryError("");
    try {
      const run = await apiRequest(`/api/runs/${runId}`, token);
      setResult(run);
      setSelectedRunId(runId);
      setShowAllAgents(true);
      setSelectedAgentOutput(run.agents?.[0]?.id || "");
      setFeedbackNote(run.feedback?.note || "");
      setFeedbackMessage("");
      setError("");
      setEnhancementNote("");
      setActivePage("workspace");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (loadError) {
      setHistoryError(errorMessage(loadError));
    }
  }

  async function submitFeedback(helpful, outcome = null) {
    if (!result?.run_id || feedbackBusy) return;
    setFeedbackBusy(true);
    setFeedbackMessage("");
    try {
      const updated = await apiRequest(`/api/runs/${result.run_id}/feedback`, token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          helpful,
          note: feedbackNote,
          outcome,
        }),
      });
      setResult((current) => ({ ...(current || {}), ...updated }));
      setFeedbackNote(updated.feedback?.note || "");
      setFeedbackMessage("Feedback saved.");
      await loadHistory(historyQuery);
    } catch (saveError) {
      setFeedbackMessage(errorMessage(saveError));
    } finally {
      setFeedbackBusy(false);
    }
  }

  const selectedTemplate =
    SCENARIO_TEMPLATES.find((template) => template.id === templateId) || null;

  function chooseTemplate(id) {
    setTemplateId(id);
    setTemplateValues({});
    setScenario("");
    setResult(null);
    setSelectedRunId(null);
    setError("");
    setEnhancementNote("");
  }

  function buildFromTemplate(text) {
    setScenario(text);
    setResult(null);
    setSelectedRunId(null);
    setError("");
    setEnhancementNote("");
  }

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadHistory("");
    }, 0);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (activePage !== "quality") return undefined;
    const timer = window.setTimeout(() => {
      void loadQuality();
    }, 0);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activePage]);

  useEffect(() => {
    if (!isAnalyzing) {
      setAnalyzingSeconds(0);
      return undefined;
    }
    const started = Date.now();
    setAnalyzingSeconds(0);
    const timer = window.setInterval(() => {
      setAnalyzingSeconds(Math.floor((Date.now() - started) / 1000));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [isAnalyzing]);

  useEffect(() => {
    let isCurrent = true;
    let retryTimer = null;

    async function loadWorkspace() {
      try {
        const [health, availableAgents] = await Promise.all([
          apiRequest("/health", null),
          apiRequest("/api/agents", token),
        ]);

        if (isCurrent) {
          setBackendStatus("online");
          setBackendMessage(health.message);
          setAgents(availableAgents);
        }
      } catch (loadError) {
        if (isCurrent) {
          setBackendStatus("offline");
          setBackendMessage(errorMessage(loadError));
          retryTimer = window.setTimeout(loadWorkspace, 5000);
        }
      }
    }

    loadWorkspace();
    return () => {
      isCurrent = false;
      if (retryTimer !== null) window.clearTimeout(retryTimer);
    };
  }, [token]);

  useEffect(() => {
    if (!pendingScenarioId) return undefined;
    let isCurrent = true;
    let refreshInFlight = false;

    async function refreshPendingResult() {
      if (!isCurrent || refreshInFlight) return;
      refreshInFlight = true;
      try {
        const latest = await apiRequest(
          `/api/scenarios/${pendingScenarioId}`,
          token,
        );
        if (isCurrent) {
          setResult((current) =>
            current?.id === pendingScenarioId ? latest : current,
          );
          setError("");
          setPollError("");
          if (latest.status === "approved") {
            void loadHistory(historyQuery);
          }
        }
      } catch (pollError) {
        if (isCurrent) setPollError(errorMessage(pollError));
      } finally {
        refreshInFlight = false;
      }
    }

    void refreshPendingResult();
    const timer = window.setInterval(refreshPendingResult, 5000);
    return () => {
      isCurrent = false;
      window.clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingScenarioId, token]);

  async function enhanceScenario() {
    setEnhancementNote("");
    const text = scenario.trim();
    if (!text || isEnhancing || isAnalyzing) return;

    setError("");
    setIsEnhancing(true);
    try {
      const response = await apiRequest("/api/scenarios/enhance", token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario: text }),
      });
      setScenario(response.enhanced_scenario || text);
      setEnhancementNote(
        response.note || "AI-enhanced wording. Review it before running the agents."
      );
      setResult(null);
      setSelectedRunId(null);
    } catch (enhanceError) {
      setError(errorMessage(enhanceError));
    } finally {
      setIsEnhancing(false);
    }
  }

  async function handleSubmit(event) {
    event.preventDefault();
    const submittedScenario = scenario.trim();
    if (
      !submittedScenario ||
      analysisInFlight.current ||
      isAnalyzing ||
      isEnhancing
    ) {
      return;
    }

    analysisInFlight.current = true;
    requestIdRef.current = createRequestId();
    setError("");
    setEnhancementNote("");
    setResult(null);
    setShowAllAgents(false);
    setSelectedAgentOutput("");
    setSelectedRunId(null);
    setIsAnalyzing(true);

    try {
      const response = await apiRequest("/api/scenarios/analyze", token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scenario: submittedScenario,
          request_id: requestIdRef.current,
        }),
      });
      setResult(response);
      setSelectedRunId(response.run_id || null);
      setSelectedAgentOutput(response.agents?.[0]?.id || "");
      setFeedbackNote("");
      setFeedbackMessage("");
      await loadHistory(historyQuery);
    } catch (analysisError) {
      setError(errorMessage(analysisError));
    } finally {
      requestIdRef.current = null;
      analysisInFlight.current = false;
      setIsAnalyzing(false);
    }
  }

  const navItems = [
    { id: "workspace", label: "Workspace" },
    { id: "agents", label: "Agents" },
    { id: "history", label: "History" },
    { id: "quality", label: "Quality" },
  ];

  return (
    <div className="app">
      <header className="topbar topbar-nav">
        <BrandMark subtitle="AI coordination platform" />
        <nav className="app-nav" aria-label="Primary">
          {navItems.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`app-nav-link${activePage === item.id ? " is-active" : ""}`}
              onClick={() => setActivePage(item.id)}
              aria-current={activePage === item.id ? "page" : undefined}
            >
              {item.label}
              {item.id === "history" && history.length > 0 ? (
                <span className="app-nav-count">{history.length}</span>
              ) : null}
            </button>
          ))}
        </nav>
        <div className="topbar-actions">
          <div
            className={`connection-status connection-status--${backendStatus}`}
            role="status"
          >
            <span className="status-dot" aria-hidden="true" />
            {backendStatus === "checking"
              ? "Connecting"
              : backendStatus === "online"
                ? "Backend connected"
                : "Backend unavailable"}
          </div>
          <span className="signed-in-user" title={currentUser.username}>
            {currentUser.username}
          </span>
          <button className="logout-button" type="button" onClick={onLogout}>
            Sign out
          </button>
        </div>
      </header>

      <main className="workspace">
        {activePage === "workspace" && (
          <>
            <section className="intro intro-with-actions">
              <div>
                <div className="eyebrow">
                  <span className="eyebrow-line" />
                  ENTERPRISE SCENARIO ANALYSIS
                </div>
                <h1>
                  Better decisions,
                  <br />
                  <span>from every angle.</span>
                </h1>
                <p>
                  Describe the decision in your own words, or start from a guided
                  template. Planning, research, analysis, decision, and response
                  generation build on one another to create a clear decision brief.
                </p>
              </div>
              <div className="intro-side-card">
                <span className="step-label">WORKSPACE</span>
                <strong>5 agents · 1 coordinated brief</strong>
                <p>
                  Each agent has a defined role. Open the Agents page to see how
                  they work together.
                </p>
                <button
                  type="button"
                  className="ghost-link-btn"
                  onClick={() => setActivePage("agents")}
                >
                  View agent roles <span aria-hidden="true">&rarr;</span>
                </button>
              </div>
            </section>

            <div className="workspace-grid">
              <section className="panel scenario-panel">
                <div className="panel-heading">
                  <div>
                    <span className="step-label">01 / YOUR SCENARIO</span>
                    <h2>What are you deciding?</h2>
                  </div>
                  <span className="panel-icon" aria-hidden="true">
                    +
                  </span>
                </div>
                <p className="panel-description">
                  Start from a template for guided input, or write the scenario
                  yourself. Include the goal, constraints, timeline, and
                  stakeholders.
                </p>

                <form onSubmit={handleSubmit}>
                  <div className="template-picker">
                    <span className="template-picker-label">
                      START FROM A TEMPLATE
                    </span>
                    <div className="template-chips">
                      <button
                        type="button"
                        className={`template-chip${!templateId ? " is-active" : ""}`}
                        onClick={() => chooseTemplate("")}
                        disabled={isAnalyzing}
                      >
                        Free text
                      </button>
                      {SCENARIO_TEMPLATES.map((template) => (
                        <button
                          key={template.id}
                          type="button"
                          className={`template-chip${
                            templateId === template.id ? " is-active" : ""
                          }`}
                          onClick={() => chooseTemplate(template.id)}
                          disabled={isAnalyzing}
                          title={template.hint}
                        >
                          {template.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {selectedTemplate && (
                    <TemplateFields
                      key={selectedTemplate.id}
                      template={selectedTemplate}
                      values={templateValues}
                      onChange={setTemplateValues}
                      onBuild={buildFromTemplate}
                      disabled={isAnalyzing || isEnhancing}
                    />
                  )}

                  <label className="field-label" htmlFor="scenario">
                    Scenario details (edit before running)
                  </label>
                  <textarea
                    id="scenario"
                    name="scenario"
                    rows="8"
                    maxLength="4000"
                    placeholder="For example: Our main supplier has warned us that a critical component may be delayed by four weeks. We have limited backup stock and a product launch scheduled next month..."
                    value={scenario}
                    onChange={(event) => {
                      setScenario(event.target.value);
                      setResult(null);
                      setSelectedRunId(null);
                      setError("");
                      setEnhancementNote("");
                    }}
                    disabled={isAnalyzing || isEnhancing}
                    required
                  />
                  <div className="enhance-row">
                    <button
                      className="enhance-button"
                      type="button"
                      onClick={enhanceScenario}
                      disabled={
                        isAnalyzing || isEnhancing || scenario.trim().length < 3
                      }
                    >
                      {isEnhancing ? (
                        <>
                          <span className="button-spinner" aria-hidden="true" />
                          Enhancing scenario...
                        </>
                      ) : (
                        "Enhance with AI"
                      )}
                    </button>
                    {enhancementNote ? (
                      <span className="enhance-note">{enhancementNote}</span>
                    ) : null}
                  </div>
                  <div className="input-meta">
                    <span>
                      {selectedTemplate
                        ? "Built from your template answers — edit freely."
                        : "Be specific. The agents will flag missing information."}
                    </span>
                    <span>{scenario.length}/4000</span>
                  </div>
                  <button
                    className="submit-button"
                    type="submit"
                    disabled={
                      isAnalyzing || isEnhancing || scenario.trim().length < 3 || agents.length === 0
                    }
                  >
                    {isAnalyzing ? (
                      <>
                        <span className="button-spinner" aria-hidden="true" />
                        Analyzing with five agents{analyzingSeconds > 0 ? ` (${analyzingSeconds}s)` : ""}
                      </>
                    ) : (
                      <>
                        Get recommendation
                        <span aria-hidden="true">&rarr;</span>
                      </>
                    )}
                  </button>
                </form>
              </section>

              <section
                className="panel result-panel"
                aria-live="polite"
                aria-busy={isAnalyzing}
              >
                <div className="panel-heading result-heading">
                  <div>
                    <span className="step-label">02 / DECISION BRIEF</span>
                    <h2>Recommendation</h2>
                  </div>
                  {result && (
                    <span className="model-badge">
                      Ollama / {result.model}
                    </span>
                  )}
                </div>

                {isAnalyzing ? (
                  <div className="progress-state">
                    <span className="large-spinner" aria-hidden="true" />
                    <h3>Analyzing your scenario from every angle.</h3>
                    <p>
                      The five agents are running in sequence using the local Ollama model.
                      This can take a few minutes on a local CPU (do not refresh the page).
                    </p>
                    <p className="analysis-elapsed">
                      Elapsed: {Math.floor(analyzingSeconds / 60)}m {analyzingSeconds % 60}s
                    </p>
                    <div className="progress-steps">
                      <span>Understand</span>
                      <span>Research</span>
                      <span>Analyze &amp; compare</span>
                      <span>Decide</span>
                      <span>Final report</span>
                    </div>
                  </div>
                ) : error ? (
                  <div className="error-state" role="alert">
                    <span className="error-mark" aria-hidden="true">
                      !
                    </span>
                    <div>
                      <h3>Analysis could not be completed</h3>
                      <p>{error}</p>
                      {backendStatus === "offline" && backendMessage && (
                        <p className="error-hint">{backendMessage}</p>
                      )}
                    </div>
                  </div>
                ) : result?.status && result.status !== "approved" ? (
                  <>
                    <div className={`pending-state pending-state--${result.status || "pending_review"}`} role="status">
                      <span className="pending-icon" aria-hidden="true">!</span>
                      <h3>Waiting for administrator review</h3>
                      <p>
                        {result.approval_reason ||
                          "This decision needs an additional review."}
                      </p>
                      <p className="pending-note">
                        The recommendation will appear here after an admin approves the AI draft or publishes a manual recommendation.
                      </p>
                      {result.reviewed_by_username ? (
                        <p className="pending-note">Reviewed by {result.reviewed_by_username}.</p>
                      ) : null}
                      {pollError ? (
                        <p className="pending-note" role="alert">{pollError}</p>
                      ) : null}
                    </div>
                    <EvidencePanel evidence={result.evidence} />
                  </>
                ) : result ? (
                  <div className="analysis-result">
                    <article className="recommendation-card">
                      <div className="recommendation-head-row">
                        <span className="result-label">{result.review_action === "manual" ? "MANUAL RECOMMENDATION" : "FINAL RECOMMENDATION"}</span>
                        <div className="report-badges">
                          {result.review_action === "manual" ? (
                            <>
                              <span className="report-badge report-badge--ok">Human approved: Yes</span>
                              <span className="report-badge report-badge--ok">Manual recommendation</span>
                            </>
                          ) : (
                            <>
                              {result.decision_outcome ? <span className={`report-badge ${(result.decision_outcome||'').includes('insufficient') || result.decision_outcome==='conditional' ? 'report-badge--warn' : 'report-badge--ok'}`}>{String(result.decision_outcome).replaceAll('_',' ')}</span> : null}
                              {result.confidence ? <span className={`report-badge report-badge--${String(result.confidence).toLowerCase()}`}>Confidence: {result.confidence}</span> : null}
                              <span className={`report-badge ${result.requires_approval || result.approval_reason ? "report-badge--warn" : "report-badge--ok"}`}>
                                Human review: {result.requires_approval || result.approval_reason ? "Required" : "Not required"}
                              </span>
                              {result.review_action ? <span className="report-badge report-badge--ok">Review: {String(result.review_action).replaceAll('_', ' ')}</span> : null}
                            </>
                          )}
                        </div>
                      </div>
                      <p>{cleanText(result.recommendation)}</p>
                      {result.run_id && (
                        <p className="run-reference">
                          Saved to MongoDB &middot; {result.run_id}
                        </p>
                      )}
                      {result.memory_matches?.length > 0 ? (
                        <div className="memory-reference memory-reference-panel">
                          <p className="memory-reference-title">
                            Memory used (approved runs only): {result.memory_matches.length} previous run
                            {result.memory_matches.length === 1 ? "" : "s"}
                          </p>
                          <ul className="memory-match-list">
                            {result.memory_matches.map((match) => (
                              <li key={match.run_id} className="memory-match-item">
                                <span className="memory-match-id">{match.run_id}</span>
                                <span className="memory-match-why">{match.why}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      ) : result.memory_used?.length > 0 ? (
                        <p className="memory-reference">
                          Memory: used {result.memory_used.length} previous run
                          {result.memory_used.length === 1 ? "" : "s"} &middot;{" "}
                          {result.memory_used.join(", ")}
                        </p>
                      ) : null}
                    </article>

                    {result.review_action !== "manual" && <EvidencePanel evidence={result.evidence} />}

                    {result.review_action !== "manual" && <ReportDetails result={result} />}

                    {result.run_id || result.id ? (
                      <BriefExport result={result} />
                    ) : null}

                    {result.run_id && (
                      <div className="feedback-card">
                        <div className="feedback-head">
                          <div>
                            <span className="step-label">FEEDBACK</span>
                            <h3>Was this recommendation helpful?</h3>
                          </div>
                          {result.feedback?.updated_at ? (
                            <span className="feedback-saved">Saved</span>
                          ) : null}
                        </div>
                        <div className="feedback-actions">
                          <button
                            type="button"
                            className={`feedback-btn${result.feedback?.helpful === true ? " is-active" : ""}`}
                            onClick={() => submitFeedback(true, result.feedback?.outcome || null)}
                            disabled={feedbackBusy}
                          >
                            Helpful
                          </button>
                          <button
                            type="button"
                            className={`feedback-btn${result.feedback?.helpful === false ? " is-active" : ""}`}
                            onClick={() => submitFeedback(false, result.feedback?.outcome || null)}
                            disabled={feedbackBusy}
                          >
                            Not helpful
                          </button>
                          <select
                            className="feedback-select"
                            value={result.feedback?.outcome || ""}
                            onChange={(event) =>
                              submitFeedback(
                                result.feedback?.helpful ?? null,
                                event.target.value || null,
                              )
                            }
                            disabled={feedbackBusy}
                            aria-label="Outcome"
                          >
                            <option value="">Outcome (optional)</option>
                            <option value="worked">Worked</option>
                            <option value="partial">Partly worked</option>
                            <option value="did_not_work">Did not work</option>
                          </select>
                        </div>
                        <label className="feedback-note-label" htmlFor="feedback-note">
                          Note (optional)
                        </label>
                        <textarea
                          id="feedback-note"
                          className="feedback-note"
                          rows="2"
                          maxLength="1000"
                          placeholder="What was right or wrong about this recommendation?"
                          value={feedbackNote}
                          onChange={(event) => setFeedbackNote(event.target.value)}
                        />
                        <div className="feedback-footer">
                          <button
                            type="button"
                            className="feedback-save"
                            onClick={() =>
                              submitFeedback(
                                result.feedback?.helpful ?? null,
                                result.feedback?.outcome || null,
                              )
                            }
                            disabled={feedbackBusy}
                          >
                            {feedbackBusy ? "Saving..." : "Save note"}
                          </button>
                          {feedbackMessage ? <span className="feedback-message">{feedbackMessage}</span> : null}
                        </div>
                      </div>
                    )}
                    {result.agents.length > 0 && (
                      <>
                        <button
                          className="agent-output-toggle"
                          type="button"
                          aria-expanded={showAllAgents}
                          aria-controls="agent-output-details"
                          onClick={() =>
                            setShowAllAgents((isVisible) => !isVisible)
                          }
                        >
                          <span>
                            {showAllAgents
                              ? "Hide agent outputs"
                              : "Show outputs from all 5 agents"}
                          </span>
                          <span aria-hidden="true">
                            {showAllAgents ? "-" : "+"}
                          </span>
                        </button>
                        <div
                          className="agent-output-details"
                          id="agent-output-details"
                          hidden={!showAllAgents}
                        >
                          <div className="agent-results-heading">
                            <h3>All agent outputs</h3>
                            <span>{result.agents.length} agents</span>
                          </div>
                          <div className="agent-tabs" role="tablist" aria-label="Agent outputs">
                            {result.agents.map((agent, index) => {
                              const activeId =
                                selectedAgentOutput || result.agents[0]?.id;
                              return (
                                <button
                                  key={agent.id}
                                  type="button"
                                  role="tab"
                                  aria-selected={activeId === agent.id}
                                  className={`agent-tab${activeId === agent.id ? " is-active" : ""}`}
                                  onClick={() => setSelectedAgentOutput(agent.id)}
                                >
                                  <span className="agent-tab-step">0{index + 1}</span>
                                  <span className="agent-tab-name">
                                    {AGENT_DETAILS[agent.id]?.label || agent.name.replace(" Agent", "")}
                                  </span>
                                </button>
                              );
                            })}
                          </div>
                          {result.agents
                            .filter((agent) => {
                              const activeId =
                                selectedAgentOutput || result.agents[0]?.id;
                              return agent.id === activeId;
                            })
                            .map((agent) => {
                              const index = result.agents.findIndex(
                                (a) => a.id === agent.id,
                              );
                              return (
                                <article className="agent-result agent-result--detail" key={agent.id}>
                                  <div className="agent-result-title">
                                    <span className="agent-number">0{index + 1}</span>
                                    <div>
                                      <h4>{agent.name}</h4>
                                      <p>{agent.focus}</p>
                                    </div>
                                  </div>
                                  <p className="agent-analysis">{cleanText(agent.analysis)}</p>
                                </article>
                              );
                            })}
                        </div>
                      </>
                    )}
                  </div>
                ) : (
                  <div className="empty-state">
                    <div className="orbit" aria-hidden="true">
                      <span className="orbit-core">5</span>
                      <span className="orbit-node orbit-node--one" />
                      <span className="orbit-node orbit-node--two" />
                      <span className="orbit-node orbit-node--three" />
                      <span className="orbit-node orbit-node--four" />
                      <span className="orbit-node orbit-node--five" />
                    </div>
                    <h3>Your decision brief starts here.</h3>
                    <p>
                      Submit a scenario to see five agents pass their findings
                      through a coordinated workflow.
                    </p>
                    <div className="empty-meta">
                      <span className="empty-meta-dot" />
                      {backendStatus === "online"
                        ? backendMessage
                        : backendStatus === "checking"
                          ? "Checking the local backend..."
                          : "Start the backend to analyze scenarios."}
                    </div>
                  </div>
                )}
              </section>
            </div>
          </>
        )}

        {activePage === "agents" && (
          <AgentsPage
            agents={agents}
            backendStatus={backendStatus}
            result={result}
            onOpenWorkspace={() => setActivePage("workspace")}
          />
        )}

        {activePage === "history" && (
          <section className="history-section history-page" aria-labelledby="history-heading">
            <div className="history-header">
              <div>
                <span className="step-label">MEMORY &amp; HISTORY</span>
                <h2 id="history-heading">Previous analyses</h2>
                <p className="history-page-lead">
                  Reopen a saved run to review its recommendation and every agent output.
                </p>
              </div>
              <form
                className="history-search"
                onSubmit={(event) => {
                  event.preventDefault();
                  loadHistory(historyQuery);
                }}
              >
                <input
                  type="search"
                  value={historyQuery}
                  onChange={(event) => setHistoryQuery(event.target.value)}
                  placeholder="Search scenarios or recommendations"
                  aria-label="Search previous analyses"
                />
                <button type="submit" disabled={historyStatus === "loading"}>
                  Search
                </button>
                <button
                  type="button"
                  className="history-refresh"
                  onClick={() => loadHistory(historyQuery)}
                  disabled={historyStatus === "loading"}
                >
                  Refresh
                </button>
              </form>
            </div>

            {history.length > 0 && (() => {
              const durations = history.filter((run) => Number(run.duration_ms) > 0);
              const avgMs = durations.length
                ? Math.round(durations.reduce((sum, run) => sum + Number(run.duration_ms), 0) / durations.length)
                : 0;
              const memoryRuns = history.filter((run) => (run.memory_used || []).length > 0).length;
              const recent = [...history].slice(0, 8).reverse();
              const chartItems = recent.map((run, index) => ({
                label: `R${index + 1}`,
                value: Number(run.duration_ms || 0) / 1000,
                displayValue: run.duration_ms ? `${(run.duration_ms / 1000).toFixed(0)}s` : "—",
                color: "#4f9376",
              }));
              return (
                <div className="history-insights">
                  <div className="history-stats">
                    <article className="history-stat">
                      <span className="history-stat-label">Saved runs</span>
                      <strong className="history-stat-value">{history.length}</strong>
                      <span className="history-stat-note">Visible in this list</span>
                    </article>
                    <article className="history-stat">
                      <span className="history-stat-label">Average time</span>
                      <strong className="history-stat-value">{avgMs ? `${(avgMs / 1000).toFixed(1)}s` : "—"}</strong>
                      <span className="history-stat-note">Per analysis run</span>
                    </article>
                    <article className="history-stat">
                      <span className="history-stat-label">Memory used</span>
                      <strong className="history-stat-value">{memoryRuns}</strong>
                      <span className="history-stat-note">Runs that referenced past decisions</span>
                    </article>
                  </div>
                  <div className="history-chart-card">
                    <div className="agent-latest-head">
                      <div>
                        <span className="step-label">RUN DURATION</span>
                        <h3>Recent analysis time</h3>
                      </div>
                      <span className="agent-latest-meta">Seconds per run</span>
                    </div>
                    <MiniBarChart items={chartItems} ariaLabel="Recent run durations in seconds" />
                  </div>
                </div>
              );
            })()}

            {historyStatus === "loading" ? (
              <p className="history-message">Loading previous analyses…</p>
            ) : historyStatus === "error" ? (
              <p className="history-message history-message--error">{historyError}</p>
            ) : history.length === 0 ? (
              <p className="history-message">
                No analyses yet. Run a scenario to create the first one.
              </p>
            ) : (
              <div className="history-list">
                {history.map((run) => (
                  <button
                    type="button"
                    key={run.run_id}
                    className={`history-item${
                      selectedRunId === run.run_id ? " history-item--active" : ""
                    }`}
                    onClick={() => openHistoryRun(run.run_id)}
                  >
                    <span className="history-item-top">
                      <span className="history-run-id">{run.run_id}</span>
                      <time dateTime={run.created_at}>
                        {formatTimestamp(run.created_at)}
                      </time>
                    </span>
                    <span className="history-scenario">
                      {shorten(run.scenario, 160)}
                    </span>
                    <span className="history-recommendation">
                      {shorten(run.recommendation, 140)}
                    </span>
                    <span className="history-meta">
                      <span>{run.agent_count} agents</span>
                      <span>{run.model}</span>
                      {run.duration_ms ? (
                        <span>{(run.duration_ms / 1000).toFixed(1)}s</span>
                      ) : null}
                      {run.memory_used?.length ? (
                        <span>
                          {run.memory_used.length} memory link
                          {run.memory_used.length === 1 ? "" : "s"}
                        </span>
                      ) : null}
                      {run.feedback?.helpful === true ? <span className="history-feedback good">Helpful</span> : null}
                      {run.feedback?.helpful === false ? <span className="history-feedback bad">Not helpful</span> : null}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </section>
        )}

        {activePage === "quality" && (
          <QualityDashboard
            data={quality}
            status={qualityStatus}
            error={qualityError}
            onRefresh={() => loadQuality()}
            onOpenHistory={() => setActivePage("history")}
          />
        )}

        <footer className="footer">
          <span>AI Agent Coordination &amp; Decision Engine</span>
          <span>Decision support only. Verify critical assumptions.</span>
        </footer>
      </main>
    </div>
  );
}

function AgentsPage({ agents, backendStatus, result, onOpenWorkspace }) {
  const [selected, setSelected] = useState("planning");
  const fallbackAgents = [
    { id: "planning", name: "Planning Agent", focus: "Clarifies the objective, constraints, and work plan" },
    { id: "research", name: "Research Agent", focus: "Organizes evidence, unknowns, and information to verify" },
    { id: "analysis", name: "Analysis Agent", focus: "Compares options, trade-offs, and material risks" },
    { id: "decision", name: "Decision Agent", focus: "Selects a recommendation and defines decision conditions" },
    { id: "response", name: "Response Generation Agent", focus: "Turns the decision and supporting work into a clear brief" },
  ];
  const list = agents.length === 5 ? agents : fallbackAgents;
  const active = list.find((agent) => agent.id === selected) || list[0];
  const detail = AGENT_DETAILS[active.id] || {};
  const latestAgentOutput =
    result?.agents?.find((agent) => agent.id === active.id) || null;
  const isManualRecommendation = result?.review_action === "manual";
  const chartItems = (result?.agents || []).map((agent, index) => {
    const meta = AGENT_DETAILS[agent.id] || {};
    return {
      label: meta.label || `A${index + 1}`,
      value: wordCount(agent.analysis),
      displayValue: `${wordCount(agent.analysis)}w`,
      color:
        agent.id === active.id
          ? "#2f7a5d"
          : agent.id === "decision"
            ? "#c79a52"
            : "#7eac95",
      muted: agent.id !== active.id,
    };
  });

  return (
    <div className="agents-page">
      <section className="intro intro-with-actions">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-line" />
            AGENT INSIGHTS
          </div>
          <h1>
            Meet the
            <br />
            <span>review team.</span>
          </h1>
          <p>
            Five specialized agents work in a fixed workflow. Review each role,
            then inspect what it produced in the latest scenario.
          </p>
        </div>
        <div className="intro-side-card">
          <span className="step-label">LATEST RUN</span>
          <strong>{isManualRecommendation ? "Manual recommendation" : result?.run_id ? "Run loaded" : "No run yet"}</strong>
          <p>
            {isManualRecommendation
              ? "This run was published as a manual recommendation by an administrator. AI agent outputs are not shown."
              : result?.run_id
                ? "Select an agent to see its latest output and compare contribution by word count."
                : "Run a scenario in Workspace to see per-agent outputs and charts here."}
          </p>
          {result?.run_id ? (
            <button type="button" className="ghost-link-btn" onClick={onOpenWorkspace}>
              Open in Workspace <span aria-hidden="true">&rarr;</span>
            </button>
          ) : null}
        </div>
      </section>

      <div className="agents-layout">
        <div className="agents-list" aria-label="Agents">
          {list.map((agent, index) => {
            const meta = AGENT_DETAILS[agent.id] || {};
            const output = result?.agents?.find((item) => item.id === agent.id);
            return (
              <button
                key={agent.id}
                type="button"
                className={`agent-list-item${active.id === agent.id ? " is-active" : ""}`}
                onClick={() => setSelected(agent.id)}
                aria-pressed={active.id === agent.id}
              >
                <span className="agent-list-step">{meta.step || `0${index + 1}`}</span>
                <span className="agent-list-body">
                  <span className="agent-list-name">{agent.name}</span>
                  <span className="agent-list-focus">{agent.focus}</span>
                  {output ? (
                    <span className="agent-list-meta">{wordCount(output.analysis)} words in latest run</span>
                  ) : null}
                </span>
              </button>
            );
          })}
          {backendStatus === "offline" && agents.length !== 5 && (
            <p className="agents-offline-note">
              Showing default agent roles. Connect the backend to load live configuration.
            </p>
          )}
        </div>

        <article className="agent-detail-card">
          <div className="agent-detail-head">
            <div>
              <span className="step-label">AGENT {detail.step || ""}</span>
              <h2>{active.name}</h2>
              <p className="agent-detail-focus">{active.focus}</p>
            </div>
            <span className="agent-detail-badge">
              Stage {detail.step || ""} · Sequential
            </span>
          </div>

          <p className="agent-detail-note">{detail.note}</p>

          <div className="agent-detail-grid">
            <div className="agent-detail-block">
              <h3>Receives</h3>
              <ul>
                {(detail.receives || []).map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
            <div className="agent-detail-block">
              <h3>Produces</h3>
              <ul className="agent-detail-tags">
                {(detail.produces || []).map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          </div>

          <div className="agent-flow">
            <span className="step-label">WORKFLOW POSITION</span>
            <div className="agent-flow-track" aria-label="Workflow position">
              {list.map((agent, index) => {
                const meta = AGENT_DETAILS[agent.id] || {};
                const state =
                  agent.id === active.id
                    ? "current"
                    : index < list.findIndex((a) => a.id === active.id)
                      ? "done"
                      : "next";
                return (
                  <div key={agent.id} className={`agent-flow-node is-${state}`}>
                    <span className="agent-flow-dot" aria-hidden="true" />
                    <span className="agent-flow-label">{meta.label || agent.name}</span>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="agent-latest">
            <div className="agent-latest-head">
              <div>
                <span className="step-label">LATEST OUTPUT</span>
                <h3>{active.name} result</h3>
              </div>
              {latestAgentOutput ? (
                <span className="agent-latest-meta">{wordCount(latestAgentOutput.analysis)} words</span>
              ) : null}
            </div>
            {latestAgentOutput ? (
              <p className="agent-latest-text">{cleanText(latestAgentOutput.analysis)}</p>
            ) : isManualRecommendation ? (
              <p className="agent-latest-empty">
                Manual recommendation: this result was published by an administrator, so AI agent outputs are not shown.
              </p>
            ) : (
              <p className="agent-latest-empty">
                No run output yet. Submit a scenario in Workspace to see this agent's real output here.
              </p>
            )}
          </div>

          <div className="agent-chart-block">
            <div className="agent-latest-head">
              <div>
                <span className="step-label">OUTPUT COMPARISON</span>
                <h3>Agent contribution (latest run)</h3>
              </div>
              <span className="agent-latest-meta">Words per agent</span>
            </div>
            {chartItems.length > 0 ? (
              <MiniBarChart items={chartItems} ariaLabel="Word count by agent for the latest run" />
            ) : isManualRecommendation ? (
              <p className="agent-latest-empty">Manual recommendation - no AI agent output chart.</p>
            ) : (
              <p className="agent-latest-empty">Run a scenario to generate chart data.</p>
            )}
          </div>
        </article>
      </div>
    </div>
  );
}

export default App;
