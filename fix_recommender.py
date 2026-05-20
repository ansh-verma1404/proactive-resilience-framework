from db import db_is_available, get_conn, read_failure_signatures


CLUSTER_FIX = {
    0: "increase_memory_limit",
    1: "increase_cpu_limit",
    2: "restart_deployment",
}


def get_cluster_for_experiment(experiment_id):
    if not db_is_available():
        rows = read_failure_signatures()
        row = next((item for item in rows if item.get("experiment_id") == experiment_id), None)
        return row.get("cluster_id") if row else None

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT cluster_id
        FROM failure_signature
        WHERE experiment_id = %s
        """,
        (experiment_id,),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row[0] if row else None


def get_last_cluster():
    if not db_is_available():
        rows = read_failure_signatures()
        return rows[-1].get("cluster_id") if rows else None

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT cluster_id
        FROM failure_signature
        ORDER BY experiment_id DESC
        LIMIT 1
        """
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row[0] if row else None


def recommend_fix(experiment_id=None, cluster_id=None):
    if cluster_id is None and experiment_id is not None:
        cluster_id = get_cluster_for_experiment(experiment_id)

    if cluster_id is None:
        cluster_id = get_last_cluster()

    if cluster_id is None:
        print("No cluster found")
        return "investigate_manually"

    fix = CLUSTER_FIX.get(cluster_id, "investigate_manually")
    print("Cluster:", cluster_id)
    print("Recommended fix:", fix)
    return fix


if __name__ == "__main__":
    recommend_fix()
