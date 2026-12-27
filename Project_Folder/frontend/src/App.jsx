import { useEffect, useRef, useState, lazy, Suspense } from "react";
import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import "./App.css";
import "./WorkspaceUI.css";
import "./StageOne.css";
import Dashboard from "./Dashboard";
import { normalizeAgentStatus } from "./WorkspaceVisuals";
import AuthPanel from "./AuthPanel";
import BriefExport from "./BriefExport";
import EvidencePanel from "./EvidencePanel";
import ExecutionMonitor, { ExecutionHistory } from "./ExecutionMonitor";
import ReportDetails from "./ReportDetails";
import "./Polish.css";
import "./DecisionView.css";
import { isPublished, recordedConfidence, statusMeta, wasReviewed, withheldNotice } from "./decisionData";
import LoadError from "./LoadError";
import "./Stage12.css";
import TemplateFields from "./ScenarioTemplates";
import { SCENARIO_TEMPLATES } from "./templateCatalog";
import {
  AgentPipeline,
  BriefSkeleton,
  DecisionEngineCore,
  Icon,
  NAV_ICONS,
  TEMPLATE_ICONS,
  cleanInlineText,
  getDecisionSummary,
  getExecutiveSections,
  getRiskSummary,
} from "./WorkspaceVisuals";
import { apiRequest, followProgress, UNAUTHORIZED_EVENT } from "./api";

// Loaded on demand to keep the first download small.
const AdminDashboard = lazy(() => import("./AdminDashboard"));
const LandingPage = lazy(() => import("./LandingPage"));
const DecisionsPage = lazy(() => import("./DecisionsPage"));
const ToolExecutions = lazy(() => import("./ToolExecutions"));
const QualityDashboard = lazy(() => import("./QualityDashboard"));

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

