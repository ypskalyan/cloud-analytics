export default function Header({ lastRefresh, loading, timeRange, onTimeRangeChange, onRefresh }) {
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
