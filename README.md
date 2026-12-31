# Chaos Engineering Playground

**Design and Evaluation of a Chaos Engineering Framework for Resilient Cloud-Native Applications**

A web-based chaos engineering platform that injects controlled failures into a cloud-native microservices application (Frontend, Order API, PostgreSQL, Redis), monitors impact live with Prometheus & Grafana, computes quantitative **Resilience Scores** (availability %, MTTR, error rate, P95 latency), compares **Baseline vs Resilient** deployments, and includes a rule-based **Recovery Advisor** that recommends concrete configuration fixes with estimated recovery improvements.

## Architecture

```text
[Chaos Dashboard (React)] → [Chaos API (FastAPI)] → HTTP Fault Hooks / Chaos Mesh CRDs
                                                        ↓ injects faults
[Users / Locust] → [Ingress] → [Storefront (React)] → [Order API (FastAPI)] → [Postgres + Redis]
                                                        ↓ metrics
                                            [Prometheus → Grafana + Alerts]
```

## Key Features

- **One-Click Fault Injection**: Pod Termination, Network Latency, CPU Stress, Memory Stress, and Database Outage.
- **Target Microservices App (`CloudShop`)**: Storefront UI, FastAPI Order API, PostgreSQL primary storage, and Redis read cache with graceful stale fallback.
- **Baseline vs Resilient Profiles**: Toggle between unhardened (`1` replica, no probes, no HPA, no retries/circuit breaker) and self-healing (`3` replicas, `5s` readiness/liveness probes, HPA, retries with backoff, circuit breaker, Redis fallback) modes.
- **Quantitative Resilience Scoring**: Calculates availability (%), error rate (%), mean time to recovery (MTTR), P95 latency, and a weighted `0–100` Resilience Score (`A–F`).
- **Rule-Based Recovery Advisor**: Analyzes observed MTTR against active deployment settings, flags likely root causes, outputs a **Current vs Suggested** comparison table with estimated MTTR improvement, and generates a ready-to-apply Kubernetes patch YAML alongside the equivalent Chaos Mesh CRD manifest.
- **Observability & Load Testing**: Pre-provisioned Prometheus alert rules, Grafana dashboard JSON, and Locust traffic generator.
- **Cloud-Ready IaC & CI/CD**: Kubernetes manifests (`k8s/`), Chaos Mesh CRDs (`k8s/chaos-mesh/`), Azure AKS Terraform (`terraform/`), and GitHub Actions workflow (`.github/workflows/ci-cd.yml`).

## Repository Structure

```text
services/
  order-api/         # Target FastAPI microservice (Postgres, Redis, /metrics, /healthz, /readyz, fault hooks)
  target-frontend/   # CloudShop React storefront (Vite + Nginx)
  chaos-api/         # FastAPI control plane (drivers, scoring, Recovery Advisor, SQLite store)
  chaos-dashboard/   # React SRE dashboard (Vanilla CSS, topology, charts, advisor, compare)
monitoring/
  prometheus/        # Scrape configs and alert rules
  grafana/           # Auto-provisioned datasource and resilience dashboard JSON
load-testing/        # Locust load generator
k8s/                 # Kubernetes manifests (baseline & resilient) + Chaos Mesh CRDs
terraform/           # Azure Resource Group, VNet, ACR, and AKS cluster
.github/workflows/   # CI/CD tests, builds, Terraform validation, GHCR image publishing
```

## Quick Start (Local with Docker Compose)

```bash
cp .env.example .env
docker compose up --build
```

Services:
- **Chaos Dashboard**: `http://localhost:3000`
- **CloudShop Storefront**: `http://localhost:3001`
- **Chaos API**: `http://localhost:8000/docs`
- **Order API**: `http://localhost:8001/docs`
- **Prometheus**: `http://localhost:9090`
- **Grafana**: `http://localhost:3002` (`admin` / `admin`)

To start simulated user traffic with Locust:

```bash
docker compose --profile loadtest up locust
# Open http://localhost:8089
```

## Deploy to Azure AKS + Chaos Mesh

1. **Provision infrastructure with Terraform** (sized for Azure for Students with `Standard_B2s`):
   ```bash
   cd terraform
   terraform init
   terraform apply
   az aks get-credentials --resource-group rg-chaos-playground --name chaosplay-aks
   ```
2. **Deploy manifests (Baseline first for "before" metrics, then Resilient for "after")**:
   ```bash
   kubectl apply -f k8s/namespace.yaml
   kubectl apply -f k8s/configmaps-and-secrets.yaml
   kubectl apply -f k8s/data-tier.yaml
   kubectl apply -f k8s/order-api-baseline.yaml
   kubectl apply -f k8s/target-frontend.yaml
   kubectl apply -f k8s/chaos-control-plane.yaml
   kubectl apply -f k8s/ingress.yaml
   ```
3. **Switch to self-healing Resilient deployment**:
   ```bash
   kubectl apply -f k8s/order-api-resilient.yaml
   ```
4. **Install Chaos Mesh & apply CRD experiments** (optional cluster-level fault driver):
   ```bash
   helm repo add chaos-mesh https://charts.chaos-mesh.org
   helm install chaos-mesh chaos-mesh/chaos-mesh -n chaos-mesh --create-namespace
   kubectl apply -f k8s/chaos-mesh/experiments.yaml
   ```
   Set `CHAOS_DRIVER=chaos-mesh` on the `chaos-api` deployment to submit CRDs directly from the dashboard.

## Running Tests Locally

```bash
# Order API tests
cd services/order-api && PYTHONPATH=. pytest -v

# Chaos API tests (scoring, Recovery Advisor, API endpoints)
cd services/chaos-api && PYTHONPATH=. pytest -v

# Frontend production builds
cd services/target-frontend && npm install && npm run build
cd services/chaos-dashboard && npm install && npm run build
```

## Recovery Advisor Example

| Setting | Current | Suggested |
| :--- | :--- | :--- |
| Replicas | `1` | `3` |
| Health check | `None` | `Every 5s` |
| HPA Autoscaling | `Disabled` | `2–6 pods @ 65% CPU` |
| Retries | `Disabled` | `3 retries (exp. backoff)` |
| Circuit breaker | `Disabled` | `Open after 5 failures` |
| Recovery time | `28.0s` | `~3.0s (estimated)` |