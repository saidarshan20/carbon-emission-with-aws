import { useEffect, useMemo, useRef, useState } from "react";
import {
  apiRequest,
  BACKEND_MODE,
  getRecentRuns,
  IS_AWS,
  IS_CLOUD,
  signOut,
  startCloudRun,
  waitForRun,
} from "./api.js";
import { RunHistory, RunInsights } from "./CloudPanels.jsx";

const PAGE_SIZE = 20;
const calculated = (row) =>
  ["calculated", "calculated_reference"].includes(row.status);
const metricNames = {
  approved_co2_kg: "Approved CO₂",
  approved_co2e_kg: "Approved CO₂e",
  reference_co2_kg: "Reference CO₂",
  reference_co2e_kg: "Reference CO₂e",
};
const statusNames = {
  calculated: "Approved calculation",
  calculated_reference: "Reference preview",
  factor_missing: "Missing factor",
  factor_review_required: "Factor needs review",
  invalid: "Invalid record",
  duplicate: "Duplicate record",
};
const number = (value, digits = 2) =>
  value === null || value === undefined || value === ""
    ? "—"
    : Number.isFinite(Number(value))
      ? Number(value).toLocaleString("en-IN", { maximumFractionDigits: digits })
      : String(value);
const bucket = (row) =>
  `${row.status === "calculated" ? "approved" : "reference"}_${row.gas_basis === "CO2 only" ? "co2" : "co2e"}_kg`;
function totals(rows) {
  const result = Object.fromEntries(
    Object.keys(metricNames).map((key) => [key, null]),
  );
  rows.filter(calculated).forEach((row) => {
    const key = bucket(row);
    result[key] = (result[key] ?? 0) + Number(row.emissions_kg);
  });
  return result;
}
function Icon({ name, size = 20 }) {
  const paths = {
    leaf: (
      <>
        <path d="M20 4c-8-2-15 1-15 8a6 6 0 0 0 6 6c7 0 9-7 9-14Z" />
        <path d="m4 21 10-11" />
      </>
    ),
    grid: (
      <>
        <rect x="3" y="3" width="7" height="7" rx="1.5" />
        <rect x="14" y="3" width="7" height="7" rx="1.5" />
        <rect x="3" y="14" width="7" height="7" rx="1.5" />
        <rect x="14" y="14" width="7" height="7" rx="1.5" />
      </>
    ),
    rows: <path d="M8 6h13M8 12h13M8 18h13M3 6h.1M3 12h.1M3 18h.1" />,
    layers: (
      <path d="m12 3 10 6-10 6L2 9l10-6ZM2 14l10 6 10-6M2 18l10 6 10-6" />
    ),
    upload: <path d="M12 16V3m-5 5 5-5 5 5M4 16v5h16v-5" />,
    arrow: <path d="M4 12h16m-6-6 6 6-6 6" />,
    download: <path d="M12 3v13m-5-5 5 5 5-5M4 17v4h16v-4" />,
    check: (
      <>
        <path d="m5 12 4 4L19 6" />
        <circle cx="12" cy="12" r="10" />
      </>
    ),
    sun: (
      <>
        <circle cx="12" cy="12" r="4" />
        <path d="M12 1v2m0 18v2M1 12h2m18 0h2M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2" />
      </>
    ),
    info: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 11v6m0-10h.01" />
      </>
    ),
  };
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.6"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {paths[name] || paths.leaf}
    </svg>
  );
}
function Status({ status }) {
  return (
    <span className={`status ${status}`}>{statusNames[status] || status}</span>
  );
}

