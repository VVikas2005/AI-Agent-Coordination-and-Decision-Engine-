import { useCallback, useEffect, useState } from "react";
import EvidencePanel from "./EvidencePanel";
import QualityDashboard from "./QualityDashboard";
import { DecisionAnalysis } from "./DecisionView";
import { REVIEW_STATUS } from "./decisionData";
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

const ACTION_LABELS = {
  submitted: "Submitted",
  approve_ai: "Approved AI draft",
  edit_approve: "Edited & approved",
  manual: "Manual override",
};

function AdminDashboard({ token, currentUser, onLogout }) {
  const [activeTab, setActiveTab] = useState("queue");
  const [reviews, setReviews] = useState([]);
  const [historyReviews, setHistoryReviews] = useState([]);
  const [historyFilter, setHistoryFilter] = useState("all");
  const [historyQuery, setHistoryQuery] = useState("");
  const [recommendations, setRecommendations] = useState({});
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busyReview, setBusyReview] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [quality, setQuality] = useState(null);
  const [qualityStatus, setQualityStatus] = useState("loading");
  const [qualityError, setQualityError] = useState("");

  useEffect(() => {
    document.querySelector(".app-nav-link.is-active")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [activeTab]);

  const loadReviews = useCallback(async () => {
    try {
      const result = await apiRequest("/api/admin/reviews?status=pending_review", token);
      setReviews(result);
      setError("");
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : "Unable to load the review queue.",
      );
    } finally {
      setIsLoading(false);
    }
  }, [token]);

  const loadHistory = useCallback(
    async (statusFilter = historyFilter, query = historyQuery) => {
      setHistoryLoading(true);
      try {
        const params = new URLSearchParams({ status: statusFilter, limit: "100" });
        if (query.trim()) {
          params.set("q", query.trim());
        }
        const result = await apiRequest(`/api/admin/reviews?${params}`, token);
        setHistoryReviews(result);
        setError("");
      } catch (loadError) {
        setError(
          loadError instanceof Error
            ? loadError.message
            : "Unable to load review history.",
        );
      } finally {
        setHistoryLoading(false);
      }
    },
    [historyFilter, historyQuery, token],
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

  async function submitReviewAction(review, action) {
    setBusyReview(review.id);
    setError("");
    setMessage("");
    try {
      const recText = (recommendations[review.id] || "").trim();
      const payload = { action };
      if (action === "manual" || action === "edit_approve") {
        payload.recommendation = recText;
      }
      await apiRequest(`/api/admin/reviews/${review.id}/publish`, token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      const actionNotice = {
        approve_ai: `Approved AI recommendation for ${review.username}.`,
        edit_approve: `Published edited recommendation for ${review.username}.`,
        manual: `Published manual recommendation for ${review.username}.`,
      }[action];
      setMessage(actionNotice || `Updated review for ${review.username}.`);
      setRecommendations((current) => {
        const next = { ...current };
        delete next[review.id];
        return next;
      });

      await loadReviews();
      if (activeTab === "history") {
        await loadHistory(historyFilter, historyQuery);
      }
    } catch (publishError) {
      setError(
        publishError instanceof Error
          ? publishError.message
          : "Unable to complete this review action.",
      );
      if (publishError?.status === 409 || publishError?.status === 404) {
        await loadReviews();
      }
    } finally {
      setBusyReview("");
    }
  }

  function prefillDraftForEdit(review) {
    setRecommendations((current) => ({
      ...current,
      [review.id]: cleanText(review.draft_recommendation),
    }));
  }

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
            onClick={() => setActiveTab("queue")}
            aria-current={activeTab === "queue" ? "page" : undefined}
          >
            <Icon name="lock" size={15} className="app-nav-icon" />
            <span>Pending queue</span>
            {reviews.length > 0 ? (
              <span className="app-nav-count">{reviews.length}</span>
            ) : null}
          </button>
          <button
            type="button"
            className={`app-nav-link${activeTab === "history" ? " is-active" : ""}`}
            onClick={() => setActiveTab("history")}
            aria-current={activeTab === "history" ? "page" : undefined}
          >
            <Icon name="history" size={15} className="app-nav-icon" />
            <span>Review history</span>
          </button>
          <button
            type="button"
            className={`app-nav-link${activeTab === "quality" ? " is-active" : ""}`}
            onClick={() => setActiveTab("quality")}
            aria-current={activeTab === "quality" ? "page" : undefined}
          >
            <Icon name="shield" size={15} className="app-nav-icon" />
            <span>Governance &amp; quality</span>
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
                  Approve AI drafts, edit before publishing, or publish a manual recommendation. Every action is logged.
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

            {error && <p className="admin-alert" role="alert">{error}</p>}
            {message && <p className="admin-success" role="status">{message}</p>}
            {isLoading ? (
              <p className="queue-empty">Loading review queue...</p>
            ) : reviews.length === 0 ? (
              <p className="queue-empty">There are no decisions waiting for review.</p>
            ) : (
              <div className="review-queue">
                {reviews.map((review) => {
                  const recText = recommendations[review.id] || "";
                  const isBusy = busyReview === review.id;
                  return (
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
                          <button
                            type="button"
                            className="ghost-link-btn review-prefill-btn"
                            onClick={() => prefillDraftForEdit(review)}
                            disabled={isBusy}
                          >
                            Edit AI draft
                          </button>
                        </div>
                        <p>{cleanText(review.draft_recommendation)}</p>
                      </div>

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

                      <label className="manual-label" htmlFor={`manual-${review.id}`}>
                        Edit AI draft or write a manual recommendation
                      </label>
                      <textarea
                        id={`manual-${review.id}`}
                        value={recText}
                        onChange={(event) =>
                          setRecommendations((current) => ({
                            ...current,
                            [review.id]: event.target.value,
                          }))
                        }
                        rows={4}
                        maxLength={4000}
                        placeholder="Click 'Edit AI draft' above to modify the AI output, or write a brand-new manual recommendation..."
                      />

                      <div className="review-actions review-actions--governance">
                        <button
                          className="submit-button review-approve"
                          type="button"
                          disabled={isBusy}
                          onClick={() => void submitReviewAction(review, "approve_ai")}
                        >
                          Approve AI draft
                        </button>
                        <button
                          className="submit-button review-edit"
                          type="button"
                          disabled={isBusy || !recText.trim()}
                          onClick={() => void submitReviewAction(review, "edit_approve")}
                        >
                          Save edited &amp; approve
                        </button>
                        <button
                          className="submit-button review-manual"
                          type="button"
                          disabled={isBusy || !recText.trim()}
                          onClick={() => void submitReviewAction(review, "manual")}
                        >
                          Publish manual
                        </button>
                      </div>

                      {isBusy && (
                        <p className="review-progress" role="status">
                          Applying governance action...
                        </p>
                      )}
                    </article>
                  );
                })}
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
                  Inspect past approvals, manual overrides, and the full audit trail.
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
                    placeholder="Search user, run ID, scenario, or note"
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
              {[
                ["all", "All"],
                ["approved", "Approved"],
                ["pending_review", "Pending"],
              ].map(([value, label]) => (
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
                  {label}
                </button>
              ))}
            </div>

            {error && <p className="admin-alert" role="alert">{error}</p>}
            {message && <p className="admin-success" role="status">{message}</p>}

            {historyLoading ? (
              <p className="queue-empty">Loading review history...</p>
            ) : historyReviews.length === 0 ? (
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
                        <span className={`agent-state agent-state--${REVIEW_STATUS[review.status]?.tone || "pending"}`}>
                          {STATUS_LABELS[review.status] || review.status}
                        </span>
                      </div>
                      <div className="review-meta-right">
                        <div className="report-badges">
                          <span
                            className={`report-badge ${
                              review.status === "approved"
                                ? "report-badge--ok"
                                : "report-badge--warn"
                            }`}
                          >
                            {ACTION_LABELS[review.review_action] ||
                              (review.status === "approved" ? "Auto-published" : STATUS_LABELS[review.status] || review.status)}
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
                        <strong>Published recommendation</strong>
                        <p>{cleanText(review.final_recommendation)}</p>
                      </div>
                    ) : null}

                    <details className="review-agents">
                      <summary>Decision explanation of the AI draft</summary>
                      <DecisionAnalysis run={review} />
                    </details>

                    {review.audit_log?.length > 0 ? (
                      <details className="review-agents">
                        <summary>Audit trail ({review.audit_log.length})</summary>
                        <ol className="audit-trail-list">
                          {review.audit_log.map((entry, idx) => (
                            <li key={`${review.id}-audit-${idx}`}>
                              <span className="audit-trail-top">
                                <strong>{ACTION_LABELS[entry.action] || entry.action}</strong>
                                <span>
                                  {entry.actor_username || "system"} · {formatDate(entry.timestamp)}
                                </span>
                              </span>
                              <span className="audit-trail-transition">
                                {entry.from_status ? `${entry.from_status} → ` : ""}
                                {entry.to_status}
                              </span>

                            </li>
                          ))}
                        </ol>
                      </details>
                    ) : null}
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

        <footer className="footer">
          <span>AI Agent Coordination &amp; Decision Engine</span>
          <span>Governance gate · Every action is audited.</span>
        </footer>
      </main>
    </div>
  );
}

export default AdminDashboard;
