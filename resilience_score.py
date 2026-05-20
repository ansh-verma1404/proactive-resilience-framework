from db import db_is_available, get_conn, read_recovery_metrics


def clamp(value, lower, upper):
    return max(lower, min(upper, value))


def _fallback_stats():
    rows = read_recovery_metrics()
    failures = float(len(rows))
    avg_mttr = (
        sum(float(row.get("mttr_seconds", 0) or 0) for row in rows) / len(rows)
        if rows
        else 0.0
    )
    avg_drop = (
        sum(float(row.get("availability_drop", 0) or 0) for row in rows) / len(rows)
        if rows
        else 0.0
    )
    return failures, avg_mttr, avg_drop


def calculate_score(mttr, availability_drop):
    if not db_is_available():
        failures, avg_mttr, avg_drop = _fallback_stats()
    else:
        conn = get_conn()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM recovery_metrics")
        failures = float(cur.fetchone()[0] or 0)
        cur.execute("SELECT AVG(mttr_seconds) FROM recovery_metrics")
        avg_mttr = float(cur.fetchone()[0] or 0)
        cur.execute("SELECT AVG(availability_drop) FROM recovery_metrics")
        avg_drop = float(cur.fetchone()[0] or 0)
        cur.close()
        conn.close()

    current_mttr_penalty = clamp((float(mttr) / 120.0) * 35.0, 0, 35)
    current_drop_penalty = clamp((float(availability_drop) / 30.0) * 40.0, 0, 40)
    failure_volume_penalty = clamp(failures * 1.5, 0, 10)
    historical_mttr_penalty = clamp((avg_mttr / 180.0) * 10.0, 0, 10)
    historical_drop_penalty = clamp((avg_drop / 20.0) * 5.0, 0, 5)

    score = 100.0
    score -= current_mttr_penalty
    score -= current_drop_penalty
    score -= failure_volume_penalty
    score -= historical_mttr_penalty
    score -= historical_drop_penalty
    return round(clamp(score, 0, 100), 2)


def show_score(mttr=0, availability_drop=0):
    score = calculate_score(mttr, availability_drop)
    print("=== Resilience Score ===")
    print("Score:", score)


if __name__ == "__main__":
    show_score()
