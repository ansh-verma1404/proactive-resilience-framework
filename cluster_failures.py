import pandas as pd
from sklearn.cluster import KMeans

from db import db_is_available, get_conn, read_failure_signatures, save_failure_signature


def load_data():
    if not db_is_available():
        rows = read_failure_signatures()
        return pd.DataFrame(rows)

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT
            experiment_id,
            cpu_spike,
            memory_spike,
            restart_count,
            latency_peak,
            availability_drop,
            mttr
        FROM failure_signature
        WHERE mttr IS NOT NULL
        ORDER BY experiment_id
        """
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()

    return pd.DataFrame(
        rows,
        columns=[
            "experiment_id",
            "cpu_spike",
            "memory_spike",
            "restart_count",
            "latency_peak",
            "availability_drop",
            "mttr",
        ],
    )


def run_clustering(df):
    if df.empty:
        return df, None

    df = df.fillna(0).copy()
    if len(df) < 2:
        df["cluster"] = 0
        return df, None

    X = df[
        [
            "cpu_spike",
            "memory_spike",
            "restart_count",
            "latency_peak",
            "availability_drop",
            "mttr",
        ]
    ]

    n_clusters = min(3, len(df))
    kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    df["cluster"] = kmeans.fit_predict(X)
    return df, kmeans


def save_clusters(df):
    for _, row in df.iterrows():
        save_failure_signature(
            {
                "experiment_id": row["experiment_id"],
                "cpu_spike": row.get("cpu_spike"),
                "memory_spike": row.get("memory_spike"),
                "latency_peak": row.get("latency_peak"),
                "restart_count": row.get("restart_count"),
                "availability_drop": row.get("availability_drop"),
                "mttr": row.get("mttr"),
                "cluster_id": int(row["cluster"]),
            }
        )


def show_clusters(df):
    print("\n=== Cluster Result ===\n")
    for cluster_id in sorted(df["cluster"].unique()):
        print("Cluster", cluster_id)
        print(
            df[df["cluster"] == cluster_id][
                [
                    "cpu_spike",
                    "memory_spike",
                    "restart_count",
                    "latency_peak",
                    "availability_drop",
                    "mttr",
                ]
            ]
        )
        print()


if __name__ == "__main__":
    df = load_data()
    if df.empty:
        print("No failure signatures available")
    else:
        clustered_df, _ = run_clustering(df)
        show_clusters(clustered_df)
        save_clusters(clustered_df)
        print("Clusters saved")
