const FIELD_DEFS = [
  { key: "goal", label: "Goal", required: true },
  { key: "deadline", label: "Deadline", required: true },
  { key: "budget", label: "Budget", required: false },
  { key: "facts", label: "Known facts", required: true },
  { key: "constraints", label: "Constraints", required: false },
  { key: "stakeholders", label: "Stakeholders", required: false },
];

function makeTemplate(id, label, hint, placeholders) {
  return {
    id,
    label,
    hint,
    fields: FIELD_DEFS.map((field) => ({
      ...field,
      placeholder: placeholders[field.key] || "",
    })),
  };
}

export const SCENARIO_TEMPLATES = [
  makeTemplate("supplier_delay", "Supplier delay", "A vendor or component is late", {
    goal: "Keep the product launch on schedule despite a late component",
    deadline: "Launch date: 2026-02-01",
    budget: "Expedited shipping budget up to $20,000",
    facts: "Supplier confirmed a 4-week delay; 3 weeks of safety stock remains",
    constraints: "No approved second supplier; quality checks still required",
    stakeholders: "Operations, product manager, sales team",
  }),
  makeTemplate("budget_overrun", "Budget overrun", "Costs are above the approved plan", {
    goal: "Bring the project back within budget without delaying delivery",
    deadline: "End of the current quarter",
    budget: "Original budget $200,000; current forecast $260,000",
    facts: "Two vendors exceeded quotes; change requests added $60,000",
    constraints: "Scope cannot drop below the minimum viable release",
    stakeholders: "Finance, project sponsor, delivery lead",
  }),
  makeTemplate("incident_response", "Incident response", "A live incident needs a decision", {
    goal: "Restore service and limit customer impact",
    deadline: "Within 2 hours",
    budget: "Emergency response budget up to $10,000",
    facts: "Production API returning 500 errors since 09:15; severity 2",
    constraints: "No destructive rollbacks without approval",
    stakeholders: "On-call engineer, support lead, communications",
  }),
  makeTemplate("hiring_decision", "Hiring decision", "Choose between candidates", {
    goal: "Choose the right candidate for the senior analyst role",
    deadline: "Offer decision by Friday",
    budget: "Approved salary band $95k-$115k",
    facts: "Three finalists; two require visa sponsorship",
    constraints: "Must start within 6 weeks; diverse slate required",
    stakeholders: "Hiring manager, HR, finance",
  }),
  makeTemplate("product_launch", "Product launch", "Go / no-go for a release", {
    goal: "Decide go or no-go for the public launch",
    deadline: "Launch window 2026-03-10",
    budget: "Marketing budget $50,000",
    facts: "Beta feedback is positive; 2 open high-severity bugs",
    constraints: "Compliance sign-off is still pending",
    stakeholders: "Product, marketing, legal, support",
  }),
  makeTemplate("customer_escalation", "Customer escalation", "An unhappy customer needs a response", {
    goal: "Resolve the escalation and retain the customer",
    deadline: "Customer expects an answer within 24 hours",
    budget: "Refund or credit authority up to $15,000",
    facts: "Enterprise customer missed SLA twice; contract up for renewal",
    constraints: "Cannot disclose the internal roadmap",
    stakeholders: "Account manager, support lead, legal",
  }),
];

export function buildScenarioText(template, values) {
  const lines = [`Decision type: ${template.label}`];
  template.fields.forEach((field) => {
    const value = String(values[field.key] || "").trim();
    if (value) {
      lines.push(`${field.label}: ${value}`);
    }
  });
  return lines.join("\n");
}
