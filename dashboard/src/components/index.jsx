// ─────────────────────────────────────────────
// Header.jsx
// ─────────────────────────────────────────────
export function Header({ lastRefresh, loading, timeRange, onTimeRangeChange, onRefresh }) {
  return (
    <header className="header">
      <div className="header-left">
        <span className="header-icon">◈</span>
        <span className="header-title">Cloud Analytics</span>
        {loading && <span className="loading-pill">Refreshing…</span>}
      </div>
      <div className="header-right">
        <select
          className="time-select"
          value={timeRange}
          onChange={(e) => onTimeRangeChange(Number(e.target.value))}
        >
          <option value={6}>Last 6 hours</option>
          <option value={24}>Last 24 hours</option>
          <option value={72}>Last 3 days</option>
          <option value={168}>Last 7 days</option>
        </select>
        <button className="refresh-btn" onClick={onRefresh} disabled={loading}>
          ↺ Refresh
        </button>
        {lastRefresh && (
          <span className="last-refresh">
            Updated {lastRefresh.toLocaleTimeString()}
          </span>
        )}
      </div>
    </header>
  );
}

// ─────────────────────────────────────────────
// MetricCards.jsx
// ─────────────────────────────────────────────
export function MetricCards({ summary, loading }) {
  const cards = [
    { label: "Pipeline Runs (24h)", value: summary?.total_runs ?? "—", color: "blue" },
    { label: "Anomalies Detected",  value: summary?.total_anomalies ?? "—", color: "red" },
    { label: "Avg Anomaly Rate",    value: summary?.avg_anomaly_rate != null ? `${summary.avg_anomaly_rate}%` : "—", color: "amber" },
    { label: "Peak Anomaly Rate",   value: summary?.max_anomaly_rate != null ? `${summary.max_anomaly_rate}%` : "—", color: "purple" },
  ];
  return (
    <div className="metric-cards">
      {cards.map((c) => (
        <div key={c.label} className={`metric-card metric-card--${c.color} ${loading ? "skeleton" : ""}`}>
          <div className="metric-label">{c.label}</div>
          <div className="metric-value">{c.value}</div>
        </div>
      ))}
    </div>
  );
}

// ─────────────────────────────────────────────
// TimeSeriesChart.jsx  (uses Chart.js via CDN in index.html)
// ─────────────────────────────────────────────
import { useEffect, useRef } from "react";

export function TimeSeriesChart({ metrics, loading }) {
  const canvasRef = useRef(null);
  const chartRef = useRef(null);

  useEffect(() => {
    if (loading || !metrics.length || !window.Chart) return;

    // Group metrics by hour bucket
    const buckets = {};
    metrics.forEach((m) => {
      const hour = m.timestamp?.slice(0, 13) ?? "unknown";
      if (!buckets[hour]) buckets[hour] = 0;
      buckets[hour] += Number(m.value) || 0;
    });

    const labels = Object.keys(buckets).sort();
    const data = labels.map((l) => Math.round(buckets[l]));

    if (chartRef.current) chartRef.current.destroy();

    const ctx = canvasRef.current?.getContext("2d");
    if (!ctx) return;

    chartRef.current = new window.Chart(ctx, {
      type: "line",
      data: {
        labels: labels.map((l) => l.slice(11) + ":00"),
        datasets: [{
          label: "Total Value",
          data,
          borderColor: "#6c63ff",
          backgroundColor: "rgba(108,99,255,0.08)",
          borderWidth: 2,
          pointRadius: 3,
          tension: 0.3,
          fill: true,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          x: { ticks: { color: "#888", maxTicksLimit: 8 }, grid: { color: "#2a2a2a" } },
          y: { ticks: { color: "#888" }, grid: { color: "#2a2a2a" } },
        },
      },
    });
    return () => chartRef.current?.destroy();
  }, [metrics, loading]);

  return (
    <div className="chart-card">
      <div className="card-title">Event Volume Over Time</div>
      <div className="chart-wrap">
        {loading ? (
          <div className="chart-placeholder">Loading…</div>
        ) : metrics.length === 0 ? (
          <div className="chart-placeholder">No data for selected range</div>
        ) : (
          <canvas ref={canvasRef} />
        )}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────
// AnomalyPanel.jsx
// ─────────────────────────────────────────────
export function AnomalyPanel({ anomalies, summary, loading }) {
  const rate = summary?.avg_anomaly_rate ?? 0;
  const status = rate > 10 ? "critical" : rate > 5 ? "warning" : "normal";
  const statusLabel = { critical: "Critical", warning: "Elevated", normal: "Normal" }[status];

  return (
    <div className="chart-card">
      <div className="card-title">Anomaly Detection</div>
      <div className={`anomaly-status anomaly-status--${status}`}>
        <span className="anomaly-dot" />
        {statusLabel} — {rate}% avg rate
      </div>
      <div className="anomaly-list">
        {loading ? (
          <div className="chart-placeholder">Loading…</div>
        ) : anomalies.length === 0 ? (
          <div className="chart-placeholder">No anomalies in selected range</div>
        ) : (
          anomalies.slice(0, 8).map((a, i) => (
            <div key={i} className="anomaly-item">
              <span className="anomaly-run">{a.run_id?.slice(-8)}</span>
              <span className="anomaly-count">{a.anomaly_count} detected</span>
              <span className={`anomaly-rate ${a.anomaly_rate_pct > 10 ? "rate-high" : ""}`}>
                {a.anomaly_rate_pct}%
              </span>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

// ─────────────────────────────────────────────
// PipelineRunsTable.jsx
// ─────────────────────────────────────────────
export function PipelineRunsTable({ runs, loading }) {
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
              {runs.slice(0, 20).map((r, i) => (
                <tr key={i}>
                  <td className="mono">{r.run_id?.slice(-12) ?? "—"}</td>
                  <td>{r.triggered_at ? new Date(r.triggered_at).toLocaleString() : "—"}</td>
                  <td>
                    <span className={`status-pill status-${(r.status || "").toLowerCase()}`}>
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
              {runs.length === 0 && (
                <tr><td colSpan={5} style={{textAlign:"center",color:"var(--text-muted)",padding:"2rem"}}>No runs found</td></tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default { Header, MetricCards, TimeSeriesChart, AnomalyPanel, PipelineRunsTable };
