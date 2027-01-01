import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { Upload } from "lucide-react";
import "./App.css";
import "./WorkspaceUI.css";
import "./styles/app-shell.css";
import AdminDashboard from "./AdminDashboard";
import AuthPanel from "./AuthPanel";
import EvidencePanel from "./EvidencePanel";
import LandingPage from "./LandingPage";
import QualityDashboard from "./QualityDashboard";
import AppSidebar from "./components/layout/AppSidebar";
import AppTopbar from "./components/layout/AppTopbar";
import DashboardPage from "./components/pages/DashboardPage";
import WorkflowTrackingPage from "./components/pages/WorkflowTrackingPage";
import PrecisionResultsPage from "./components/pages/PrecisionResultsPage";
import {
  AgentPipeline,
  BriefSkeleton,
  DecisionEngineCore,
  Icon,
  getDecisionSummary,
  getRiskSummary,
} from "./WorkspaceVisuals";
import DecisionVisual from "./DecisionVisual";
import { API_BASE_URL, apiRequest, UNAUTHORIZED_EVENT } from "./api";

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
  return window.sessionStorage.getItem("accessToken") || "";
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

function MiniBarChart({ items, ariaLabel, color = "#5965D8" }) {
  const max = Math.max(...items.map((item) => item.value), 1);
  const width = 560;
  const height = 220;
  const padX = 28;
  const padY = 22;
  const innerW = width - padX * 2;
  const innerH = height - padY * 2;
  const gap = 14;
  const barW = (innerW - gap * (items.length - 1)) / Math.max(items.length, 1);
  const gridLevels = [0.25, 0.5, 0.75, 1];

  return (
    <div className="mini-chart">
      <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={ariaLabel}>
        {gridLevels.map((level) => {
          const gy = height - padY - level * (innerH - 18);
          return (
            <line
              key={level}
              x1={padX}
              y1={gy}
              x2={width - padX}
              y2={gy}
              className="chart-gridline"
            />
          );
        })}
        <line x1={padX} y1={height - padY} x2={width - padX} y2={height - padY} className="chart-axis" />
        {items.map((item, index) => {
          const barH = Math.max((item.value / max) * (innerH - 18), item.value > 0 ? 4 : 0);
          const x = padX + index * (barW + gap);
          const y = height - padY - barH;
          return (
            <g key={item.label} className={item.muted ? "chart-bar is-muted" : "chart-bar"}>
              <rect
                x={x}
                y={y}
                width={barW}
                height={barH}
                rx="6"
                fill={item.color || color}
                opacity={item.muted ? 0.36 : 0.94}
              />
              <text x={x + barW / 2} y={Math.max(y - 7, 13)} textAnchor="middle" className="chart-value">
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

function App() {
  const [token, setToken] = useState("");
  const [currentUser, setCurrentUser] = useState(null);
  const [authChecking, setAuthChecking] = useState(() =>
    Boolean(readStoredToken()),
  );
  const [authMessage, setAuthMessage] = useState("");
  const [showAuth, setShowAuth] = useState(false);
  const [theme, setTheme] = useState(() => {
    const stored = localStorage.getItem("aide-theme");
    if (stored === "light" || stored === "dark") return stored;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  });
  const toggleTheme = () => setTheme((t) => (t === "dark" ? "light" : "dark"));

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("aide-theme", theme);
  }, [theme]);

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

  useEffect(() => {
    if (!token) return undefined;

    function signOutWhenTabCloses() {
      clearStoredToken();
      try {
        fetch(`${API_BASE_URL}/api/auth/logout`, {
          method: "POST",
          headers: { Authorization: `Bearer ${token}` },
          keepalive: true,
        }).catch(() => undefined);
      } catch {
        // Closing the tab does not require a best-effort logout to block.
      }
    }

    window.addEventListener("pagehide", signOutWhenTabCloses);
    return () => window.removeEventListener("pagehide", signOutWhenTabCloses);
  }, [token]);

  useEffect(() => {
    function handleRestoredPage(event) {
      if (event.persisted) {
        clearStoredToken();
        window.location.reload();
      }
    }
    window.addEventListener("pageshow", handleRestoredPage);
    return () => window.removeEventListener("pageshow", handleRestoredPage);
  }, []);

  function handleAuthenticated(session, _remember = false) {
    clearStoredToken();
    window.sessionStorage.setItem("accessToken", session.access_token);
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
      return (
        <LandingPage
          onSignIn={() => setShowAuth(true)}
          theme={theme}
          onToggleTheme={toggleTheme}
        />
      );
    }
    return (
      <AuthPanel
        onAuthenticated={handleAuthenticated}
        initialMessage={authMessage}
        onBack={() => setShowAuth(false)}
        theme={theme}
        onToggleTheme={toggleTheme}
      />
    );
  }
  if (currentUser.role === "admin") {
    return (
      <AdminDashboard
        token={token}
        currentUser={currentUser}
        onLogout={handleLogout}
        theme={theme}
        onToggleTheme={toggleTheme}
      />
    );
  }
  return (
    <UserWorkspace
      token={token}
      currentUser={currentUser}
      onLogout={handleLogout}
      theme={theme}
      onToggleTheme={toggleTheme}
    />
  );
}

function UserWorkspace({ token, currentUser, onLogout, theme, onToggleTheme }) {
  const [activePage, setActivePage] = useState("dashboard");
  const [scenario, setScenario] = useState("");
  const [agents, setAgents] = useState([]);
  const [result, setResult] = useState(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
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
  const [quality, setQuality] = useState(null);
  const [qualityStatus, setQualityStatus] = useState("loading");
  const [qualityError, setQualityError] = useState("");
  const analysisInFlight = useRef(false);
  const requestIdRef = useRef(null);
  const pendingScenarioId =
    result?.status === "pending_review" || result?.status === "running"
      ? result.id
      : null;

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
      setError("");
      setEnhancementNote("");
      setActivePage("workspace");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (loadError) {
      setHistoryError(errorMessage(loadError));
    }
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
    let previousStatus = null;

    async function refreshPendingResult() {
      if (!isCurrent || refreshInFlight) return;
      refreshInFlight = true;
      try {
        const latest = await apiRequest(
          `/api/scenarios/${pendingScenarioId}`,
          token,
        );
        if (isCurrent) {
          if (
            latest.status === "approved" ||
            (previousStatus === "running" && latest.status !== "running")
          ) {
            void loadHistory(historyQuery);
          }
          previousStatus = latest.status;
          setResult((current) =>
            current?.id === pendingScenarioId ? latest : current,
          );
          setError("");
          setPollError("");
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
      await loadHistory(historyQuery);
    } catch (analysisError) {
      setError(errorMessage(analysisError));
    } finally {
      requestIdRef.current = null;
      analysisInFlight.current = false;
      setIsAnalyzing(false);
    }
  }

  function handleGlobalSearch() {
    setActivePage("history");
    loadHistory(historyQuery);
  }
  const reduceMotion = useReducedMotion();
  const briefMotion = reduceMotion
    ? { initial: false, animate: { opacity: 1 }, exit: { opacity: 1 }, transition: { duration: 0 } }
    : {
        initial: { opacity: 0, y: 10 },
        animate: { opacity: 1, y: 0 },
        exit: { opacity: 0, y: -6 },
        transition: { duration: 0.24, ease: [0.22, 1, 0.36, 1] },
      };
  const riskSummary = getRiskSummary(result);
  const decisionSummary = getDecisionSummary(result);

  return (
    <div className="sa-shell app ws-shell" data-theme={theme}>
      <AppSidebar
        activePage={activePage}
        onNavigate={setActivePage}
        collapsed={sidebarCollapsed}
        onToggle={() => setSidebarCollapsed((v) => !v)}
        mobileOpen={mobileNavOpen}
        onCloseMobile={() => setMobileNavOpen(false)}
        historyCount={history.length}
      />
      <div className="sa-main-wrap">
        <AppTopbar
          activePage={activePage}
          backendStatus={backendStatus}
          theme={theme}
          onToggleTheme={onToggleTheme}
          currentUser={currentUser}
          onLogout={onLogout}
          onOpenMobileNav={() => setMobileNavOpen(true)}
          onSearch={handleGlobalSearch}
          searchValue={historyQuery}
          onSearchChange={setHistoryQuery}
        />
        <main className="sa-main workspace">
        {activePage === "dashboard" && (
          <DashboardPage
            currentUser={currentUser}
            history={history}
            quality={quality}
            qualityStatus={qualityStatus}
            agents={agents}
            backendStatus={backendStatus}
            onNavigate={(page) => {
              setActivePage(page);
              if (page === "workspace") {
                window.setTimeout(() => document.querySelector(".scenario-input")?.focus(), 50);
              }
            }}
            onOpenRun={(run) => openHistoryRun(run.run_id || run.id || run._id)}
            onStartTask={() => {
              setActivePage("workspace");
              window.setTimeout(() => document.querySelector(".scenario-input")?.focus(), 50);
            }}
          />
        )}

        {activePage === "workflow" && (
          <WorkflowTrackingPage
            result={result}
            isAnalyzing={isAnalyzing}
            onNavigate={setActivePage}
          />
        )}

        {activePage === "results" && (
          <PrecisionResultsPage
            result={result}
            onNavigate={setActivePage}
          />
        )}

        {activePage === "workspace" && (
          <>
            <section className="intro intro-with-actions workspace-hero">
              <div className="ws-hero-copy">
                <div className="eyebrow">
                  <span className="eyebrow-line" />
                  DECISION INTELLIGENCE WORKSPACE
                </div>
                <h1>
                  Better decisions,
                  <br />
                  <span>from every angle.</span>
                </h1>
                <p>
                  Describe a business or organizational scenario and five
                  specialized AI agents coordinate to produce a structured
                  decision brief — grounded in evidence, trade-offs, and human
                  governance.
                </p>
              </div>
              <div className="intro-side-card ws-info-card">
                <div className="ws-info-head">
                  <div>
                    <span className="ws-mono-label">WORKFLOW ASSURANCE</span>
                    <strong>Coordinated by design</strong>
                  </div>
                  <DecisionEngineCore size={68} />
                </div>
                <ul className="ws-assurance-list">
                  <li>
                    <Icon name="network" size={14} />
                    <span>Five specialized agents</span>
                  </li>
                  <li>
                    <Icon name="layers" size={14} />
                    <span>Coordinated workflow</span>
                  </li>
                  <li>
                    <Icon name="lock" size={14} />
                    <span>Human governance</span>
                  </li>
                </ul>
                <button
                  type="button"
                  className="ghost-link-btn ws-info-link"
                  onClick={() => setActivePage("agents")}
                >
                  View agent roles <Icon name="arrow" size={14} />
                </button>
              </div>
            </section>

            <div className="workspace-grid">
              <section className="panel scenario-panel">
                <div className="panel-heading">
                  <div className="panel-heading-main">
                    <div>
                      <span className="step-label">01 / SCENARIO STUDIO</span>
                      <h2>What are you deciding?</h2>
                    </div>
                  </div>
                </div>
                <p className="panel-description">
                  Describe the situation, objectives, constraints, timeline and
                  stakeholders.
                </p>

                <form onSubmit={handleSubmit}>
                  <div className="ws-editor">
                    <div className="ws-editor-bar">
                      <label className="field-label" htmlFor="scenario">
                        Scenario details
                      </label>
                      <span className="ws-editor-format">PLAIN TEXT · EDIT FREELY</span>
                    </div>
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
                    <div
                      className="sa-dropzone"
                      onDragOver={(e) => {
                        e.preventDefault();
                        e.currentTarget.classList.add("is-dragover");
                      }}
                      onDragLeave={(e) => {
                        e.currentTarget.classList.remove("is-dragover");
                      }}
                      onDrop={(e) => {
                        e.preventDefault();
                        e.currentTarget.classList.remove("is-dragover");
                        const file = e.dataTransfer?.files?.[0];
                        if (!file) return;
                        const reader = new FileReader();
                        reader.onload = () => {
                          const text = String(reader.result || "").slice(0, 4000);
                          setScenario(text);
                          setResult(null);
                          setSelectedRunId(null);
                          setError("");
                          setEnhancementNote(`Loaded from ${file.name}`);
                        };
                        reader.readAsText(file);
                      }}
                    >
                      <label className="sa-dropzone-label">
                        <input
                          type="file"
                          accept=".txt,.md,.csv,.json,.log"
                          className="sa-dropzone-input"
                          disabled={isAnalyzing || isEnhancing}
                          onChange={(e) => {
                            const file = e.target.files?.[0];
                            if (!file) return;
                            const reader = new FileReader();
                            reader.onload = () => {
                              const text = String(reader.result || "").slice(0, 4000);
                              setScenario(text);
                              setResult(null);
                              setSelectedRunId(null);
                              setError("");
                              setEnhancementNote(`Loaded from ${file.name}`);
                            };
                            reader.readAsText(file);
                            e.target.value = "";
                          }}
                        />
                        <span className="sa-dropzone-icon" aria-hidden="true">
                          <Upload size={15} />
                        </span>
                        <span className="sa-dropzone-text">
                          <strong>Add file</strong> or drag &amp; drop (.txt, .md, .csv, .json)
                        </span>
                      </label>
                    </div>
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
                          <>
                            <Icon name="sparkle" size={14} />
                            <span>Enhance with AI</span>
                          </>
                        )}
                      </button>
                      {enhancementNote ? (
                        <span className="enhance-note">{enhancementNote}</span>
                      ) : null}
                    </div>
                    <div className="input-meta">
                      <span className={scenario.trim().length > 0 && scenario.trim().length < 3 ? "ws-validation-hint" : undefined}>
                        {scenario.trim().length > 0 && scenario.trim().length < 3
                          ? "Enter at least 3 characters to analyze this scenario."
                          : "Be specific. The agents will flag missing information."}
                      </span>
                      <span
                        className={`char-counter${scenario.length > 3600 ? " is-near-limit" : ""}`}
                        aria-label={`${scenario.length} of 4000 characters`}
                      >
                        {scenario.length} / 4000
                      </span>
                    </div>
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
                        <span>Get recommendation</span>
                        <span className="submit-arrow" aria-hidden="true">&rarr;</span>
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
                  <div className="panel-heading-main">
                    <div>
                      <span className="step-label">02 / DECISION INTELLIGENCE</span>
                      <h2>Decision brief</h2>
                    </div>
                  </div>
                  {result && (
                    <span className="model-badge">
                      Ollama / {result.model}
                    </span>
                  )}
                </div>

                <AnimatePresence mode="wait">
                {isAnalyzing ? (
                  <motion.div key="analyzing" {...briefMotion}>
                  <div className="ws-analyzing-state">
                    <div className="ws-analyzing-head">
                      <span className="large-spinner" aria-hidden="true" />
                      <div>
                        <span className="ws-mono-label">WORKFLOW IN PROGRESS</span>
                        <h3>Analyzing your scenario from every angle.</h3>
                        <p>
                          Five agents are coordinating in sequence using the
                          local Ollama model. This can take a few minutes on a
                          local CPU — please keep this page open.
                        </p>
                      </div>
                    </div>
                    <AgentPipeline isAnalyzing variant="showcase" />
                    <BriefSkeleton />
                    <p className="analysis-elapsed">
                      Elapsed: {Math.floor(analyzingSeconds / 60)}m {analyzingSeconds % 60}s
                    </p>
                  </div>
                  </motion.div>
                ) : error ? (
                  <motion.div key="error" {...briefMotion}>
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
                  </motion.div>
                ) : result?.status === "running" ? (
                  <motion.div key="still-running" {...briefMotion}>
                  <div className="ws-analyzing-state" role="status">
                    <div className="ws-analyzing-head">
                      <span className="large-spinner" aria-hidden="true" />
                      <div>
                        <span className="ws-mono-label">WORKFLOW CONTINUING</span>
                        <h3>Local Ollama is still finishing the five-agent run.</h3>
                        <p>
                          The run is continuing safely on the backend and will
                          be saved automatically. This page checks for the
                          result every 5 seconds — please keep it open.
                        </p>
                      </div>
                    </div>
                    <AgentPipeline isAnalyzing variant="showcase" />
                    <BriefSkeleton />
                    {pollError ? (
                      <p className="pending-note" role="alert">{pollError}</p>
                    ) : null}
                  </div>
                  </motion.div>
                ) : result?.status && result.status !== "approved" ? (
                  <motion.div key="pending" {...briefMotion}>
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
                  </motion.div>
                ) : result ? (
                  <motion.div key="result" {...briefMotion}>
                    <div className="analysis-result" style={{ textAlign: "left" }}>
                      {result.review_action !== "manual" && result.agent_statuses?.length > 0 ? (
                        <AgentPipeline statuses={result.agent_statuses} variant="compact" />
                      ) : null}

                      <div className="ws-report-head">
                        <span className="ws-mono-label">ANALYSIS COMPLETE</span>
                        <h3>Decision brief ready</h3>
                      </div>

                      <DecisionVisual result={result} />

                      <div className="ws-brief-overview">
                        <div className="ws-brief-metrics">
                          {result.confidence && result.review_action !== "manual" ? (
                            <div className="ws-metric">
                              <span className="ws-metric-label">Confidence</span>
                              <strong className={`ws-metric-value is-${String(result.confidence).toLowerCase()}`}>
                                {String(result.confidence).replaceAll("_", " ")}
                              </strong>
                            </div>
                          ) : null}
                          {riskSummary?.level && result.review_action !== "manual" ? (
                            <div className="ws-metric">
                              <span className="ws-metric-label">Risk level</span>
                              <strong className={`ws-metric-value is-${riskSummary.level}`}>
                                {riskSummary.level}
                              </strong>
                            </div>
                          ) : null}
                          <div className="ws-metric">
                            <span className="ws-metric-label">Human review</span>
                            <strong className={`ws-metric-value ${result.requires_approval || result.approval_reason ? "is-moderate" : "is-low-risk"}`}>
                              {result.review_action === "manual"
                                ? "Approved"
                                : result.requires_approval || result.approval_reason
                                  ? "Required"
                                  : "Not required"}
                            </strong>
                          </div>
                        </div>

                        {decisionSummary ? (
                          <div className="ws-decision-summary">
                            <span className="ws-mono-label">SUMMARY</span>
                            <p>{decisionSummary}</p>
                          </div>
                        ) : null}
                      </div>

                      <div style={{ display: "flex", gap: "12px", flexWrap: "wrap", marginTop: "16px" }}>
                        <button
                          type="button"
                          className="primary-btn"
                          onClick={() => setActivePage("results")}
                        >
                          View Precision Results
                        </button>
                        <button
                          type="button"
                          className="sa-btn sa-btn-secondary"
                          onClick={() => setActivePage("workflow")}
                        >
                          Track Workflow
                        </button>
                      </div>
                    </div>
                  </motion.div>
                ) : (
                  <motion.div key="empty" {...briefMotion}>
                  <div className="empty-state ws-empty-state">
                    <div className="ws-empty-intro">
                      <span className="ws-mono-label">READY WHEN YOU ARE</span>
                      <h3>Your decision brief starts here.</h3>
                      <p>
                        Submit a scenario to initiate the coordinated workflow.
                        Planning, Research, Analysis, Decision, and Response
                        build on one another to produce a structured brief.
                      </p>
                    </div>
                    <AgentPipeline variant="showcase" />
                    <div className="sa-quick-grid" aria-label="Quick-start scenarios">
                      {[
                        {
                          title: "Vendor & Procurement",
                          prompt: "Evaluate whether to switch our primary cloud vendor based on a 22% cost reduction vs. 6-week migration risk.",
                        },
                        {
                          title: "Launch Readiness",
                          prompt: "Assess if our v2.4 release is ready for general availability given 2 open P2 bugs and 94% test coverage.",
                        },
                        {
                          title: "Resource Allocation",
                          prompt: "Recommend how to allocate 4 engineers between technical debt reduction and Q3 enterprise feature delivery.",
                        },
                        {
                          title: "Risk Mitigation",
                          prompt: "Analyze supply-chain contingency options if our primary hardware supplier lead time increases from 14 to 30 days.",
                        },
                      ].map((item) => (
                        <button
                          key={item.title}
                          type="button"
                          className="sa-quick-card"
                          onClick={() => setScenario(item.prompt)}
                        >
                          <span className="sa-quick-title">{item.title}</span>
                          <span className="sa-quick-desc">{item.prompt}</span>
                        </button>
                      ))}
                    </div>
                    <div className="empty-meta">
                      <span className="empty-meta-dot" />
                      {backendStatus === "online"
                        ? backendMessage
                        : backendStatus === "checking"
                          ? "Checking the local backend..."
                          : "Start the backend to analyze scenarios."}
                    </div>
                  </div>
                  </motion.div>
                )}
                </AnimatePresence>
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
          <motion.section key="history-page" {...briefMotion} className="history-section history-page" aria-labelledby="history-heading">
            <div className="intro intro-with-actions history-hero">
              <div>
                <div className="eyebrow">
                  <span className="eyebrow-line" />
                  MEMORY &amp; HISTORY
                </div>
                <h1 id="history-heading">
                  Decision
                  <br />
                  <span>archive.</span>
                </h1>
                <p className="history-page-lead">
                  Reopen any saved analysis to inspect its executive recommendation,
                  supporting evidence, and all five agent outputs.
                </p>
              </div>
              <form
                className="history-search"
                onSubmit={(event) => {
                  event.preventDefault();
                  loadHistory(historyQuery);
                }}
              >
                <span className="history-search-label">SEARCH ARCHIVE</span>
                <div className="history-search-row">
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
                </div>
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
                color: index === recent.length - 1 ? "#7C88F0" : "#5965D8",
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
          </motion.section>
        )}

        {activePage === "quality" && (
          <motion.div key="quality-page" {...briefMotion}>
            <QualityDashboard
              data={quality}
              status={qualityStatus}
              error={qualityError}
              onRefresh={() => loadQuality()}
              onOpenHistory={() => setActivePage("history")}
            />
          </motion.div>
        )}

        <footer className="sa-footer">
          <span>CogniDecision — AI Decision Engine</span>
          <span>Decision support only. Verify critical assumptions before acting.</span>
        </footer>
      </main>
      </div>
    </div>
  );
}

function AgentsPage({ agents, backendStatus, result, onOpenWorkspace }) {
  const [selected, setSelected] = useState("planning");
  const reduceMotion = useReducedMotion();
  const pageMotion = reduceMotion
    ? { initial: false, animate: { opacity: 1 }, transition: { duration: 0 } }
    : {
        initial: { opacity: 0, y: 10 },
        animate: { opacity: 1, y: 0 },
        transition: { duration: 0.24, ease: [0.22, 1, 0.36, 1] },
      };
  const agentIcons = {
    planning: "compass",
    research: "search",
    analysis: "bars",
    decision: "scale",
    response: "send",
  };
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
  const maxWords = Math.max(
    ...(result?.agents || []).map((agent) => wordCount(agent.analysis)),
    1,
  );
  const totalWords = (result?.agents || []).reduce(
    (sum, agent) => sum + wordCount(agent.analysis),
    0,
  );

  return (
    <motion.div className="agents-page" {...pageMotion}>
      <section className="intro intro-with-actions agents-hero">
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
                ? `${totalWords} total words across 5 agents. Select any role to inspect its output and contribution.`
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
            const words = output ? wordCount(output.analysis) : 0;
            const sharePct = output ? Math.max((words / maxWords) * 100, 6) : 0;
            return (
              <button
                key={agent.id}
                type="button"
                className={`agent-list-item${active.id === agent.id ? " is-active" : ""}${agent.id === "decision" ? " is-decision" : ""}`}
                onClick={() => setSelected(agent.id)}
                aria-pressed={active.id === agent.id}
              >
                <span className="agent-list-step">
                  <Icon name={agentIcons[agent.id] || "network"} size={15} />
                  <small>{meta.step || `0${index + 1}`}</small>
                </span>
                <span className="agent-list-body">
                  <span className="agent-list-name">{agent.name}</span>
                  <span className="agent-list-focus">{agent.focus}</span>
                  {output ? (
                    <span className="agent-list-meter">
                      <span className="agent-list-meta">{words} words in latest run</span>
                      <span className="agent-list-bar" aria-hidden="true">
                        <span style={{ width: `${sharePct}%` }} />
                      </span>
                    </span>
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
                const activeIdx = list.findIndex((a) => a.id === active.id);
                const state =
                  agent.id === active.id
                    ? "current"
                    : index < activeIdx
                      ? "done"
                      : "next";
                return (
                  <button
                    key={agent.id}
                    type="button"
                    className={`agent-flow-node is-${state}`}
                    onClick={() => setSelected(agent.id)}
                    aria-current={state === "current" ? "step" : undefined}
                  >
                    <span className="agent-flow-dot" aria-hidden="true">
                      {meta.step || `0${index + 1}`}
                    </span>
                    <span className="agent-flow-label">{meta.label || agent.name}</span>
                  </button>
                );
              })}
            </div>
          </div>

        </article>
      </div>

      <section className="sa-panel" style={{ marginTop: "20px", textAlign: "left" }}>
        <div className="sa-panel-head">
          <div>
            <p className="sa-panel-eyebrow">LATEST OUTPUT</p>
            <h3 className="sa-panel-title">{active.name} result</h3>
          </div>
          {latestAgentOutput ? (
            <span className="sa-pill sa-pill--neutral">{wordCount(latestAgentOutput.analysis)} words</span>
          ) : null}
        </div>
        {latestAgentOutput ? (
          <p className="agent-latest-text" style={{ margin: 0, textAlign: "left", lineHeight: 1.65 }}>
            {cleanText(latestAgentOutput.analysis)}
          </p>
        ) : isManualRecommendation ? (
          <p className="agent-latest-empty">
            Manual recommendation: this result was published by an administrator, so AI agent outputs are not shown.
          </p>
        ) : (
          <p className="agent-latest-empty">
            No run output yet. Submit a scenario in Workspace to see this agent&apos;s real output here.
          </p>
        )}
      </section>
    </motion.div>
  );
}

export default App;

