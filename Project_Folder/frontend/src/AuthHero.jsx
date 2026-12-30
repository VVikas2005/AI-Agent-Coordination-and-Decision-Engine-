import { motion, useReducedMotion } from "framer-motion";
import "./AuthHero.css";

const CORE = { x: 260, y: 218 };

const AGENTS = [
  {
    id: "planning",
    step: "01",
    name: "Planning",
    cue: "Scope & constraints",
    x: 92,
    y: 128,
    tilt: -1.4,
  },
  {
    id: "research",
    step: "02",
    name: "Research",
    cue: "Evidence & unknowns",
    x: 260,
    y: 52,
    tilt: 0.7,
  },
  {
    id: "analysis",
    step: "03",
    name: "Analysis",
    cue: "Options & trade-offs",
    x: 428,
    y: 128,
    tilt: 1.4,
  },
  {
    id: "decision",
    step: "04",
    name: "Decision",
    cue: "Recommendation",
    x: 365,
    y: 340,
    tilt: -0.7,
  },
  {
    id: "response",
    step: "05",
    name: "Response",
    cue: "Decision brief",
    x: 155,
    y: 340,
    tilt: 1,
  },
];

const SEQUENCE = [...AGENTS, AGENTS[0]];
const PERIMETER = SEQUENCE.slice(0, -1).reduce((path, node, index) => {
  const next = SEQUENCE[index + 1];
  const midX = (node.x + next.x) / 2;
  const midY = (node.y + next.y) / 2;
  const dx = midX - CORE.x;
  const dy = midY - CORE.y;
  const length = Math.hypot(dx, dy) || 1;
  const offset = 16;
  const controlX = midX + (dx / length) * offset;
  const controlY = midY + (dy / length) * offset;
  return `${path} Q ${controlX.toFixed(1)} ${controlY.toFixed(1)} ${next.x} ${next.y}`;
}, `M ${AGENTS[0].x} ${AGENTS[0].y}`);

function BrandMark() {
  return (
    <a
      className="au-logo"
      href="#"
      aria-label="CogniDecision"
      onClick={(event) => event.preventDefault()}
    >
      <span className="au-logo-mark" aria-hidden="true">
        <img src="/favicon.svg" alt="" />
      </span>
      <span className="au-logo-text">
        <strong>CogniDecision</strong>
        <span>AI coordination platform</span>
      </span>
    </a>
  );
}

