import { useEffect, useState } from 'react';
import { Save } from 'lucide-react';

export default function ConfigPanel({ activeConfig, onSave, onPreset }) {
  const [draft, setDraft] = useState(activeConfig);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setDraft(activeConfig);
  }, [activeConfig]);

  if (!draft) return null;

  async function handleSave(e) {
    e.preventDefault();
    setSaving(true);
    try {
      await onSave(draft);
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="panel" onSubmit={handleSave}>
      <div className="panel-head">
        <div>
          <h2 className="panel-title">Self-Healing &amp; Resilience Configuration</h2>
          <p className="panel-sub">Toggle between Baseline (unprotected) and Resilient profiles, or fine-tune individual controls.</p>
        </div>
        <div className="segmented" role="group" aria-label="Resilience presets">
          <button
            type="button"
            className={draft.profile === 'baseline' ? 'active' : ''}
            onClick={() => onPreset('baseline')}
          >
            Baseline
          </button>
          <button
            type="button"
            className={draft.profile === 'resilient' ? 'active' : ''}
            onClick={() => onPreset('resilient')}
          >
            Resilient
          </button>
        </div>
      </div>

      <div className="form-grid" style={{ marginBottom: 18 }}>
        <div className="field">
          <label htmlFor="cfg-replicas">Replicas</label>
          <input
            id="cfg-replicas"
            type="number"
            min="1"
            max="20"
            value={draft.replicas}
            onChange={(e) => setDraft({ ...draft, replicas: Number(e.target.value) })}
          />
        </div>
        <div className="field">
          <label htmlFor="cfg-hc">Health Check Interval (s, 0 = None)</label>
          <input
            id="cfg-hc"
            type="number"
            min="0"
            max="120"
            value={draft.health_check_interval_s}
            onChange={(e) => setDraft({ ...draft, health_check_interval_s: Number(e.target.value) })}
          />
        </div>
        <div className="field">
          <label htmlFor="cfg-cpu">CPU Limit (millicores)</label>
          <input
            id="cfg-cpu"
            type="number"
            min="100"
            max="4000"
            step="50"
            value={draft.cpu_limit_millicores}
            onChange={(e) => setDraft({ ...draft, cpu_limit_millicores: Number(e.target.value) })}
          />
        </div>
        <div className="field">
          <label htmlFor="cfg-mem">Memory Limit (MB)</label>
          <input
            id="cfg-mem"
            type="number"
            min="128"
            max="8192"
            step="64"
            value={draft.memory_limit_mb}
            onChange={(e) => setDraft({ ...draft, memory_limit_mb: Number(e.target.value) })}
          />
        </div>
        <div className="field">
          <label htmlFor="cfg-retries">Max Retries</label>
          <input
            id="cfg-retries"
            type="number"
            min="0"
            max="10"
            value={draft.max_retries}
            onChange={(e) => setDraft({ ...draft, max_retries: Number(e.target.value) })}
          />
        </div>
        <div className="field">
          <label htmlFor="cfg-timeout">Request Timeout (ms)</label>
          <input
            id="cfg-timeout"
            type="number"
            min="100"
            max="30000"
            step="100"
            value={draft.timeout_ms}
            onChange={(e) => setDraft({ ...draft, timeout_ms: Number(e.target.value) })}
          />
        </div>
      </div>

      <div className="form-grid" style={{ marginBottom: 18 }}>
        <label className="toggle-line">
          <span>Readiness Probe (/readyz)</span>
          <input
            type="checkbox"
            checked={draft.readiness_probe_enabled}
            onChange={(e) => setDraft({ ...draft, readiness_probe_enabled: e.target.checked })}
          />
        </label>
        <label className="toggle-line">
          <span>Liveness Probe (/healthz)</span>
          <input
            type="checkbox"
            checked={draft.liveness_probe_enabled}
            onChange={(e) => setDraft({ ...draft, liveness_probe_enabled: e.target.checked })}
          />
        </label>
        <label className="toggle-line">
          <span>HPA Horizontal Autoscaling</span>
          <input
            type="checkbox"
            checked={draft.hpa_enabled}
            onChange={(e) => setDraft({ ...draft, hpa_enabled: e.target.checked })}
          />
        </label>
        <label className="toggle-line">
          <span>Retries with Exponential Backoff</span>
          <input
            type="checkbox"
            checked={draft.retry_enabled}
            onChange={(e) => setDraft({ ...draft, retry_enabled: e.target.checked })}
          />
        </label>
        <label className="toggle-line">
          <span>Circuit Breaker &amp; Redis Fallback</span>
          <input
            type="checkbox"
            checked={draft.circuit_breaker_enabled}
            onChange={(e) => setDraft({ ...draft, circuit_breaker_enabled: e.target.checked })}
          />
        </label>
      </div>

      <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
        <button type="submit" className="btn btn-primary" disabled={saving}>
          <Save size={14} /> {saving ? 'Saving…' : 'Save & Sync to Order API'}
        </button>
      </div>
    </form>
  );
}
