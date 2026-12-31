import { Trash2 } from 'lucide-react';
import { FAULT_LABELS } from '../api.js';

export default function ExperimentHistory({ experiments, onSelect, onDelete, onSeedDemo }) {
  if (!experiments || experiments.length === 0) {
    return (
      <div className="panel">
        <div className="empty-state">
          <div>No chaos experiments recorded yet. Inject a fault from Overview or load the sample comparison.</div>
          <button type="button" className="btn btn-primary" onClick={onSeedDemo}>
            Load Sample Comparison
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h2 className="panel-title">Experiment History</h2>
          <p className="panel-sub">Click any row to open its Recovery Advisor report and Chaos Mesh CRD YAML.</p>
        </div>
        <span className="status-tag">{experiments.length} runs</span>
      </div>
      <div className="data-table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th>Experiment</th>
              <th>Fault</th>
              <th>Profile</th>
              <th>Status</th>
              <th>Availability</th>
              <th>MTTR</th>
              <th>Error Rate</th>
              <th>Score</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {experiments.map((exp) => (
              <tr key={exp.id} className="clickable" onClick={() => onSelect(exp)}>
                <td className="mono">
                  {exp.id}
                  {exp.is_demo && (
                    <span className="text-muted" style={{ marginLeft: 6, fontSize: '0.68rem' }}>
                      sample
                    </span>
                  )}
                </td>
                <td style={{ fontWeight: 600 }}>{FAULT_LABELS[exp.fault_type] || exp.fault_type}</td>
                <td>
                  <span className={`status-tag ${exp.profile === 'resilient' ? 'healthy' : 'warning'}`}>
                    {exp.profile}
                  </span>
                </td>
                <td className="mono">{exp.status}</td>
                <td className="mono">{exp.metrics ? `${exp.metrics.availability_pct.toFixed(1)}%` : '—'}</td>
                <td className="mono">{exp.metrics ? `${exp.metrics.mttr_s.toFixed(1)}s` : '—'}</td>
                <td className="mono">{exp.metrics ? `${exp.metrics.error_rate_pct.toFixed(1)}%` : '—'}</td>
                <td className="mono" style={{ fontWeight: 600 }}>
                  {exp.metrics ? `${exp.metrics.resilience_score} (${exp.metrics.grade})` : '—'}
                </td>
                <td onClick={(e) => e.stopPropagation()}>
                  <button
                    type="button"
                    className="btn"
                    style={{ padding: '5px 8px' }}
                    aria-label={`Delete ${exp.id}`}
                    onClick={() => onDelete(exp.id)}
                  >
                    <Trash2 size={13} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
