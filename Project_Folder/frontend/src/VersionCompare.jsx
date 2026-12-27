import { useState } from "react";
import { ACTION_LABELS, compareVersions } from "./decisionData";

const name = (v) => `Version ${v.version}: ${ACTION_LABELS[v.action] || v.action}`;

// Any two stored versions of one review. Defaults to the latest change.
export default function VersionCompare({ versions }) {
  const [picked, setPicked] = useState({});
  if (versions.length < 2) return null;
  const find = (number, fallback) => versions.find((v) => v.version === number) || fallback;
  const before = find(picked.from, versions.at(-2));
  const after = find(picked.to, versions.at(-1));

  const select = (label, field, value) => (
    <label>
      {label}
      <select value={value} onChange={(e) => setPicked({ ...picked, [field]: Number(e.target.value) })}>
        {versions.map((v) => <option key={v.version} value={v.version}>{name(v)}</option>)}
      </select>
    </label>
  );

  return (
    <div className="version-compare" role="group" aria-label="Compare versions">
      <h4>Compare versions</h4>
      <div className="version-compare-pickers">
        {select("From", "from", before.version)}
        {select("To", "to", after.version)}
      </div>
      {before.version === after.version ? (
        <p>Choose two different versions.</p>
      ) : (
        compareVersions(before, after).map((part) => (
          <div key={part.title}>
            <h5>{part.title}</h5>
            {!part.added.length && !part.removed.length ? (
              <p>No change.</p>
            ) : (
              <ul>
                {part.removed.map((v, i) => <li className="is-removed" key={`r${i}`}>Removed: {v}</li>)}
                {part.added.map((v, i) => <li className="is-added" key={`a${i}`}>Added: {v}</li>)}
              </ul>
            )}
          </div>
        ))
      )}
    </div>
  );
}
