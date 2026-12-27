import { statusMeta } from "./decisionData";

const SECTION_LABELS =
  "recommendation|do now|reassess if|executive summary|original objective|final recommendation|decision justification|implementation roadmap|contingency plan|risks and mitigation|missing information|assumptions and limitations|human review|final conclusion";

function cleanText(text) {
  return String(text || "")
    .replace(/\*\*(.+?)\*\*/g, "$1")
    .replace(/__(.+?)__/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/^[ \t>*_-]+/gm, "")
    .replace(/\*\*/g, "")
    .replace(/__/g, "")
    .trim();
}

function sectionValue(label, text) {
  const pattern = new RegExp(
    `^[ \\t>*_#\\-]*${label}\\s*[:\\-–—]?\\s*(.*)$`,
    "i",
  );
  const lines = String(text || "").split("\n");
  const start = lines.findIndex((line) => pattern.test(line.trim()));
  if (start === -1) return "";

  const heading = new RegExp(`^[ \\t>*_#\\-]*(?:${SECTION_LABELS})\\b`, "i");
  const collected = [];
  for (let index = start; index < lines.length; index += 1) {
    const raw = lines[index].trim();
    const first = index === start;
    const withoutHeading = first
      ? raw.replace(pattern, "$1").trim()
      : raw.replace(/^[ \t>*_-]+/, "").trim();
    if (!first && heading.test(raw)) break;
    if (withoutHeading) collected.push(withoutHeading);
  }
  return cleanText(collected.join(" "));
}

export function parseBriefSections(recommendation) {
  const text = cleanText(recommendation);
  const recommendationText = sectionValue("recommendation", text);
  return {
    recommendation: recommendationText || text,
    doNow: sectionValue("do now", text),
    reassessIf: sectionValue("reassess if", text),
  };
}

function evidenceLists(result) {
  const evidence = result?.evidence || {};
  return {
    facts: evidence.facts || [],
    constraints: evidence.constraints || [],
    assumptions: evidence.assumptions || [],
    missing: evidence.missing || [],
  };
}

function formatList(items) {
  return items.length ? items.map((item) => `- ${item}`).join("\n") : "- None recorded";
}

export function buildMarkdownBrief(result) {
  const sections = parseBriefSections(result?.recommendation);
  const evidence = evidenceLists(result);
  const runId = result?.run_id || result?.id || "draft";
  const status = result?.status || "completed";
  const lines = [
    `# Decision Brief — ${runId}`,
    "",
    `**Status:** ${status === "completed" ? status : statusMeta(status).label}`,
    "",
    `**Scenario:** ${cleanText(result?.scenario) || "Not provided"}`,
    "",
  ];

  if (sections.recommendation) {
    lines.push(`**Recommendation:** ${sections.recommendation}`, "");
  } else {
    lines.push(
      "**Recommendation:** Not yet published — this decision is awaiting administrator review.",
      "",
    );
  }
  if (sections.doNow) lines.push(`**Do now:** ${sections.doNow}`, "");
  if (sections.reassessIf) lines.push(`**Reassess if:** ${sections.reassessIf}`, "");
  if (result?.approval_reason) {
    lines.push(`**Review reason:** ${cleanText(result.approval_reason)}`, "");
  }

  lines.push("## Evidence", "");
  lines.push("### Facts used", formatList(evidence.facts), "");
  if (evidence.constraints.length > 0) {
    lines.push("### Constraints", formatList(evidence.constraints), "");
  }
  lines.push("### Assumptions made", formatList(evidence.assumptions), "");
  lines.push("### Missing information", formatList(evidence.missing), "");

  lines.push(
    "---",
    `Model: ${result?.model || "unknown"} · Run ID: ${runId} · Exported: ${new Date().toLocaleString()}`,
  );
  return `${lines.join("\n")}\n`;
}

export function buildJsonBrief(result) {
  const sections = parseBriefSections(result?.recommendation);
  return `${JSON.stringify(
    {
      run_id: result?.run_id || null,
      status: result?.status || "completed",
      scenario: cleanText(result?.scenario) || "",
      recommendation: sections.recommendation || null,
      do_now: sections.doNow || null,
      reassess_if: sections.reassessIf || null,
      evidence: evidenceLists(result),
      approval_reason: result?.approval_reason || null,
      model: result?.model || null,
      exported_at: new Date().toISOString(),
    },
    null,
    2,
  )}\n`;
}

export function briefFilename(result, extension) {
  const raw = String(result?.run_id || result?.id || "draft");
  const safe = raw.replace(/[^a-zA-Z0-9_-]+/g, "-").replace(/^-+|-+$/g, "");
  return `decision-brief-${safe || "draft"}.${extension}`;
}

export function downloadTextFile(filename, content, mimeType) {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function copyText(text) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall back to the legacy selection-based copy below.
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  let copied;
  try {
    copied = document.execCommand("copy");
  } catch {
    copied = false;
  }
  area.remove();
  return copied;
}
