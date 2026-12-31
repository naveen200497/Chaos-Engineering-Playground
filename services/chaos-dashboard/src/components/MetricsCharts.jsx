function SparkChart({ title, subtitle, values, color, min = 0, max, unit = '', latestLabel }) {
  const width = 340;
  const height = 128;
  const padX = 12;
  const padY = 14;

  const safeVals = values.length > 0 ? values : [min, min];
  const computedMax = max !== undefined ? max : Math.max(min + 1, ...safeVals) * 1.15;
  const range = Math.max(0.001, computedMax - min);

  const coords = safeVals.map((v, i) => {
    const x = padX + (safeVals.length === 1 ? 0 : (i / (safeVals.length - 1)) * (width - padX * 2));
    const y = height - padY - ((Math.max(min, Math.min(computedMax, v)) - min) / range) * (height - padY * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });

  const linePath = `M ${coords.join(' L ')}`;
  const areaPath = `${linePath} L ${(width - padX).toFixed(1)},${(height - padY).toFixed(1)} L ${padX},${(height - padY).toFixed(1)} Z`;

  return (
    <div className="panel">
      <div className="panel-head" style={{ marginBottom: 8 }}>
        <div>
          <h3 className="panel-title">{title}</h3>
          <p className="panel-sub">{subtitle}</p>
        </div>
        <span className="mono" style={{ fontSize: '0.95rem', fontWeight: 600, color }}>
          {latestLabel}
        </span>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} width="100%" aria-label={title}>
        <line x1={padX} y1={padY} x2={width - padX} y2={padY} stroke="rgba(255,255,255,0.06)" />
        <line x1={padX} y1={height / 2} x2={width - padX} y2={height / 2} stroke="rgba(255,255,255,0.06)" />
        <line x1={padX} y1={height - padY} x2={width - padX} y2={height - padY} stroke="rgba(255,255,255,0.12)" />
        <path d={areaPath} fill={color} fillOpacity="0.14" />
        <path d={linePath} fill="none" stroke={color} strokeWidth="2.2" strokeLinejoin="round" strokeLinecap="round" />
        <text x={padX} y={11} fill="#64748b" fontSize="9.5" fontFamily="JetBrains Mono">
          {Math.round(computedMax)}{unit}
        </text>
        <text x={padX} y={height - 3} fill="#64748b" fontSize="9.5" fontFamily="JetBrains Mono">
          {Math.round(min)}{unit}
        </text>
      </svg>
    </div>
  );
}

export default function MetricsCharts({ samples }) {
  const availVals = samples.map((s) => s.availability_pct);
  const errVals = samples.map((s) => s.error_rate_pct);
  const latVals = samples.map((s) => s.latency_ms);
  const latest = samples[samples.length - 1];

  return (
    <div className="charts-grid">
      <SparkChart
        title="Availability"
        subtitle="Rolling 25-probe success rate"
        values={availVals}
        min={0}
        max={100}
        unit="%"
        color="#10b981"
        latestLabel={latest ? `${latest.availability_pct.toFixed(1)}%` : '—'}
      />
      <SparkChart
        title="Error Rate"
        subtitle="5xx / unreachable probe percentage"
        values={errVals}
        min={0}
        max={100}
        unit="%"
        color="#ef4444"
        latestLabel={latest ? `${latest.error_rate_pct.toFixed(1)}%` : '—'}
      />
      <SparkChart
        title="Response Latency"
        subtitle="End-to-end Order API round trip"
        values={latVals}
        min={0}
        unit="ms"
        color="#14b8a6"
        latestLabel={latest ? `${latest.latency_ms.toFixed(0)} ms` : '—'}
      />
    </div>
  );
}
