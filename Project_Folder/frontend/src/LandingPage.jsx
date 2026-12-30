import { useEffect, useRef, useState } from "react";
import "./LandingPage.css";

const AGENTS = [
  {
    id: "planning",
    step: "01",
    name: "Planning Agent",
    cue: "Scope & constraints",
    focus: "Clarifies the objective, constraints, and work plan",
  },
  {
    id: "research",
    step: "02",
    name: "Research Agent",
    cue: "Evidence & unknowns",
    focus: "Organizes evidence, unknowns, and information to verify",
  },
  {
    id: "analysis",
    step: "03",
    name: "Analysis Agent",
    cue: "Options & trade-offs",
    focus: "Compares options, trade-offs, and material risks",
  },
  {
    id: "decision",
    step: "04",
    name: "Decision Agent",
    cue: "Recommendation",
    focus: "Selects a recommendation and defines decision conditions",
    decisive: true,
  },
  {
    id: "response",
    step: "05",
    name: "Response Agent",
    cue: "Decision brief",
    focus: "Turns the decision and supporting work into a clear brief",
  },
];

const SAMPLES = [
  {
    id: "supplier",
    chip: "Supplier delay",
    scenario:
      "A key supplier is three weeks late, committed orders are due in ten days, and current stock may not cover demand. Expediting is possible but the cost is unquoted.",
    agents: [
      "Objective: protect committed orders without committing unverified spend.",
      "Check on-hand stock against committed demand and confirm the revised ETA.",
      "Expedite cost and backup-supplier availability are both unknown, so a reversible check comes first.",
      "Verify stock and ETA; expedite only if a shortfall is confirmed.",
      "Draft a brief with a reversible first step and an explicit trigger.",
    ],
    brief: {
      decision: "Verify on-hand stock against committed demand before expediting.",
      reason: "A shortfall is unconfirmed and expedite pricing is unknown.",
      trigger: "Confirmed stock falls below committed demand.",
      nextStep: "Expedite the minimum quantity or qualify a backup supplier.",
      humanReview: true,
      reviewReason: "Expedite pricing and supplier ETA are not yet established.",
    },
  },
  {
    id: "budget",
    chip: "Budget overrun",
    scenario:
      "Cloud spend is projected to exceed the quarterly budget by 18% with six weeks left. The team can cut non-critical workloads, renegotiate the plan, or request extra budget.",
    agents: [
      "Objective: contain spend without degrading critical reliability.",
      "Break down spend by workload and confirm which services are on the critical path.",
      "Cutting non-critical workloads is reversible; a budget request is not guaranteed.",
      "Cut non-critical workloads first, then renegotiate if savings fall short.",
      "Draft a brief with a spend trigger and a named owner.",
    ],
    brief: {
      decision:
        "Pause non-critical workloads and re-measure spend before requesting more budget.",
      reason: "The cut is reversible and the projection is not yet verified.",
      trigger: "Savings stay under 12% after two weeks.",
      nextStep: "Renegotiate the plan or escalate a budget request with evidence.",
      humanReview: false,
      reviewReason: "",
    },
  },
  {
    id: "privacy",
    chip: "Data-privacy risk",
    scenario:
      "A vendor will process customer records and wants broad data access. The contract is ready to sign and the launch date is fixed.",
    agents: [
      "Objective: protect customer data and keep the launch on schedule.",
      "Identify which records are in scope and whether the vendor needs all of them.",
      "Least-privilege access is reversible; signing broad access is not.",
      "Limit scope to the minimum fields and require a security addendum before signing.",
      "Draft a brief with a pre-signature checklist and an escalation trigger.",
    ],
    brief: {
      decision:
        "Sign only after narrowing access to the minimum fields and adding a security addendum.",
      reason: "Broad data access is hard to reverse once the contract is signed.",
      trigger: "The vendor refuses least-privilege access or the addendum.",
      nextStep: "Escalate to legal and delay the integration, not the launch.",
      humanReview: true,
      reviewReason: "Legal exposure and data scope are high impact.",
    },
  },
];

function prefersReducedMotion() {
  return Boolean(
    typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches,
  );
}

