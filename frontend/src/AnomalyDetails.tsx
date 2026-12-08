import { useEffect, useRef } from 'react';
import type { Anomaly } from './api';

export type SelectedAnomaly = { sensorId: string; anomaly: Anomaly };
const features = [['temperature', 'Temperature'], ['smoke', 'Smoke'], ['gas', 'Gas'], ['uv', 'UV']] as const;
const number = (value: number) => value.toLocaleString(undefined, { maximumFractionDigits: 5 });
const time = (value: string) => new Date(value).toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'medium' });

export function AnomalyDetails({ selection, onClose }: { selection: SelectedAnomaly; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const { sensorId, anomaly } = selection;
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { element?.close(); document.body.style.overflow = previous; };
  }, []);
  const totalError = Object.values(anomaly.feature_errors).reduce((sum, error) => sum + error, 0);
  return <dialog ref={dialog} className="anomaly-dialog" aria-labelledby="anomaly-title" onCancel={event => { event.preventDefault(); onClose(); }} onClick={event => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="dialog-content"><header className="dialog-header"><div><p className="eyebrow">PATTERN ANALYSIS</p><h2 id="anomaly-title">Unusual pattern · {sensorId}</h2><p className="muted">Detected {time(anomaly.received_at)}</p></div><button autoFocus onClick={onClose} aria-label="Close anomaly details">Close</button></header>
    <p>The reconstruction error exceeded the model’s normal-pattern threshold. This identifies an unusual sequence, not a confirmed hazard or its cause.</p>
    <div className="anomaly-summary"><div><span>Anomaly score</span><strong>{number(anomaly.score ?? 0)}</strong></div><div><span>Threshold</span><strong>{number(anomaly.threshold)}</strong></div><div><span>Above threshold</span><strong>{((anomaly.score ?? 0) / anomaly.threshold).toFixed(1)}×</strong></div><div><span>Window</span><strong>{anomaly.samples} readings</strong></div></div>
    <h3>Reconstruction error by channel</h3><p className="muted">Standardized mean squared error. The percentages show each channel’s share of the total error, not causal importance.</p><div className="feature-errors">{features.map(([key,label]) => {
      const error = anomaly.feature_errors[key];
      const share = error === undefined || totalError === 0 ? 0 : error / totalError * 100;
      return <div key={key}><div><strong>{label}</strong><span>{error === undefined ? 'Unavailable' : `${number(error)} · ${share.toFixed(1)}%`}</span></div><progress max={100} value={share} aria-label={`${label} share of reconstruction error`}/></div>;
    })}</div>
    <h3>Analyzed readings</h3><p className="muted">Oldest to newest · server receipt times in your local timezone. This snapshot stays fixed while live readings continue.</p>
    <div className="table-scroll"><table><thead><tr><th>Sample</th><th>Received</th>{features.map(([key,label]) => <th key={key}>{label}</th>)}</tr></thead><tbody>{anomaly.window.map((reading,index) => <tr key={`${reading.received_at}-${index}`}><td>{index+1}</td><td>{time(reading.received_at)}</td>{features.map(([key]) => <td key={key}>{number(reading[key])}</td>)}</tr>)}</tbody></table>{!anomaly.window.length && <p className="empty">Detailed readings are unavailable for this snapshot. Refresh after updating the backend.</p>}</div>
    <footer className="dialog-footer"><span>Model: {anomaly.model_version}</span><span>Experimental · trained on synthetic data</span></footer></div>
  </dialog>;
}
