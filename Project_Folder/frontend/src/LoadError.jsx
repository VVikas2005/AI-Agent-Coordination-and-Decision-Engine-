// A failed load, with the way out of it next to the message.
export default function LoadError({ message, onRetry, busy = false }) {
  return (
    <div className="load-error" role="alert">
      <span>{message}</span>
      <button type="button" onClick={onRetry} disabled={busy}>
        {busy ? "Retrying…" : "Retry"}
      </button>
    </div>
  );
}
