import { BarChart3 } from 'lucide-react';
import { FAULT_LABELS } from '../api.js';

export default function ResilienceCompare({ comparison, onSeedDemo }) {
  const summary = comparison?.summary;
  const rows = comparison?.by_fault || [];

  if (!summary || (summary.baseline.count === 0 && summary.resilient.count === 0)) {
    return (
      <div className="panel">
        <div className="empty-state">
          <BarChart3 size={28} className="text-muted" />
          <div>Run experiments under both Baseline and Resilient profiles to compare Resilience Score, Availability, and MTTR.</div>
          <button type="button" className="btn btn-primary" id="seed-demo-btn" onClick={onSeedDemo}>
            Load Sample Comparison
          </button>
        </div>
      </div>
    );
  }

  const base = summary.baseline;
  const res = summary.resilient;
  const scoreGain = res.count > 0 && base.count > 0 ? res.avg_score - base.avg_score : null;
  const mttrGain =
    res.count > 0 && base.count > 0 && base.avg_mttr_s > 0
      ? Math.round(((base.avg_mttr_s - res.avg_mttr_s) / base.avg_mttr_s) * 100)
      : null;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="kpi-grid">
        <div className="panel">
          <div className="kpi-label">Resilience Score (Before)</div>
          <div className="kpi-value text-critical">{base.count ? base.avg_score : '—'}</div>
          <div className="kpi-foot">{base.count} baseline run(s)</div>
        </div>
        <div className="panel">
          <div className="kpi-label">Resilience Score (After)</div>
          <div className="kpi-value text-healthy">{res.count ? res.avg_score : '—'}</div>
          <div className="kpi-foot">
            {scoreGain !== null ? `+${scoreGain} pts improvement` : `${res.count} resilient run(s)`}
          </div>
        </div>
        <div className="panel">
          <div className="kpi-label">Average MTTR</div>
          <div className="kpi-value text-accent">
            {base.count ? `${base.avg_mttr_s.toFixed(1)}s` : '—'} → {res.count ? `${res.avg_mttr_s.toFixed(1)}s` : '—'}
          </div>
          <div className="kpi-foot">
            {mttrGain !== null ? `${mttrGain}% faster recovery` : 'Run both profiles for delta'}
          </div>
        </div>
        <div className="panel">
          <div className="kpi-label">Avg Availability</div>
          <div className="kpi-value">
            {base.count ? `${base.avg_availability_pct.toFixed(1)}%` : '—'} → {res.count ? `${res.avg_availability_pct.toFixed(1)}%` : '—'}
          </div>
          <div className="kpi-foot">
            Error rate {base.avg_error_rate_pct.toFixed(1)}% → {res.avg_error_rate_pct.toFixed(1)}%
          </div>
        </div>
      </div>

      <div className="panel">
        <div className="panel-head">
          <div>
            <h2 className="panel-title">Resilience Score by Fault Scenario</h2>
            <p className="panel-sub">Higher is better (0–100 composite of availability, MTTR, error rate, and P95 latency).</p>
          </div>
        </div>
        {rows.map((row) => (
          <div className="compare-bar-row" key={row.fault_type}>
            <div>
              <div style={{ fontWeight: 600, fontSize: '0.86rem' }}>{FAULT_LABELS[row.fault_type] || row.fault_type}</div>
              {row.score_delta !== null && (
                <div className="mono text-healthy" style={{ fontSize: '0.73rem' }}>
                  +{row.score_delta} pts
                </div>
              )}
            </div>
            <div className="bar-track-group">
              <div className="bar-line">
                <span className="text-muted">Baseline</span>
                <div className="bar-track">
                  <div
                    className="bar-fill"
                    style={{ width: `${row.baseline?.resilience_score || 0}%`, background: '#ef4444' }}
                  />
                </div>
                <span className="mono" style={{ textAlign: 'right' }}>
                  {row.baseline ? `${row.baseline.resilience_score} (${row.baseline.grade})` : '—'}
                </span>
              </div>
              <div className="bar-line">
                <span className="text-muted">Resilient</span>
                <div className="bar-track">
                  <div
                    className="bar-fill"
                    style={{ width: `${row.resilient?.resilience_score || 0}%`, background: '#10b981' }}
                  />
                </div>
                <span className="mono" style={{ textAlign: 'right' }}>
                  {row.resilient ? `${row.resilient.resilience_score} (${row.resilient.grade})` : '—'}
                </span>
              </div>
            </div>
          </div>
        ))}
      </div>

      <div className="panel">
        <div className="panel-head">
          <div>
            <h3 className="panel-title">Mean Time to Recovery (MTTR) Comparison</h3>
            <p className="panel-sub">Seconds from first failed probe until service returns healthy responses.</p>
          </div>
        </div>
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Fault Scenario</th>
                <th>Baseline MTTR</th>
                <th>Resilient MTTR</th>
                <th>Baseline Avail.</th>
                <th>Resilient Avail.</th>
                <th>Speedup</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.fault_type}>
                  <td style={{ fontWeight: 600 }}>{FAULT_LABELS[row.fault_type] || row.fault_type}</td>
                  <td className="mono text-critical">{row.baseline ? `${row.baseline.mttr_s.toFixed(1)}s` : '—'}</td>
                  <td className="mono text-healthy">{row.resilient ? `${row.resilient.mttr_s.toFixed(1)}s` : '—'}</td>
                  <td className="mono">{row.baseline ? `${row.baseline.availability_pct.toFixed(1)}%` : '—'}</td>
                  <td className="mono">{row.resilient ? `${row.resilient.availability_pct.toFixed(1)}%` : '—'}</td>
                  <td className="mono text-accent">
                    {row.mttr_improvement_pct !== null ? `-${row.mttr_improvement_pct}%` : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
