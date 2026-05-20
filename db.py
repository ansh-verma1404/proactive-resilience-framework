import json
import os
from datetime import datetime

import psycopg2


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FALLBACK_DIR = os.path.join(BASE_DIR, "local_store")
POSTGRES_DSN = {
    "dbname": os.environ.get("POSTGRES_DB", "resilience_platform"),
    "user": os.environ.get("POSTGRES_USER", "postgres"),
    "password": os.environ.get("POSTGRES_PASSWORD", ""),
    "host": os.environ.get("POSTGRES_HOST", "localhost"),
    "port": int(os.environ.get("POSTGRES_PORT", "5432")),
    "connect_timeout": int(os.environ.get("POSTGRES_CONNECT_TIMEOUT", "2")),
}


def _ensure_store():
    os.makedirs(FALLBACK_DIR, exist_ok=True)


def _store_path(name):
    _ensure_store()
    return os.path.join(FALLBACK_DIR, name)


def _json_default(value):
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _save_json(path, payload):
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, default=_json_default)


def _append_jsonl(path, record):
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, default=_json_default) + "\n")


def _upsert_list_json(path, key_field, record):
    data = _load_json(path, [])
    updated = False
    for idx, existing in enumerate(data):
        if existing.get(key_field) == record.get(key_field):
            merged = existing.copy()
            merged.update(record)
            data[idx] = merged
            updated = True
            break
    if not updated:
        data.append(record)
    _save_json(path, data)


def get_conn():
    return psycopg2.connect(**POSTGRES_DSN)


def db_is_available():
    try:
        conn = get_conn()
        conn.close()
        return True
    except Exception:
        return False


def register_experiment(data):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO chaos_experiment (
                experiment_id, experiment_type, service,
                namespace, target, blast_radius, start_time
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (experiment_id) DO NOTHING
            """,
            (
                data["experiment_id"],
                data["experiment_type"],
                data["service"],
                data["namespace"],
                data["target"],
                data["blast_radius"],
                data["start_time"],
            ),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception:
        _upsert_list_json(_store_path("chaos_experiment.json"), "experiment_id", data)


def save_system_metrics(data):
    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute(
            """
            INSERT INTO system_metrics (
                experiment_id,
                timestamp,
                cpu_usage,
                memory_usage,
                pod_restarts,
                ready_pods,
                total_pods,
                request_latency
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                data["experiment_id"],
                data["timestamp"],
                data["cpu_usage"],
                data["memory_usage"],
                data["pod_restarts"],
                data["ready_pods"],
                data["total_pods"],
                data["request_latency"],
            ),
        )

        conn.commit()
        cur.close()
        conn.close()
    except Exception:
        _append_jsonl(_store_path("system_metrics.jsonl"), data)


def save_recovery_metrics(data):
    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute(
            """
            INSERT INTO recovery_metrics (
                experiment_id,
                mttr_seconds,
                availability_drop,
                full_recovery_time,
                recovery_success
            )
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (experiment_id) DO NOTHING
        """,
            (
                data["experiment_id"],
                data["mttr_seconds"],
                data["availability_drop"],
                data["full_recovery_time"],
                data["recovery_success"],
            ),
        )

        conn.commit()
        cur.close()
        conn.close()
    except Exception:
        _upsert_list_json(_store_path("recovery_metrics.json"), "experiment_id", data)


def save_evaluation_run(data):
    try:
        conn = get_conn()
        cur = conn.cursor()

        cur.execute(
            """
            INSERT INTO evaluation_runs (
                experiment_id,
                run_number,
                failure_type,
                cluster_id,
                t_injected,
                t_detected,
                t_recovered,
                mttr_seconds,
                detection_latency,
                action_taken,
                action_success,
                resilience_score
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                data.get("experiment_id"),
                data.get("run_number"),
                data.get("failure_type"),
                data.get("cluster_id"),
                data.get("t_injected"),
                data.get("t_detected"),
                data.get("t_recovered"),
                data.get("mttr_seconds"),
                data.get("detection_latency"),
                data.get("action_taken"),
                data.get("action_success"),
                data.get("resilience_score"),
            ),
        )

        conn.commit()
        cur.close()
        conn.close()
    except Exception:
        path = _store_path("evaluation_runs.json")
        rows = _load_json(path, [])
        rows.append(data)
        _save_json(path, rows)


def save_failure_signature(data):
    try:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO failure_signature (
                experiment_id,
                cpu_spike,
                memory_spike,
                latency_peak,
                restart_count,
                availability_drop,
                mttr,
                cluster_id
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (experiment_id) DO UPDATE SET
                cpu_spike = EXCLUDED.cpu_spike,
                memory_spike = EXCLUDED.memory_spike,
                latency_peak = EXCLUDED.latency_peak,
                restart_count = EXCLUDED.restart_count,
                availability_drop = EXCLUDED.availability_drop,
                mttr = EXCLUDED.mttr,
                cluster_id = COALESCE(failure_signature.cluster_id, EXCLUDED.cluster_id)
            """,
            (
                data.get("experiment_id"),
                data.get("cpu_spike"),
                data.get("memory_spike"),
                data.get("latency_peak"),
                data.get("restart_count"),
                data.get("availability_drop"),
                data.get("mttr"),
                data.get("cluster_id"),
            ),
        )
        conn.commit()
        cur.close()
        conn.close()
    except Exception:
        _upsert_list_json(_store_path("failure_signature.json"), "experiment_id", data)


def read_chaos_experiments():
    return _load_json(_store_path("chaos_experiment.json"), [])


def read_system_metrics(experiment_id=None):
    path = _store_path("system_metrics.jsonl")
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            if experiment_id is None or row.get("experiment_id") == experiment_id:
                rows.append(row)
    return rows


def read_recovery_metrics():
    return _load_json(_store_path("recovery_metrics.json"), [])


def read_evaluation_runs():
    return _load_json(_store_path("evaluation_runs.json"), [])


def read_failure_signatures():
    return _load_json(_store_path("failure_signature.json"), [])
