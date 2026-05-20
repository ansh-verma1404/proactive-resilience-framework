from db import db_is_available, get_conn, save_evaluation_run


def get_table_columns(cur, table_name):
    cur.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = %s
        """,
        (table_name,),
    )
    return {row[0] for row in cur.fetchall()}


def log_evaluation(data):
    if not db_is_available():
        save_evaluation_run(data)
        return

    conn = get_conn()
    cur = conn.cursor()

    available_columns = get_table_columns(cur, "evaluation_runs")
    ordered_fields = [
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
    ]

    insert_fields = [field for field in ordered_fields if field in available_columns]
    values = [data.get(field) for field in insert_fields]
    placeholders = ", ".join(["%s"] * len(insert_fields))
    columns_sql = ", ".join(insert_fields)

    cur.execute(
        f"""
        INSERT INTO evaluation_runs ({columns_sql})
        VALUES ({placeholders})
        """,
        values,
    )

    conn.commit()
    cur.close()
    conn.close()
