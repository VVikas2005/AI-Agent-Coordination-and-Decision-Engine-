import { Component } from "react";

// Shows a recovery screen instead of a blank page if rendering fails.
export default class ErrorBoundary extends Component {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <main className="page-fallback" role="alert">
        <h1>This page could not be displayed</h1>
        <p>Reload to try again. Your saved decisions are not affected.</p>
        <button type="button" onClick={() => window.location.reload()}>Reload</button>
      </main>
    );
  }
}
