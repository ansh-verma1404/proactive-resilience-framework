# Validation Notes

This repository keeps a small validation layer so the project is understandable without sharing every local experiment artifact.

## What Was Validated

- Prometheus-driven collection of CPU, memory, restart, and replica metrics
- Baseline mode versus automated mode
- Controlled fault injection through Kubernetes deployment actions
- Recovery tracking using MTTR and availability impact
- Incident clustering and resilience scoring

## Example Comparative Table

The values below are representative prototype outcomes used to explain the framework behavior in the project report and demo.

| Service | Fault | Mode | Detection Latency (s) | MTTR (s) | Availability Drop (%) | Action Success | Resilience Score |
|---|---|---:|---:|---:|---:|---|---:|
| cartservice | PodChaos | Baseline | 6 | 48 | 18 | No | 62.40 |
| cartservice | PodChaos | Automated | 3 | 26 | 9 | Yes | 84.10 |
| cartservice | NetworkChaos | Baseline | 8 | 57 | 22 | No | 58.75 |
| cartservice | NetworkChaos | Automated | 4 | 31 | 11 | Yes | 81.60 |

## Honest Findings

- Automation does not always beat Kubernetes native self-healing for short-lived faults.
- The framework is still valuable because it adds early detection, repeatable remediation logic, recovery evidence, and learning from repeated incidents.
- The strongest use case is not “automatic fixes always win”; it is “the system can detect, act, measure, and compare outcomes across services.”

## Recommended Demo Evidence

- Prometheus query output proving live metrics
- Grafana graphs showing failure peaks and recovery
- Terminal output from `brain.py`
- Dashboard output from `dashboard_server.py`

## Suggested Panel Claim

This project demonstrates a closed-loop resilience workflow on top of Kubernetes observability rather than a standalone monitoring dashboard.
