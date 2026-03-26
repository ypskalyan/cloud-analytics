export default function MetricCards({ summary, loading }) {
  const cards = [
    { label: "Pipeline Runs (24h)", value: summary?.total_runs ?? "—",       color: "blue"   },
    { label: "Anomalies Detected",  value: summary?.total_anomalies ?? "—",   color: "red"    },
    { label: "Avg Anomaly Rate",    value: summary?.avg_anomaly_rate != null ? `${summary.avg_anomaly_rate}%` : "—", color: "amber"  },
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
