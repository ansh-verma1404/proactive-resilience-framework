import csv
import os
import time
import uuid
import argparse
import subprocess
import sys
from datetime import datetime, timezone

import joblib
import pandas as pd
from sklearn.ensemble import IsolationForest

from db import register_experiment, save_system_metrics
from prometheus_collector import collect_system_metrics
from recovery_tracker import RecoveryTracker
from services_config import get_service_config, list_services


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


parser = argparse.ArgumentParser(description="Run the resilience brain for one service.")
parser.add_argument(
    "--service",
    default="cartservice",
    help="Service name from services_config.py, or 'all' to run one brain per configured service",
)
parser.add_argument(
    "--services",
    default="",
    help="Optional comma-separated service list for multi-service mode, for example: cartservice,api-gateway,userservice",
)
parser.add_argument(
    "--mode",
    default="automated",
    choices=["automated", "baseline"],
    help="automated executes fixes, baseline only detects and measures",
)
parser.add_argument(
    "--demo-sensitive",
    action="store_true",
    help="Use more sensitive thresholds for demos and chaos experiments",
)
args = parser.parse_args()

if args.service == "all" or args.services:
    requested_services = (
        [svc.strip() for svc in args.services.split(",") if svc.strip()]
        if args.services
        else list_services()
    )
    available_services = set(list_services())
    invalid_services = [svc for svc in requested_services if svc not in available_services]
    if invalid_services:
        available = ", ".join(list_services())
        raise SystemExit(
            f"Unknown services: {', '.join(invalid_services)}. Available services: {available}"
        )

    logs_dir = os.path.join(SCRIPT_DIR, "logs")
    os.makedirs(logs_dir, exist_ok=True)
    processes = []

    print("Starting multi-service resilience brain")
    print("Services:", ", ".join(requested_services))
    print("Mode:", args.mode)
    print("Demo sensitive:", args.demo_sensitive)

    try:
        for service_name in requested_services:
            log_path = os.path.join(logs_dir, f"{service_name}_{args.mode}.log")
            log_handle = open(log_path, "a", buffering=1)
            cmd = [
                sys.executable,
                "-u",
                __file__,
                "--service",
                service_name,
                "--mode",
                args.mode,
            ]
            if args.demo_sensitive:
                cmd.append("--demo-sensitive")

            proc = subprocess.Popen(
                cmd,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                cwd=SCRIPT_DIR,
                env={**os.environ, "PYTHONUNBUFFERED": "1"},
            )
            processes.append((service_name, proc, log_handle, log_path))
            print(f"[{service_name}] pid={proc.pid} log={log_path}")

        print("Multi-service runner active. Press Ctrl+C to stop all brains.")
        while True:
            time.sleep(2)
            for service_name, proc, _, log_path in processes:
                if proc.poll() is not None:
                    print(
                        f"[{service_name}] exited with code {proc.returncode}. Check log: {log_path}"
                    )
                    raise SystemExit(proc.returncode or 0)
    except KeyboardInterrupt:
        print("Stopping all service brains...")
        for _, proc, _, _ in processes:
            if proc.poll() is None:
                proc.terminate()
        for _, proc, _, _ in processes:
            if proc.poll() is None:
                proc.wait(timeout=10)
    finally:
        for _, _, log_handle, _ in processes:
            log_handle.close()
    raise SystemExit(0)

SERVICE_CONFIG = get_service_config(args.service)
SERVICE_NAME = SERVICE_CONFIG["service"]
NAMESPACE = SERVICE_CONFIG["namespace"]
DEPLOYMENT = SERVICE_CONFIG["deployment"]
RUN_MODE = args.mode
DEMO_SENSITIVE = args.demo_sensitive


# ======================================================
# CONFIG
# ======================================================
BASE_DIR = SCRIPT_DIR
DATA_FILE = os.path.join(BASE_DIR, f"dataset_{SERVICE_NAME}.csv")
MODEL_FILE = os.path.join(BASE_DIR, f"model_{SERVICE_NAME}.pkl")

SLEEP_INTERVAL = 1
MIN_FAILURE_DURATION = 5 if DEMO_SENSITIVE else 10

ANOMALY_STABILITY = 2 if DEMO_SENSITIVE else 3
RECOVERY_STABILITY = 3 if DEMO_SENSITIVE else 4
COOLDOWN = 10
MODEL_RETRAIN_INTERVAL = 25
BASELINE_ALPHA = 0.2
MIN_BASELINE_SAMPLES = 12


# ======================================================
# STATE
# ======================================================
t_injected = None
t_detected = None
failure_type_global = None
run_number = 1

