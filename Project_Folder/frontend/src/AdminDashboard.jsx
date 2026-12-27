import { useCallback, useEffect, useRef, useState } from "react";
import EvidencePanel from "./EvidencePanel";
import QualityDashboard from "./QualityDashboard";
import ToolExecutions from "./ToolExecutions";
import { DecisionAnalysis, ReviewRecord } from "./DecisionView";
import { ACTION_LABELS, REVIEW_STATUS, statusMeta } from "./decisionData";
import LoadError from "./LoadError";
import { Icon } from "./WorkspaceVisuals";
import { apiRequest } from "./api";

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

function formatDate(value) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : date.toLocaleString();
}

const STATUS_LABELS = Object.fromEntries(
  Object.entries(REVIEW_STATUS).map(([id, meta]) => [id, meta.label]),
);

const NOTICES = {
  approve_ai: "Published the AI recommendation for",
  edit_approve: "Published the edited recommendation for",
  manual: "Published a manual recommendation for",
  approve: "Approved, not yet published, for",
  publish: "Published the approved recommendation for",
  reject: "Rejected the recommendation for",
  request_clarification: "Requested clarification from",
  reopen: "Returned to review the decision of",
};

const isOpen = (status) => status === "pending_review" || status === "needs_clarification";

const STATUS_HINTS = {
  pending_review: "Waiting for your decision. The submitter cannot see the recommendation.",
  needs_clarification: "Waiting for the submitter's answer. You can still decide without it.",
  approved: "Signed off but still hidden from the submitter. Publish to release it.",
  published: "Visible to the submitter. Returning it to review withdraws it.",
  rejected: "Never shown to the submitter. Return it to review to reconsider.",
};

// Actions that change what the submitter can see, or end the review, are confirmed.
function confirmationFor(action, status, typed) {
  const unused = typed && (action === "approve_ai" || action === "publish")
    ? " The text you typed will not be used."
    : "";
  if (action === "approve_ai") return `Publish the AI draft to the submitter now?${unused}`;
  if (action === "edit_approve") return "Publish your edited text to the submitter now?";
  if (action === "manual") return "Publish your manual recommendation? The AI analysis will be hidden from the submitter.";
  if (action === "publish") return `Publish the approved recommendation to the submitter now?${unused}`;
  if (action === "reject") return "Reject this decision? The submitter will see your reason.";
  if (action === "reopen" && status === "published") {
    return "Withdraw the published recommendation and return it to review?";
  }
  return "";
}

