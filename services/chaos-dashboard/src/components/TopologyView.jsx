export default function TopologyView({ activeFault, profile, replicas, reachable, latestSample }) {
  const apiAffected = ['pod_termination', 'network_latency', 'cpu_stress', 'memory_stress'].includes(activeFault);
  const dbAffected = activeFault === 'db_outage';
  const apiError = apiAffected || (latestSample && !latestSample.ok && !dbAffected);
  const dbError = dbAffected;

  const nodeColor = (isErr, isWarn) => {
    if (isErr) return '#ef4444';
    if (isWarn) return '#f59e0b';
    return '#14b8a6';
  };

  const linkColor = (isErr) => (isErr ? '#ef4444' : 'rgba(255,255,255,0.22)');

  return (
    <div className="panel">
      <div className="panel-head">
        <div>
          <h2 className="panel-title">Live Cluster Topology</h2>
          <p className="panel-sub">
            {activeFault
              ? `Fault active on ${dbAffected ? 'PostgreSQL link' : 'Order API'} (${activeFault.replace('_', ' ')})`
              : reachable
              ? 'All target microservices reachable and serving traffic'
              : 'Standby telemetry mode — start Order API / Compose stack for live container hits'}
          </p>
        </div>
        <span className={`status-tag ${activeFault ? 'critical' : 'healthy'}`}>
          <span className="dot" />
          {profile.toUpperCase()} · {replicas} {replicas === 1 ? 'REPLICA' : 'REPLICAS'}
        </span>
      </div>

      <div className="topology-wrap">
        <svg viewBox="0 0 820 190" width="100%" role="img" aria-label="Microservices architecture topology">
          {/* Links */}
          <line x1="120" y1="95" x2="188" y2="95" stroke={linkColor(false)} strokeWidth="2" />
          <line x1="300" y1="95" x2="368" y2="95" stroke={linkColor(activeFault === 'network_latency')} strokeWidth="2" strokeDasharray={activeFault === 'network_latency' ? '5 4' : undefined} />
          <line x1="482" y1="95" x2="554" y2="55" stroke={linkColor(dbError)} strokeWidth="2" strokeDasharray={dbError ? '5 4' : undefined} />
          <line x1="482" y1="95" x2="554" y2="135" stroke={linkColor(false)} strokeWidth="2" />
          <line x1="684" y1="55" x2="730" y2="55" stroke="rgba(255,255,255,0.12)" strokeWidth="1.5" strokeDasharray="3 3" />

          {/* Nodes */}
          <g transform="translate(18, 65)">
            <rect width="102" height="60" rx="10" fill="#171f2b" stroke="rgba(255,255,255,0.12)" />
            <text x="51" y="27" textAnchor="middle" fill="#f1f5f9" fontSize="12" fontWeight="600">Ingress</text>
            <text x="51" y="44" textAnchor="middle" fill="#94a3b8" fontSize="10" fontFamily="JetBrains Mono">Users / Locust</text>
          </g>

          <g transform="translate(188, 65)">
            <rect width="112" height="60" rx="10" fill="#171f2b" stroke={nodeColor(false, false)} strokeOpacity="0.6" />
            <text x="56" y="27" textAnchor="middle" fill="#f1f5f9" fontSize="12" fontWeight="600">Storefront</text>
            <text x="56" y="44" textAnchor="middle" fill="#94a3b8" fontSize="10" fontFamily="JetBrains Mono">React / Nginx</text>
          </g>

          <g transform="translate(368, 57)">
            <rect
              width="116"
              height="76"
              rx="10"
              fill={apiError ? '#2a1518' : '#171f2b'}
              stroke={nodeColor(apiError, false)}
              strokeWidth={apiError ? '2' : '1.4'}
            />
            <text x="58" y="28" textAnchor="middle" fill="#f1f5f9" fontSize="12" fontWeight="700">Order API</text>
            <text x="58" y="45" textAnchor="middle" fill="#cbd5e1" fontSize="10" fontFamily="JetBrains Mono">
              FastAPI × {replicas}
            </text>
            <text
              x="58"
              y="62"
              textAnchor="middle"
              fill={apiError ? '#fca5a5' : '#5eead4'}
              fontSize="9.5"
              fontFamily="JetBrains Mono"
            >
              {activeFault && apiAffected ? activeFault.toUpperCase() : latestSample ? `${latestSample.latency_ms}ms` : 'HEALTHY'}
            </text>
          </g>

          <g transform="translate(554, 24)">
            <rect
              width="130"
              height="62"
              rx="10"
              fill={dbError ? '#2a1518' : '#171f2b'}
              stroke={nodeColor(dbError, false)}
              strokeWidth={dbError ? '2' : '1.2'}
            />
            <text x="65" y="27" textAnchor="middle" fill="#f1f5f9" fontSize="12" fontWeight="600">PostgreSQL</text>
            <text
              x="65"
              y="44"
              textAnchor="middle"
              fill={dbError ? '#fca5a5' : '#94a3b8'}
              fontSize="10"
              fontFamily="JetBrains Mono"
            >
              {dbError ? 'PARTITIONED' : 'Primary DB'}
            </text>
          </g>

          <g transform="translate(554, 104)">
            <rect
              width="130"
              height="62"
              rx="10"
              fill="#171f2b"
              stroke={dbError && profile === 'resilient' ? '#f59e0b' : '#14b8a6'}
              strokeOpacity={dbError && profile === 'resilient' ? '0.95' : '0.6'}
              strokeWidth={dbError && profile === 'resilient' ? '2' : '1.2'}
            />
            <text x="65" y="27" textAnchor="middle" fill="#f1f5f9" fontSize="12" fontWeight="600">Redis Cache</text>
            <text
              x="65"
              y="44"
              textAnchor="middle"
              fill={dbError && profile === 'resilient' ? '#fcd34d' : '#94a3b8'}
              fontSize="10"
              fontFamily="JetBrains Mono"
            >
              {dbError && profile === 'resilient' ? 'STALE FALLBACK' : 'Read Cache'}
            </text>
          </g>

          <g transform="translate(722, 24)">
            <rect width="84" height="62" rx="10" fill="#131922" stroke="rgba(255,255,255,0.1)" />
            <text x="42" y="27" textAnchor="middle" fill="#cbd5e1" fontSize="10.5" fontWeight="600">Metrics</text>
            <text x="42" y="43" textAnchor="middle" fill="#64748b" fontSize="9.5" fontFamily="JetBrains Mono">Prom/Graf</text>
          </g>
        </svg>
      </div>
    </div>
  );
}
