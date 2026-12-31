import { useEffect, useState } from 'react';

export default function App() {
  const [products, setProducts] = useState([]);
  const [orders, setOrders] = useState([]);
  const [dataSource, setDataSource] = useState('postgres');
  const [health, setHealth] = useState({ status: 'loading', profile: 'unknown' });
  const [latencyMs, setLatencyMs] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [submittingId, setSubmittingId] = useState(null);

  async function refresh() {
    const t0 = performance.now();
    try {
      const [hRes, pRes, oRes] = await Promise.all([
        fetch('/healthz'),
        fetch('/api/products'),
        fetch('/api/orders'),
      ]);
      const elapsed = Math.round(performance.now() - t0);
      setLatencyMs(elapsed);

      if (!hRes.ok) {
        setHealth({ status: 'down', profile: 'unavailable' });
        setError(`Order API unhealthy (HTTP ${hRes.status}) — likely pod termination or restart.`);
        return;
      }

      const hData = await hRes.json();
      setHealth({ status: 'ok', profile: hData.profile });

      if (pRes.ok) {
        const pData = await pRes.json();
        setProducts(pData.items || []);
      }

      if (!oRes.ok) {
        const body = await oRes.json().catch(() => ({}));
        setError(`Failed to load orders (HTTP ${oRes.status}): ${body.detail || 'database error'}`);
        return;
      }

      const oData = await oRes.json();
      setOrders(oData.items || []);
      setDataSource(oData.source || 'postgres');
      setError(null);
      if (oData.degraded) {
        setNotice('Serving cached orders from Redis while PostgreSQL is degraded (resilient fallback active).');
      } else {
        setNotice(null);
      }
    } catch (err) {
      setHealth({ status: 'down', profile: 'offline' });
      setError(`Network error contacting Order API: ${err.message}`);
    }
  }

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, 4000);
    return () => clearInterval(id);
  }, []);

  async function placeOrder(productId) {
    setSubmittingId(productId);
    setError(null);
    try {
      const res = await fetch('/api/orders', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product_id: productId,
          quantity: 1,
          customer: 'student@cloudshop.dev',
        }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `HTTP ${res.status}`);
      }
      await refresh();
    } catch (err) {
      setError(`Order failed: ${err.message}`);
    } finally {
      setSubmittingId(null);
    }
  }

  const dotClass = error ? 'err' : notice ? 'warn' : health.status === 'ok' ? 'ok' : '';

  return (
    <main className="page">
      <header className="topbar">
        <div className="brand">
          <h1>CloudShop Storefront</h1>
          <p>Target cloud-native application monitored by the Chaos Engineering Playground</p>
        </div>
        <div className="status-row">
          <span className="pill" id="storefront-health-pill">
            <span className={`dot ${dotClass}`} />
            {error ? 'DEGRADED' : notice ? 'FALLBACK' : health.status === 'ok' ? 'HEALTHY' : 'CHECKING'}
          </span>
          <span className="pill">profile: {health.profile}</span>
          <span className="pill">{latencyMs !== null ? `${latencyMs} ms` : '—'}</span>
        </div>
      </header>

      {error && (
        <div className="banner err" role="alert" id="storefront-error-banner">
          {error}
        </div>
      )}
      {!error && notice && (
        <div className="banner warn" role="status" id="storefront-fallback-banner">
          {notice}
        </div>
      )}

      <section aria-label="Catalog" className="grid">
        {products.map((product) => (
          <article className="card" key={product.id}>
            <div>
              <div className="category">{product.category}</div>
              <h3>{product.name}</h3>
            </div>
            <div>
              <div className="price-row">
                <span>${product.price.toFixed(2)}</span>
                <span className="stock">{product.stock} in stock</span>
              </div>
            </div>
            <button
              type="button"
              className="btn"
              id={`buy-${product.id}`}
              disabled={submittingId === product.id}
              onClick={() => placeOrder(product.id)}
            >
              {submittingId === product.id ? 'Placing order…' : 'Place Order'}
            </button>
          </article>
        ))}
      </section>

      <section className="orders-panel" aria-label="Recent Orders">
        <div className="orders-head">
          <h2>Recent Orders</h2>
          <span className="meta">
            source: <strong>{dataSource}</strong> · {orders.length} records
          </span>
        </div>
        <table>
          <thead>
            <tr>
              <th>Order ID</th>
              <th>Product</th>
              <th>Qty</th>
              <th>Total</th>
              <th>Customer</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {orders.length === 0 ? (
              <tr>
                <td colSpan={6} className="meta">
                  No orders available yet.
                </td>
              </tr>
            ) : (
              orders.map((order) => (
                <tr key={order.id}>
                  <td className="mono">{order.id}</td>
                  <td>{order.product_name}</td>
                  <td>{order.quantity}</td>
                  <td className="mono">${Number(order.total_price).toFixed(2)}</td>
                  <td>{order.customer}</td>
                  <td className="mono">{order.status}</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </section>
    </main>
  );
}
