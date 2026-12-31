import { useState } from 'react';
import { Cpu, DatabaseZap, HardDrive, Square, Timer, Zap } from 'lucide-react';
import { FAULT_DESCRIPTIONS, FAULT_LABELS } from '../api.js';

const FAULT_LIST = [
  { key: 'pod_termination', icon: Zap, defaultParams: {} },
  { key: 'network_latency', icon: Timer, defaultParams: { latency_ms: 450, jitter_ms: 80 } },
  { key: 'cpu_stress', icon: Cpu, defaultParams: { cpu_pct: 85 } },
  { key: 'memory_stress', icon: HardDrive, defaultParams: { memory_mb: 64 } },
  { key: 'db_outage', icon: DatabaseZap, defaultParams: {} },
];

export default function FaultControls({ activeExperiment, onInject, onStop, busy }) {
  const [duration, setDuration] = useState(16);

  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h2 className="panel-title">One-Click Fault Injection</h2>
          <p className="panel-sub">Select a failure scenario to inject into Order API and measure recovery live.</p>
        </div>
        {activeExperiment && (
          <button type="button" className="btn btn-danger" id="stop-experiment-btn" onClick={onStop}>
            <Square size={14} /> Stop Experiment
          </button>
        )}
      </div>

      <div className="slider-row">
        <label htmlFor="fault-duration">Duration</label>
        <input
          id="fault-duration"
          type="range"
          min="8"
          max="45"
          value={duration}
          onChange={(e) => setDuration(Number(e.target.value))}
          disabled={Boolean(activeExperiment)}
        />
        <span className="mono">{duration}s</span>
        {activeExperiment && (
          <span className="status-tag critical">
            <span className="dot" />
            Running: {FAULT_LABELS[activeExperiment.fault_type]} ({activeExperiment.timeline?.length || 0}s)
          </span>
        )}
      </div>

      <div className="fault-grid">
        {FAULT_LIST.map(({ key, icon: Icon, defaultParams }) => (
          <button
            type="button"
            key={key}
            id={`inject-${key}`}
            className="fault-btn"
            disabled={busy || Boolean(activeExperiment)}
            onClick={() => onInject({ fault_type: key, duration_s: duration, target_service: 'order-api', params: defaultParams })}
          >
            <div className="fault-btn-title">
              <span>{FAULT_LABELS[key]}</span>
              <Icon size={15} className="text-accent" />
            </div>
            <span className="fault-btn-desc">{FAULT_DESCRIPTIONS[key]}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
