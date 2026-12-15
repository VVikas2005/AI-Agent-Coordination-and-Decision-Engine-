import { useState } from "react";
import {
  briefFilename,
  buildJsonBrief,
  buildMarkdownBrief,
  copyText,
  downloadTextFile,
} from "./briefExportUtils";

function BriefExport({ result }) {
  const [message, setMessage] = useState("");

  async function handleCopy() {
    try {
      const copied = await copyText(buildMarkdownBrief(result));
      setMessage(
        copied ? "Brief copied to clipboard." : "Copy failed — use a download instead.",
      );
    } catch {
      setMessage("Copy failed — use a download instead.");
    }
  }

  function handleDownloadMarkdown() {
    downloadTextFile(
      briefFilename(result, "md"),
      buildMarkdownBrief(result),
      "text/markdown;charset=utf-8",
    );
    setMessage("Markdown file downloaded.");
  }

  function handleDownloadJson() {
    downloadTextFile(
      briefFilename(result, "json"),
      buildJsonBrief(result),
      "application/json;charset=utf-8",
    );
    setMessage("JSON file downloaded.");
  }

  return (
    <section className="brief-export" aria-label="Export decision brief">
      <div className="brief-export-head">
        <div>
          <span className="step-label">TAKE IT WITH YOU</span>
          <h3>Export this brief</h3>
        </div>
        <span className="brief-export-meta">Ready to share</span>
      </div>
      <div className="brief-export-actions">
        <button type="button" className="brief-export-btn" onClick={handleCopy}>
          Copy as Markdown
        </button>
        <button
          type="button"
          className="brief-export-btn"
          onClick={handleDownloadMarkdown}
        >
          Download .md
        </button>
        <button
          type="button"
          className="brief-export-btn"
          onClick={handleDownloadJson}
        >
          Download JSON
        </button>
      </div>
      {message ? (
        <p className="brief-export-message" role="status">
          {message}
        </p>
      ) : null}
    </section>
  );
}

export default BriefExport;