anomaly_count = 0
healthy_count = 0
sample_count = 0
baseline_sample_count = 0

baseline_memory = None
baseline_ready_pods = None
prev_restarts = None
prev_cpu = None
candidate_anomaly_time = None

failure_start_time = None
last_recovery_time = None
last_fix_result = None

model = None


# ======================================================
# EXPERIMENT SETUP
# ======================================================
current_experiment_id = uuid.uuid4()
print(f"Experiment registered: {current_experiment_id}")
print(f"Service target: {SERVICE_NAME} ({NAMESPACE}/{DEPLOYMENT})")
print(f"Run mode: {RUN_MODE}")
print(f"Demo sensitive: {DEMO_SENSITIVE}")

register_experiment(
    {
        "experiment_id": str(current_experiment_id),
        "experiment_type": f"observational_resilience_run_{RUN_MODE}",
        "service": SERVICE_NAME,
        "namespace": NAMESPACE,
        "target": f"deployment/{DEPLOYMENT}",
        "blast_radius": "single-service",
        "start_time": datetime.now(timezone.utc),
    }
)


# ======================================================
# TRACKER
# ======================================================
tracker = RecoveryTracker(
    experiment_id=str(current_experiment_id),
    baseline_ready_pods=None,
)


# ======================================================
# CLASSIFIER
# ======================================================
def classify_failure(rows, latency, memory, restart_spike, ready_pods, total_pods):
    cpu = rows[0][0]

    if baseline_memory is not None and memory > 1.5 * baseline_memory and restart_spike > 5:
        return "memory_collapse"

    if total_pods > 0 and ready_pods < total_pods:
        return "availability_drop"

    if baseline_ready_pods is not None and baseline_ready_pods > 0:
        if ready_pods < max(1, 0.95 * baseline_ready_pods):
            return "availability_drop"
        if rows[0][2] > 0 and restart_spike > 0:
            return "crash_loop"

    if cpu > 1.1:
        return "cpu_saturation"

    if restart_spike > 5:
        return "crash_loop"

    if latency > 0.1:
        return "network_degradation"

    return "transient_anomaly"


def suggest_fix(failure_class):
    return {
        "memory_collapse": "increase_memory_limit",
        "cpu_saturation": "increase_cpu_limit",
        "crash_loop": "restart_service",
        "network_degradation": "check_network",
        "availability_drop": "restart_service",
        "resource_drift": "increase_cpu_limit",
    }.get(failure_class, "investigate_manually")


# ======================================================
# HEALTH / BASELINE
# ======================================================
def update_baseline(metrics):
    global baseline_memory, baseline_ready_pods, baseline_sample_count

    memory = metrics["memory_usage"]
    ready_pods = metrics["ready_pods"]

    if memory > 0:
        if baseline_memory is None:
            baseline_memory = memory
        else:
            baseline_memory = ((1 - BASELINE_ALPHA) * baseline_memory) + (BASELINE_ALPHA * memory)

    if ready_pods > 0:
        if baseline_ready_pods is None:
            baseline_ready_pods = ready_pods
        else:
            baseline_ready_pods = max(baseline_ready_pods, ready_pods)

    baseline_sample_count += 1
    tracker.baseline_ready_pods = baseline_ready_pods


def is_system_healthy(metrics):
    global baseline_memory, prev_cpu, baseline_ready_pods

    if baseline_memory is None or baseline_ready_pods is None:
        return False

    cpu_ok = metrics["cpu_usage"] < 0.9
    mem_ok = metrics["memory_usage"] < 1.2 * baseline_memory
    latency_ok = metrics["request_latency"] < 0.1
    pods_ok = metrics["ready_pods"] >= 0.95 * baseline_ready_pods

    trend_ok = True
    if prev_cpu is not None:
        trend_ok = metrics["cpu_usage"] <= (prev_cpu + 0.05)

    return cpu_ok and mem_ok and latency_ok and pods_ok and trend_ok


# ======================================================
# DATASET + ML
# ======================================================
def append_dataset(rows):
    new_file = not os.path.exists(DATA_FILE)

    with open(DATA_FILE, "a", newline="") as f:
        writer = csv.writer(f)
        if new_file:
            writer.writerow(["cpu", "memory", "restarts", "latency"])
        writer.writerows(rows)


def train_model():
    if not os.path.exists(DATA_FILE):
        return None

    df = pd.read_csv(DATA_FILE)
    if len(df) < 50:
        return None

    trained_model = IsolationForest(
        n_estimators=200,
        contamination=0.05,
        random_state=42,
    )
    trained_model.fit(df)
    joblib.dump(trained_model, MODEL_FILE)

    return trained_model


