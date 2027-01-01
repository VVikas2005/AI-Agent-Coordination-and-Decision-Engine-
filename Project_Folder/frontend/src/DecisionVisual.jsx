const LEVEL = { low: 33, medium: 66, high: 100 };
const COLOR = { low: "#16a34a", medium: "#d97706", high: "#dc2626" };

function Bar({ label, percent, value, color = "#6366f1", bold }) {
  return (
    <div style={{ margin: "8px 0", fontSize: 13, fontWeight: bold ? 700 : 400 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
        <span>{label}</span>
        <span>{value}</span>
      </div>
      <div style={{ height: 10, borderRadius: 6, background: "rgba(127,127,127,.18)" }}>
        <div style={{ width: `${percent}%`, height: "100%", borderRadius: 6, background: color }} />
      </div>
    </div>
  );
}

export default function DecisionVisual({ result }) {
  if (!result || result.review_action === "manual") return null;
  const data = (id) => result.agents?.find((a) => a.id === id)?.structured || {};
  const analysis = data("analysis");
  const chosen = String(data("decision").selected_option || "");
  const rows = analysis.decision_matrix?.rows || [];
  const risks = (analysis.options || []).flatMap((o) => o.risks || []);
  const confidence = String(result.confidence || "").toLowerCase();
  const missing = result.evidence?.missing?.length || 0;

  return (
    <div style={{ border: "1px solid rgba(127,127,127,.25)", borderRadius: 12, padding: 16, margin: "12px 0" }}>
      {chosen ? <h4 style={{ margin: "0 0 8px" }}>Decision: {chosen}</h4> : null}
      {LEVEL[confidence] ? (
        <Bar label="Confidence" value={confidence} percent={LEVEL[confidence]}
             color={COLOR[confidence === "high" ? "low" : confidence === "low" ? "high" : "medium"]} />
      ) : null}
      {rows.length > 0 && <strong style={{ fontSize: 13 }}>Option scores (out of 5)</strong>}
      {rows.map((row) => (
        <Bar key={row.name} label={row.name === chosen ? `${row.name} (chosen)` : row.name}
             bold={row.name === chosen} value={row.weighted_score}
             percent={Math.min(100, (Number(row.weighted_score) || 0) * 20)} />
      ))}
      {risks.length > 0 && <strong style={{ fontSize: 13 }}>Risks by severity</strong>}
      {risks.length > 0 && ["high", "medium", "low"].map((level) => {
        const count = risks.filter((r) => String(r.severity).toLowerCase() === level).length;
        return <Bar key={level} label={level} value={count} color={COLOR[level]}
                    percent={(count / risks.length) * 100} />;
      })}
      <p style={{ margin: "8px 0 0", fontSize: 13 }}>Missing information: {missing} item(s)</p>
    </div>
  );
}