function Ledger({
  filtered,
  selectedCount,
  report,
  search,
  setSearch,
  status,
  setStatus,
  page,
  setPage,
}) {
  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, pageCount);
  return (
    <section className="panel ledger-panel">
      <div className="panel-heading">
        <div>
          <h3>Activity ledger</h3>
          <p>Original activities, calculation status and factor evidence.</p>
        </div>
        <span className="count-pill">{number(selectedCount, 0)} records</span>
      </div>
      <div className="ledger-tools">
        <input
          aria-label="Search activities"
          type="search"
          placeholder="Search facility, activity or record ID…"
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
        />
        <select
          aria-label="Calculation status"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
        >
          <option value="all">All statuses</option>
          {Object.entries(statusNames).map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Facility / record</th>
              <th>Period</th>
              <th>Activity</th>
              <th>Quantity</th>
              <th>Status</th>
              <th>Emissions / evidence</th>
            </tr>
          </thead>
          <tbody>
            {filtered
              .slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE)
              .map((r) => (
                <tr key={r.csv_record_number}>
                  <td>
                    <strong>
                      {r.activity.facility_name || "Missing facility"}
                    </strong>
                    <small>{r.activity.record_id || "Missing ID"}</small>
                  </td>
                  <td>
                    {r.activity.reporting_month || "—"}
                    <small>{r.activity.scope}</small>
                  </td>
                  <td className="activity-cell">
                    {r.activity.activity_code
                      .replaceAll("_", " ")
                      .toLowerCase()}
                  </td>
                  <td>
                    {number(r.activity.activity_quantity)}
                    <small>{r.activity.activity_unit}</small>
                  </td>
                  <td>
                    <Status status={r.status} />
                  </td>
                  <td>
                    <strong>
                      {r.emissions_kg === null
                        ? "Unknown"
                        : `${number(r.emissions_kg)} kg ${r.gas_basis === "CO2 only" ? "CO₂" : "CO₂e"}`}
                    </strong>
                    <details>
                      <summary>View evidence</summary>
                      <div className="evidence">
                        {r.messages.map((message) => (
                          <p key={message}>{message}</p>
                        ))}
                        {r.factor && (
                          <>
                            <p>
                              <b>Factor:</b>{" "}
                              {r.factor.factor_value || "Missing"}{" "}
                              {r.factor.factor_unit}
                            </p>
                            <p>
                              <b>Source:</b> {r.factor.source} ·{" "}
                              {r.factor.source_location || "not supplied"}
                            </p>
                            <p>
                              <b>Applicability:</b> {r.factor.geography},{" "}
                              {r.factor.financial_year}
                            </p>
                            <p>
                              <b>Status:</b> {r.factor.factor_status}
                            </p>
                            <p>{r.factor.notes}</p>
                          </>
                        )}
                        <p>
                          <b>Data:</b> {r.activity.data_origin} ·{" "}
                          {r.activity.qa_status}
                        </p>
                        <p>
                          <b>Factor key:</b> {r.activity.emission_factor_key}
                        </p>
                      </div>
                    </details>
                  </td>
                </tr>
              ))}
            {!filtered.length && (
              <tr>
                <td colSpan="6" className="empty-table">
                  {report
                    ? "No records match the selected filters."
                    : "Upload your operational CSV or explore the synthetic sample to get started."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="table-footer">
        <span>
          {filtered.length
            ? `${(safePage - 1) * PAGE_SIZE + 1}–${Math.min(safePage * PAGE_SIZE, filtered.length)}`
            : "0"}{" "}
          of {number(filtered.length, 0)} records
        </span>
        <div>
          <button
            className="pagination-button"
            disabled={safePage <= 1}
            onClick={() => setPage(safePage - 1)}
          >
            Previous
          </button>
          <span>
            {safePage} / {pageCount}
          </span>
          <button
            className="pagination-button"
            disabled={safePage >= pageCount}
            onClick={() => setPage(safePage + 1)}
          >
            Next
          </button>
        </div>
      </div>
    </section>
  );
}

export default function App() {
  const [tab, setTab] = useState("overview");
  const [file, setFile] = useState(null);
  const [allowReference, setAllowReference] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [report, setReport] = useState(null);
  const [reportName, setReportName] = useState("");
  const [catalog, setCatalog] = useState(null);
  const [factorError, setFactorError] = useState("");
  const [facility, setFacility] = useState("all");
  const [month, setMonth] = useState("all");
  const [status, setStatus] = useState("all");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [metric, setMetric] = useState("reference_co2_kg");
  const [dragging, setDragging] = useState(false);
  const fileInput = useRef(null);
  const [progress, setProgress] = useState("");
  const [runs, setRuns] = useState([]);
  const [historyError, setHistoryError] = useState("");
  const [aiEnabled, setAiEnabled] = useState(false);
  async function refreshRuns() {
    if (!IS_CLOUD) return;
    try {
      setHistoryError("");
      setRuns((await getRecentRuns()).runs);
    } catch (err) {
      setHistoryError(err.message);
    }
  }
  async function openRun(id) {
    setBusy(true);
    setError("");
    setTab("overview");
    setReport(null);
    try {
      const result = await waitForRun(id, { onProgress: setProgress });
      setReport(result);
      setReportName(result.file_name || "Saved activity run");
      setFacility("all");
      setMonth("all");
      setStatus("all");
      setSearch("");
      setPage(1);
      await refreshRuns();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    if (IS_CLOUD) {
      refreshRuns();
      apiRequest("/api/config")
        .then((config) => setAiEnabled(config.ai_enabled))
        .catch(() => {});
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    apiRequest("/api/factors", { signal: controller.signal })
      .then(setCatalog)
      .catch((err) => {
        if (err.name !== "AbortError")
          setFactorError(
            "Could not load factors. Start the backend and refresh this page.",
          );
      });
    return () => controller.abort();
  }, []);
  const facilities = report?.groups.facility_id || [];
  const months = report?.groups.reporting_month || [];
  const selected = useMemo(
    () =>
      (report?.results || []).filter(
        (r) =>
          (facility === "all" || r.activity.facility_id === facility) &&
          (month === "all" || r.activity.reporting_month === month),
      ),
    [report, facility, month],
  );
  const selectedTotals = useMemo(() => totals(selected), [selected]);
  const calculatedCount = selected.filter(calculated).length;
  const attention = selected.length - calculatedCount;
  const coverage = selected.length
    ? ((100 * calculatedCount) / selected.length).toFixed(1)
    : "0";
  const filtered = useMemo(
    () =>
      selected.filter(
        (r) =>
          (status === "all" || r.status === status) &&
          `${r.activity.record_id} ${r.activity.facility_name} ${r.activity.activity_code}`
            .toLowerCase()
            .includes(search.toLowerCase()),
      ),
    [selected, status, search],
  );
  const chartRows = facilities
    .filter((f) => facility === "all" || f.key === facility)
    .map((f) => ({
      ...f,
      value: totals(selected.filter((r) => r.activity.facility_id === f.key))[
        metric
      ],
    }));
  const chartMax = Math.max(1, ...chartRows.map((row) => row.value || 0));
  const periodLabel = month === "all" ? "All reporting months" : month;
  function chooseFile(next) {
    if (!next) return;
    setError("");
    if (!next.name.toLowerCase().endsWith(".csv")) {
      setFile(null);
      setError("Choose an operational activity CSV file.");
      return;
    }
    if (next.size > 10 * 1024 * 1024) {
      setFile(null);
      setError("Choose a CSV smaller than 10 MB.");
      return;
    }
    setFile(next);
  }
  async function analyze(sample = false) {
    if (!sample && !file) return;
    setBusy(true);
    setError("");
    setReport(null);
    setProgress(
      "Checking activity records, factor mappings and reporting periods…",
    );
    const data = new FormData();
    data.append("allow_reference", String(allowReference));
    if (!sample) data.append("file", file);
    try {
      const result = IS_CLOUD
        ? await startCloudRun(file, allowReference, {
            sample,
            onProgress: setProgress,
          })
        : await apiRequest(`/api/${sample ? "sample" : "calculate"}`, {
            method: "POST",
            body: data,
          });
      setReport(result);
      setReportName(
        sample ? "carbon_ai_synthetic_operational_activity.csv" : file.name,
      );
      setFacility("all");
      setMonth("all");
      setStatus("all");
      setSearch("");
      setPage(1);
      setTab("overview");
      if (IS_CLOUD) await refreshRuns();
    } catch (err) {
      setError(
        err instanceof TypeError
          ? BACKEND_MODE === "demo"
            ? "Cannot reach local practice mode. Start python scripts/run_cloud_demo.py and try again."
            : BACKEND_MODE === "aws-local"
              ? "Cannot reach the Phase 3 AWS connection. Start python scripts/run_aws_local.py and try again."
            : IS_AWS
              ? "Cannot reach the configured AWS API. Check your connection and sign-in."
              : "Cannot reach the API. Start the Python backend on port 8000 and try again."
          : err.message,
      );
    } finally {
      setBusy(false);
    }
  }
  function download() {
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }),
    );
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `carboniq-${report.run_id}.json`;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  const navigation = [
    ["overview", "grid", "Overview"],
    ["ledger", "rows", "Activity ledger"],
    ["factors", "layers", "Factor register"],
    ...(IS_CLOUD ? [["insights", "leaf", "Run insights"]] : []),
  ];
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            setTab("overview");
          }}
        >
          <span className="brand-mark">
            <Icon name="leaf" size={27} />
          </span>
          <span>
            Carbon<span className="brand-iq">IQ</span>
            <small>ENERGY. WITH INTELLIGENCE.</small>
          </span>
        </a>
        <div className="workspace-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          {navigation.map(([id, icon, label]) => (
            <button
              key={id}
              className={`nav-item ${tab === id ? "active" : ""}`}
              aria-label={label}
              onClick={() => setTab(id)}
            >
              <Icon name={icon} />
              {label}
              {tab === id && <span className="nav-dot" />}
            </button>
          ))}
        </nav>
        <div className="sidebar-note">
          <span className="mini-label">BUILT FOR RENEWABLES</span>
          <Icon name="sun" size={34} />
          <h3>
            Cleaner energy.
            <br />
            Clearer insights.
          </h3>
          <p>Understand the emissions behind your operations.</p>
        </div>
        <div className="sidebar-footer">
          <span className="connection-dot" />
          <div>
            {IS_CLOUD ? "AWS workspace" : "Local workspace"}
            <small>
              {BACKEND_MODE === "demo"
                ? "Phase 2 · Local AWS practice"
                : BACKEND_MODE === "aws-local"
                  ? "Phase 3 - Local servers + real AWS"
                  : IS_AWS
                  ? "Phase 2 · AWS connected"
                  : "Phase 1 · No cloud connection"}
            </small>
          </div>
          <span className="version">v0.1</span>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumb">
            Workspace <span>/</span>{" "}
            <strong>{navigation.find(([id]) => id === tab)[2]}</strong>
          </div>
          <div className="local-pill">
            <span className="connection-dot" />{" "}
            {BACKEND_MODE === "demo"
              ? "AWS practice · local"
              : BACKEND_MODE === "aws-local"
                ? "Real AWS - local servers"
                : IS_AWS
                ? "AWS connected"
                : "Local mode"}
            {IS_AWS && (
              <button
                className="text-button signout"
                disabled={busy}
                onClick={signOut}
              >
                Sign out
              </button>
            )}
          </div>
        </header>
        <main>
          <div className="page-heading">
            <div>
              <div className="eyebrow">CARBON INTELLIGENCE</div>
              <h1>
                {tab === "insights"
                  ? "Understand this run."
                  : tab === "overview"
                    ? "Your operational footprint, clearer."
                    : tab === "ledger"
                      ? "Every activity. Fully traceable."
                      : "The factors behind the figures."}
              </h1>
              <p>
                {tab === "insights"
                  ? "See what the saved data can tell you, with its evidence and limitations."
                  : tab === "overview"
                    ? "Turn facility activity into transparent, actionable carbon insights."
                    : tab === "ledger"
                      ? "Review calculations, validation findings and source metadata."
                      : "Review source, units and approval status before using a factor."}
              </p>
            </div>
            {report && (
              <button className="button secondary" onClick={download}>
                <Icon name="download" size={17} /> Export run JSON
              </button>
            )}
          </div>
          {BACKEND_MODE === "aws-local" && (
            <div className="practice-banner">
              <strong>Phase 3: local servers connected to real AWS.</strong>{" "}
              Uploaded files and results persist in your AWS account. This local sign-in is for one user only.
            </div>
          )}
          {BACKEND_MODE === "demo" && (
            <div className="practice-banner">
              <strong>AWS practice mode — running on your computer.</strong>{" "}
              Uses local S3 and DynamoDB emulation. Nothing is hosted on AWS; no
              AI model calls are made.
            </div>
          )}
          {IS_CLOUD && tab === "overview" && (
            <RunHistory
              runs={runs}
              busy={busy}
              error={historyError}
              onOpen={openRun}
              onRefresh={refreshRuns}
            />
          )}
          {tab === "insights" && (
            <RunInsights
              key={report?.run_id || "none"}
              runId={report?.run_id}
              aiEnabled={aiEnabled}
            />
          )}
          {tab === "overview" && (
            <>
              <section
                className="upload-panel"
                aria-labelledby="upload-heading"
              >
                <div className="upload-intro">
                  <span className="section-number">01 / GET STARTED</span>
                  <h2 id="upload-heading">Bring your activity data.</h2>
                  <p>
                    Upload monthly solar and wind operational activity. We’ll
                    validate each record and show what can be calculated.
                  </p>
                  <button
                    className="text-button"
                    disabled={busy}
                    onClick={() => analyze(true)}
                  >
                    Explore the synthetic sample <Icon name="arrow" size={16} />
                  </button>
                </div>
                <div className="upload-actions">
                  <input
                    ref={fileInput}
                    id="activity-file"
                    type="file"
                    accept=".csv,text/csv"
                    aria-label="Operational activity CSV"
                    onChange={(e) => chooseFile(e.target.files[0])}
                    disabled={busy}
                  />
                  <button
                    className={`drop-zone ${dragging ? "dragging" : ""}`}
                    disabled={busy}
                    onClick={() => fileInput.current?.click()}
                    onDragOver={(e) => {
                      e.preventDefault();
                      if (!busy) setDragging(true);
                    }}
                    onDragLeave={() => setDragging(false)}
                    onDrop={(e) => {
                      e.preventDefault();
                      setDragging(false);
                      if (!busy) chooseFile(e.dataTransfer.files[0]);
                    }}
                  >
                    <span className="upload-icon">
                      <Icon name="upload" size={22} />
                    </span>
                    <span className="drop-title">
                      {file ? file.name : "Click to upload or drag and drop"}
                    </span>
                    <small>
                      Operational activity CSV · UTF-8 · up to 10 MB
                    </small>
                  </button>
                  <label className="reference-option">
                    <input
                      type="checkbox"
                      checked={allowReference}
                      onChange={(e) => setAllowReference(e.target.checked)}
                      disabled={busy}
                    />
                    <span>
                      Enable experimental reference preview
                      <small>
                        Uses unapproved CEA CO₂-only factors for demonstration.
                        Applies to the next analysis.
                      </small>
                    </span>
                  </label>
                  <button
                    className="button primary analyze-button"
                    disabled={!file || busy}
                    onClick={() => analyze()}
                  >
                    {busy ? "Validating activities…" : "Validate & calculate"}
                    <Icon name="arrow" size={17} />
                  </button>
                </div>
              </section>
              {error && (
                <div className="error-banner" role="alert">
                  <Icon name="info" />
                  {error}
                </div>
              )}
              {busy && (
                <p className="loading" role="status">
                  {progress || "Checking activity records…"}
                </p>
              )}
            </>
          )}
          {tab !== "factors" && tab !== "insights" && (
            <>
              <div className="section-heading">
                <div>
                  <h2>
                    {tab === "overview"
                      ? "Emissions overview"
                      : "Activity results"}
                  </h2>
                  <p>
                    {report ? (
                      <>
                        {reportName}{" "}
                        <span className="muted">
                          · {report.synthetic_record_count} synthetic records in
                          upload
                        </span>
                      </>
                    ) : (
                      "Your results will appear after an analysis."
                    )}
                  </p>
                </div>
                <div className="filters">
                  <label className="sr-only" htmlFor="facility">
                    Facility
                  </label>
                  <select
                    id="facility"
                    value={facility}
                    disabled={!report}
                    onChange={(e) => {
                      setFacility(e.target.value);
                      setPage(1);
                    }}
                  >
                    <option value="all">All facilities</option>
                    {facilities.map((f) => (
                      <option key={f.key} value={f.key}>
                        {f.label}
                      </option>
                    ))}
                  </select>
                  <label className="sr-only" htmlFor="month">
                    Reporting month
                  </label>
                  <select
                    id="month"
                    value={month}
                    disabled={!report}
                    onChange={(e) => {
                      setMonth(e.target.value);
                      setPage(1);
                    }}
                  >
                    <option value="all">All reporting months</option>
                    {months.map((m) => (
                      <option key={m.key}>{m.key}</option>
                    ))}
                  </select>
                </div>
              </div>
              {report && (
                <div className="coverage-notice">
                  <Icon name="info" size={18} />
                  <span>
                    <strong>
                      {report.synthetic_record_count
                        ? "Contains synthetic data. "
                        : ""}
                      Partial inventory.
                    </strong>{" "}
                    {report.reference_preview_enabled
                      ? "Reference preview was enabled for this run. "
                      : "Only approved factors were allowed for this run. "}
                    Missing values stay unknown; CO₂ and CO₂e are reported
                    separately.
                  </span>
                </div>
              )}
              {tab === "overview" && (
                <>
                  <div className="metrics-grid">
                    {Object.entries(metricNames).map(([key, label], index) => (
                      <article
                        className={`metric-card ${index === 2 ? "highlight" : ""}`}
                        key={key}
                      >
                        <span className="metric-label">
                          {label}
                          <Icon name={index < 2 ? "check" : "leaf"} size={16} />
                        </span>
                        <div className="metric-value">
                          {number(
                            selectedTotals[key] === null
                              ? null
                              : selectedTotals[key] / 1000,
                          )}
                          <small>
                            t {key.includes("co2e") ? "CO₂e" : "CO₂"}
                          </small>
                        </div>
                        <span className="metric-footnote">
                          {key.startsWith("reference")
                            ? "Experimental · requires approval"
                            : "Calculated with approved factors"}
                        </span>
                      </article>
                    ))}
                  </div>
                  <div className="insights-grid">
                    <section className="panel comparison">
                      <div className="panel-heading">
                        <div>
                          <h3>Facility comparison</h3>
                          <p>{periodLabel} · partial subtotal</p>
                        </div>
                        <label className="sr-only" htmlFor="chart-metric">
                          Comparison metric
                        </label>
                        <select
                          id="chart-metric"
                          value={metric}
                          onChange={(e) => setMetric(e.target.value)}
                        >
                          {Object.entries(metricNames).map(([key, label]) => (
                            <option key={key} value={key}>
                              {label}
                            </option>
                          ))}
                        </select>
                      </div>
                      {chartRows.some((r) => r.value !== null) ? (
                        <div
                          className="bar-chart"
                          aria-label={`${metricNames[metric]} by facility`}
                        >
                          {chartRows.map((r) => (
                            <div className="chart-row" key={r.key}>
                              <div className="chart-label">
                                <span>{r.label}</span>
                                <strong>
                                  {r.value === null
                                    ? "Not calculated"
                                    : `${number(r.value / 1000)} t`}
                                </strong>
                              </div>
                              <div className="bar-track">
                                <div
                                  className="bar-fill"
                                  style={{
                                    width: `${(100 * (r.value || 0)) / chartMax}%`,
                                  }}
                                />
                              </div>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <div className="empty-chart">
                          <span className="empty-icon">
                            <Icon name="layers" size={30} />
                          </span>
                          <h4>
                            {report
                              ? "No calculations for this metric"
                              : "A clearer picture starts with your data"}
                          </h4>
                          <p>
                            {report
                              ? "Check factor status or choose another metric. Unknown emissions are never shown as zero."
                              : "Analyze a CSV to compare your facilities here."}
                          </p>
                        </div>
                      )}
                      <div className="chart-caption">
                        Display values in tonnes. Exact kilogram values are
                        retained in the run export.
                      </div>
                    </section>
                    <section className="panel quality-panel">
                      <div className="panel-heading">
                        <div>
                          <span className="eyebrow">DATA CONFIDENCE</span>
                          <h3>Know your coverage.</h3>
                        </div>
                        <Icon name="check" size={23} />
                      </div>
                      <div className="coverage-number">
                        {coverage}
                        <span>%</span>
                      </div>
                      <p>of selected activity records calculated</p>
                      <div className="coverage-track">
                        <div style={{ width: `${coverage}%` }} />
                      </div>
                      <div className="quality-row">
                        <span>Calculated records</span>
                        <strong>
                          {number(calculatedCount, 0)} /{" "}
                          {number(selected.length, 0)}
                        </strong>
                      </div>
                      <div className="quality-row">
                        <span>Needs attention</span>
                        <strong className={attention ? "amber-text" : ""}>
                          {number(attention, 0)}
                        </strong>
                      </div>
                      <div className="quality-note">
                        <Icon name="info" size={16} />
                        <span>
                          Record coverage is not emissions coverage. A complete
                          facility footprint has not been assessed.
                        </span>
                      </div>
                    </section>
                  </div>
                </>
              )}
              <Ledger
                filtered={filtered}
                selectedCount={selected.length}
                report={report}
                search={search}
                setSearch={setSearch}
                status={status}
                setStatus={setStatus}
                page={page}
                setPage={setPage}
              />
              {report && (
                <div className="run-metadata">
                  <span>Run {report.run_id}</span>
                  <span>
                    Engine {report.engine_version} ·{" "}
                    {new Date(report.created_at).toLocaleString()}
                  </span>
                  <details>
                    <summary>Integrity hashes</summary>
                    <p>Input SHA-256: {report.input_sha256}</p>
                    <p>
                      Factor catalog SHA-256: {report.factor_catalog_sha256}
                    </p>
                  </details>
                </div>
              )}
            </>
          )}
          {tab === "factors" && (
            <>
              <div className="coverage-notice">
                <Icon name="info" size={18} />
                <span>
                  The supplied catalog contains two CEA CO₂-only reference
                  values and seven missing factors. Approval and accounting
                  applicability require review.
                </span>
              </div>
              {factorError && (
                <div className="error-banner" role="alert">
                  {factorError}
                </div>
              )}
              <section className="panel">
                <div className="panel-heading">
                  <div>
                    <h3>Emission factor register</h3>
                    <p>
                      Read-only catalog · no automatic substitutions or
                      approvals
                    </p>
                  </div>
                  <span className="count-pill">
                    {catalog?.factors.length ?? 0} factors
                  </span>
                </div>
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Factor / activity</th>
                        <th>Value</th>
                        <th>Applicability</th>
                        <th>Status</th>
                        <th>Source</th>
                      </tr>
                    </thead>
                    <tbody>
                      {catalog?.factors.map((f) => (
                        <tr key={f.emission_factor_key}>
                          <td>
                            <strong>{f.emission_factor_key}</strong>
                            <small>{f.activity_code}</small>
                          </td>
                          <td>
                            {f.factor_value || "Missing"}
                            <small>
                              {f.factor_unit} · {f.gas_basis}
                            </small>
                          </td>
                          <td>
                            {f.geography}
                            <small>{f.financial_year}</small>
                          </td>
                          <td>
                            <Status
                              status={
                                f.factor_status === "MISSING_APPROVED_FACTOR"
                                  ? "factor_missing"
                                  : f.factor_status === "APPROVED"
                                    ? "calculated"
                                    : "factor_review_required"
                              }
                            />
                          </td>
                          <td className="factor-source">
                            {f.source}
                            <small>
                              {f.source_location ||
                                "No source location supplied"}
                            </small>
                            <details>
                              <summary>Notes</summary>
                              <p>{f.notes}</p>
                            </details>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
              <p className="hash-text">
                Catalog SHA-256: {catalog?.sha256 || "Awaiting API connection"}
              </p>
              <div className="benchmark-note">
                <h3>A separate view for Australian benchmarks.</h3>
                <p>
                  The Australian reference includes facility and corporate rows.
                  It is inspected separately and is never joined to Indian
                  activity records. See the dataset findings in the project
                  documentation.
                </p>
              </div>
            </>
          )}
          <footer className="page-footer">
            <span>
              <Icon name="leaf" size={15} /> CarbonIQ · Built for transparent
              carbon accounting
            </span>
            <span>Deterministic calculations. Traceable sources.</span>
          </footer>
        </main>
      </div>
    </div>
  );
}