def load_or_train_model():
    if os.path.exists(MODEL_FILE):
        try:
            return joblib.load(MODEL_FILE)
        except Exception:
            pass

    return train_model()


def detect_anomaly(active_model, rows):
    if active_model is None or baseline_sample_count < MIN_BASELINE_SAMPLES:
        return False

    df = pd.DataFrame(rows, columns=["cpu", "memory", "restarts", "latency"])
    preds = active_model.predict(df)
    return -1 in preds


def has_supporting_drift(metrics, restart_spike):
    if baseline_memory is None or baseline_ready_pods is None:
        return False

    memory_pressure = metrics["memory_usage"] > 1.1 * baseline_memory
    cpu_pressure = metrics["cpu_usage"] > 0.8
    latency_pressure = metrics["request_latency"] > 0.08
    pod_pressure = metrics["ready_pods"] < 0.98 * baseline_ready_pods
    restart_pressure = restart_spike > 0

    return any(
        [
            memory_pressure,
            cpu_pressure,
            latency_pressure,
            pod_pressure,
            restart_pressure,
        ]
    )


def should_open_anomaly(metrics, rows, restart_spike):
    pod_availability_drop = metrics["ready_pods"] < metrics["total_pods"]
    baseline_pod_drop = (
        baseline_ready_pods is not None
        and metrics["ready_pods"] < max(1, 0.95 * baseline_ready_pods)
    )
    ml_flag = detect_anomaly(model, rows)
    rule_flag = (
        metrics["cpu_usage"] > 1.1
        or metrics["request_latency"] > 0.1
        or restart_spike > 5
        or pod_availability_drop
        or baseline_pod_drop
    )

    ml_supported = ml_flag and has_supporting_drift(metrics, restart_spike)
    is_anomaly = rule_flag or ml_supported

    if ml_flag and not ml_supported and not rule_flag:
        print("ML anomaly suppressed: no supporting drift from baseline")

    return is_anomaly, ml_flag, rule_flag, ml_supported


# ======================================================
# MAIN LOOP
# ======================================================
model = load_or_train_model()
print("Resilience Brain started")

