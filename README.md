# Proactive Resilience Framework

A Kubernetes-focused prototype that closes the gap between observability and resilience automation.

Built by **Ansh Verma**  
GitHub: [github.com/ansh-verma1404](http://github.com/ansh-verma1404)

## What This Project Solves

Most cloud-native stacks can observe failures, but they stop at dashboards and alerts. This project explores a closed-loop approach:

**Observe -> Detect -> Classify -> Remediate -> Recover -> Learn**

The framework combines Prometheus, Grafana, Kubernetes, anomaly detection, automated remediation, recovery tracking, clustering, and resilience scoring into one experimental workflow.

## Key Capabilities

- Collects live service metrics from Prometheus
- Detects abnormal behavior using rule-based logic plus Isolation Forest
- Supports `baseline` and `automated` experiment modes
- Executes remediation actions such as safe scale-up or rollout restart
- Tracks detection latency, MTTR, availability drop, and action success
- Stores failure signatures and clusters repeated incidents
- Serves a lightweight dashboard for resilience evidence

## Architecture

```mermaid
flowchart LR
    A["Prometheus Metrics"] --> B["Resilience Brain"]
    G["HTTP Probe / Service Health"] --> B
    B --> C["Failure Classification"]
    C --> D["Automated Remediation"]
    D --> E["Kubernetes Deployments"]
    B --> F["Recovery Tracking + Scoring"]
    F --> H["Dashboard + Grafana Evidence"]
```

## Validation Snapshot

This repository intentionally keeps the files that help explain and validate the project:

- Core Python modules for anomaly detection and recovery tracking
- Kubernetes manifests for demo microservices
- Demo scripts for fault injection and port forwarding
- Documentation for demo flow and validation

Sample comparative results are documented in [docs/VALIDATION.md](./docs/VALIDATION.md).

## Tech Stack

- Python
- Kubernetes
- Prometheus
- Grafana
- Pandas
- Scikit-learn
- PostgreSQL (optional)

## Repository Layout

```text
.
├── brain.py
├── dashboard_server.py
├── prometheus_collector.py
├── services_config.py
├── k8s/
├── scripts/
└── docs/
```

## Quick Start

1. Install dependencies:

```bash
pip install -r requirements.txt
```

2. Switch to the correct cluster:

```bash
kubectl config use-context kind-resilience-platform
```

3. Start the support ports:

```bash
./scripts/start_demo_ports.sh
```

4. Verify local readiness:

```bash
./scripts/check_demo_ready.sh
```

5. Start the resilience brain:

```bash
python3 brain.py --service orderservice --mode automated --demo-sensitive
```

6. Inject a demo fault:

```bash
./scripts/demo_fault.sh orderservice replica-drop 20
```

7. Launch the dashboard:

```bash
python3 dashboard_server.py
```

## Baseline vs Automated

- `baseline`: detect and measure recovery without executing a fix
- `automated`: detect, remediate, then compare the outcome

This is useful for demonstrating when automation improves resilience and when Kubernetes native self-healing is already enough.

## Project Status

This is a **major-project / research prototype**, not a production platform.  
The goal is to demonstrate architecture, experimentation, and resilience evidence honestly.

## Useful Docs

- [Demo Guide](./docs/DEMO_GUIDE.md)
- [Validation Notes](./docs/VALIDATION.md)
- [Public Project Summary](./docs/PROJECT_SUMMARY.md)
