import { useEffect, useState } from "react";
import { askAssistant, BACKEND_MODE, getInsights } from "./api.js";

export function RunHistory({ runs, busy, error, onOpen, onRefresh }) {
  return (
    <section className="panel run-history">
      <div className="panel-heading">
        <div>
          <h3>Saved runs</h3>
          <p>
            {BACKEND_MODE === "demo"
              ? "Practice runs stay available until the local practice server stops."
              : BACKEND_MODE === "aws-local"
                ? "Runs are saved in AWS and remain available after the local servers stop."
              : "Reopen a previous upload without recalculating it."}
          </p>
        </div>
        <button
          className="button secondary"
          disabled={busy}
          onClick={onRefresh}
        >
          Refresh runs
        </button>
      </div>
      {error && (
        <p className="history-error" role="alert">
          {error}
        </p>
      )}
      <div className="history-list">
        {runs.length ? (
          runs.map((run) => (
            <button
              className="history-item"
              key={run.run_id}
              disabled={busy || run.status === "FAILED"}
              onClick={() => onOpen(run.run_id)}
            >
              <span>
                <strong>{run.file_name}</strong>
                <small>
                  {new Date(run.created_at).toLocaleString()} ·{" "}
                  {run.run_id.slice(0, 8)}
                </small>
              </span>
              <span
                className={`status ${run.status === "COMPLETED" ? "calculated" : run.status === "FAILED" ? "invalid" : "factor_review_required"}`}
              >
                {run.status === "COMPLETED"
                  ? "Ready"
                  : run.status === "FAILED"
                    ? "Failed"
                    : "Processing"}
              </span>
              {run.error && <small>{run.error}</small>}
            </button>
          ))
        ) : (
          <p className="history-empty">
            No saved runs yet. Upload an activity CSV or explore the synthetic
            sample.
          </p>
        )}
      </div>
    </section>
  );
}

export function RunInsights({ runId, aiEnabled }) {
  const [facts, setFacts] = useState(null);
  const [error, setError] = useState("");
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    let current = true;
    setFacts(null);
    setError("");
    setMessages([]);
    if (runId)
      getInsights(runId)
        .then((result) => {
          if (current) setFacts(result);
        })
        .catch((err) => {
          if (current) setError(err.message);
        });
    return () => {
      current = false;
    };
  }, [runId]);
  async function ask(event) {
    event.preventDefault();
    if (!question.trim()) return;
    const text = question.trim();
    setBusy(true);
    setError("");
    setQuestion("");
    try {
      const result = await askAssistant(runId, text);
      setMessages((items) => [
        ...items,
        { question: text, answer: result.answer },
      ]);
    } catch (err) {
      setError(err.message);
      setQuestion(text);
    } finally {
      setBusy(false);
    }
  }
  if (!runId)
    return (
      <section className="panel empty-insights">
        <h2>Start with an activity file.</h2>
        <p>Analyse a CSV or open a saved run to see its stored insights.</p>
      </section>
    );
  const refs = facts?.factor_sources || [];
  return (
    <>
      <div className="coverage-notice">
        {BACKEND_MODE === "demo"
          ? "Local practice mode: these insights come from saved results. No AI model is being called."
          : "Insights use the selected saved run. Missing emissions remain unknown."}
      </div>
      {error && (
        <p className="error-banner" role="alert">
          {error}
        </p>
      )}
      <section className="panel insights-explanation">
        <div className="panel-heading">
          <div>
            <h3>What this run tells us</h3>
            <p>
              Retrieved from the saved report, with its original factor
              evidence.
            </p>
          </div>
        </div>
        {facts ? (
          <div className="insights-body">
            <p>
              <strong>
                {facts.summary.calculated_count} of {facts.summary.record_count}{" "}
                activity records
              </strong>{" "}
              have calculated results. {facts.summary.uncalculated_count} remain
              unresolved.
            </p>
            <p>
              {facts.synthetic_record_count
                ? `${facts.synthetic_record_count} records are synthetic test data. `
                : ""}
              This is a partial inventory. CO₂-only and CO₂e values remain
              separate.
            </p>
            <h4>Facility coverage</h4>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Facility</th>
                    <th>Calculated records</th>
                    <th>Record coverage</th>
                  </tr>
                </thead>
                <tbody>
                  {facts.facility_summaries?.map((f) => (
                    <tr key={f.key}>
                      <td>{f.label}</td>
                      <td>
                        {f.calculated_count} / {f.record_count}
                      </td>
                      <td>{f.record_coverage_percent}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <h4>Sources used for calculated results</h4>
            {refs.length ? (
              refs.map((f) => (
                <p key={f.emission_factor_key}>
                  <strong>
                    {f.financial_year}: {f.factor_value} {f.factor_unit}
                  </strong>
                  <br />
                  {f.source} · {f.source_location}
                  <br />
                  <small>
                    {f.factor_status === "APPROVED"
                      ? "Marked approved in the factor catalog"
                      : "Reference only — suitability still requires review"}
                  </small>
                </p>
              ))
            ) : (
              <p>No factors were used to calculate emissions in this run.</p>
            )}
            <p className="muted">
              Record coverage measures rows calculated; it does not measure how
              much of the actual emissions is known.
            </p>
          </div>
        ) : (
          <p className="loading" role="status">
            Retrieving the stored report…
          </p>
        )}
      </section>
      <section className="panel assistant-panel">
        <div className="panel-heading">
          <div>
            <h3>Carbon assistant</h3>
            <p>
              {aiEnabled
                ? "Ask a question about the selected run."
                : "The live AI connection is not enabled."}
            </p>
          </div>
        </div>
        {!aiEnabled ? (
          <div className="insights-body">
            <p>
              {BACKEND_MODE === "demo"
                ? "The practice mode tests the information-retrieval part locally. Bedrock model calls and AWS hosting are switched off."
                : "Bedrock must be configured and explicitly enabled before questions can be sent to an AI model."}
            </p>
          </div>
        ) : (
          <>
            <div className="chat-messages">
              {messages.map((m, i) => (
                <article key={i}>
                  <strong>You: {m.question}</strong>
                  <p>{m.answer}</p>
                </article>
              ))}
            </div>
            <form className="chat-form" onSubmit={ask}>
              <label className="sr-only" htmlFor="question">
                Question about the selected run
              </label>
              <input
                id="question"
                value={question}
                maxLength={1000}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Which facility has the highest calculated emissions?"
                disabled={busy}
              />
              <button
                className="button primary"
                disabled={busy || !question.trim()}
              >
                {busy ? "Thinking…" : "Ask"}
              </button>
            </form>
            <p className="assistant-notice">
              AI suggestions need operational review. Exact saved calculations
              remain the source of truth.
            </p>
          </>
        )}
      </section>
    </>
  );
}
