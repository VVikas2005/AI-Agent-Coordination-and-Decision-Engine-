import { StrictMode, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'
import ErrorBoundary from './ErrorBoundary.jsx'

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <ErrorBoundary>
      <Suspense fallback={<p className="page-fallback" role="status">Loading…</p>}>
        <App />
      </Suspense>
    </ErrorBoundary>
  </StrictMode>,
)
