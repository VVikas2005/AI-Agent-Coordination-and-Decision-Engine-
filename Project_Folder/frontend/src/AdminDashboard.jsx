import { useCallback, useEffect, useState } from "react";
import EvidencePanel from "./EvidencePanel";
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

function AdminDashboard({ token, currentUser, onLogout }) {
  const [reviews, setReviews] = useState([]);
  const [recommendations, setRecommendations] = useState({});
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busyReview, setBusyReview] = useState("");
  const [isLoading, setIsLoading] = useState(true);

  const loadReviews = useCallback(async () => {
    try {
      const result = await apiRequest("/api/admin/reviews", token);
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

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadReviews();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [loadReviews]);

  async function publishReview(review, action) {
    setBusyReview(review.id);
    setError("");
    setMessage("");
    try {
      const recommendation =
        action === "manual" ? recommendations[review.id] : undefined;
      await apiRequest(`/api/admin/reviews/${review.id}/publish`, token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action,
          ...(recommendation ? { recommendation } : {}),
        }),
      });
      setMessage(`Recommendation for ${review.username} was published.`);
      await loadReviews();
    } catch (publishError) {
      setError(
        publishError instanceof Error
          ? publishError.message
          : "Unable to publish this recommendation.",
      );
      if (publishError?.status === 409 || publishError?.status === 404) {
        await loadReviews();
      }
    } finally {
      setBusyReview("");
    }
  }

  return (
    <div className="app">
      <header className="topbar topbar-nav">
        <a className="brand" href="#" aria-label="Decision Engine home">
          <span className="brand-mark" aria-hidden="true">D</span>
          <span className="brand-name">
            <strong>Decision Engine</strong>
            <span>Administrator workspace</span>
          </span>
        </a>
        <nav className="app-nav" aria-label="Primary">
          <span className="app-nav-link is-active" aria-current="page">
            Reviews
          </span>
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
        <div className="admin-heading">
          <div>
            <span className="step-label">ADMIN / MANUAL REVIEW</span>
            <h1>Decision approvals</h1>
            <p>Review AI drafts and publish an approved or manually written recommendation.</p>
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
            {reviews.map((review) => (
              <article className="review-card" key={review.id}>
                <div className="review-meta">
                  <div>
                    <span className="step-label">SUBMITTED BY</span>
                    <h2>{review.username}</h2>
                  </div>
                  <span className="review-date">
                    {new Date(review.created_at).toLocaleString()}
                  </span>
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
                  <strong>AI draft - {review.model}</strong>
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
                <label className="manual-label" htmlFor={`manual-${review.id}`}>
                  Or write a manual recommendation
                </label>
                <textarea
                  id={`manual-${review.id}`}
                  value={recommendations[review.id] || ""}
                  onChange={(event) =>
                    setRecommendations((current) => ({
                      ...current,
                      [review.id]: event.target.value,
                    }))
                  }
                  rows={3}
                  maxLength={4000}
                  placeholder="Enter the recommendation to publish to the user..."
                />
                <div className="review-actions">
                  <button
                    className="submit-button review-approve"
                    type="button"
                    disabled={busyReview === review.id}
                    onClick={() => void publishReview(review, "approve_ai")}
                  >
                    Approve AI recommendation
                  </button>
                  <button
                    className="submit-button review-manual"
                    type="button"
                    disabled={
                      busyReview === review.id ||
                      !(recommendations[review.id] || "").trim()
                    }
                    onClick={() => void publishReview(review, "manual")}
                  >
                    Publish manual recommendation
                  </button>
                </div>
                {busyReview === review.id && (
                  <p className="review-progress" role="status">Publishing...</p>
                )}
              </article>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}

export default AdminDashboard;
