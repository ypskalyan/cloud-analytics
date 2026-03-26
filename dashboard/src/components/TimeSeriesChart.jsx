import { useEffect, useRef } from "react";

export default function TimeSeriesChart({ metrics, loading }) {
  const canvasRef = useRef(null);
  const chartRef  = useRef(null);

  useEffect(() => {
    if (loading || !metrics.length || !window.Chart) return;

    const buckets = {};
    metrics.forEach((m) => {
      const hour = (m.timestamp ?? "").slice(0, 13) || "unknown";
      buckets[hour] = (buckets[hour] ?? 0) + (Number(m.value) || 0);
    });

    const labels = Object.keys(buckets).sort();
    const data   = labels.map((l) => Math.round(buckets[l]));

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
          y: { ticks: { color: "#888" },                   grid: { color: "#2a2a2a" } },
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