// The actions offered match what the server allows from each status.
function ReviewControls({ review, busy, working, failure, onAction }) {
  const [recommendation, setRecommendation] = useState("");
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState(null);
  const { status } = review;
  const text = recommendation.trim();
  const why = reason.trim();
  // A confirmation belongs to the version it was asked about.
  const confirming = pending && pending.version === review.version && pending.status === status ? pending : null;

  async function run(action) {
    setPending(null);
    // An untouched copy of the draft is an approval of the draft, not an edit.
    const unedited = action === "approve" && text === cleanText(review.draft_recommendation);
    const succeeded = await onAction(review, action, { recommendation: unedited ? "" : text, reason: why });
    // Typed text is kept after a failure so nothing has to be written twice.
    if (succeeded) {
      setRecommendation("");
      setReason("");
    }
  }

  const button = (action, label, className, disabled = false) => (
    <button
      className={`submit-button ${className}`}
      type="button"
      disabled={busy || disabled}
      onClick={() => {
        const question = confirmationFor(action, status, text);
        if (question) setPending({ action, label, question, version: review.version, status });
        else void run(action);
      }}
    >
      {label}
    </button>
  );

  return (
    <div className="review-controls">
      {STATUS_HINTS[status] && <p className="review-hint">{STATUS_HINTS[status]}</p>}
      {isOpen(status) && (
        <>
          <button
            type="button"
            className="ghost-link-btn review-prefill-btn"
            onClick={() => setRecommendation(cleanText(review.draft_recommendation))}
            disabled={busy}
          >
            Edit AI draft
          </button>
          <label className="manual-label" htmlFor={`manual-${review.id}`}>
            Edit AI draft or write a manual recommendation
          </label>
          <textarea
            id={`manual-${review.id}`}
            value={recommendation}
            onChange={(event) => setRecommendation(event.target.value)}
            rows={4}
            maxLength={4000}
            placeholder="Click 'Edit AI draft' to modify the AI output, or write a new manual recommendation..."
          />
          <small className="review-count">{recommendation.length} / 4000</small>
        </>
      )}
      <label className="manual-label" htmlFor={`reason-${review.id}`}>
        Reason or question (required to reject, request clarification or return to review)
      </label>
      <input
        id={`reason-${review.id}`}
        type="text"
        value={reason}
        onChange={(event) => setReason(event.target.value)}
        maxLength={2000}
      />
      {confirming ? (
        <div className="review-confirm" role="group" aria-label="Confirm action">
          <p>{confirming.question}</p>
          <div className="review-actions">
            <button type="button" className="submit-button review-approve" disabled={busy}
              onClick={() => void run(confirming.action)}>
              Confirm: {confirming.label}
            </button>
            <button type="button" className="ghost-link-btn" onClick={() => setPending(null)}>
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <div className="review-actions review-actions--governance">
          {isOpen(status) && (
            <>
              {button("approve_ai", "Approve AI draft", "review-approve")}
              {button("edit_approve", "Save edited & approve", "review-edit", !text)}
              {button("manual", "Publish manual", "review-manual", !text)}
              {button("approve", "Approve, publish later", "review-edit")}
            </>
          )}
          {status === "approved" && button("publish", "Publish", "review-approve")}
          {status === "pending_review" &&
            button("request_clarification", "Request clarification", "review-manual", !why)}
          {(isOpen(status) || status === "approved") && button("reject", "Reject", "review-manual", !why)}
          {["approved", "rejected", "published"].includes(status) &&
            button("reopen", "Return to review", "review-edit", !why)}
        </div>
      )}
      {working && <p className="review-progress" role="status">Applying governance action...</p>}
      {failure && <p className="admin-alert" role="alert">{failure}</p>}
    </div>
  );
}

// The latest question and answer, so a returned review can be judged at a glance.
function ClarificationExchange({ comments = [] }) {
  const last = (kind) => comments.filter((c) => c.kind === kind).at(-1);
  const question = last("clarification_request");
  if (!question) return null;
  const reply = last("clarification_response");
  const answered = reply && new Date(reply.created_at) >= new Date(question.created_at);
  return (
    <div className="review-clarification">
      <strong>Clarification</strong>
      <p>Asked: {question.body}</p>
      <p>{answered ? `Answered: ${reply.body}` : "No answer from the submitter yet."}</p>
    </div>
  );
}

// Loaded when opened, so the list stays light.
function ReviewHistoryPanel({ review, token }) {
  const [open, setOpen] = useState(false);
  const [record, setRecord] = useState(null);
  const [error, setError] = useState("");
  const [body, setBody] = useState("");
  const [shared, setShared] = useState(false);
  const [busy, setBusy] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [saved, setSaved] = useState("");
  const [attempt, setAttempt] = useState(0);
  const base = `/api/admin/reviews/${review.id}`;

  // Reloads when an action changes the review while this panel is open.
  useEffect(() => {
    if (!open) return undefined;
    let current = true;
    apiRequest(`${base}/history`, token)
      .then((data) => { if (current) { setRecord(data); setError(""); } })
      .catch((e) => current && setError(e.message));
    return () => { current = false; };
  }, [open, base, token, review.version, review.status, attempt]);

  async function addComment(event) {
    event.preventDefault();
    setBusy(true);
    setSaved("");
    setSaveError("");
    try {
      setRecord(await apiRequest(`${base}/comments`, token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ body: body.trim(), shared }),
      }));
      setBody("");
      setSaved(shared ? "Comment added. The submitter can see it." : "Internal comment added.");
    } catch (e) {
      setSaveError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const total = (record?.comments || review.comments || []).length;

  return (
    <details className="review-agents" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Comments, versions and audit trail{total ? ` (${total} comment${total === 1 ? "" : "s"})` : ""}</summary>
      {error && (
        <LoadError message={`Could not load the review record: ${error}`} onRetry={() => setAttempt(attempt + 1)} />
      )}
      {!record && !error && <p role="status">Loading review record...</p>}
      {record && <ReviewRecord record={record} />}
      <form className="review-comment" onSubmit={addComment}>
        <label className="manual-label" htmlFor={`comment-${review.id}`}>Add a comment</label>
        <textarea
          id={`comment-${review.id}`}
          rows={2}
          value={body}
          onChange={(event) => { setBody(event.target.value); setSaved(""); }}
          maxLength={2000}
        />
        <small className="review-count">{body.length} / 2000</small>
        <label>
          <input type="checkbox" checked={shared} onChange={(event) => setShared(event.target.checked)} />
          {" "}Visible to the submitter
        </label>
        <button type="submit" className="ghost-link-btn" disabled={busy || !body.trim()}>
          {busy ? "Adding..." : "Add comment"}
        </button>
        {saved && <p role="status">{saved}</p>}
        {saveError && <p className="admin-alert" role="alert">Comment not saved: {saveError}</p>}
      </form>
    </details>
  );
}

