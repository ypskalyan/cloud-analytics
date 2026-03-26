export default function AnomalyPanel({ anomalies, summary, loading }) {
  const rate   = summary?.avg_anomaly_rate ?? 0;
  const status = rate > 10 ? "critical" : rate > 5 ? "warning" : "normal";
  const label  = { critical: "Critical", warning: "Elevated", normal: "Normal" }[status];

  return (
    <div className="chart-card">
      <div className="card-title">Anomaly Detection</div>
      <div className={`anomaly-status anomaly-status--${status}`}>
        <span className="anomaly-dot" />
        {label} — {rate}% avg rate
      </div>
      <div className="anomaly-list">
        {loading ? (
          <div className="chart-placeholder">Loading…</div>
        ) : anomalies.length === 0 ? (
          <div className="chart-placeholder">No anomalies in selected range</div>
        ) : (
          anomalies.slice(0, 8).map((a, i) => (
            <div key={i} className="anomaly-item">
              <span className="anomaly-run">{(a.run_id ?? "").slice(-8)}</span>
              <span className="anomaly-count">{a.anomaly_count ?? 0} detected</span>
              <span className={`anomaly-rate ${a.anomaly_rate_pct > 10 ? "rate-high" : ""}`}>
                {a.anomaly_rate_pct ?? 0}%
              </span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
