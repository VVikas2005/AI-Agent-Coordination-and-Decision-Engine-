function EvidenceCard({ label, items, tone, emptyText }) {
  return (
    <article className={`evidence-card evidence-card--${tone}`}>
      <span className="evidence-card-label">{label}</span>
      {items.length ? (
        <ul>
          {items.map((item, index) => (
            <li key={`${label}-${index}`}>{item}</li>
          ))}
        </ul>
      ) : (
        <p className="evidence-card-empty">{emptyText}</p>
      )}
    </article>
  );
}

function EvidencePanel({ evidence, compact = false }) {
  const facts = evidence?.facts || [];
  const constraints = evidence?.constraints || [];
  const contradictions = evidence?.contradictions || [];
  const sources = evidence?.sources || [];
  const hasEvidence = [facts, constraints, contradictions, sources].some((a) => a.length > 0);

  if (!hasEvidence) {
    return (
      <section className={`evidence-panel evidence-panel--empty${compact ? " evidence-panel--compact" : ""}`}>
        <span className="step-label">EVIDENCE</span>
        <p>Evidence was not recorded for this recommendation.</p>
      </section>
    );
  }

  return (
    <section className={`evidence-panel${compact ? " evidence-panel--compact" : ""}`} aria-label="Evidence behind this recommendation">
      <div className="evidence-head">
        <div>
          <span className="step-label">HOW THIS DECISION WAS REACHED</span>
          <h3>Evidence behind the recommendation</h3>
        </div>
      </div>
      <div className="evidence-grid">
        <EvidenceCard label="Facts used" items={facts} tone="green" emptyText="No explicit facts were recorded." />
        <EvidenceCard label="Constraints" items={constraints} tone="green" emptyText="No constraints were recorded." />
      </div>
      {(contradictions.length > 0 || sources.length > 0) ? (
        <div className="evidence-sources">
          {contradictions.length > 0 ? (<><span className="evidence-card-label">Contradictions</span><ul>{contradictions.map((item, i) => <li key={`c-${i}`}>{item}</li>)}</ul></>) : null}
          {sources.length > 0 ? (<><span className="evidence-card-label">Sources / evidence basis</span><ul>{sources.map((item, i) => {
            const url = typeof item === "string" && /^https?:\/\//i.test(item.trim()) ? item.trim() : (item?.url || (typeof item?.reference === "string" && /^https?:\/\//i.test(item.reference.trim()) ? item.reference.trim() : ""));
            const label = typeof item === "string" ? item : (item?.title || item?.name || item?.reference || url || "Source");
            return <li key={`s-${i}`}>{url ? <a href={url} target="_blank" rel="noopener noreferrer">{label}</a> : label}</li>;
          })}</ul></>) : null}
        </div>
      ) : null}
      <p className="evidence-footnote">Evidence is merged from Planning/Research/Decision outputs. No live web search is claimed unless sources are shown.</p>
    </section>
  );
}

export default EvidencePanel;
