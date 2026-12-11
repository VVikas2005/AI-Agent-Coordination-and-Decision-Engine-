import { useEffect, useState } from "react";
import "./App.css";

const API_URL = "http://127.0.0.1:8000";

function App() {
  const [backendStatus, setBackendStatus] = useState("Checking backend...");
  const [llmConfigured, setLlmConfigured] = useState(false);
  const [provider, setProvider] = useState("anthropic");
  const [request, setRequest] = useState("");
  const [workflow, setWorkflow] = useState(null);
  const [error, setError] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const providerName =
    provider === "anthropic"
      ? "Claude"
      : provider === "ollama"
        ? "Ollama"
        : "AI provider";

  useEffect(() => {
    fetch(`${API_URL}/health`)
      .then((response) => {
        if (!response.ok) {
          throw new Error("Backend health check failed");
        }
        return response.json();
      })
      .then((data) => {
        setLlmConfigured(data.llm_configured);
        setProvider(data.llm_provider);
        setBackendStatus(data.message);
      })
      .catch(() => {
        setLlmConfigured(false);
        setBackendStatus("Backend connection failed");
      });
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setWorkflow(null);
    setIsSubmitting(true);

    try {
      const response = await fetch(`${API_URL}/api/workflows/run`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ request }),
      });
      const data = await response.json();

      if (!response.ok) {
        const detail = Array.isArray(data.detail)
          ? data.detail.map((item) => item.msg).join(" ")
          : data.detail;
        throw new Error(detail || "Workflow request failed.");
      }

      setWorkflow(data);
    } catch (submitError) {
      setError(
        submitError.message ||
          "Could not reach the backend. Check that the API is running.",
      );
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="app-shell">
      <header className="page-header">
        <p className="eyebrow">AI AGENT PLATFORM - {providerName.toUpperCase()}</p>
        <h1>Coordination &amp; Decision Engine</h1>
        <p className="intro">
          {providerName} coordinates planning, research, analysis, and decision
          stages.
        </p>
        <p className="backend-status" role="status">
          <span
            className={
              llmConfigured ? "status-dot is-online" : "status-dot"
            }
          />
          {backendStatus}
        </p>
        {!llmConfigured && (
          <p className="setup-hint">
            {provider === "anthropic" ? (
              <>
                Add your Anthropic API key as <code>ANTHROPIC_API_KEY</code> in
                the backend <code>.env</code> file, then restart the backend.
              </>
            ) : (
              <>
                Start Ollama and download the configured model, then refresh
                this page.
              </>
            )}
          </p>
        )}
      </header>

      <section className="workflow-panel" aria-labelledby="workflow-heading">
        <h2 id="workflow-heading">Start a workflow</h2>
        <form onSubmit={handleSubmit}>
          <label htmlFor="business-request">Business objective</label>
          <textarea
            id="business-request"
            value={request}
            onChange={(event) => setRequest(event.target.value)}
            placeholder="For example: Improve the customer onboarding process"
            maxLength={2000}
            required
            rows={4}
          />
          <p className="local-model-note">
            Requests are sent to the configured AI provider. With Anthropic,
            request data is sent to Anthropic's API.
          </p>
          <div className="form-footer">
            <span>{request.length}/2000 characters</span>
            <button
              type="submit"
              disabled={isSubmitting || !request.trim() || !llmConfigured}
            >
              {isSubmitting
                ? "Running workflow..."
                : `Run ${providerName} workflow`}
            </button>
          </div>
        </form>
        {error && (
          <p className="error-message" role="alert">
            {error}
          </p>
        )}
      </section>

      {workflow && (
        <section className="result-panel" aria-labelledby="result-heading">
          <div className="result-heading">
            <div>
              <p className="eyebrow">WORKFLOW {workflow.workflow_id}</p>
              <h2 id="result-heading">Recommendation</h2>
            </div>
            <span className="demo-badge">
              {workflow.mode.toUpperCase()} - {workflow.status}
            </span>
          </div>
          <p className="recommendation">{workflow.recommendation}</p>

          <h3>Agent activity</h3>
          <ol className="agent-steps">
            {workflow.steps.map((step) => (
              <li key={step.agent}>
                <div className="step-heading">
                  <strong>{step.agent}</strong>
                  <span>{step.status}</span>
                </div>
                <p>{step.detail}</p>
              </li>
            ))}
          </ol>
          <p className="limitations">{workflow.limitations}</p>
        </section>
      )}
    </main>
  );
}

export default App;