function MultiAgentIllustration({ reducedMotion }) {
  const reveal = (delay) =>
    reducedMotion
      ? { duration: 0 }
      : { duration: 0.65, delay, ease: [0.22, 1, 0.36, 1] };

  return (
    <div className="au-hero-stage" aria-hidden="true">
      <div className="au-hero-aura" />

      <svg
        className="au-hero-orbits"
        viewBox="0 0 520 440"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <linearGradient id="auHeroOrbit" x1="40" y1="80" x2="470" y2="360" gradientUnits="userSpaceOnUse">
            <stop stopColor="#7C88F0" stopOpacity="0.05" />
            <stop offset="0.45" stopColor="#A5AEF6" stopOpacity="0.52" />
            <stop offset="1" stopColor="#4652C4" stopOpacity="0.08" />
          </linearGradient>
          <linearGradient id="auHeroLink" x1="260" y1="218" x2="390" y2="340" gradientUnits="userSpaceOnUse">
            <stop stopColor="#EEF0FF" stopOpacity="0.62" />
            <stop offset="1" stopColor="#5965D8" stopOpacity="0.18" />
          </linearGradient>
          <linearGradient id="auHeroPerimeter" x1="128" y1="62" x2="392" y2="336" gradientUnits="userSpaceOnUse">
            <stop stopColor="#7C88F0" stopOpacity="0.28" />
            <stop offset="0.5" stopColor="#EEF0FF" stopOpacity="0.42" />
            <stop offset="1" stopColor="#7C88F0" stopOpacity="0.24" />
          </linearGradient>
          <filter id="auHeroGlow" x="-60%" y="-60%" width="220%" height="220%">
            <feGaussianBlur stdDeviation="3.2" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Depth rings */}
        <ellipse
          cx="260"
          cy="218"
          rx="208"
          ry="82"
          transform="rotate(-18 260 218)"
          stroke="url(#auHeroOrbit)"
          strokeWidth="1"
        />
        <ellipse
          cx="260"
          cy="218"
          rx="186"
          ry="70"
          transform="rotate(24 260 218)"
          stroke="url(#auHeroOrbit)"
          strokeWidth="0.9"
          strokeOpacity="0.7"
        />
        <circle
          cx="260"
          cy="218"
          r="112"
          stroke="#D9DEFA"
          strokeOpacity="0.12"
          strokeDasharray="2 7"
        />

        <motion.ellipse
          cx="260"
          cy="218"
          rx="222"
          ry="92"
          transform="rotate(-18 260 218)"
          stroke="#EEF0FF"
          strokeOpacity="0.48"
          strokeWidth="1.35"
          strokeDasharray="54 420 22 420"
          strokeLinecap="round"
          style={{ transformOrigin: "260px 218px", transformBox: "view-box" }}
          animate={reducedMotion ? undefined : { rotate: 360 }}
          transition={{ duration: 46, repeat: Infinity, ease: "linear" }}
        />

        {/* Agent-to-agent perimeter and core connections */}
        <motion.path
          d={PERIMETER}
          stroke="url(#auHeroPerimeter)"
          strokeWidth="1.15"
          strokeDasharray="5 7"
          animate={reducedMotion ? undefined : { strokeDashoffset: [0, -48] }}
          transition={{ duration: 9, repeat: Infinity, ease: "linear" }}
        />

        {AGENTS.map((node) => (
          <g key={`link-${node.id}`}>
            <line
              x1={CORE.x}
              y1={CORE.y}
              x2={node.x}
              y2={node.y}
              stroke="url(#auHeroLink)"
              strokeWidth="1.2"
            />
            <circle cx={node.x} cy={node.y} r="3.4" fill="#7C88F0" filter="url(#auHeroGlow)" />
          </g>
        ))}

        {/* Subtle travelling energy pulses */}
        {!reducedMotion &&
          AGENTS.map((node, index) => (
            <motion.circle
              key={`pulse-${node.id}`}
              r="2.4"
              fill="#EEF0FF"
              filter="url(#auHeroGlow)"
              initial={{ cx: CORE.x, cy: CORE.y, opacity: 0 }}
              animate={{
                cx: [CORE.x, node.x, CORE.x],
                cy: [CORE.y, node.y, CORE.y],
                opacity: [0, 0.95, 0],
              }}
              transition={{
                duration: 5.4,
                delay: index * 1.05,
                repeat: Infinity,
                ease: "easeInOut",
              }}
            />
          ))}
      </svg>

      {/* Central 3D glass decision core */}
      <div className="au-hero-core-anchor">
        <motion.div
          className="au-hero-core"
          initial={reducedMotion ? false : { opacity: 0, scale: 0.88 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={reveal(0.25)}
        >
          <motion.div
            className="au-hero-core-halo"
            animate={reducedMotion ? undefined : { scale: [1, 1.09, 1], opacity: [0.55, 0.82, 0.55] }}
            transition={{ duration: 6, repeat: Infinity, ease: "easeInOut" }}
          />
          <div className="au-hero-core-ring" />
          <div className="au-hero-core-glass">
            <strong>5 AGENTS</strong>
          </div>
        </motion.div>
      </div>

      {/* Five glassmorphic agent nodes */}
      {AGENTS.map((agent, index) => (
        <div
          key={agent.id}
          className={`au-hero-node au-hero-node--${agent.id}`}
          style={{ left: `${(agent.x / 520) * 100}%`, top: `${(agent.y / 440) * 100}%` }}
        >
          <motion.div
            className="au-hero-node-card"
            initial={reducedMotion ? false : { opacity: 0, y: 10, scale: 0.94 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            transition={reveal(0.38 + index * 0.09)}
          >
            <motion.div
              className="au-hero-node-inner"
              style={{ "--au-node-tilt": `${agent.tilt}deg` }}
              animate={reducedMotion ? undefined : { y: [0, -5, 0] }}
              transition={{
                duration: 6.5 + index * 0.6,
                delay: index * 0.55,
                repeat: Infinity,
                ease: "easeInOut",
              }}
            >
              <span className="au-hero-node-step">{agent.step}</span>
              <span className="au-hero-node-copy">
                <strong>{agent.name}</strong>
                <small>{agent.cue}</small>
              </span>
            </motion.div>
          </motion.div>
        </div>
      ))}
    </div>
  );
}

export default function AuthHero({ onBack, theme = "dark", onToggleTheme }) {
  const reducedMotion = useReducedMotion();
  const reveal = (delay) =>
    reducedMotion
      ? { duration: 0 }
      : { duration: 0.6, delay, ease: [0.22, 1, 0.36, 1] };

  return (
    <aside className="au-brand">
      <div className="au-brand-head">
        <div className="au-brand-head-actions">
          {onBack && (
          <button type="button" className="au-back" onClick={onBack}>
            <span aria-hidden="true">←</span> Back to overview
          </button>
          )}
          {onToggleTheme && (
            <button
              type="button"
              className="au-theme-btn"
              onClick={onToggleTheme}
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              title={theme === "dark" ? "Light mode" : "Dark mode"}
            >
              {theme === "dark" ? (
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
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
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
                </svg>
              )}
            </button>
          )}
        </div>
        <BrandMark />
      </div>

      <div className="au-brand-body">
        <motion.div
          className="au-hero-copy"
          initial={reducedMotion ? false : { opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={reveal(0.05)}
        >
          <span className="au-eyebrow">Multi-agent decision intelligence</span>
          <h2 className="au-brand-title">
            Think smarter.
            <br />
            <em>Decide better.</em>
          </h2>
          <p className="au-brand-lead">
            Five specialist agents plan, research, analyse and draft a
            recommendation — then a human approves it before anything is
            published.
          </p>
        </motion.div>

        <div className="au-hero-visual" aria-hidden="true">
          <MultiAgentIllustration reducedMotion={reducedMotion} />
        </div>
      </div>

      <p className="au-brand-foot">
        Local-first · Ollama · MongoDB memory
      </p>
    </aside>
  );
}

