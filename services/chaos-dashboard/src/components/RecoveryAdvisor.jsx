import { useState } from 'react';
import { Check, Copy, ShieldCheck, Wrench } from 'lucide-react';
import { FAULT_LABELS } from '../api.js';

export default function RecoveryAdvisor({ report, chaosMeshYaml, onApplyResilient, onSeedDemo }) {
  const [copied, setCopied] = useState(null);

  function copyText(text, label) {
    navigator.clipboard?.writeText(text).catch(() => {});
    setCopied(label);
    setTimeout(() => setCopied(null), 1500);
  }

  if (!report) {
    return (
      <div className="panel">
        <div className="empty-state">
          <Wrench size={28} className="text-muted" />
          <div>No experiment analysis yet. Run a fault experiment or load a sample comparison to generate Recovery Advisor recommendations.</div>
          <button type="button" className="btn btn-primary" onClick={onSeedDemo}>
            Load Sample Comparison
          </button>
        </div>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div className="panel">
        <div className="panel-head">
          <div>
            <h2 className="panel-title">Recovery Advisor Report — {FAULT_LABELS[report.fault_type] || report.fault_type}</h2>
            <p className="panel-sub">{report.summary}</p>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <span className={`status-tag ${report.severity}`}>
              <span className="dot" />
              {report.severity.toUpperCase()}
            </span>
            {report.suggestions.length > 0 && (
              <button type="button" className="btn btn-primary" id="apply-resilient-btn" onClick={onApplyResilient}>
                <ShieldCheck size={15} /> Apply Resilient Profile
              </button>
            )}
          </div>
        </div>

        <div className="kpi-grid" style={{ marginBottom: 18 }}>
          <div style={{ background: 'var(--bg-elevated)', padding: 14, borderRadius: 10 }}>
            <div className="kpi-label">Observed Recovery</div>
            <div className={`kpi-value ${report.observed_mttr_s > 8 ? 'text-critical' : 'text-healthy'}`}>
              {report.observed_mttr_s.toFixed(1)}s
            </div>
            <div className="kpi-foot">Profile: {report.profile}</div>
          </div>
          <div style={{ background: 'var(--bg-elevated)', padding: 14, borderRadius: 10 }}>
            <div className="kpi-label">Estimated After Fix</div>
            <div className="kpi-value text-accent">~{report.estimated_mttr_s.toFixed(1)}s</div>
            <div className="kpi-foot">Based on rule-based model</div>
          </div>
          <div style={{ background: 'var(--bg-elevated)', padding: 14, borderRadius: 10 }}>
            <div className="kpi-label">Projected Speedup</div>
            <div className="kpi-value text-healthy">
              {report.mttr_reduction_pct > 0 ? `-${report.mttr_reduction_pct.toFixed(0)}%` : 'Optimal'}
            </div>
            <div className="kpi-foot">{report.suggestions.length} suggested change(s)</div>
          </div>
        </div>

        <h3 className="panel-title" style={{ marginBottom: 8 }}>Likely Causes</h3>
        <ul className="cause-list">
          {report.likely_causes.map((cause, idx) => (
            <li key={idx}>{cause}</li>
          ))}
        </ul>
      </div>

      <div className="panel">
        <div className="panel-head">
          <div>
            <h3 className="panel-title">Current vs Suggested Configuration</h3>
            <p className="panel-sub">Concrete deployment fixes ranked by estimated MTTR reduction.</p>
          </div>
        </div>
        <div className="data-table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Setting</th>
                <th>Current</th>
                <th>Suggested</th>
                <th>Impact</th>
                <th>Rationale</th>
              </tr>
            </thead>
            <tbody>
              {report.suggestions.length === 0 ? (
                <tr>
                  <td colSpan={5} className="text-healthy">
                    All core resilience controls (replicas, 5s probes, HPA, retries, circuit breaker, limits) are already enabled.
                  </td>
                </tr>
              ) : (
                report.suggestions.map((s) => (
                  <tr key={s.parameter}>
                    <td style={{ fontWeight: 600 }}>{s.parameter}</td>
                    <td className="mono text-critical">{s.current}</td>
                    <td className="mono text-healthy">{s.suggested}</td>
                    <td>
                      <span className={`status-tag ${s.impact === 'high' ? 'critical' : s.impact === 'medium' ? 'warning' : 'healthy'}`}>
                        {s.impact.toUpperCase()}
                      </span>
                    </td>
                    <td className="text-secondary">{s.reason}</td>
                  </tr>
                ))
              )}
              <tr>
                <td style={{ fontWeight: 600 }}>Recovery time</td>
                <td className="mono">{report.observed_mttr_s.toFixed(1)}s</td>
                <td className="mono text-accent">~{report.estimated_mttr_s.toFixed(1)}s (est.)</td>
                <td colSpan={2} className="text-muted">Estimated MTTR after applying recommended Kubernetes configuration</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div className="split-grid">
        <div className="panel">
          <div className="panel-head">
            <div>
              <h3 className="panel-title">Suggested Kubernetes Deployment Patch</h3>
              <p className="panel-sub">Apply with kubectl patch or commit to k8s/order-api-resilient.yaml</p>
            </div>
            <button
              type="button"
              className="btn"
              onClick={() => copyText(report.kubernetes_patch_yaml, 'k8s')}
            >
              {copied === 'k8s' ? <Check size={14} /> : <Copy size={14} />}
              {copied === 'k8s' ? 'Copied' : 'Copy YAML'}
            </button>
          </div>
          <pre className="code-block">{report.kubernetes_patch_yaml}</pre>
        </div>

        {chaosMeshYaml && (
          <div className="panel">
            <div className="panel-head">
              <div>
                <h3 className="panel-title">Chaos Mesh CRD Manifest</h3>
                <p className="panel-sub">Equivalent AKS / k3s experiment resource for Chaos Mesh</p>
              </div>
              <button
                type="button"
                className="btn"
                onClick={() => copyText(chaosMeshYaml, 'crd')}
              >
                {copied === 'crd' ? <Check size={14} /> : <Copy size={14} />}
                {copied === 'crd' ? 'Copied' : 'Copy CRD'}
              </button>
            </div>
            <pre className="code-block">{chaosMeshYaml}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
