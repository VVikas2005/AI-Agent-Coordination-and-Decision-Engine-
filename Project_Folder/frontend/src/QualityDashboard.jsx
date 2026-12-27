import LoadError from "./LoadError";

function formatRate(value) {
  return typeof value === "number" ? `${value.toFixed(1)}%` : "No data";
}

function formatMs(value) {
  if (typeof value !== "number") return "—";
  return `${(value / 1000).toFixed(1)}s`;
}

function RateDial({ label, value, detail, tone = "green" }) {
  const hasValue = typeof value === "number";
  const safeValue = hasValue ? Math.max(0, Math.min(value, 100)) : 0;
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  const dash = (safeValue / 100) * circumference;

  return (
    <article className={`quality-dial quality-dial--${tone}`}>
      <div className="quality-dial-visual">
        <svg viewBox="0 0 100 100" aria-hidden="true">
          <circle cx="50" cy="50" r={radius - 8} className="quality-dial-inner" />
          <circle cx="50" cy="50" r={radius} className="quality-dial-track" />
          <circle
            cx="50"
            cy="50"
            r={radius}
            className="quality-dial-value"
            strokeLinecap="round"
            strokeDasharray={`${dash} ${circumference}`}
          />
        </svg>
        <strong>{hasValue ? `${Math.round(safeValue)}%` : "—"}</strong>
      </div>
      <div className="quality-dial-copy">
        <span className="step-label">{label}</span>
        <h3>{formatRate(value)}</h3>
        <p>{detail}</p>
      </div>
    </article>
  );
}

function BreakdownCard({ title, subtitle, rows }) {
  const max = Math.max(...rows.map((row) => row.value), 1);
  return (
    <article className="quality-breakdown-card">
      <div className="quality-breakdown-head">
        <span className="step-label">{subtitle}</span>
        <h3>{title}</h3>
      </div>
      <div className="quality-bars">
        {rows.map((row) => (
          <div className="quality-bar-row" key={row.label}>
            <div className="quality-bar-label">
              <span>{row.label}</span>
              <strong>{row.value}</strong>
            </div>
            <div className="quality-bar-track">
              <span
                className={`quality-bar-fill quality-bar-fill--${row.tone || "green"}`}
                style={{ width: `${Math.max((row.value / max) * 100, row.value ? 3 : 0)}%` }}
              />
            </div>
          </div>
        ))}
      </div>
    </article>
  );
}

