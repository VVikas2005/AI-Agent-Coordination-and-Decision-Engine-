import { useEffect, useState } from "react";
import "./App.css";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function readJson(response) {
  const payload = await response.json();
  if (!response.ok) {
    const message =
      typeof payload.detail === "string"
        ? payload.detail
        : `Request failed with status ${response.status}.`;
    throw new Error(message);
  }
  return payload;
}

function errorMessage(error) {
  return error instanceof Error ? error.message : "An unexpected error occurred.";
}

function App() {
  const [scenario, setScenario] = useState("");
  const [agents, setAgents] = useState([]);
  const [result, setResult] = useState(null);
  const [showAllAgents, setShowAllAgents] = useState(false);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [error, setError] = useState("");
  const [backendStatus, setBackendStatus] = useState("checking");
  const [backendMessage, setBackendMessage] = useState("");

  useEffect(() => {
    let isCurrent = true;

    async function loadWorkspace() {
      try {
        const [healthResponse, agentsResponse] = await Promise.all([
          fetch(`${API_BASE_URL}/health`),
          fetch(`${API_BASE_URL}/api/agents`),
        ]);
        const [health, availableAgents] = await Promise.all([
          readJson(healthResponse),
          readJson(agentsResponse),
        ]);

        if (isCurrent) {
          setBackendStatus("online");
          setBackendMessage(health.message);
          setAgents(availableAgents);
        }
      } catch (loadError) {
        if (isCurrent) {
          setBackendStatus("offline");
          setBackendMessage(errorMessage(loadError));
        }
      }
    }

    loadWorkspace();
    return () => {
      isCurrent = false;
    };
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();
    const submittedScenario = scenario.trim();
    if (!submittedScenario || isAnalyzing) return;

    setError("");
    setResult(null);
    setShowAllAgents(false);
    setIsAnalyzing(true);

    try {
      const response = await fetch(`${API_BASE_URL}/api/scenarios/analyze`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scenario: submittedScenario }),
      });
      setResult(await readJson(response));
    } catch (analysisError) {
      setError(errorMessage(analysisError));
    } finally {
      setIsAnalyzing(false);
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <a className="brand" href="#" aria-label="Decision Engine home">
          <span className="brand-mark" aria-hidden="true">
            D
          </span>
          <span className="brand-name">
            <strong>Decision Engine</strong>
            <span>AI coordination platform</span>
          </span>
        </a>
        <div
          className={`connection-status connection-status--${backendStatus}`}
          role="status"
        >
          <span className="status-dot" aria-hidden="true" />
          {backendStatus === "checking"
            ? "Connecting"
            : backendStatus === "online"
              ? "Backend connected"
              : "Backend unavailable"}
        </div>
      </header>

      <main className="workspace">
        <section className="intro">
          <div className="eyebrow">
            <span className="eyebrow-line" />
            ENTERPRISE SCENARIO ANALYSIS
          </div>
          <h1>
            Better decisions,
            <br />
            <span>from every angle.</span>
          </h1>
          <p>
            Describe the decision in front of you. Planning, research, analysis,
            decision, and response generation build on one another to create a
            clear decision brief.
          </p>
        </section>

        <div className="workspace-grid">
          <section className="panel scenario-panel">
            <div className="panel-heading">
              <div>
                <span className="step-label">01 / YOUR SCENARIO</span>
                <h2>What are you deciding?</h2>
              </div>
              <span className="panel-icon" aria-hidden="true">
                +
              </span>
            </div>
            <p className="panel-description">
              Include the goal, constraints, timeline, and any important
              stakeholders.
            </p>

            <form onSubmit={handleSubmit}>
              <label className="field-label" htmlFor="scenario">
                Scenario details
              </label>
              <textarea
                id="scenario"
                name="scenario"
                rows="8"
                maxLength="4000"
                placeholder="For example: Our main supplier has warned us that a critical component may be delayed by four weeks. We have limited backup stock and a product launch scheduled next month..."
                value={scenario}
                onChange={(event) => {
                  setScenario(event.target.value);
                  setResult(null);
                  setError("");
                }}
                disabled={isAnalyzing}
                required
              />
              <div className="input-meta">
                <span>Be specific. The agents will flag missing information.</span>
                <span>{scenario.length}/4000</span>
              </div>
              <button
                className="submit-button"
                type="submit"
                disabled={
                  isAnalyzing || scenario.trim().length < 3 || agents.length !== 5
                }
              >
                {isAnalyzing ? (
                  <>
                    <span className="button-spinner" aria-hidden="true" />
                    Analyzing with five agents
                  </>
                ) : (
                  <>
                    Get recommendation
                    <span aria-hidden="true">&rarr;</span>
                  </>
                )}
              </button>
            </form>
          </section>

          <section
            className="panel result-panel"
            aria-live="polite"
            aria-busy={isAnalyzing}
          >
            <div className="panel-heading result-heading">
              <div>
                <span className="step-label">02 / DECISION BRIEF</span>
                <h2>Recommendation</h2>
              </div>
              {result && (
                <span className="model-badge">
                  Ollama / {result.model}
                </span>
              )}
            </div>

            {isAnalyzing ? (
              <div className="progress-state">
                <span className="large-spinner" aria-hidden="true" />
                <h3>Five perspectives, one clear direction.</h3>
                <p>
                  Each agent is building on the previous stage. The Response
                  Generation Agent will prepare the final decision brief.
                </p>
                <div className="progress-steps">
                  <span>Planning</span>
                  <span>Research</span>
                  <span>Analysis</span>
                  <span>Decision</span>
                  <span>Response generation</span>
                </div>
              </div>
            ) : error ? (
              <div className="error-state" role="alert">
                <span className="error-mark" aria-hidden="true">
                  !
                </span>
                <div>
                  <h3>Analysis could not be completed</h3>
                  <p>{error}</p>
                  {backendStatus === "offline" && backendMessage && (
                    <p className="error-hint">{backendMessage}</p>
                  )}
                </div>
              </div>
            ) : result ? (
              <div className="analysis-result">
                <article className="recommendation-card">
                  <span className="result-label">FINAL AGENT RESPONSE</span>
                  <p>{result.recommendation}</p>
                </article>
                <button
                  className="agent-output-toggle"
                  type="button"
                  aria-expanded={showAllAgents}
                  aria-controls="agent-output-details"
                  onClick={() => setShowAllAgents((isVisible) => !isVisible)}
                >
                  <span>
                    {showAllAgents
                      ? "Hide all agent outputs"
                      : "Show outputs from all 5 agents"}
                  </span>
                  <span aria-hidden="true">{showAllAgents ? "-" : "+"}</span>
                </button>
                <div
                  className="agent-output-details"
                  id="agent-output-details"
                  hidden={!showAllAgents}
                >
                  <div className="agent-results-heading">
                    <h3>All agent outputs</h3>
                    <span>{result.agents.length} agents</span>
                  </div>
                  <div className="agent-results">
                    {result.agents.map((agent, index) => (
                      <article className="agent-result" key={agent.id}>
                        <div className="agent-result-title">
                          <span className="agent-number">0{index + 1}</span>
                          <div>
                            <h4>{agent.name}</h4>
                            <p>{agent.focus}</p>
                          </div>
                        </div>
                        <p className="agent-analysis">{agent.analysis}</p>
                      </article>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              <div className="empty-state">
                <div className="orbit" aria-hidden="true">
                  <span className="orbit-core">5</span>
                  <span className="orbit-node orbit-node--one" />
                  <span className="orbit-node orbit-node--two" />
                  <span className="orbit-node orbit-node--three" />
                  <span className="orbit-node orbit-node--four" />
                  <span className="orbit-node orbit-node--five" />
                </div>
                <h3>Your decision brief starts here.</h3>
                <p>
                  Submit a scenario to see five agents pass their findings
                  through a coordinated workflow.
                </p>
                <div className="empty-meta">
                  <span className="empty-meta-dot" />
                  {backendStatus === "online"
                    ? backendMessage
                    : backendStatus === "checking"
                      ? "Checking the local backend..."
                      : "Start the backend to analyze scenarios."}
                </div>
              </div>
            )}
          </section>
        </div>

        <section className="agent-roster" aria-labelledby="agents-heading">
          <div className="roster-header">
            <div>
              <span className="step-label">THE REVIEW TEAM</span>
              <h2 id="agents-heading">Five agents. One decision.</h2>
            </div>
            <span className="roster-caption">Powered by local Ollama</span>
          </div>
          {agents.length === 5 ? (
            <div className="roster-grid">
              {agents.map((agent, index) => (
                <article className="roster-card" key={agent.id}>
                  <span className="roster-number">0{index + 1}</span>
                  <h3>{agent.name}</h3>
                  <p>{agent.focus}</p>
                </article>
              ))}
            </div>
          ) : (
            <p className="roster-message">
              {backendStatus === "offline"
                ? "The analyst team could not be loaded. Check the backend connection."
                : "Loading the analyst team..."}
            </p>
          )}
        </section>

        <footer className="footer">
          <span>AI Agent Coordination &amp; Decision Engine</span>
          <span>Decision support only. Verify critical assumptions.</span>
        </footer>
      </main>
    </div>
  );
}

export default App;
