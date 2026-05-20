import json
from statistics import mean

from db import (
    db_is_available,
    get_conn,
    read_chaos_experiments,
    read_evaluation_runs,
    read_failure_signatures,
    read_recovery_metrics,
)


def get_table_columns(table_name):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s
        """,
        (table_name,),
    )
    columns = {row[0] for row in cur.fetchall()}
    cur.close()
    conn.close()
    return columns


def fetch_rows(query, params=None):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(query, params or ())
    rows = cur.fetchall()
    columns = [desc[0] for desc in cur.description]
    cur.close()
    conn.close()
    return [dict(zip(columns, row)) for row in rows]


def safe_mean(values):
    values = [float(v) for v in values if v is not None]
    if not values:
        return 0.0
    return round(mean(values), 2)


def build_select(table_name, ordered_fields, order_by, limit):
    available_columns = get_table_columns(table_name)
    selected_fields = [field for field in ordered_fields if field in available_columns]
    if not selected_fields:
        return []
    query = f"""
        SELECT
            {", ".join(selected_fields)}
        FROM {table_name}
        ORDER BY {order_by}
        LIMIT %s
    """
    return fetch_rows(query, (limit,))


def fetch_experiment_metadata():
    if not db_is_available():
        rows = read_chaos_experiments()
    else:
        if not get_table_columns("chaos_experiment"):
            return {}
        rows = fetch_rows(
            """
            SELECT
                experiment_id,
                experiment_type,
                service,
                namespace,
                target,
                start_time
            FROM chaos_experiment
            """
        )

    metadata = {}
    for row in rows:
        experiment_type = row.get("experiment_type") or ""
        run_mode = "automated"
        if experiment_type.endswith("_baseline"):
            run_mode = "baseline"
        elif experiment_type.endswith("_automated"):
            run_mode = "automated"

        metadata[row["experiment_id"]] = {
            "service": row.get("service"),
            "namespace": row.get("namespace"),
            "target": row.get("target"),
            "experiment_type": experiment_type,
            "run_mode": run_mode,
            "start_time": row.get("start_time"),
        }
    return metadata


def enrich_with_metadata(rows, metadata):
    enriched = []
    for row in rows:
        experiment_id = row.get("experiment_id")
        extra = metadata.get(experiment_id, {})
        merged = row.copy()
        merged.update(extra)
        enriched.append(merged)
    return enriched


def _fallback_snapshot(limit):
    metadata = fetch_experiment_metadata()
    evaluations = enrich_with_metadata(read_evaluation_runs()[-limit:][::-1], metadata)
    recoveries = enrich_with_metadata(read_recovery_metrics()[-limit:][::-1], metadata)
    signatures = enrich_with_metadata(read_failure_signatures()[-limit:][::-1], metadata)
    return evaluations, recoveries, signatures


def get_dashboard_snapshot(limit=10):
    metadata = fetch_experiment_metadata()

    if not db_is_available():
        evaluations, recoveries, signatures = _fallback_snapshot(limit)
    else:
        evaluations = build_select(
            "evaluation_runs",
            [
                "experiment_id",
                "run_number",
                "failure_type",
                "cluster_id",
                "t_injected",
                "t_detected",
                "t_recovered",
                "mttr_seconds",
                "detection_latency",
                "action_taken",
                "action_success",
                "resilience_score",
            ],
            "t_recovered DESC NULLS LAST",
            limit,
        )
        evaluations = enrich_with_metadata(evaluations, metadata)

        recoveries = build_select(
            "recovery_metrics",
            ["experiment_id", "mttr_seconds", "availability_drop", "recovery_success"],
            "experiment_id DESC",
            limit,
        )
        recoveries = enrich_with_metadata(recoveries, metadata)

        signatures = build_select(
            "failure_signature",
            [
                "experiment_id",
                "cluster_id",
                "cpu_spike",
                "memory_spike",
                "restart_count",
                "latency_peak",
                "availability_drop",
                "mttr",
            ],
            "experiment_id DESC",
            limit,
        )
        signatures = enrich_with_metadata(signatures, metadata)

    summary = {
        "experiments_observed": len(evaluations),
        "avg_detection_latency_seconds": safe_mean([row.get("detection_latency") for row in evaluations]),
        "avg_mttr_seconds": safe_mean([row.get("mttr_seconds") for row in evaluations]),
        "avg_resilience_score": safe_mean([row.get("resilience_score") for row in evaluations]),
        "automation_success_rate": round(
            (sum(1 for row in evaluations if row.get("action_success")) / len(evaluations)) * 100,
            2,
        ) if evaluations else 0.0,
        "cluster_distribution": {},
        "service_distribution": {},
        "mode_distribution": {},
    }

    for row in signatures:
        cluster_key = str(row.get("cluster_id"))
        summary["cluster_distribution"][cluster_key] = summary["cluster_distribution"].get(cluster_key, 0) + 1

    for row in evaluations:
        service_key = row.get("service") or "unknown"
        mode_key = row.get("run_mode") or "unknown"
        summary["service_distribution"][service_key] = summary["service_distribution"].get(service_key, 0) + 1
        summary["mode_distribution"][mode_key] = summary["mode_distribution"].get(mode_key, 0) + 1

    return {
        "summary": summary,
        "recent_evaluations": evaluations,
        "recent_recoveries": recoveries,
        "recent_signatures": signatures,
    }


if __name__ == "__main__":
    print(json.dumps(get_dashboard_snapshot(), default=str, indent=2))
