import { Menu, Search, Bell, Sun, Moon, LogOut } from "lucide-react";

const PAGE_META = {
  dashboard: { title: "Dashboard", crumb: "Overview" },
  workspace: { title: "AI Workspace", crumb: "Workspace" },
  agents: { title: "Agent Monitoring", crumb: "Agents" },
  workflow: { title: "Workflow Tracking", crumb: "Workflow" },
  results: { title: "Precision Results", crumb: "Results" },
  quality: { title: "Quality Analysis", crumb: "Quality" },
  history: { title: "History", crumb: "History" },
};

export default function AppTopbar({
  activePage,
  backendStatus,
  theme,
  onToggleTheme,
  currentUser,
  onLogout,
  onOpenMobileNav,
  onSearch,
  searchValue,
  onSearchChange,
}) {
  const meta = PAGE_META[activePage] || { title: "Workspace", crumb: "Workspace" };
  return (
    <header className="sa-topbar">
      <div className="sa-topbar-left">
        <button type="button" className="sa-mobile-menu" onClick={onOpenMobileNav} aria-label="Open menu">
          <Menu size={18} />
        </button>
        <div className="sa-topbar-title-wrap">
          <div className="sa-breadcrumbs">
            <span>CogniDecision</span>
            <span className="sa-breadcrumb-sep">/</span>
            <span className="sa-breadcrumb-current">{meta.crumb}</span>
          </div>
          <h1 className="sa-page-title">{meta.title}</h1>
        </div>
      </div>

      <div className="sa-topbar-right">
        <form className="sa-topbar-search" onSubmit={(e) => { e.preventDefault(); onSearch?.(); }} role="search">
          <Search size={15} className="sa-search-icon" />
          <input
            type="search"
            placeholder="Search history..."
            value={searchValue}
            onChange={(e) => onSearchChange?.(e.target.value)}
            aria-label="Search history"
          />
        </form>

        <div
          className={`sa-status-pill sa-status-pill--${backendStatus}`}
          role="status"
          title={backendStatus === "online" ? "Backend connected" : backendStatus === "checking" ? "Connecting" : "Backend unavailable"}
        >
          <span className="sa-status-dot" aria-hidden="true" />
          <span className="sa-status-text">
            {backendStatus === "checking" ? "Connecting" : backendStatus === "online" ? "Connected" : "Offline"}
          </span>
        </div>

        <button type="button" className="sa-icon-btn" aria-label="Notifications" title="Notifications">
          <Bell size={17} />
          {backendStatus === "offline" && <span className="sa-notif-dot" />}
        </button>

        <button
          type="button"
          className="sa-icon-btn sa-theme-btn"
          onClick={onToggleTheme}
          aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          title={theme === "dark" ? "Light mode" : "Dark mode"}
        >
          {theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}
        </button>

        <div className="sa-user-menu">
          <div className="sa-avatar" aria-hidden="true">{(currentUser?.username || "U").slice(0, 1).toUpperCase()}</div>
          <div className="sa-user-meta">
            <span className="sa-user-name">{currentUser?.username || "User"}</span>
            <span className="sa-user-role">{currentUser?.role || "member"}</span>
          </div>
          <button type="button" className="sa-signout-btn" onClick={onLogout} title="Sign out">
            <LogOut size={14} />
            <span>Sign out</span>
          </button>
        </div>
      </div>
    </header>
  );
}
