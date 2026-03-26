import { useState, useEffect, useCallback } from "react";
import Header from "./components/Header";
import MetricCards from "./components/MetricCards";
import TimeSeriesChart from "./components/TimeSeriesChart";
import AnomalyPanel from "./components/AnomalyPanel";
import PipelineRunsTable from "./components/PipelineRunsTable";
import "./App.css";

const API = import.meta.env.VITE_API_URL || "http://localhost:8001";

export default function App() {
  const [summary,     setSummary]     = useState(null);
  const [metrics,     setMetrics]     = useState([]);
  const [runs,        setRuns]        = useState([]);
  const [anomalies,   setAnomalies]   = useState([]);
  const [loading,     setLoading]     = useState(true);
  const [lastRefresh, setLastRefresh] = useState(null);
  const [timeRange,   setTimeRange]   = useState(24);

  const fetchAll = useCallback(async () => {
    setLoading(true);
    try {
      const [sumRes, metRes, runRes, anomRes] = await Promise.all([
        fetch(`${API}/api/summary`),
        fetch(`${API}/api/metrics?hours=${timeRange}`),
        fetch(`${API}/api/pipeline-runs?hours=${timeRange}`),
        fetch(`${API}/api/anomalies?hours=${timeRange}`),
      ]);
      const [sum, met, run, anom] = await Promise.all([
        sumRes.json(), metRes.json(), runRes.json(), anomRes.json(),
      ]);
      setSummary(sum);
      setMetrics(met.metrics  || []);
      setRuns(run.runs         || []);
      setAnomalies(anom.anomalies || []);
      setLastRefresh(new Date());
    } catch (err) {
      console.error("Failed to fetch dashboard data:", err);
    } finally {
      setLoading(false);
    }
  }, [timeRange]);

  useEffect(() => {
    fetchAll();
    const id = setInterval(fetchAll, 60_000);
    return () => clearInterval(id);
  }, [fetchAll]);

  return (
    <div className="app">
      <Header
        lastRefresh={lastRefresh}
        loading={loading}
        timeRange={timeRange}
        onTimeRangeChange={setTimeRange}
        onRefresh={fetchAll}
      />
      <main className="main">
        <MetricCards summary={summary} loading={loading} />
        <div className="charts-row">
          <TimeSeriesChart metrics={metrics} loading={loading} />
          <AnomalyPanel anomalies={anomalies} summary={summary} loading={loading} />
        </div>
        <PipelineRunsTable runs={runs} loading={loading} />
      </main>
    </div>
  );
}