function LandingPage({ onSignIn, theme = "dark", onToggleTheme }) {
  const [sampleIndex, setSampleIndex] = useState(0);
  const [stage, setStage] = useState(-1); // not started until Run sample is clicked
  const timers = useRef([]);
  const landingRef = useRef(null);

  useEffect(() => {
    const root = landingRef.current;
    if (!root) return undefined;
    const nodes = root.querySelectorAll("[data-reveal]");
    if (typeof IntersectionObserver === "undefined") {
      nodes.forEach((node) => node.classList.add("is-visible"));
      return undefined;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12, rootMargin: "0px 0px -40px 0px" },
    );
    nodes.forEach((node) => observer.observe(node));
    return () => observer.disconnect();
  }, []);

  useEffect(
    () => () => {
      timers.current.forEach((timer) => window.clearTimeout(timer));
    },
    [],
  );

  const sample = SAMPLES[sampleIndex];

  function runSample(index) {
    timers.current.forEach((timer) => window.clearTimeout(timer));
    timers.current = [];
    setSampleIndex(index);
    if (prefersReducedMotion()) {
      setStage(AGENTS.length);
      return;
    }
    setStage(0);
    AGENTS.forEach((_, position) => {
      timers.current.push(
        window.setTimeout(() => setStage(position + 1), 700 * (position + 1)),
      );
    });
  }

  function scrollTo(id) {
    document.getElementById(id)?.scrollIntoView({
      behavior: prefersReducedMotion() ? "auto" : "smooth",
      block: "start",
    });
  }

  return (
    <div className="landing" ref={landingRef}>
      <header className="lg-nav">
        <a
          className="brand lg-brand"
          href="#top"
          onClick={(event) => {
            event.preventDefault();
            scrollTo("top");
          }}
        >
          <span className="brand-mark" aria-hidden="true">
            <img src="/favicon.svg" alt="" />
          </span>
          <span className="brand-name">
            <strong>CogniDecision</strong>
            <span>AI coordination platform</span>
          </span>
        </a>

        <nav className="lg-nav-links" aria-label="Landing sections">
          {[
            ["how", "How it works"],
            ["demo", "Live sample"],
            ["memory", "Memory"],
            ["review", "Review"],
          ].map(([id, label]) => (
            <a
              key={id}
              href={`#${id}`}
              onClick={(event) => {
                event.preventDefault();
                scrollTo(id);
              }}
            >
              {label}
            </a>
          ))}
        </nav>

        <div className="lg-nav-actions">
          {onToggleTheme && (
            <button
              className="lg-theme-btn"
              type="button"
              onClick={onToggleTheme}
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              title={theme === "dark" ? "Light mode" : "Dark mode"}
            >
              {theme === "dark" ? (
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2" />
                  <path d="M12 20v2" />
                  <path d="m4.93 4.93 1.41 1.41" />
                  <path d="m17.66 17.66 1.41 1.41" />
                  <path d="M2 12h2" />
                  <path d="M20 12h2" />
                  <path d="m6.34 17.66-1.41 1.41" />
                  <path d="m19.07 4.93-1.41 1.41" />
                </svg>
              ) : (
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
                </svg>
              )}
            </button>
          )}
          <button className="lg-btn lg-btn-ghost lg-nav-cta" type="button" onClick={onSignIn}>
            Sign in
          </button>
        </div>
      </header>

      <div id="top" className="lg-main">
        <section className="lg-hero">
          <div className="lg-hero-bg" aria-hidden="true" />
          <div className="lg-hero-copy">
            <span className="lg-eyebrow">Multi-agent decision intelligence</span>
            <h1>
              Five agents.
              <br />
              <em>One defensible decision.</em>
            </h1>
            <p className="lg-lead">
              Drop in a complex scenario. Planning, research, analysis, decision,
              and response agents coordinate in sequence, recall past calls, and
              pause for human review before anything is published.
            </p>
            <div className="lg-cta-row">
              <button className="lg-btn lg-btn-primary" type="button" onClick={onSignIn}>
                Start a decision <span aria-hidden="true">→</span>
              </button>
              <button
                className="lg-btn lg-btn-ghost"
                type="button"
                onClick={() => scrollTo("demo")}
              >
                Watch a sample run
              </button>
            </div>
            <ul className="lg-trust">
              <li>Runs locally</li>
              <li>Memory-backed</li>
              <li>Admin approved</li>
            </ul>
          </div>

          <div className="lg-console" data-reveal aria-label="Agent orchestration preview">
            <div className="lg-console-bar">
              <span>ORCHESTRATION · RUN-8F2A</span>
              <span className="lg-live">
                <span className="lg-live-dot" aria-hidden="true" /> LIVE
              </span>
            </div>
            <div className="lg-agents">
              <span className="lg-scan" aria-hidden="true" />
              {AGENTS.map((agent) => (
                <div
                  key={agent.id}
                  className={`lg-agent${agent.decisive ? " is-decision" : ""}`}
                >
                  <span className="lg-agent-step">{agent.step}</span>
                  <span className="lg-agent-text">
                    <strong>{agent.name}</strong>
                    <small>{agent.cue}</small>
                  </span>
                  <span className="lg-agent-state" aria-hidden="true" />
                </div>
              ))}
            </div>
            <div className="lg-console-foot">
              <span>Gate</span>
              <span className="lg-gate">
                <span className="lg-live-dot is-amber" aria-hidden="true" />
                Awaiting administrator review
              </span>
            </div>
          </div>
        </section>

        <section id="how" className="lg-section">
          <div className="lg-section-head" data-reveal>
            <span className="lg-eyebrow">The pipeline</span>
            <h2>A decision, assembled in five passes.</h2>
            <p className="lg-lead">
              Each agent has one job. Outputs flow forward, so later agents build
              on verified earlier work instead of guessing.
            </p>
          </div>
          <div className="lg-role-grid">
            {AGENTS.map((agent) => (
              <article
                key={agent.id}
                className={`lg-role${agent.decisive ? " is-decision" : ""}`}
                data-reveal
              >
                <span className="lg-role-step">{agent.step}</span>
                <h3>{agent.name}</h3>
                <p>{agent.focus}.</p>
              </article>
            ))}
          </div>
        </section>

        <section id="demo" className="lg-section">
          <div className="lg-section-head" data-reveal>
            <span className="lg-eyebrow">Try it</span>
            <h2>Watch the handoff.</h2>
            <p className="lg-lead">
              Pick a scenario. The agents light up in sequence and produce a draft
              brief. This preview is canned, so nothing is sent to the server.
            </p>
          </div>

          <div className="lg-demo" data-reveal>
            <div className="lg-demo-left">
              <div className="lg-chips" role="tablist" aria-label="Sample scenarios">
                {SAMPLES.map((item, index) => (
                  <button
                    key={item.id}
                    type="button"
                    role="tab"
                    aria-selected={index === sampleIndex}
                    className={`lg-chip${index === sampleIndex ? " is-active" : ""}`}
                    onClick={() => {
                      timers.current.forEach((timer) => window.clearTimeout(timer));
                      timers.current = [];
                      setSampleIndex(index);
                      setStage(-1);
                    }}
                  >
                    {item.chip}
                  </button>
                ))}
              </div>
              <p className="lg-scenario">{sample.scenario}</p>
              <button
                className="lg-btn lg-btn-primary lg-demo-run"
                type="button"
                onClick={() => runSample(sampleIndex)}
                disabled={stage >= 0 && stage < AGENTS.length}
              >
                {stage >= 0 && stage < AGENTS.length ? "Running..." : "Run sample"}
              </button>
              <p className="lg-demo-note">Canned preview · no server call</p>
            </div>

            <div className="lg-demo-right">
              <ol className="lg-stream">
                {AGENTS.map((agent, position) => {
                  const active = position < stage;
                  return (
                    <li
                      key={agent.id}
                      className={`lg-stream-row${active ? " is-active" : ""}${
                        agent.decisive ? " is-decision" : ""
                      }`}
                    >
                      <span className="lg-stream-dot" aria-hidden="true" />
                      <span className="lg-stream-body">
                        <strong>{agent.name}</strong>
                        <small>{active ? sample.agents[position] : "Queued"}</small>
                      </span>
                    </li>
                  );
                })}
              </ol>

              {stage === AGENTS.length ? (
                <div className="lg-brief">
                  <div className="lg-brief-head">
                    <span>Decision brief</span>
                    {sample.brief.humanReview ? (
                      <span className="lg-badge is-amber">Human review: YES</span>
                    ) : (
                      <span className="lg-badge">Auto-published</span>
                    )}
                  </div>
                  <dl>
                    <div>
                      <dt>Decision</dt>
                      <dd>{sample.brief.decision}</dd>
                    </div>
                    <div>
                      <dt>Reason</dt>
                      <dd>{sample.brief.reason}</dd>
                    </div>
                    <div>
                      <dt>Trigger</dt>
                      <dd>{sample.brief.trigger}</dd>
                    </div>
                    <div>
                      <dt>Next step</dt>
                      <dd>{sample.brief.nextStep}</dd>
                    </div>
                  </dl>
                  {sample.brief.humanReview && (
                    <p className="lg-brief-review">
                      Held for review: {sample.brief.reviewReason}
                    </p>
                  )}
                </div>
              ) : stage === -1 ? (
                <div className="lg-brief lg-brief--placeholder">
                  <div className="lg-brief-head">
                    <span>Decision brief</span>
                    <span className="lg-badge">Not run yet</span>
                  </div>
                  <p className="lg-brief-review">Click "Run sample" to see the agent output.</p>
                </div>
              ) : null}
            </div>
          </div>
        </section>

        <section id="memory" className="lg-section">
          <div className="lg-split">
            <div className="lg-section-head" data-reveal>
              <span className="lg-eyebrow">Long-term memory</span>
              <h2>Every decision makes the next one sharper.</h2>
              <p className="lg-lead">
                Past runs are stored and retrieved as context for new scenarios.
                The engine shows exactly which earlier runs it reused, so a
                recommendation is never a black box.
              </p>
            </div>

            <div className="lg-memory" data-reveal>
              <div className="lg-memory-badge">Memory: used 2 previous runs</div>
              <ol className="lg-timeline">
                <li>
                  <span className="lg-timeline-id">RUN-389A…</span>
                  <strong>Supplier delay</strong>
                  <small>Expedite only after confirming a shortfall</small>
                </li>
                <li>
                  <span className="lg-timeline-id">RUN-3963…</span>
                  <strong>Budget overrun</strong>
                  <small>Cut reversible workloads before new spend</small>
                </li>
                <li className="is-current">
                  <span className="lg-timeline-id">RUN-8F2A · current</span>
                  <strong>New scenario</strong>
                  <small>Carries both prior runs as background</small>
                </li>
              </ol>
            </div>
          </div>
        </section>

        <section id="review" className="lg-section">
          <div className="lg-section-head" data-reveal>
            <span className="lg-eyebrow">Human in the loop</span>
            <h2>The AI drafts. A human decides.</h2>
            <p className="lg-lead">
              High-impact or uncertain calls are held for administrator review.
              Nothing reaches the user until a person approves the draft or
              writes the final recommendation.
            </p>
          </div>

          <div className="lg-gate-flow">
            <article className="lg-step" data-reveal>
              <span className="lg-step-num">01</span>
              <h3>AI drafts</h3>
              <p>Five agents produce a recommendation and a review assessment.</p>
            </article>
            <article className="lg-step is-decision" data-reveal>
              <span className="lg-step-num">02</span>
              <h3>Admin reviews</h3>
              <p>An administrator approves the draft or publishes a manual call.</p>
            </article>
            <article className="lg-step" data-reveal>
              <span className="lg-step-num">03</span>
              <h3>Published</h3>
              <p>The user sees the final recommendation, usually within seconds.</p>
            </article>
          </div>
        </section>

        <section className="lg-section lg-private">
          <div className="lg-section-head" data-reveal>
            <span className="lg-eyebrow">Private by design</span>
            <h2>Runs on your infrastructure.</h2>
            <p className="lg-lead">
              No third-party AI service required. The engine talks to a local
              model, keeps memory in your database, and keeps a human on the
              final call.
            </p>
          </div>

          <div className="lg-feature-grid">
            <article className="lg-feature" data-reveal>
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <rect x="7" y="7" width="10" height="10" rx="2" />
                <path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3M18 9h3M18 15h3" />
              </svg>
              <h3>Local model</h3>
              <p>Runs against Ollama on your machine, so scenarios stay private.</p>
            </article>
            <article className="lg-feature" data-reveal>
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <ellipse cx="12" cy="6" rx="7" ry="3" />
                <path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6" />
                <path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6" />
              </svg>
              <h3>MongoDB memory</h3>
              <p>History is stored and reused deliberately, with cited run IDs.</p>
            </article>
            <article className="lg-feature" data-reveal>
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M12 3l7 3v6c0 4.4-3 7.6-7 9-4-1.4-7-4.6-7-9V6z" />
                <path d="M9 12l2 2 4-4" />
              </svg>
              <h3>Admin gate</h3>
              <p>Uncertain or high-impact decisions wait for a human sign-off.</p>
            </article>
          </div>
        </section>

        <section className="lg-final">
          <div className="lg-final-inner" data-reveal>
            <span className="lg-eyebrow">Ready when you are</span>
            <h2>
              Bring a messy decision.
              <br />
              <em>Leave with a clear brief.</em>
            </h2>
            <button className="lg-btn lg-btn-primary" type="button" onClick={onSignIn}>
              Sign in to the decision room <span aria-hidden="true">→</span>
            </button>
          </div>
        </section>
      </div>

      <footer className="lg-footer">
        <span className="brand lg-footer-brand">
          <span className="brand-mark" aria-hidden="true">
            <img src="/favicon.svg" alt="" />
          </span>
          <span className="brand-name">
            <strong>CogniDecision</strong>
            <span>AI coordination platform</span>
          </span>
        </span>
        <p>Local-first AI coordination · Ollama · MongoDB</p>
        <span>© {new Date().getFullYear()} CogniDecision</span>
      </footer>
    </div>
  );
}

export default LandingPage;
