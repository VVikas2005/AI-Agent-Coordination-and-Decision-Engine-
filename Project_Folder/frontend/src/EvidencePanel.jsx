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
  const assumptions = evidence?.assumptions || [];
  const missing = evidence?.missing || [];
  const hasEvidence = facts.length + assumptions.length + missing.length > 0;

  if (!hasEvidence) {
    return (
      <section className={`evidence-panel evidence-panel--empty${compact ? " evidence-panel--compact" : ""}`}>
        <span className="step-label">EVIDENCE</span>
        <p>Evidence was not recorded for this recommendation.</p>
      </section>
    );
  }

  return (
    <section
      className={`evidence-panel${compact ? " evidence-panel--compact" : ""}`}
      aria-label="Evidence behind this recommendation"
    >
      <div className="evidence-head">
        <div>
          <span className="step-label">HOW THIS DECISION WAS REACHED</span>
          <h3>Evidence behind the recommendation</h3>
        </div>
        {missing.length > 0 ? (
          <span className="evidence-warning">Verify before acting</span>
        ) : null}
      </div>
      <div className="evidence-grid">
        <EvidenceCard
          label="Facts used"
          items={facts}
          tone="green"
          emptyText="No explicit facts were recorded."
        />
        <EvidenceCard
          label="Assumptions made"
          items={assumptions}
          tone="amber"
          emptyText="No assumptions were recorded."
        />
        <EvidenceCard
          label="Missing information"
          items={missing}
          tone="rose"
          emptyText="Nothing flagged as missing."
        />
      </div>
      <p className="evidence-footnote">
        Extracted from the Decision Agent's own output. Check missing information
        before acting on the recommendation.
      </p>
    </section>
  );
}

export default EvidencePanel;
