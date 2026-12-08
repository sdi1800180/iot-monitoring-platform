import { StrictMode, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { type Device, type Risk, type Anomaly } from './api';
import { useMonitor } from './useMonitor';
import './style.css';
import { AnomalyDetails, type SelectedAnomaly } from './AnomalyDetails';
const labels: Record<Risk, string> = { LOW_RISK: 'Low risk', MEDIUM_RISK: 'Medium risk', HIGH_RISK: 'High risk' };
const formatTime = (value: string) => new Date(value).toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'medium' });
const value = (number: number | null) => number === null ? '—' : number.toLocaleString(undefined, { maximumFractionDigits: 2 });
function Badge({ risk }: { risk: Risk }) { return <span className={`badge ${risk}`}>{labels[risk]}</span>; }
function SensorCard({ sensor, anomaly, onInspect }: { sensor: Device; anomaly?: Anomaly; onInspect: (selection: SelectedAnomaly) => void }) {
  const stale = Date.now() - new Date(sensor.received_at).getTime() > 30000;
  return <article className="sensor-card">
    <div className="sensor-heading"><span className="sensor-icon" aria-hidden="true">◉</span><div><h3>{sensor.id}</h3><span className="muted">{sensor.lat.toFixed(4)}, {sensor.lon.toFixed(4)}</span></div><Badge risk={sensor.riskLevel}/></div>
    <div className="readings">{[['Temperature', sensor.temperature], ['Smoke', sensor.smoke], ['Gas', sensor.gas], ['UV', sensor.uv]].map(([label, number]) => <div key={String(label)}><span>{label}</span><strong>{value(number as number | null)}</strong></div>)}</div>
    {anomaly && <div className={`ml-reading ${anomaly.is_anomaly ? 'ml-anomaly' : ''}`}><strong>Pattern analysis</strong><span>{anomaly.status === 'warming_up' ? `Learning window · ${anomaly.samples}/${anomaly.window_size} readings` : anomaly.is_anomaly ? <button className="anomaly-trigger" aria-haspopup="dialog" aria-label={`Unusual pattern details for ${sensor.id}`} onClick={() => onInspect({ sensorId:sensor.id, anomaly })}>Unusual pattern <span aria-hidden="true">ⓘ</span></button> : 'Within learned pattern'}</span>{anomaly.score !== null && <small>Score {anomaly.score.toFixed(4)} · threshold {anomaly.threshold.toFixed(4)}</small>}</div>}
    <footer><span>Battery {value(sensor.battery)}%</span><span className={stale ? 'stale' : ''}>{stale ? 'Stale · ' : 'Received · '}{new Date(sensor.received_at).toLocaleTimeString()}</span></footer>
  </article>;
}
function App() {
  const [selectedAnomaly, setSelectedAnomaly] = useState<SelectedAnomaly | null>(null);
  const [paused, setPaused] = useState(false);
  const [filter, setFilter] = useState('all');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const { data, error, updated, refresh } = useMonitor(paused);
  const sensors = Object.values(data?.devices ?? {});
  const users = Object.values(data?.mobiles ?? {});
  const filtered = (data?.events ?? []).filter(event => (filter === 'all' || event.device.riskLevel === filter) && event.device.id.toLowerCase().includes(query.toLowerCase())).sort((a, b) => b.id - a.id);
  const pages = Math.max(1, Math.ceil(filtered.length / 10));
  const currentPage = Math.min(page, pages - 1);
  const online = !error && data?.health.mqtt === 'ready';
  return <div className="app-shell">
    <aside className="sidebar"><a href="#overview" className="brand"><span className="brand-mark">◈</span>skrFieldWatch<span className="brand-dot">.</span></a><p className="sidebar-label">WORKSPACE</p><nav aria-label="Main navigation"><a href="#overview">◫ <span>Overview</span></a><a href="#sensors">◉ <span>Sensors</span></a><a href="#events">☷ <span>Event history</span></a><a href="#users">◎ <span>Registered users</span></a></nav><div className="sidebar-bottom"><span className="demo-label">LOCAL LAB</span><p>Environmental monitoring</p><small>Synthetic sensor data<br/>Coursework risk rules</small></div></aside>
    <main id="overview"><header className="topbar"><span>Workspace <span className="muted">/ Overview</span></span><a href="/docs" target="_blank" rel="noreferrer">API docs</a></header>
      <div className="content"><section className="page-heading"><div><p className="eyebrow">skrFieldWatch</p><h1>A clearer view of your environment.</h1><p className="subtitle">Sensor readings, registered users, and risk events in one place.</p></div><span className={`connection ${online ? 'connected' : ''}`}><i/>{error ? 'Connection interrupted' : data ? `MQTT ${data.health.mqtt}` : 'Connecting…'}</span></section>
      <div className="toolbar"><span aria-live="polite">{updated ? `Last updated ${updated.toLocaleTimeString()}` : 'Loading your workspace…'}{paused ? ' · Auto-refresh paused' : ' · Refreshes every 3s'}</span><div><button onClick={() => setPaused(!paused)}>{paused ? 'Resume updates' : 'Pause updates'}</button><button onClick={refresh}>Refresh now</button></div></div>
      {error && <div role="alert" className="error"><strong>Could not refresh data.</strong> {error}. {data ? 'Showing the last successful snapshot.' : 'Check that the FastAPI backend is running.'}</div>}
      <section className="stats" aria-label="Workspace summary">{[
        ['Registered sensors', sensors.length, 'Latest states in backend memory'],
        ['High-risk sensors', sensors.filter(sensor => sensor.riskLevel === 'HIGH_RISK').length, 'Based on the last received reading'],
        ['Registered users', users.length, 'Locations in backend memory'],
        ['Recorded events', data?.events.length ?? 0, 'Medium and high risk · MySQL'],
      ].map(([label, count, note]) => <article key={String(label)}><span>{label}</span><strong>{data ? count : '—'}</strong><small>{note}</small></article>)}</section>
      <section id="sensors"><div className="section-heading"><div><h2>Sensor network</h2><p>Latest readings from your simulated devices.</p></div><span className="pill">{sensors.length} registered</span></div><div className="sensor-grid">{sensors.length ? sensors.map(sensor => <SensorCard key={sensor.id} sensor={sensor} anomaly={data?.anomalies.devices[sensor.id]} onInspect={setSelectedAnomaly}/>) : <div className="empty">{data ? 'No sensors yet. Start the sensor simulator to receive readings.' : 'Loading sensors…'}</div>}</div><p className="footnote">{data?.anomalies.enabled ? 'Pattern analysis uses an experimental model trained on synthetic data; an unusual pattern is not a risk classification. ' : 'Pattern analysis is disabled. '}Readings use coursework values; physical units are not established. A reading becomes stale after 30 seconds. Risk labels describe the last reading, not live device health.</p></section>
      <section id="events" className="panel"><div className="section-heading"><div><h2>Event history</h2><p>Risk events persisted in MySQL. Newest first.</p></div><div className="filters"><label><span className="sr-only">Search sensor ID</span><input placeholder="Search sensor…" value={query} onChange={event => { setQuery(event.target.value); setPage(0); }}/></label><label><span className="sr-only">Filter risk</span><select value={filter} onChange={event => { setFilter(event.target.value); setPage(0); }}><option value="all">All risks</option><option value="MEDIUM_RISK">Medium risk</option><option value="HIGH_RISK">High risk</option></select></label></div></div><div className="table-scroll"><table><thead><tr><th>Event</th><th>Sensor</th><th>Risk level</th><th>Temperature</th><th>Gas</th><th>Received · local time</th></tr></thead><tbody>{filtered.slice(currentPage * 10, currentPage * 10 + 10).map(event => <tr key={event.id}><td className="muted">#{event.id}</td><td className="device-name">{event.device.id}</td><td><Badge risk={event.device.riskLevel}/></td><td>{value(event.device.temperature)}</td><td>{value(event.device.gas)}</td><td>{formatTime(event.device.received_at)}</td></tr>)}</tbody></table>{!filtered.length && <div className="empty">{data ? 'No events match this view.' : 'Loading event history…'}</div>}</div><div className="pagination"><span>{filtered.length} matching events</span><div><button disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>Previous</button><span>{currentPage + 1} / {pages}</span><button disabled={currentPage + 1 >= pages} onClick={() => setPage(currentPage + 1)}>Next</button></div></div></section>
      <section id="users" className="panel"><div className="section-heading"><div><h2>Registered users</h2><p>All registered users are notified on each medium/high reading.</p></div><span className="pill">{users.length} users</span></div>{users.length ? <div className="users-grid">{users.map(user => <article key={user.id}><span className="avatar">◎</span><div><h3>{user.id}</h3><p>{user.lat.toFixed(5)}, {user.lon.toFixed(5)}</p></div></article>)}</div> : <div className="empty">{data ? 'Start the user simulator to register a location.' : 'Loading users…'}</div>}<p className="footnote">Registration does not indicate an active connection. Locations do not expire yet.</p></section><footer className="page-footer">skrFieldWatch · DEVELOPMENT WORKSPACE<span>Python / FastAPI + React / TypeScript</span></footer>
      </div></main>{selectedAnomaly && <AnomalyDetails selection={selectedAnomaly} onClose={() => setSelectedAnomaly(null)}/>}</div>;
}
createRoot(document.getElementById('root')!).render(<StrictMode><App/></StrictMode>);
