import {
  LayoutDashboard,
  Sparkles,
  Bot,
  GitBranch,
  FileCheck2,
  BarChart3,
  History,
  ChevronLeft,
  ChevronRight,
  Cpu,
} from "lucide-react";

const NAV = [
  { id: "dashboard", label: "Dashboard", Icon: LayoutDashboard },
  { id: "workspace", label: "AI Workspace", Icon: Sparkles },
  { id: "agents", label: "Agent Monitoring", Icon: Bot },
  { id: "workflow", label: "Workflow Tracking", Icon: GitBranch },
  { id: "results", label: "Precision Results", Icon: FileCheck2 },
  { id: "quality", label: "Quality Analysis", Icon: BarChart3 },
  { id: "history", label: "History", Icon: History },
];

export default function AppSidebar({ activePage, onNavigate, collapsed, onToggle, mobileOpen, onCloseMobile, historyCount }) {
  return (
    <>
      <div className={`sa-sidebar-overlay${mobileOpen ? " is-open" : ""}`} onClick={onCloseMobile} aria-hidden="true" />
      <aside className={`sa-sidebar${collapsed ? " is-collapsed" : ""}${mobileOpen ? " is-mobile-open" : ""}`}>
        <div className="sa-sidebar-top">
          <div className="sa-brand" title="CogniDecision — AI Agent Coordination & Decision Engine">
            <div className="sa-brand-mark" aria-hidden="true">
              <Cpu size={20} strokeWidth={2} />
            </div>
            {!collapsed && (
              <div className="sa-brand-text">
                <span className="sa-brand-name">CogniDecision</span>
                <span className="sa-brand-sub">AI Orchestration</span>
              </div>
            )}
          </div>
          <button
            type="button"
            className="sa-sidebar-toggle"
            onClick={onToggle}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          </button>
        </div>

        <nav className="sa-nav" aria-label="Main navigation">
          {!collapsed && <p className="sa-nav-section">PLATFORM</p>}
          {NAV.map((item) => {
            const NavIcon = item.Icon;
            const isActive = activePage === item.id;
            return (
              <button
                key={item.id}
                type="button"
                className={`sa-nav-item${isActive ? " is-active" : ""}`}
                onClick={() => {
                  onNavigate(item.id);
                  onCloseMobile();
                }}
                aria-current={isActive ? "page" : undefined}
                title={collapsed ? item.label : undefined}
              >
                <span className="sa-nav-icon">
                  <NavIcon size={18} strokeWidth={isActive ? 2.2 : 1.85} />
                </span>
                {!collapsed && <span className="sa-nav-label">{item.label}</span>}
                {!collapsed && item.id === "history" && historyCount > 0 && (
                  <span className="sa-nav-badge">{historyCount}</span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="sa-sidebar-foot">
          {!collapsed ? (
            <div className="sa-sidebar-note">
              <span className="sa-sidebar-note-dot" />
              <span>Multi-agent engine ready</span>
            </div>
          ) : (
            <span className="sa-sidebar-note-dot" title="Multi-agent engine ready" />
          )}
        </div>
      </aside>
    </>
  );
}
