# Proactive Self-Healing Resilience Framework for Kubernetes Microservices

A research-oriented Kubernetes resilience prototype that extends observability into a closed-loop recovery workflow.

Built by **Ansh Verma**  
GitHub: [github.com/ansh-verma1404](https://github.com/ansh-verma1404)

## Overview

Modern cloud-native systems are good at **observing failures**, but much weaker at **responding to them intelligently and proving whether resilience improved**.

This project explores that gap by building a framework that can:

- observe live service metrics from Prometheus
- detect abnormal behavior using rules and anomaly detection
- trigger safe remediation actions in Kubernetes
- track recovery behavior with MTTR and availability impact
- cluster repeated incidents and assign resilience scores

In short, the project moves from:

**monitoring -> alerting**

to:

**observe -> detect -> classify -> remediate -> recover -> learn**

## Problem Statement

Tools like **Prometheus** and **Grafana** provide excellent observability, but they do not by themselves:

- decide whether a metric spike is a meaningful incident
- choose a remediation action
- execute recovery logic
- compare baseline versus automated handling
- quantify resilience improvement across repeated experiments

This framework adds that missing resilience layer on top of Kubernetes and the observability stack.

## Core Features

- **Prometheus-backed telemetry**
  - CPU usage
  - memory usage
  - restart count
  - available replicas
  - desired replicas
  - service latency

- **Hybrid anomaly detection**
  - rule-based thresholds
  - ML-assisted anomaly detection using Isolation Forest
  - stability logic to reduce noisy false positives

- **Two experiment modes**
  - `baseline`: detect and measure only
  - `automated`: detect, remediate, then measure outcome

- **Automated remediation**
  - rollout restart
  - safe scale-up
  - policy-driven execution path

- **Recovery evaluation**
  - detection latency
  - MTTR
  - availability drop
  - action success
  - resilience score

- **Incident learning**
  - failure signatures
  - clustering of repeated incidents
  - reusable remediation insight

- **Dashboard and evidence layer**
  - lightweight Python dashboard
  - Grafana links for failure peaks and recovery trends

## System Architecture

```mermaid
flowchart LR
    A["Prometheus Metrics"] --> B["Resilience Brain"]
    H["HTTP Probes / Service Health"] --> B
    B --> C["Failure Classification"]
    C --> D["Remediation Decision"]
    D --> E["Kubernetes Action Layer"]
    B --> F["Recovery Tracking"]
    F --> G["Scoring + Incident Clustering"]
    G --> I["Dashboard + Grafana Evidence"]
```

## Tech Stack

- Python
- Kubernetes
- Prometheus
- Grafana
- Pandas
- Scikit-learn
- PostgreSQL (optional, local fallback supported)

## Repository Structure

```text
.
├── brain.py                  # Main resilience loop
├── prometheus_collector.py   # Prometheus queries and latency probes
├── fix_executor.py           # Automated remediation actions
├── recovery_tracker.py       # MTTR and recovery measurement
├── cluster_failures.py       # Incident clustering
├── resilience_score.py       # Composite resilience scoring
├── dashboard_server.py       # Lightweight dashboard server
├── services_config.py        # Multi-service configuration
├── k8s/                      # Demo Kubernetes manifests
├── scripts/                  # Demo and fault injection scripts
└── docs/                     # Demo notes, validation, summary
```

## What Makes This Different

This is **not just a monitoring dashboard**.

The project combines:

- observability
- anomaly reasoning
- remediation execution
- recovery validation
- incident learning

into a **single resilience workflow**.

That makes it useful as:

- a major project
- a research prototype
- a resilience experimentation framework

## Validation Snapshot

This public repository intentionally includes the parts that best validate the work:

- core resilience engine code
- Kubernetes manifests for demo services
- fault injection and demo scripts
- experiment and validation documentation

See:

- [Validation Notes](./docs/VALIDATION.md)
- [Project Summary](./docs/PROJECT_SUMMARY.md)
- [Demo Guide](./docs/DEMO_GUIDE.md)

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Switch to the correct Kubernetes context

```bash
kubectl config use-context kind-resilience-platform
```

### 3. Start the required local forwards

```bash
./scripts/start_demo_ports.sh
```

### 4. Verify readiness

```bash
./scripts/check_demo_ready.sh
```

### 5. Run the resilience brain

Automated mode:

```bash
python3 brain.py --service orderservice --mode automated --demo-sensitive
```

Baseline mode:

```bash
python3 brain.py --service orderservice --mode baseline --demo-sensitive
```

### 6. Inject a controlled fault

```bash
./scripts/demo_fault.sh orderservice replica-drop 20
```

### 7. Launch the dashboard

```bash
python3 dashboard_server.py
```

## Demo Workflow

The simplest demonstration flow is:

1. Run `baseline` mode on one service
2. Inject a fault
3. Observe anomaly detection and natural recovery
4. Run `automated` mode on the same service
5. Inject the same fault again
6. Compare MTTR, action success, and resilience score

Recommended demo service:

- `orderservice`

Recommended fault:

- `replica-drop`
- or `outage`

## Example Evaluation Dimensions

The framework is designed to compare:

- detection latency
- MTTR
- availability drop
- action success
- resilience score

This makes the project stronger than a pure feature demo because it supports **baseline vs automated evaluation**.

## Honest Findings

One of the key observations from this work is that:

> automation does not always outperform Kubernetes native self-healing for short-lived, lightweight faults.

That is an important result, not a weakness. It shows the framework is measuring resilience honestly rather than forcing a success claim.

The strongest value of the project is that it can:

- detect
- act
- measure
- compare
- learn

across repeated experiments.

## Project Status

This repository represents a **major-project / research prototype**, not a production SaaS platform.

It is ready to demonstrate:

- architecture
- experimentation
- resilience workflow
- engineering depth

It is not yet positioned as a fully hardened production system.

## Public Repository Scope

To keep this repository clean and presentation-focused, it does **not** include:

- local logs
- local report artifacts
- temporary datasets and model outputs
- machine-specific debug clutter

Only the files necessary to understand, run, and validate the framework are included.

## Author

**Ansh Verma**  
GitHub: [github.com/ansh-verma1404](https://github.com/ansh-verma1404)