function QualityDashboard({
  data,
  status = "loading",
  error = "",
  onRefresh,
  onOpenHistory,
  isAdmin = false,
}) {
  const feedback = data?.feedback || {};
  const outcomes = data?.outcomes || {};
  const reviews = data?.reviews || {};
  const recent = feedback.recent || [];

  return (
    <div className="quality-page">
      <section className="intro intro-with-actions">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-line" />
            {isAdmin ? "GOVERNANCE & QUALITY" : "QUALITY & FEEDBACK"}
          </div>
          <h1>
            {isAdmin ? (
              <>
                Platform oversight,
                {" "}
                <br />
                <span>by the numbers.</span>
              </>
            ) : (
              <>
                See what
                {" "}
                <br />
                <span>actually works.</span>
              </>
            )}
          </h1>
          <p>
            {isAdmin
              ? "Aggregated governance metrics across all users: review turnaround, overrides, rejections, and real-world outcomes."
              : "This page measures recommendation quality using user feedback and administrator review decisions — not the AI grading itself."}
          </p>
        </div>
        <div className="intro-side-card">
          <span className="step-label">HOW RATES ARE CALCULATED</span>
          <strong>Based on saved human signals</strong>
          <p>
            Helpful rate uses user feedback. Worked rate uses outcome feedback.
            AI approval rate uses admin review decisions. Empty metrics show
            &quot;No data&quot;.
          </p>
          <button type="button" className="ghost-link-btn" onClick={onRefresh}>
            Refresh data <span aria-hidden="true">&rarr;</span>
          </button>
        </div>
      </section>

      {status === "loading" ? (
        <div className="quality-state">Loading quality data...</div>
      ) : status === "error" ? (
        <div className="quality-state quality-state--error">
          <LoadError message={error || "Could not load quality data."} onRetry={onRefresh} />
        </div>
      ) : (
        <>
          <div className="quality-summary">
            <article className="quality-summary-card">
              <span className="step-label">SAVED RUNS</span>
              <strong>{data?.total_runs ?? 0}</strong>
              <span>{isAdmin ? "Total analyses across users" : "Analyses in your history"}</span>
            </article>
            <article className="quality-summary-card">
              <span className="step-label">FEEDBACK GIVEN</span>
              <strong>{feedback.with_feedback ?? 0}</strong>
              <span>{feedback.without_feedback ?? 0} runs without feedback</span>
            </article>
            <article className="quality-summary-card">
              <span className="step-label">{isAdmin ? "AVG REVIEW TURNAROUND" : "AVERAGE TIME"}</span>
              <strong>
                {isAdmin
                  ? formatMs(reviews.average_review_time_ms)
                  : formatMs(data?.average_duration_ms)}
              </strong>
              <span>
                {isAdmin ? "Submission to admin decision" : "Per completed analysis"}
              </span>
            </article>
            <article className="quality-summary-card">
              <span className="step-label">MEMORY USED</span>
              <strong>{data?.memory_used_runs ?? 0}</strong>
              <span>Runs that reused past decisions</span>
            </article>
          </div>

          <div className="quality-dials">
            <RateDial
              label="HELPFUL RATE"
              value={feedback.helpful_rate}
              detail={`${feedback.helpful ?? 0} helpful / ${feedback.not_helpful ?? 0} not helpful`}
            />
            <RateDial
              label="WORKED RATE"
              value={outcomes.worked_rate}
              detail={`${outcomes.worked ?? 0} worked / ${outcomes.with_outcome ?? 0} outcomes`}
              tone="mint"
            />
            <RateDial
              label="AI APPROVAL RATE"
              value={reviews.ai_approval_rate}
              detail={`${reviews.ai_approved ?? 0} AI approved / ${(reviews.edited_approved ?? 0) + (reviews.manual_published ?? 0)} edited/manual`}
              tone="amber"
            />
            <RateDial
              label="MANUAL OVERRIDE"
              value={reviews.manual_override_rate}
              detail="Admin edited or rewrote the recommendation"
              tone="rose"
            />
            <RateDial
              label="REVIEW NEEDED"
              value={reviews.review_required_rate}
              detail={`${reviews.review_required ?? 0} of ${reviews.total ?? 0} runs flagged`}
              tone="slate"
            />
          </div>

          <div className="quality-breakdowns">
            <BreakdownCard
              title="Feedback breakdown"
              subtitle="USER SIGNALS"
              rows={[
                { label: "Helpful", value: feedback.helpful ?? 0, tone: "green" },
                { label: "Not helpful", value: feedback.not_helpful ?? 0, tone: "rose" },
                { label: "No feedback", value: feedback.without_feedback ?? 0, tone: "slate" },
              ]}
            />
            <BreakdownCard
              title="Outcome breakdown"
              subtitle="REAL-WORLD RESULT"
              rows={[
                { label: "Worked", value: outcomes.worked ?? 0, tone: "green" },
                { label: "Partly worked", value: outcomes.partial ?? 0, tone: "amber" },
                { label: "Did not work", value: outcomes.did_not_work ?? 0, tone: "rose" },
                {
                  label: "No outcome",
                  value: Math.max((data?.total_runs ?? 0) - (outcomes.with_outcome ?? 0), 0),
                  tone: "slate",
                },
              ]}
            />
            <BreakdownCard
              title="Admin decisions"
              subtitle="REVIEW QUEUE"
              rows={[
                { label: "AI approved", value: reviews.ai_approved ?? 0, tone: "green" },
                { label: "Edited & approved", value: reviews.edited_approved ?? 0, tone: "mint" },
                { label: "Manual published", value: reviews.manual_published ?? 0, tone: "amber" },
                { label: "Direct approved", value: reviews.direct_approved ?? 0, tone: "mint" },
                { label: "Pending", value: reviews.pending ?? 0, tone: "slate" },
                { label: "Needs clarification", value: reviews.needs_clarification ?? 0, tone: "amber" },
                { label: "Awaiting publication", value: reviews.awaiting_publication ?? 0, tone: "mint" },
                { label: "Rejected", value: reviews.rejected ?? 0, tone: "rose" },
              ]}
            />
          </div>

          <section className="quality-notes">
            <div className="quality-notes-head">
              <div>
                <span className="step-label">RECENT NOTES</span>
                <h3>What users said</h3>
              </div>
              {onOpenHistory ? (
                <button type="button" className="ghost-link-btn" onClick={onOpenHistory}>
                  Open history <span aria-hidden="true">&rarr;</span>
                </button>
              ) : null}
            </div>
            {recent.length === 0 ? (
              <p className="quality-empty">
                No feedback notes yet. Open a completed recommendation and add
                feedback to start building this dashboard.
              </p>
            ) : (
              <div className="quality-note-list">
                {recent.map((item) => (
                  <article className="quality-note" key={`${item.run_id}-${item.updated_at || ""}`}>
                    <div className="quality-note-top">
                      <span className="quality-note-run">{item.run_id}</span>
                      <span className="quality-note-tags">
                        {typeof item.helpful === "boolean" ? (
                          <span className={item.helpful ? "good" : "bad"}>
                            {item.helpful ? "Helpful" : "Not helpful"}
                          </span>
                        ) : null}
                        {item.outcome ? <span>{item.outcome.replaceAll("_", " ")}</span> : null}
                      </span>
                    </div>
                    <p>{item.note || "No written note."}</p>
                  </article>
                ))}
              </div>
            )}
          </section>

          <p className="quality-disclaimer">
            These rates show feedback and review outcomes. They do not prove the
            recommendation was objectively correct.
          </p>
        </>
      )}
    </div>
  );
}

export default QualityDashboard;
