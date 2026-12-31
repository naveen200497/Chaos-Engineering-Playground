const BASE = '';

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${res.status})`);
  }
  return res.json();
}

export const api = {
  status: () => request('/api/status'),
  telemetry: (limit = 60) => request(`/api/telemetry?limit=${limit}`),
  config: () => request('/api/config'),
  updateConfig: (cfg) => request('/api/config', { method: 'PUT', body: JSON.stringify(cfg) }),
  applyPreset: (name) => request(`/api/config/preset/${name}`, { method: 'POST' }),
  experiments: (limit = 50) => request(`/api/experiments?limit=${limit}`),
  experiment: (id) => request(`/api/experiments/${id}`),
  startExperiment: (payload) => request('/api/experiments', { method: 'POST', body: JSON.stringify(payload) }),
  stopExperiment: () => request('/api/experiments/stop', { method: 'POST' }),
  seedDemo: () => request('/api/experiments/seed-demo', { method: 'POST' }),
  deleteExperiment: (id) => request(`/api/experiments/${id}`, { method: 'DELETE' }),
  compare: () => request('/api/compare'),
  latestAdvisor: () => request('/api/advisor/latest'),
};

export const FAULT_LABELS = {
  pod_termination: 'Pod Termination',
  network_latency: 'Network Latency',
  cpu_stress: 'CPU Stress',
  memory_stress: 'Memory Stress',
  db_outage: 'Database Outage',
};

export const FAULT_DESCRIPTIONS = {
  pod_termination: 'Terminates an Order API replica to verify restart speed and failover.',
  network_latency: 'Injects 450 ms delay + 80 ms jitter on incoming API traffic.',
  cpu_stress: 'Sustains heavy CPU load to test throttling, probes, and HPA scaling.',
  memory_stress: 'Allocates 64 MB memory ballast to expose tight OOM resource limits.',
  db_outage: 'Partitions PostgreSQL connectivity to test retries, circuit breaker, and cache fallback.',
};
