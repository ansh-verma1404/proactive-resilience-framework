# Showcase Demo Guide

## Why Use This Instead of Only Chaos Mesh

Chaos Mesh is useful, but in small demo clusters it can be too fast or too mild to create visually obvious failure peaks.

For a strong demo, use:

- `restart` for quick disturbance
- `outage` for a very visible fault
- `replica-drop` when the service has more than one replica

These faults are easier to explain, easier to capture in Grafana, and easier for the resilience brain to detect consistently.

## One Command To Watch Many Services

Run one common brain process that launches one child brain per service:

```bash
cd proactive-resilience-framework
python3 brain.py --service all --mode automated --demo-sensitive
```

This creates one log file per service in:

```text
./logs
```

To watch only a few services:

```bash
python3 brain.py --services cartservice,api-gateway,userservice,orderservice --mode automated --demo-sensitive
```

For baseline:

```bash
python3 brain.py --services cartservice,api-gateway,userservice,orderservice --mode baseline --demo-sensitive
```

## Required Terminals

### Terminal 1: All demo port-forwards

```bash
cd proactive-resilience-framework
./scripts/start_demo_ports.sh
```

This keeps Prometheus, Grafana, and all demo-service ports alive. If a pod restarts, the script reconnects automatically.

### Terminal 2: Dashboard

```bash
cd proactive-resilience-framework
python3 dashboard_server.py
```

### Terminal 3: Multi-service brain

```bash
cd proactive-resilience-framework
python3 brain.py --services cartservice,api-gateway,userservice,orderservice --mode automated --demo-sensitive
```

### Terminal 4: Fault injection

Use this terminal to inject restart/outage faults.

## Best Demo Sequence

### Demo A: Baseline vs Automated on One Service

1. Run baseline:

```bash
python3 brain.py --service api-gateway --mode baseline --demo-sensitive
```

2. Inject visible outage:

```bash
./scripts/demo_fault.sh api-gateway outage 20
```

3. Record:
- anomaly detection time
- no automated fix
- MTTR
- resilience score

4. Run automated:

```bash
python3 brain.py --service api-gateway --mode automated --demo-sensitive
```

5. Inject same fault:

```bash
./scripts/demo_fault.sh api-gateway outage 20
```

6. Compare the dashboard and logs.

### Demo B: Multi-Service Monitoring

Run one brain command for:

- `cartservice`
- `api-gateway`
- `userservice`
- `orderservice`

Then inject one fault at a time:

```bash
./scripts/demo_fault.sh userservice restart
./scripts/demo_fault.sh orderservice outage 20
./scripts/demo_fault.sh api-gateway restart
```

This showcases:

- one control plane
- multiple monitored services
- per-service resilience logs
- per-service graphs in Grafana

## If Ports Disconnect During Faults

That is normal with plain `kubectl port-forward`, because the pod being forwarded may be restarted or replaced.

Use:

```bash
./scripts/start_demo_ports.sh
```

instead of opening raw `kubectl port-forward` commands manually.

After the demo, stop them with:

```bash
./scripts/stop_demo_ports.sh
```

## What To Show During Viva

1. The framework is using Prometheus directly for CPU, memory, restarts, and replica availability.
2. Grafana shows the actual failure peak and recovery curve.
3. The resilience brain detects the incident and decides whether to act.
4. In automated mode, remediation is attempted.
5. The dashboard stores MTTR, detection latency, action outcome, and resilience score.

## Recommended Experiment Investment

### Minimum Demo-Ready Set

- 4 services
- 2 fault types
- 2 modes
- 2 repetitions

Total: `32 runs`

### Fast Practical Set

- 3 services
- 2 fault types
- 2 modes
- 2 repetitions

Total: `24 runs`

This is the best tradeoff for your current project stage.