while True:
    try:
        metrics = collect_system_metrics(SERVICE_CONFIG)

        if not metrics:
            print(
                "Invalid snapshot, skipping"
                f" | service={SERVICE_NAME}"
                " | likely cause: Prometheus not reachable or service deployment not visible yet"
            )
            time.sleep(SLEEP_INTERVAL)
            continue

        if metrics["total_pods"] == 0 and baseline_ready_pods is None and metrics["request_latency"] < 0.1:
            print(
                "Invalid snapshot, skipping"
                f" | service={SERVICE_NAME}"
                " | no baseline yet and deployment currently invisible"
            )
            time.sleep(SLEEP_INTERVAL)
            continue

        timestamp = datetime.now(timezone.utc)
        rows = [[
            metrics["cpu_usage"],
            metrics["memory_usage"],
            metrics["pod_restarts"],
            metrics["request_latency"],
        ]]

        save_system_metrics(
            {
                "experiment_id": str(current_experiment_id),
                "timestamp": timestamp,
                "cpu_usage": metrics["cpu_usage"],
                "memory_usage": metrics["memory_usage"],
                "pod_restarts": metrics["pod_restarts"],
                "ready_pods": metrics["ready_pods"],
                "total_pods": metrics["total_pods"],
                "request_latency": metrics["request_latency"],
            }
        )

        append_dataset(rows)
        sample_count += 1

        if model is None or sample_count % MODEL_RETRAIN_INTERVAL == 0:
            refreshed_model = train_model()
            if refreshed_model is not None:
                model = refreshed_model

        print("Metrics:", metrics)

        restart_spike = 0
        if prev_restarts is not None:
            restart_spike = metrics["pod_restarts"] - prev_restarts
        prev_restarts = metrics["pod_restarts"]

        is_anomaly, ml_flag, rule_flag, ml_supported = should_open_anomaly(
            metrics,
            rows,
            restart_spike,
        )

        if not tracker.active and not is_anomaly:
            update_baseline(metrics)

        if is_anomaly and anomaly_count == 0:
            candidate_anomaly_time = timestamp

        anomaly_count = anomaly_count + 1 if is_anomaly else 0
        if not is_anomaly:
            candidate_anomaly_time = None

        if anomaly_count >= ANOMALY_STABILITY and not tracker.active:
            if last_recovery_time and (time.time() - last_recovery_time < COOLDOWN):
                time.sleep(SLEEP_INTERVAL)
                continue

            t_detected = timestamp
            t_injected = candidate_anomaly_time or t_detected
            failure_start_time = time.time()

            failure_class = classify_failure(
                rows,
                metrics["request_latency"],
                metrics["memory_usage"],
                restart_spike,
                metrics["ready_pods"],
                metrics["total_pods"],
            )
            if failure_class == "transient_anomaly" and ml_supported:
                failure_class = "resource_drift"
            failure_type_global = failure_class
            fix_hint = suggest_fix(failure_class)

            print(
                "Stable anomaly detected:"
                f" {failure_class} | ml={ml_flag} rule={rule_flag} ml_supported={ml_supported}"
                f" | ready={metrics['ready_pods']}/{metrics['total_pods']}"
                f" | suggested fix: {fix_hint}"
            )

            from fix_executor import execute_fix

            if RUN_MODE == "automated":
                last_fix_result = execute_fix(
                    recommended_fix=fix_hint,
                    experiment_id=str(current_experiment_id),
                    deployment=DEPLOYMENT,
                    namespace=NAMESPACE,
                )
            else:
                print("Baseline mode: anomaly detected, no automated remediation executed")
                last_fix_result = {
                    "attempted": False,
                    "executed": False,
                    "reason": "baseline_mode_no_automation",
                }

            tracker.start_anomaly(
                timestamp,
                metrics["ready_pods"],
                metrics["pod_restarts"],
            )

        if tracker.active:
            tracker.min_ready_pods = min(tracker.min_ready_pods, metrics["ready_pods"])
            tracker.last_restart_count = metrics["pod_restarts"]

            if is_system_healthy(metrics):
                healthy_count += 1
            else:
                healthy_count = 0

            if (
                failure_start_time is not None
                and healthy_count >= RECOVERY_STABILITY
                and (time.time() - failure_start_time) >= MIN_FAILURE_DURATION
            ):
                tracker.recovery_end = timestamp
                recovery_result = tracker.finish()
                print("Recovery metrics:", recovery_result)

                mttr_seconds = recovery_result["mttr_seconds"]
                availability_drop = recovery_result["availability_drop"]

                from cluster_failures import load_data, run_clustering, save_clusters
                from evaluation_logger import log_evaluation
                from fix_recommender import recommend_fix
                from resilience_score import calculate_score
                from signature_builder import build_failure_signature

                cluster_id = build_failure_signature(str(current_experiment_id))
                if cluster_id is None:
                    print("Skipping clustering and scoring because no failure signature was built")
                    last_recovery_time = time.time()
                    run_number += 1
                    anomaly_count = 0
                    healthy_count = 0
                    failure_start_time = None
                    candidate_anomaly_time = None
                    last_fix_result = None
                    tracker.reset()
                    continue

                df = load_data()
                if len(df) >= 3:
                    clustered_df, _ = run_clustering(df)
                    save_clusters(clustered_df)
                    cluster_row = clustered_df[
                        clustered_df["experiment_id"] == str(current_experiment_id)
                    ]
                    if not cluster_row.empty:
                        cluster_id = int(cluster_row.iloc[0]["cluster"])
                recommended_fix = recommend_fix(
                    experiment_id=str(current_experiment_id),
                    cluster_id=cluster_id,
                )

                score = calculate_score(mttr_seconds, availability_drop)
                print("Cluster:", cluster_id)
                print("Resilience score:", score)
                t_recovered = datetime.now(timezone.utc)

                log_evaluation(
                    {
                        "experiment_id": str(current_experiment_id),
                        "run_number": run_number,
                        "failure_type": failure_type_global,
                        "cluster_id": cluster_id,
                        "t_injected": t_injected,
                        "t_detected": t_detected,
                        "t_recovered": t_recovered,
                        "mttr_seconds": mttr_seconds,
                        "detection_latency": (
                            (t_detected - t_injected).total_seconds()
                            if t_detected and t_injected
                            else None
                        ),
                        "action_taken": (
                            recommended_fix
                            if last_fix_result and last_fix_result["attempted"]
                            else (
                                "baseline_mode_no_automation"
                                if RUN_MODE == "baseline"
                                else "manual_investigation_required"
                            )
                        ),
                        "action_success": bool(
                            last_fix_result and last_fix_result["executed"]
                        ),
                        "resilience_score": score,
                    }
                )

                last_recovery_time = time.time()
                run_number += 1
                anomaly_count = 0
                healthy_count = 0
                failure_start_time = None
                candidate_anomaly_time = None
                last_fix_result = None
                tracker.reset()

        prev_cpu = metrics["cpu_usage"]

        print("Snapshot:", timestamp)
        time.sleep(SLEEP_INTERVAL)

    except Exception as e:
        print("Error:", e)
        time.sleep(2)
