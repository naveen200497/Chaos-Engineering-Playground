import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  BarChart3,
  History,
  SlidersHorizontal,
  Sparkles,
  Zap,
} from 'lucide-react';
import { api, FAULT_LABELS } from './api.js';
import ConfigPanel from './components/ConfigPanel.jsx';
import ExperimentHistory from './components/ExperimentHistory.jsx';
import FaultControls from './components/FaultControls.jsx';
import MetricsCharts from './components/MetricsCharts.jsx';
import RecoveryAdvisor from './components/RecoveryAdvisor.jsx';
import ResilienceCompare from './components/ResilienceCompare.jsx';
import TopologyView from './components/TopologyView.jsx';

const NAV_ITEMS = [
  { id: 'overview', label: 'Overview & Faults', icon: Activity },
  { id: 'advisor', label: 'Recovery Advisor', icon: Sparkles },
  { id: 'compare', label: 'Before vs After', icon: BarChart3 },
  { id: 'config', label: 'Self-Healing Config', icon: SlidersHorizontal },
  { id: 'history', label: 'Experiments Log', icon: History },
];

export default function App() {
  const [tab, setTab] = useState('overview');
  const [status, setStatus] = useState(null);
  const [samples, setSamples] = useState([]);
  const [experiments, setExperiments] = useState([]);
  const [comparison, setComparison] = useState(null);
  const [selectedExp, setSelectedExp] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const fetchAll = useCallback(async () => {
    try {
      const [st, tel, exps, cmp] = await Promise.all([
        api.status(),
        api.telemetry(60),
        api.experiments(50),
        api.compare(),
      ]);
      setStatus(st);
      setSamples(tel.samples || []);
      setExperiments(exps || []);
      setComparison(cmp);
      setError(null);
    } catch (err) {
      setError(`Cannot reach Chaos API: ${err.message}`);
    }
  }, []);

  useEffect(() => {
    fetchAll();
    const id = setInterval(fetchAll, 1500);
    return () => clearInterval(id);
  }, [fetchAll]);

  const activeExp = status?.active_experiment || null;
  const activeConfig = status?.active_config || null;
  const latestSample = samples[samples.length - 1] || null;
  const latestCompleted = experiments.find((e) => e.metrics && e.advisor) || null;
  const advisorTarget = selectedExp || latestCompleted;

  async function handleInject(payload) {
    setBusy(true);
    setError(null);
    try {
      await api.startExperiment(payload);
      await fetchAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleStop() {
    try {
      await api.stopExperiment();
      await fetchAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handlePreset(profile) {
    try {
      await api.applyPreset(profile);
      await fetchAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSaveConfig(cfg) {
    try {
      await api.updateConfig(cfg);
      await fetchAll();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleSeedDemo() {
    setBusy(true);
    try {
      await api.seedDemo();
      setSelectedExp(null);
      await fetchAll();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function handleDelete(id) {
    try {
      await api.deleteExperiment(id);
      if (selectedExp?.id === id) setSelectedExp(null);
      await fetchAll();
    } catch (err) {
      setError(err.message);
    }
  }

  function handleSelectExperiment(exp) {
    setSelectedExp(exp);
    setTab('advisor');
  }

  const pageTitle = NAV_ITEMS.find((n) => n.id === tab)?.label || 'Chaos Engineering Playground';

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark">
            <Zap size={17} />
          </div>
          <div>
            <div className="brand-title">Chaos Playground</div>
            <div className="brand-sub">Resilience Control Plane</div>
          </div>
        </div>

        <nav className="nav-list" aria-label="Dashboard navigation">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
            <button
              type="button"
              key={id}
              id={`nav-${id}`}
              className={`nav-btn ${tab === id ? 'active' : ''}`}
              onClick={() => setTab(id)}
            >
              <Icon size={16} />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-foot">
          <div className="sidebar-foot-row">
            <span>Driver</span>
            <span className="mono text-primary">{status?.driver || '—'}</span>
          </div>
          <div className="sidebar-foot-row">
            <span>Target API</span>
            <span className={`mono ${status?.target_reachable ? 'text-healthy' : 'text-warning'}`}>
              {status?.target_reachable ? 'live' : 'fallback'}
            </span>
          </div>
          <div className="sidebar-foot-row">
            <span>Profile</span>
            <span className="mono text-accent">{activeConfig?.profile || '—'}</span>
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div>
            <h1>{pageTitle}</h1>
            <p className="topbar-sub">
              Design and Evaluation of a Chaos Engineering Framework for Resilient Cloud-Native Applications
            </p>
          </div>
          <div className="topbar-actions">
            {activeConfig && (
              <div className="segmented" role="group" aria-label="Quick profile switch">
                <button
                  type="button"
                  id="preset-baseline-btn"
                  className={activeConfig.profile === 'baseline' ? 'active' : ''}
                  onClick={() => handlePreset('baseline')}
                >
                  Baseline
                </button>
                <button
                  type="button"
                  id="preset-resilient-btn"
                  className={activeConfig.profile === 'resilient' ? 'active' : ''}
                  onClick={() => handlePreset('resilient')}
                >
                  Resilient
                </button>
              </div>
            )}
            <span className={`status-tag ${activeExp ? 'critical' : error ? 'warning' : 'healthy'}`}>
              <span className="dot" />
              {activeExp ? `FAULT: ${FAULT_LABELS[activeExp.fault_type]}` : error ? 'API ISSUE' : 'STEADY STATE'}
            </span>
          </div>
        </header>

        <main className="content">
          {error && (
            <div className="alert-banner" role="alert">
              <span>{error}</span>
            </div>
          )}

          {tab === 'overview' && (
            <>
              <div className="kpi-grid">
                <div className="panel">
                  <div className="kpi-label">Live Availability</div>
                  <div className={`kpi-value ${latestSample && latestSample.availability_pct < 90 ? 'text-critical' : 'text-healthy'}`}>
                    {latestSample ? `${latestSample.availability_pct.toFixed(1)}%` : '—'}
                  </div>
                  <div className="kpi-foot">Rolling 25-request probe window</div>
                </div>
                <div className="panel">
                  <div className="kpi-label">Last MTTR</div>
                  <div className={`kpi-value ${latestCompleted?.metrics?.mttr_s > 8 ? 'text-critical' : 'text-accent'}`}>
                    {latestCompleted?.metrics ? `${latestCompleted.metrics.mttr_s.toFixed(1)}s` : '—'}
                  </div>
                  <div className="kpi-foot">
                    {latestCompleted ? FAULT_LABELS[latestCompleted.fault_type] : 'No completed run yet'}
                  </div>
                </div>
                <div className="panel">
                  <div className="kpi-label">Error Rate</div>
                  <div className={`kpi-value ${latestSample && latestSample.error_rate_pct > 10 ? 'text-critical' : ''}`}>
                    {latestSample ? `${latestSample.error_rate_pct.toFixed(1)}%` : '—'}
                  </div>
                  <div className="kpi-foot">
                    {latestSample ? `HTTP ${latestSample.status_code || 'ERR'} latest` : 'Waiting for telemetry'}
                  </div>
                </div>
                <div className="panel">
                  <div className="kpi-label">Resilience Score</div>
                  <div className="kpi-value text-accent">
                    {latestCompleted?.metrics ? `${latestCompleted.metrics.resilience_score}` : '—'}
                    {latestCompleted?.metrics && (
                      <span style={{ fontSize: '0.95rem', marginLeft: 8, color: 'var(--text-secondary)' }}>
                        / 100 ({latestCompleted.metrics.grade})
                      </span>
                    )}
                  </div>
                  <div className="kpi-foot">
                    {latestCompleted ? `${latestCompleted.profile} profile` : 'Run a fault to compute'}
                  </div>
                </div>
              </div>

              <TopologyView
                activeFault={activeExp?.fault_type || null}
                profile={activeConfig?.profile || 'baseline'}
                replicas={activeConfig?.replicas || 1}
                reachable={Boolean(status?.target_reachable)}
                latestSample={latestSample}
              />

              <FaultControls
                activeExperiment={activeExp}
                onInject={handleInject}
                onStop={handleStop}
                busy={busy}
              />

              <MetricsCharts samples={samples} />

              {latestCompleted?.advisor && (
                <div className="panel">
                  <div className="panel-head" style={{ marginBottom: 8 }}>
                    <div>
                      <h3 className="panel-title">Latest Recovery Advisor Insight</h3>
                      <p className="panel-sub">{latestCompleted.advisor.summary}</p>
                    </div>
                    <button type="button" className="btn btn-primary" onClick={() => setTab('advisor')}>
                      View Full Report
                    </button>
                  </div>
                </div>
              )}
            </>
          )}

          {tab === 'advisor' && (
            <RecoveryAdvisor
              report={advisorTarget?.advisor || null}
              chaosMeshYaml={advisorTarget?.chaos_mesh_yaml || null}
              onApplyResilient={() => handlePreset('resilient')}
              onSeedDemo={handleSeedDemo}
            />
          )}

          {tab === 'compare' && (
            <ResilienceCompare comparison={comparison} onSeedDemo={handleSeedDemo} />
          )}

          {tab === 'config' && (
            <ConfigPanel
              activeConfig={activeConfig}
              onSave={handleSaveConfig}
              onPreset={handlePreset}
            />
          )}

          {tab === 'history' && (
            <ExperimentHistory
              experiments={experiments}
              onSelect={handleSelectExperiment}
              onDelete={handleDelete}
              onSeedDemo={handleSeedDemo}
            />
          )}
        </main>
      </div>
    </div>
  );
}