function AdminDashboard({ token, currentUser, onLogout }) {
  const [activeTab, setActiveTab] = useState("queue");
  const [reviews, setReviews] = useState([]);
  const [historyReviews, setHistoryReviews] = useState([]);
  const [historyFilter, setHistoryFilter] = useState("all");
  const [historyQuery, setHistoryQuery] = useState("");
  const [historyReviewer, setHistoryReviewer] = useState("");
  const [counts, setCounts] = useState({});
  const [queueError, setQueueError] = useState("");
  const [historyError, setHistoryError] = useState("");
  const [actionError, setActionError] = useState(null);
  const [message, setMessage] = useState("");
  const historyRequest = useRef(0);
  const [busyReview, setBusyReview] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [quality, setQuality] = useState(null);
  const [qualityStatus, setQualityStatus] = useState("loading");
  const [qualityError, setQualityError] = useState("");

  useEffect(() => {
    document.querySelector(".app-nav-link.is-active")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [activeTab]);

  // Counts are secondary: a failure here must not hide a loaded list.
  const loadCounts = useCallback(async () => {
    try {
      setCounts(await apiRequest("/api/admin/reviews/counts", token));
    } catch {
      setCounts({});
    }
  }, [token]);

  const loadReviews = useCallback(async () => {
    try {
      const result = await apiRequest("/api/admin/reviews?status=pending_review", token);
      setReviews(result);
      setQueueError("");
      await loadCounts();
    } catch (loadError) {
      setQueueError(`Unable to load the review queue. ${loadError.message}`);
    } finally {
      setIsLoading(false);
    }
  }, [token, loadCounts]);

  const loadHistory = useCallback(
    async (statusFilter = historyFilter, query = historyQuery) => {
      const request = ++historyRequest.current;
      setHistoryLoading(true);
      try {
        const params = new URLSearchParams({ status: statusFilter, limit: "100" });
        if (query.trim()) {
          params.set("q", query.trim());
        }
        if (historyReviewer.trim()) {
          params.set("reviewer", historyReviewer.trim());
        }
        const result = await apiRequest(`/api/admin/reviews?${params}`, token);
        if (request !== historyRequest.current) return; // a newer filter won
        setHistoryReviews(result);
        setHistoryError("");
        await loadCounts();
      } catch (loadError) {
        if (request !== historyRequest.current) return;
        // Never leave another filter's results under this one.
        setHistoryReviews([]);
        setHistoryError(`Unable to load review history. ${loadError.message}`);
      } finally {
        if (request === historyRequest.current) setHistoryLoading(false);
      }
    },
    [historyFilter, historyQuery, historyReviewer, token, loadCounts],
  );

  const loadQuality = useCallback(async () => {
    setQualityStatus("loading");
    setQualityError("");
    try {
      const stats = await apiRequest("/api/admin/quality", token);
      setQuality(stats);
      setQualityStatus("ready");
    } catch (loadError) {
      setQualityError(
        loadError instanceof Error
          ? loadError.message
          : "Unable to load governance metrics.",
      );
      setQualityStatus("error");
    }
  }, [token]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadReviews();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadReviews]);

  useEffect(() => {
    if (activeTab === "history") {
      void loadHistory(historyFilter, historyQuery);
    } else if (activeTab === "quality") {
      void loadQuality();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab]);

  async function submitReviewAction(review, action, { recommendation, reason }) {
    setBusyReview(review.id);
    setActionError(null);
    setMessage("");
    const payload = { action, reason, expected_version: review.version };
    if (action === "manual" || action === "edit_approve" || (action === "approve" && recommendation)) {
      payload.recommendation = recommendation;
    }
    const reload = async () => {
      await loadReviews();
      if (activeTab === "history") {
        await loadHistory(historyFilter, historyQuery);
      }
    };
    try {
      await apiRequest(`/api/admin/reviews/${review.id}/actions`, token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setMessage(`${NOTICES[action]} ${review.username}.`);
      await reload();
      return true;
    } catch (failure) {
      setActionError({ id: review.id, text: failure.message });
      if (failure.status === 409 || failure.status === 404) {
        await reload();
      }
      return false;
    } finally {
      setBusyReview("");
    }
  }

  const openStatus = (status) => {
    setHistoryFilter(status);
    setActiveTab("history");
    setMessage("");
    setActionError(null);
    // The tab effect loads when arriving; reload here if already there.
    if (activeTab === "history") void loadHistory(status, historyQuery);
  };

  const showTab = (tab) => {
    setActiveTab(tab);
    setMessage("");
    setActionError(null);
  };

  const controlsFor = (review) => (
    <ReviewControls
      review={review}
      busy={Boolean(busyReview)}
      working={busyReview === review.id}
      failure={actionError?.id === review.id ? actionError.text : ""}
      onAction={submitReviewAction}
    />
  );

  // A failed action on a card that has left the list is reported at the top.
  const listed = activeTab === "history" ? historyReviews : reviews;
  const orphanedFailure =
    actionError && !listed.some((review) => review.id === actionError.id) ? actionError.text : "";
  const pendingCount = counts.pending_review ?? reviews.length;

  return (
    <div className="app ws-shell">
      <header className="topbar topbar-nav">
        <a className="brand" href="#" aria-label="Decision Engine home">
          <span className="brand-mark" aria-hidden="true">D</span>
          <span className="brand-name">
            <strong>Decision Engine</strong>
            <span>Administrator workspace</span>
          </span>
        </a>
        <nav className="app-nav" aria-label="Primary">
          <button
            type="button"
            className={`app-nav-link${activeTab === "queue" ? " is-active" : ""}`}
            onClick={() => showTab("queue")}
            aria-current={activeTab === "queue" ? "page" : undefined}
          >
            <Icon name="lock" size={15} className="app-nav-icon" />
            <span>Pending queue</span>
            {pendingCount > 0 ? (
              <span className="app-nav-count">{pendingCount}</span>
            ) : null}
          </button>
          <button
            type="button"
            className={`app-nav-link${activeTab === "history" ? " is-active" : ""}`}
            onClick={() => showTab("history")}
            aria-current={activeTab === "history" ? "page" : undefined}
          >
            <Icon name="history" size={15} className="app-nav-icon" />
            <span>Review history</span>
          </button>
          <button
            type="button"
            className={`app-nav-link${activeTab === "quality" ? " is-active" : ""}`}
            onClick={() => showTab("quality")}
            aria-current={activeTab === "quality" ? "page" : undefined}
          >
            <Icon name="shield" size={15} className="app-nav-icon" />
            <span>Governance &amp; quality</span>
          </button>
          <button
            type="button"
            className={`app-nav-link${activeTab === "tools" ? " is-active" : ""}`}
            onClick={() => showTab("tools")}
            aria-current={activeTab === "tools" ? "page" : undefined}
          >
            <Icon name="layers" size={15} className="app-nav-icon" />
            <span>Tool monitoring</span>
          </button>
        </nav>
        <div className="topbar-actions">
          <span className="signed-in-user" title={currentUser.username}>
            {currentUser.username}
          </span>
          <button className="logout-button" type="button" onClick={onLogout}>
            Sign out
          </button>
        </div>
      </header>

      <main className="admin-workspace">
        {activeTab === "queue" && (
          <>
            <div className="admin-heading">
              <div>
                <div className="eyebrow">
                  <span className="eyebrow-line" />
                  ADMIN / GOVERNANCE GATE
                </div>
                <h1>
                  Decision
                  {" "}
                  <br />
                  <span>approvals.</span>
                </h1>
                <p>
                  Approve, publish, edit, reject or ask for clarification. Every action is logged.
                </p>
              </div>
              <button
                className="refresh-button"
                type="button"
                onClick={() => void loadReviews()}
                disabled={isLoading}
              >
                Refresh queue
              </button>
            </div>

            <div className="status-summary" role="group" aria-label="Reviews in other states">
              {["needs_clarification", "approved", "published", "rejected"].map((status) => (
                <button type="button" key={status} onClick={() => openStatus(status)}>
                  <span>{REVIEW_STATUS[status].label}</span>
                  <strong>{counts[status] ?? "—"}</strong>
                </button>
              ))}
            </div>

            {queueError && <LoadError message={queueError} onRetry={() => void loadReviews()} />}
            {orphanedFailure && <p className="admin-alert" role="alert">{orphanedFailure}</p>}
            {message && <p className="admin-success" role="status">{message}</p>}
            {isLoading ? (
              <p className="queue-empty" role="status">Loading review queue...</p>
            ) : reviews.length === 0 && queueError ? null : reviews.length === 0 ? (
              <p className="queue-empty">There are no decisions waiting for review.</p>
            ) : (
              <div className="review-queue">
                {reviews.map((review) => (
                    <article className="review-card" key={review.id}>
                      <div className="review-meta">
                        <div>
                          <span className="step-label">
                            SUBMITTED BY {review.run_id ? `· ${review.run_id}` : ""}
                          </span>
                          <h2>{review.username}</h2>
                        </div>
                        <div className="review-meta-right">
                          <div className="report-badges">
                            {review.decision_outcome ? (
                              <span
                                className={`report-badge ${
                                  review.decision_outcome === "final"
                                    ? "report-badge--ok"
                                    : "report-badge--warn"
                                }`}
                              >
                                {String(review.decision_outcome).replaceAll("_", " ")}
                              </span>
                            ) : null}
                            {review.confidence ? (
                              <span
                                className={`report-badge report-badge--${String(
                                  review.confidence,
                                ).toLowerCase()}`}
                              >
                                Confidence: {review.confidence}
                              </span>
                            ) : null}
                          </div>
                          <span className="review-date">
                            {formatDate(review.created_at)}
                          </span>
                        </div>
                      </div>

                      <div className="review-reason">
                        <strong>Why review was requested</strong>
                        <p>{review.approval_reason}</p>
                      </div>

                      <div className="review-scenario">
                        <strong>Scenario</strong>
                        <p>{review.scenario}</p>
                      </div>

                      <div className="review-draft">
                        <div className="review-draft-head">
                          <strong>AI draft - {review.model}</strong>
                        </div>
                        <p>{cleanText(review.draft_recommendation)}</p>
                      </div>

                      <ClarificationExchange comments={review.comments} />

                      <EvidencePanel evidence={review.evidence} compact />

                      <details className="review-agents">
                        <summary>View all agent analysis</summary>
                        <div className="review-agent-list">
                          {review.agents.map((agent) => (
                            <article key={agent.id}>
                              <strong>{agent.name}</strong>
                              <p>{cleanText(agent.analysis)}</p>
                            </article>
                          ))}
                        </div>
                      </details>

                      <details className="review-agents">
                        <summary>Decision explanation, confidence and evidence</summary>
                        <DecisionAnalysis run={review} />
                      </details>

                      {controlsFor(review)}
                      <ReviewHistoryPanel review={review} token={token} />
                    </article>
                ))}
              </div>
            )}
          </>
        )}

        {activeTab === "history" && (
          <>
            <div className="admin-heading">
              <div>
                <div className="eyebrow">
                  <span className="eyebrow-line" />
                  AUDIT LOG &amp; DECISIONS
                </div>
                <h1>
                  Review
                  {" "}
                  <br />
                  <span>history.</span>
                </h1>
                <p>
                  Track each decision by status, act on it, and inspect its versions and audit trail.
                </p>
              </div>
              <form
                className="history-search"
                onSubmit={(event) => {
                  event.preventDefault();
                  void loadHistory(historyFilter, historyQuery);
                }}
              >
                <span className="history-search-label">SEARCH REVIEWS</span>
                <div className="history-search-row">
                  <input
                    type="search"
                    value={historyQuery}
                    onChange={(event) => setHistoryQuery(event.target.value)}
                    placeholder="Search user, run ID, scenario, or comment"
                    aria-label="Search review history"
                  />
                  <button type="submit" disabled={historyLoading}>
                    Search
                  </button>
                  <button
                    type="button"
                    className="history-refresh"
                    onClick={() => void loadHistory(historyFilter, historyQuery)}
                    disabled={historyLoading}
                  >
                    Refresh
                  </button>
                </div>
              </form>
            </div>

            <div className="admin-filter-chips" role="tablist" aria-label="Filter by status">
              {[["all", "All"], ...Object.entries(STATUS_LABELS)].map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  role="tab"
                  aria-selected={historyFilter === value}
                  className={`template-chip${historyFilter === value ? " is-active" : ""}`}
                  onClick={() => {
                    setHistoryFilter(value);
                    void loadHistory(value, historyQuery);
                  }}
                >
                  {label}{value in counts ? ` (${counts[value]})` : ""}
                </button>
              ))}
            </div>

            <input
              type="search"
              className="review-reviewer"
              value={historyReviewer}
              onChange={(event) => setHistoryReviewer(event.target.value)}
              onKeyDown={(event) => event.key === "Enter" && void loadHistory(historyFilter, historyQuery)}
              placeholder="Reviewer username, then Enter"
              aria-label="Filter by reviewer"
            />

            {historyError && (
              <LoadError message={historyError} onRetry={() => void loadHistory(historyFilter, historyQuery)} />
            )}
            {orphanedFailure && <p className="admin-alert" role="alert">{orphanedFailure}</p>}
            {message && <p className="admin-success" role="status">{message}</p>}

            {historyLoading ? (
              <p className="queue-empty" role="status">Loading review history...</p>
            ) : historyError ? null : historyReviews.length === 0 ? (
              <p className="queue-empty">No matching reviews found.</p>
            ) : (
              <div className="review-queue">
                {historyReviews.map((review) => (
                  <article className="review-card" key={review.id}>
                    <div className="review-meta">
                      <div>
                        <span className="step-label">
                          {review.username} {review.run_id ? `· ${review.run_id}` : ""}
                        </span>
                        <span className={`agent-state agent-state--${statusMeta(review.status).tone}`}>
                          {statusMeta(review.status).label}
                        </span>
                      </div>
                      <div className="review-meta-right">
                        <div className="report-badges">
                          <span
                            className={`report-badge ${
                              review.status === "published"
                                ? "report-badge--ok"
                                : "report-badge--warn"
                            }`}
                          >
                            {ACTION_LABELS[review.review_action] ||
                              (review.status === "published" ? "Auto-published" : statusMeta(review.status).label)}
                          </span>
                          {review.reviewed_by_username ? (
                            <span className="report-badge">
                              By {review.reviewed_by_username}
                            </span>
                          ) : null}
                        </div>
                        <span className="review-date">
                          {formatDate(review.reviewed_at || review.created_at)}
                        </span>
                      </div>
                    </div>

                    <div className="review-scenario">
                      <strong>Scenario</strong>
                      <p>{review.scenario}</p>
                    </div>

                    {review.final_recommendation ? (
                      <div className="review-draft">
                        <strong>{review.status === "published" ? "Published recommendation" : review.status === "approved" ? "Approved, not yet published" : "Last approved text (not visible to the submitter)"}</strong>
                        <p>{cleanText(review.final_recommendation)}</p>
                      </div>
                    ) : null}

                    <details className="review-agents">
                      <summary>Decision explanation of the AI draft</summary>
                      <DecisionAnalysis run={review} />
                    </details>

                    <ClarificationExchange comments={review.comments} />

                    {controlsFor(review)}
                    <ReviewHistoryPanel review={review} token={token} />
                  </article>
                ))}
              </div>
            )}
          </>
        )}

        {activeTab === "quality" && (
          <QualityDashboard
            data={quality}
            status={qualityStatus}
            error={qualityError}
            onRefresh={() => void loadQuality()}
            isAdmin
          />
        )}

        {activeTab === "tools" && <ToolExecutions token={token} admin />}

        <footer className="footer">
          <span>AI Agent Coordination &amp; Decision Engine</span>
          <span>Governance gate · Every action is audited.</span>
        </footer>
      </main>
    </div>
  );
}

export default AdminDashboard;
