import { useState } from "react";
import { buildScenarioText } from "./templateCatalog";

function TemplateFields({ template, values, onChange, onBuild, disabled }) {
  const [touched, setTouched] = useState(false);
  const missingRequired = template.fields.some(
    (field) => field.required && !String(values[field.key] || "").trim(),
  );

  function update(key, value) {
    onChange({ ...values, [key]: value });
  }

  function build() {
    setTouched(true);
    if (missingRequired) return;
    onBuild(buildScenarioText(template, values));
  }

  return (
    <div className="template-fields">
      <div className="template-fields-head">
        <div>
          <span className="step-label">GUIDED INPUT</span>
          <h3>{template.label}</h3>
        </div>
        <span className="template-fields-hint">{template.hint}</span>
      </div>
      <div className="template-field-grid">
        {template.fields.map((field) => (
          <label
            className={`template-field${field.required ? " is-required" : ""}`}
            key={field.key}
          >
            <span className="template-field-label">
              {field.label}
              {field.required ? <em> required</em> : <em> optional</em>}
            </span>
            <input
              type="text"
              value={values[field.key] || ""}
              placeholder={field.placeholder}
              onChange={(event) => update(field.key, event.target.value)}
              disabled={disabled}
            />
          </label>
        ))}
      </div>
      <div className="template-fields-footer">
        <button
          type="button"
          className="template-build-btn"
          onClick={build}
          disabled={disabled || missingRequired}
        >
          Build &amp; analyze <span aria-hidden="true">&rarr;</span>
        </button>
        <span className="template-build-note">
          {touched && missingRequired
            ? "Fill in the required fields first."
            : "Runs the five agents now. The text stays editable so you can refine and rerun."}
        </span>
      </div>
    </div>
  );
}

export default TemplateFields;
