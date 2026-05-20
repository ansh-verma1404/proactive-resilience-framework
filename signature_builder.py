from db import (
    db_is_available,
    get_conn,
    read_failure_signatures,
    read_recovery_metrics,
    read_system_metrics,
    save_failure_signature,
)


def infer_cluster_id(cpu_spike, memory_spike, restart_count, latency_peak):
    if memory_spike > 5e9:
        return 0

    if cpu_spike > 0.9:
        return 1

    if restart_count > 0 or latency_peak > 0.1:
        return 2

    return 2


def _build_from_rows(experiment_id, system_rows, recovery_rows, existing_rows):
    if not system_rows:
        print("No system metrics found for", experiment_id)
        return None

    cpu_spike = max(row.get("cpu_usage", 0) or 0 for row in system_rows)
    memory_spike = max(row.get("memory_usage", 0) or 0 for row in system_rows)
    restart_count = max(row.get("pod_restarts", 0) or 0 for row in system_rows)
    latency_peak = max(row.get("request_latency", 0) or 0 for row in system_rows)
    min_ready = min(row.get("ready_pods", 0) or 0 for row in system_rows)
    total = max(row.get("total_pods", 0) or 0 for row in system_rows)

    recovery = next((row for row in recovery_rows if row.get("experiment_id") == experiment_id), None)
    mttr = recovery.get("mttr_seconds", 0) if recovery else 0

    if recovery and recovery.get("availability_drop") is not None:
        availability_drop = float(recovery["availability_drop"])
    else:
        availability_drop = ((total - min_ready) / total) * 100 if total > 0 else 0

    existing = next((row for row in existing_rows if row.get("experiment_id") == experiment_id), None)
    existing_cluster_id = existing.get("cluster_id") if existing else None
    inferred_cluster_id = infer_cluster_id(cpu_spike, memory_spike, restart_count, latency_peak)
    cluster_id_to_store = existing_cluster_id if existing_cluster_id is not None else inferred_cluster_id

    payload = {
        "experiment_id": experiment_id,
        "cpu_spike": cpu_spike,
        "memory_spike": memory_spike,
        "latency_peak": latency_peak,
        "restart_count": restart_count,
        "availability_drop": round(availability_drop, 2),
        "mttr": mttr,
        "cluster_id": cluster_id_to_store,
    }
    save_failure_signature(payload)
    print("Failure signature stored for", experiment_id, "| bootstrap cluster:", cluster_id_to_store)
    return cluster_id_to_store


def build_failure_signature(experiment_id):
    if not db_is_available():
        return _build_from_rows(
            experiment_id,
            read_system_metrics(experiment_id),
            read_recovery_metrics(),
            read_failure_signatures(),
        )

    conn = get_conn()
    cur = conn.cursor()

    try:
        cur.execute(
            """
            SELECT
                MAX(cpu_usage),
                MAX(memory_usage),
                MAX(pod_restarts),
                MAX(request_latency),
                MIN(ready_pods),
                MAX(total_pods)
            FROM system_metrics
            WHERE experiment_id = %s
            """,
            (experiment_id,),
        )

        row = cur.fetchone()
        if not row or all(value is None for value in row):
            print("No system metrics found for", experiment_id)
            return None

        cpu_spike = row[0] or 0
        memory_spike = row[1] or 0
        restart_count = row[2] or 0
        latency_peak = row[3] or 0
        min_ready = row[4] or 0
        total = row[5] or 0

        cur.execute(
            """
            SELECT mttr_seconds, availability_drop
            FROM recovery_metrics
            WHERE experiment_id = %s
            """,
            (experiment_id,),
        )
        mttr_row = cur.fetchone()
        mttr = mttr_row[0] if mttr_row else 0

        if mttr_row and mttr_row[1] is not None:
            availability_drop = float(mttr_row[1])
        else:
            availability_drop = ((total - min_ready) / total) * 100 if total > 0 else 0

        cur.execute(
            """
            SELECT cluster_id
            FROM failure_signature
            WHERE experiment_id = %s
            """,
            (experiment_id,),
        )
        existing_row = cur.fetchone()
        existing_cluster_id = existing_row[0] if existing_row else None
        inferred_cluster_id = infer_cluster_id(cpu_spike, memory_spike, restart_count, latency_peak)
        cluster_id_to_store = existing_cluster_id if existing_cluster_id is not None else inferred_cluster_id

        save_failure_signature(
            {
                "experiment_id": experiment_id,
                "cpu_spike": cpu_spike,
                "memory_spike": memory_spike,
                "latency_peak": latency_peak,
                "restart_count": restart_count,
                "availability_drop": round(availability_drop, 2),
                "mttr": mttr,
                "cluster_id": cluster_id_to_store,
            }
        )
        print("Failure signature stored for", experiment_id, "| bootstrap cluster:", cluster_id_to_store)
        return cluster_id_to_store

    except Exception as e:
        print("Signature error:", e)
        return None

    finally:
        cur.close()
        conn.close()
