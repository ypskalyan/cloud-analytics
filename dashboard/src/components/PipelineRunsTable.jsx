export default function PipelineRunsTable({ runs, loading }) {
  return (
    <div className="table-card">
      <div className="card-title">Recent Pipeline Runs</div>
      {loading ? (
        <div className="chart-placeholder">Loading…</div>
      ) : (
        <div className="table-wrap">
          <table className="runs-table">
            <thead>
              <tr>
                <th>Run ID</th>
                <th>Triggered At</th>
                <th>Status</th>
                <th>Anomalies</th>
                <th>Anomaly Rate</th>
              </tr>
            </thead>
            <tbody>
              {runs.length === 0 && (
                <tr>
                  <td colSpan={5} style={{ textAlign: "center", color: "var(--text-muted)", padding: "2rem" }}>
                    No runs found
                  </td>
                </tr>
              )}
              {runs.slice(0, 20).map((r, i) => (
                <tr key={i}>
                  <td className="mono">{(r.run_id ?? "").slice(-12) || "—"}</td>
                  <td>{r.triggered_at ? new Date(r.triggered_at).toLocaleString() : "—"}</td>
                  <td>
                    <span className={`status-pill status-${(r.status ?? "").toLowerCase()}`}>
                      {r.status ?? "—"}
                    </span>
                  </td>
                  <td>{r.anomaly_count ?? 0}</td>
                  <td>
                    <span className={Number(r.anomaly_rate_pct) > 10 ? "rate-high" : ""}>
                      {r.anomaly_rate_pct ?? 0}%
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