// Metric colours describe risk, so high confidence takes the low-risk colour.
const CONFIDENCE_TONE = { high: "is-low-risk", medium: "is-medium", low: "is-high" };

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
  const [sessionError, setSessionError] = useState("");
  const [sessionAttempt, setSessionAttempt] = useState(0);

  useEffect(() => {
    const savedToken = readStoredToken();
    if (!savedToken) return undefined;
    let isCurrent = true;

    apiRequest("/api/auth/me", savedToken)
      .then((user) => {
        if (isCurrent) {
          setToken(savedToken);
          setCurrentUser(user);
          setSessionError("");
        }
      })
      .catch((authError) => {
        const rejected = authError?.status === 401 || authError?.status === 403;
        if (rejected) clearStoredToken();
        if (isCurrent) {
          setAuthMessage(errorMessage(authError));
          // An unreachable backend does not end the session; offer a retry.
          setSessionError(rejected ? "" : errorMessage(authError));
        }
      })
      .finally(() => {
        if (isCurrent) setAuthChecking(false);
      });

    return () => {
      isCurrent = false;
    };
  }, [sessionAttempt]);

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
  if (sessionError && !token) {
    return (
      <main className="page-fallback">
        <h1>Your session could not be checked</h1>
        <LoadError
          message={sessionError}
          onRetry={() => { setAuthChecking(true); setSessionAttempt((n) => n + 1); }}
        />
        <button type="button" onClick={() => { clearStoredToken(); setSessionError(""); setAuthMessage(""); }}>
          Sign out
        </button>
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
  const [decisionRunId, setDecisionRunId] = useState(null);
  useEffect(() => {
    document.querySelector(".app-nav-link.is-active")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [activePage]);
  const openDecision = (runId) => {
    setDecisionRunId(runId || null);
    setActivePage("decisions");
    window.scrollTo({ top: 0 });
  };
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
  const [enhanceError, setEnhanceError] = useState("");
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);
  const [openingRunId, setOpeningRunId] = useState(null);
  const openRequest = useRef(0);
  const failedSubmission = useRef(null);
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
  const [monitorId, setMonitorId] = useState(null);
  const pendingScenarioId =
    result?.status && !["published", "rejected"].includes(result.status) ? result.id : null;
  const pendingRunId = pendingScenarioId ? result.run_id : null;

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
    // The workspace is showing the running analysis and will be replaced by its
    // result, so a saved run opens on the Decisions page meanwhile.
    if (analysisInFlight.current) {
      openDecision(runId);
      return;
    }
    setHistoryError("");
    const request = ++openRequest.current;
    setOpeningRunId(runId);
    try {
      const run = await apiRequest(`/api/runs/${runId}`, token);
      if (request !== openRequest.current) return; // a later click won
      setPollError("");
      setEnhanceError("");
      setMonitorId(null);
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
      // The message is shown on History, so go there if opened from elsewhere.
      setActivePage("history");
    } finally {
      if (request === openRequest.current) setOpeningRunId(null);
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
    setMonitorId(null);
      setResult(null);
    setSelectedRunId(null);
    setError("");
    setEnhancementNote("");
  }

  function buildFromTemplate(text) {
    setScenario(text);
    setMonitorId(null);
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
          const degraded = health.status === "degraded";
          setBackendStatus(degraded ? "degraded" : "online");
          setBackendMessage(
            degraded ? "The database is unavailable. Check that MongoDB is running." : health.message,
          );
          setAgents(availableAgents);
          // Keep checking, so the header notices a later outage or recovery.
          retryTimer = window.setTimeout(loadWorkspace, degraded ? 5000 : 30000);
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
    let retryTimer = null;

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
          if (latest.status === "published") {
            void loadHistory(historyQuery);
          }
        }
      } catch (pollError) {
        if (isCurrent) {
          setPollError(errorMessage(pollError));
          window.clearTimeout(retryTimer);
          if (pollError.status !== 404) {
            retryTimer = window.setTimeout(refreshPendingResult, 5000);
          }
        }
      } finally {
        refreshInFlight = false;
      }
    }

    void refreshPendingResult();
    // The server pushes the review decision. Records without a run id cannot
    // be followed, so only those are still checked on a slow timer.
    let stop;
    let seenStatus = null;
    if (pendingRunId) {
      stop = followProgress(pendingRunId, token, {
        onData: (data) => {
          if (data.review_status && data.review_status !== seenStatus) {
            seenStatus = data.review_status;
            void refreshPendingResult();
          }
        },
        onError: (message) => message && setPollError(message),
        keepGoing: () => isCurrent,
      });
    } else {
      const timer = window.setInterval(refreshPendingResult, 30000);
      stop = () => window.clearInterval(timer);
    }
    return () => {
      isCurrent = false;
      window.clearTimeout(retryTimer);
      stop();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingScenarioId, pendingRunId, token]);

  async function checkForUpdates() {
    const id = result?.id;
    if (!id || checking) return;
    setChecking(true);
    try {
      const latest = await apiRequest(`/api/scenarios/${id}`, token);
      setResult((current) => (current?.id === id ? latest : current));
      setPollError("");
      if (latest.status === "published") await loadHistory(historyQuery);
    } catch (checkError) {
      setPollError(errorMessage(checkError));
    } finally {
      setChecking(false);
    }
  }

  async function enhanceScenario() {
    setEnhancementNote("");
    setEnhanceError("");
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
      setMonitorId(null);
      setResult(null);
      setSelectedRunId(null);
    } catch (failure) {
      // Shown beside the editor; it must not replace an open decision brief.
      setEnhanceError(errorMessage(failure));
    } finally {
      setIsEnhancing(false);
    }
  }

  async function handleSubmit(event) {
    event?.preventDefault();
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
    // Retrying the same text reuses its request id, so a run the server already
    // finished is returned instead of being analysed a second time.
    const failed = failedSubmission.current;
    requestIdRef.current =
      failed?.scenario === submittedScenario ? failed.requestId : createRequestId();
    setError("");
    setEnhanceError("");
    setPollError("");
    setEnhancementNote("");
    setMonitorId(null);
      setResult(null);
    setShowAllAgents(false);
    setSelectedAgentOutput("");
    setSelectedRunId(null);
    setIsAnalyzing(true);
    setMonitorId(requestIdRef.current);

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
      failedSubmission.current = null;
      await loadHistory(historyQuery);
    } catch (analysisError) {
      failedSubmission.current = { scenario: submittedScenario, requestId: requestIdRef.current };
      setError(errorMessage(analysisError));
    } finally {
      requestIdRef.current = null;
      analysisInFlight.current = false;
      setIsAnalyzing(false);
    }
  }

  const navItems = [
    { id: "dashboard", label: "Dashboard", icon: "bars" },
    { id: "workspace", label: "Workspace", icon: NAV_ICONS.workspace },
    { id: "agents", label: "Agents", icon: NAV_ICONS.agents },
    { id: "decisions", label: "Decisions", icon: "scale" },
    { id: "tools", label: "Tools", icon: "layers" },
    { id: "history", label: "History", icon: NAV_ICONS.history },
    { id: "quality", label: "Quality", icon: NAV_ICONS.quality },
  ];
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
  const evidenceCount = result?.evidence
    ? ["facts", "constraints", "assumptions", "missing", "research_findings", "contradictions", "sources"].reduce(
        (total, key) => total + (Array.isArray(result.evidence[key]) ? result.evidence[key].length : 0),
        0,
      )
    : 0;
  const executive = getExecutiveSections(result);
  const executiveSections = [
    { key: "findings", label: "Key supporting findings", icon: "search", items: executive.findings },
    { key: "alternatives", label: "Alternative options", icon: "scale", items: executive.alternatives },
    { key: "uncertainties", label: "Important uncertainties", icon: "alert", items: executive.uncertainties },
    { key: "actions", label: "Recommended next actions", icon: "arrow", items: executive.nextActions },
  ].filter((section) => section.items.length > 0);

  return (
    <div className="app ws-shell">
      <header className="topbar topbar-nav">
        <BrandMark subtitle="AI coordination platform" />
        <nav className="app-nav" aria-label="Primary">
          {navItems.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`app-nav-link${activePage === item.id ? " is-active" : ""}`}
              onClick={() => {
                if (item.id === "decisions") setDecisionRunId(null);
                setActivePage(item.id);
              }}
              aria-current={activePage === item.id ? "page" : undefined}
            >
              <Icon name={item.icon} size={15} className="app-nav-icon" />
              <span>{item.label}</span>
              {item.id === "history" && history.length > 0 ? (
                <span className="app-nav-count">{history.length}</span>
              ) : null}
            </button>
          ))}
        </nav>
        <div className="topbar-actions">
          <div
            className={`connection-status connection-status--${backendStatus === "degraded" ? "offline" : backendStatus}`}
            role="status"
          >
            <span className="status-dot" aria-hidden="true" />
            {backendStatus === "checking"
              ? "Connecting"
              : backendStatus === "online"
                ? "Backend connected"
                : backendStatus === "degraded"
                  ? "Database unavailable"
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
            <section className="intro intro-with-actions workspace-hero">
              <div className="ws-hero-copy">
                <div className="eyebrow">
                  <span className="eyebrow-line" />
                  DECISION INTELLIGENCE WORKSPACE
                </div>
                <h1>
                  Better decisions,
                  {" "}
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
                  <div className="template-picker">
                    <span className="template-picker-label">
                      SCENARIO TEMPLATES
                    </span>
                    <div className="template-chips">
                      <button
                        type="button"
                        className={`template-chip${!templateId ? " is-active" : ""}`}
                        onClick={() => chooseTemplate("")}
                        disabled={isAnalyzing}
                      >
                        <Icon name={TEMPLATE_ICONS.free_text} size={13} />
                        <span>Free text</span>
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
                          <Icon name={TEMPLATE_ICONS[template.id] || "text"} size={13} />
                          <span>{template.label}</span>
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
                        setMonitorId(null);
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
                          <>
                            <Icon name="sparkle" size={14} />
                            <span>Enhance with AI</span>
                          </>
                        )}
                      </button>
                      {enhanceError ? (
                        <span className="enhance-note enhance-note--error" role="alert">{enhanceError}</span>
                      ) : null}
                      {enhancementNote ? (
                        <span className="enhance-note">{enhancementNote}</span>
                      ) : null}
                    </div>
                    <div className="input-meta">
                      <span className={scenario.trim().length > 0 && scenario.trim().length < 3 ? "ws-validation-hint" : undefined}>
                        {scenario.trim().length > 0 && scenario.trim().length < 3
                          ? "Enter at least 3 characters to analyze this scenario."
                          : selectedTemplate
                            ? "Built from your template answers — edit freely."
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

                {(isAnalyzing || result || error) && result?.review_action !== "manual" && (
                  <ExecutionMonitor
                    key={monitorId || result?.run_id || "saved"}
                    token={token}
                    requestId={monitorId}
                    live={isAnalyzing}
                    result={result}
                  />
                )}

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
                          Five agents are coordinating, with follow-up checks when needed, using the
                          local Ollama model. This can take a few minutes on a
                          local CPU — please keep this page open.
                        </p>
                      </div>
                    </div>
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
                      {["offline", "degraded"].includes(backendStatus) && backendMessage && (
                        <p className="error-hint">{backendMessage}</p>
                      )}
                      {failedSubmission.current && scenario.trim().length >= 3 && (
                        <button type="button" className="dash-btn" onClick={() => void handleSubmit()}>
                          Try again
                        </button>
                      )}
                    </div>
                  </div>
                  </motion.div>
                ) : result && !isPublished(result) ? (
                  <motion.div key="pending" {...briefMotion}>
                    <div className={`pending-state pending-state--${result.status}`} role="status">
                      <span className="pending-icon" aria-hidden="true">!</span>
                      <span className={`agent-state agent-state--${statusMeta(result.status).tone}`}>
                        {statusMeta(result.status).label}
                      </span>
                      <h3>{withheldNotice(result.status).title}</h3>
                      {result.approval_reason ? <p>Why it was reviewed: {result.approval_reason}</p> : null}
                      {result.review_note ? <p>Reviewer: {result.review_note}</p> : null}
                      <p className="pending-note">{withheldNotice(result.status).message}</p>
                      {result.reviewed_by_username ? (
                        <p className="pending-note">Reviewed by {result.reviewed_by_username}.</p>
                      ) : null}
                      {pollError ? (
                        <p className="pending-note" role="alert">Could not check for updates: {pollError}</p>
                      ) : null}
                    </div>
                    <div className="pending-actions">
                      {result.run_id && (
                        <button type="button" className="dash-btn" onClick={() => openDecision(result.run_id)}>
                          {result.status === "needs_clarification" ? "Answer the reviewer" : "View review details"}
                        </button>
                      )}
                      {result.id && (
                        <button type="button" className="dash-btn" onClick={() => void checkForUpdates()} disabled={checking}>
                          {checking ? "Checking…" : "Check for updates"}
                        </button>
                      )}
                    </div>
                  </motion.div>
                ) : result ? (
                  <motion.div key="result" {...briefMotion}>
                  <div className="analysis-result">
                    <div className="ws-report-head">
                      <span className="ws-mono-label">EXECUTIVE DECISION REPORT</span>
                      <h3>Executive recommendation</h3>
                    </div>
                    {result.run_id && (
                      <button type="button" className="dash-btn di-open" onClick={() => openDecision(result.run_id)}>
                        Explain this decision
                      </button>
                    )}

                    <div className="ws-brief-overview">
                      <div className="ws-brief-metrics">
                        {recordedConfidence(result) ? (
                          <div
                            className="ws-metric"
                            title={
                              result.confidence_assessment?.basis?.length
                                ? result.confidence_assessment.basis.join(" ")
                                : undefined
                            }
                          >
                            <span className="ws-metric-label">Confidence</span>
                            <strong className={`ws-metric-value ${CONFIDENCE_TONE[String(result.confidence).toLowerCase()] || ""}`}>
                              {String(result.confidence).replaceAll("_", " ")}
                            </strong>
                          </div>
                        ) : null}
                        {riskSummary?.level && result.review_action !== "manual" ? (
                          <div className="ws-metric" title={riskSummary.basis}>
                            <span className="ws-metric-label">Risk level</span>
                            <strong className={`ws-metric-value is-${riskSummary.level}`}>
                              {riskSummary.level}
                            </strong>
                          </div>
                        ) : null}
                        {evidenceCount > 0 ? (
                          <div className="ws-metric" title="Items recorded in supporting evidence">
                            <span className="ws-metric-label">Supporting evidence</span>
                            <strong className="ws-metric-value">{evidenceCount} items</strong>
                          </div>
                        ) : null}
                        <div className="ws-metric">
                          <span className="ws-metric-label">Human review</span>
                          <strong className={`ws-metric-value ${wasReviewed(result) ? "is-moderate" : "is-low-risk"}`}>
                            {result.review_action === "manual"
                              ? "Approved"
                              : wasReviewed(result)
                                ? "Required"
                                : "Not required"}
                          </strong>
                        </div>
                      </div>
                      {decisionSummary ? (
                        <div className="ws-decision-summary">
                          <span className="ws-mono-label">DECISION CONTEXT</span>
                          <p>{decisionSummary}</p>
                        </div>
                      ) : null}
                      {riskSummary?.assessment && result.review_action !== "manual" ? (
                        <p className="ws-risk-assessment">
                          <span className="ws-metric-label">Risk assessment</span>{" "}
                          {cleanInlineText(riskSummary.assessment)}
                        </p>
                      ) : null}
                    </div>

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
                              {recordedConfidence(result) ? <span className={`report-badge report-badge--${String(result.confidence).toLowerCase()}`}>Confidence: {result.confidence}</span> : null}
                              <span className={`report-badge ${wasReviewed(result) ? "report-badge--warn" : "report-badge--ok"}`}>
                                Human review: {wasReviewed(result) ? "Required" : "Not required"}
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

                    {executiveSections.length > 0 ? (
                      <div className="ws-executive-grid">
                        {executiveSections.map((section) => (
                          <section className="ws-executive-section" key={section.key}>
                            <div className="ws-executive-head">
                              <Icon name={section.icon} size={15} />
                              <span className="ws-mono-label">{section.label}</span>
                            </div>
                            <ul>
                              {section.items.map((item, index) => (
                                <li key={index}>{item}</li>
                              ))}
                            </ul>
                          </section>
                        ))}
                      </div>
                    ) : null}

                    <div className="ws-governance">
                      <div className="ws-governance-head">
                        <Icon name="lock" size={15} />
                        <span className="ws-mono-label">HUMAN GOVERNANCE</span>
                      </div>
                      <div className="ws-governance-body">
                        <strong>
                          {result.review_action === "manual"
                            ? "Human-approved recommendation"
                            : executive.humanReview
                              ? "Human review required"
                              : "Human review not required"}
                        </strong>
                        <p>
                          {executive.reviewReason ||
                            (result.review_action === "manual"
                              ? "Published by an administrator after review."
                              : "Decision support only — verify critical assumptions and context before acting.")}
                        </p>
                      </div>
                    </div>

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
                    <div className="empty-meta">
                      <span className="empty-meta-dot" />
                      {backendStatus === "online"
                        ? backendMessage
                        : backendStatus === "checking"
                          ? "Checking the local backend..."
                          : backendStatus === "degraded"
                            ? backendMessage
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
                  {" "}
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
              const rated = history.filter((run) => typeof run.feedback?.helpful === "boolean");
              const helpfulRuns = rated.filter((run) => run.feedback.helpful).length;
              const longestMs = Math.max(0, ...durations.map((run) => Number(run.duration_ms)));
              const recent = [...history].slice(0, 8).reverse();
              const chartItems = recent.map((run, index) => ({
                label: `R${index + 1}`,
                value: Number(run.duration_ms || 0) / 1000,
                displayValue: run.duration_ms ? `${(run.duration_ms / 1000).toFixed(0)}s` : "—",
                color: index === recent.length - 1 ? "#A6DCC0" : "#5D9E81",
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
                    <article className="history-stat">
                      <span className="history-stat-label">Longest run</span>
                      <strong className="history-stat-value">{longestMs ? `${(longestMs / 1000).toFixed(1)}s` : "—"}</strong>
                      <span className="history-stat-note">Among listed runs</span>
                    </article>
                    <article className="history-stat">
                      <span className="history-stat-label">Rated helpful</span>
                      <strong className="history-stat-value">{rated.length ? `${helpfulRuns}/${rated.length}` : "—"}</strong>
                      <span className="history-stat-note">{rated.length ? "Of runs with feedback" : "No feedback yet"}</span>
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

            {openingRunId && <p className="history-message" role="status">Opening {openingRunId}…</p>}
            {historyStatus === "ready" && historyError && (
              <p className="history-message history-message--error" role="alert">{historyError}</p>
            )}
            {historyStatus === "loading" ? (
              <p className="history-message">Loading previous analyses…</p>
            ) : historyStatus === "error" ? (
              <LoadError message={historyError} onRetry={() => loadHistory(historyQuery)} />
            ) : history.length === 0 ? (
              <p className="history-message">
                {historyQuery.trim()
                  ? "No analyses match this search. Clear it and press Search to see all."
                  : "No analyses yet. Run a scenario to create the first one."}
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
                      {isPublished(run) ? shorten(run.recommendation, 140) : withheldNotice(run.status).title}
                    </span>
                    <span className="history-meta">
                      <span>{run.agent_count} agents</span>
                      <span className={`agent-state agent-state--${statusMeta(run.status).tone}`}>
                        {statusMeta(run.status).label}
                      </span>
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
            <ExecutionHistory token={token} />
          </motion.section>
        )}

        {activePage === "dashboard" && (
          <Dashboard
            onExplain={openDecision}
            token={token}
            isAnalyzing={isAnalyzing}
            requestId={monitorId}
            onOpenRun={(runId) => {
              void openHistoryRun(runId);
            }}
          />
        )}

        {activePage === "decisions" && <Suspense fallback={<p className="page-fallback" role="status">Loading…</p>}><DecisionsPage token={token} initialRunId={decisionRunId} /></Suspense>}

        {activePage === "tools" && <Suspense fallback={<p className="page-fallback" role="status">Loading…</p>}><ToolExecutions token={token} /></Suspense>}

        {activePage === "quality" && (
          <motion.div key="quality-page" {...briefMotion}>
            <Suspense fallback={<p className="page-fallback" role="status">Loading…</p>}>
              <QualityDashboard
                data={quality}
                status={qualityStatus}
                error={qualityError}
                onRefresh={() => loadQuality()}
                onOpenHistory={() => setActivePage("history")}
              />
            </Suspense>
          </motion.div>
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
  // Agent outputs belong to the recommendation, so they wait for publication too.
  const withheld = result && !isPublished(result) ? withheldNotice(result.status) : null;
  const shownResult = withheld ? null : result;
  const latestAgentOutput =
    shownResult?.agents?.find((agent) => agent.id === active.id) || null;
  const isManualRecommendation = result?.review_action === "manual";
  const maxWords = Math.max(
    ...(shownResult?.agents || []).map((agent) => wordCount(agent.analysis)),
    1,
  );
  const totalWords = (shownResult?.agents || []).reduce(
    (sum, agent) => sum + wordCount(agent.analysis),
    0,
  );
  const chartItems = (shownResult?.agents || []).map((agent, index) => {
    const meta = AGENT_DETAILS[agent.id] || {};
    return {
      label: meta.label || `A${index + 1}`,
      value: wordCount(agent.analysis),
      displayValue: `${wordCount(agent.analysis)}w`,
      color:
        agent.id === active.id
          ? "#A6DCC0"
          : agent.id === "decision"
            ? "#D7B16D"
            : "#5D9E81",
      muted: agent.id !== active.id,
    };
  });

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
            {" "}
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
          <strong>{isManualRecommendation ? "Manual recommendation" : withheld ? withheld.title : result?.run_id ? "Run loaded" : "No run yet"}</strong>
          <p>
            {isManualRecommendation
              ? "This run was published as a manual recommendation by an administrator. AI agent outputs are not shown."
              : withheld
                ? "Agent outputs are shown once the recommendation is published."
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
            const output = shownResult?.agents?.find((item) => item.id === agent.id);
            const words = output ? wordCount(output.analysis) : 0;
            const reported = shownResult?.agent_statuses?.find((item) => item.id === agent.id);
            const state = reported ? normalizeAgentStatus(reported.status) : null;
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
                  {state && !isManualRecommendation ? (
                    <span className={`agent-state agent-state--${state.tone}`}>{state.label}</span>
                  ) : null}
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
            ) : withheld ? (
              <p className="agent-latest-empty">Withheld until the recommendation is published.</p>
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
              <p className="agent-latest-empty">
                {withheld ? "Available once the recommendation is published." : "Run a scenario to generate chart data."}
              </p>
            )}
          </div>
        </article>
      </div>
    </motion.div>
  );
}

export default App;
