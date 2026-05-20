import time
from urllib.parse import quote

import requests


PROM_URL = "http://localhost:9090"
DEFAULT_FRONTEND_URL = "http://localhost:8080"
DEFAULT_GRAFANA_URL = "http://localhost:3000"


def build_queries(service_config):
    namespace = service_config["namespace"]
    pod_regex = service_config["pod_regex"]
    deployment = service_config["deployment"]

    return {
        "cpu": (
            "sum(rate(container_cpu_usage_seconds_total{"
            f'namespace="{namespace}",pod=~"{pod_regex}",container!="",container!="POD"'
            "}[1m]))"
        ),
        "memory": (
            "sum(container_memory_working_set_bytes{"
            f'namespace="{namespace}",pod=~"{pod_regex}",container!="",container!="POD"'
            "})"
        ),
        "restarts": (
            "sum(kube_pod_container_status_restarts_total{"
            f'namespace="{namespace}",pod=~"{pod_regex}"'
            "})"
        ),
        "ready": (
            "max(kube_deployment_status_replicas_available{"
            f'namespace="{namespace}",deployment="{deployment}"'
            "})"
        ),
        "total": (
            "max(kube_deployment_spec_replicas{"
            f'namespace="{namespace}",deployment="{deployment}"'
            "})"
        ),
    }


def query(query_string):
    try:
        response = requests.get(
            f"{PROM_URL}/api/v1/query",
            params={"query": query_string},
            timeout=5,
        )
        response.raise_for_status()
        result = response.json()["data"]["result"]
        if not result:
            return 0.0
        return float(result[0]["value"][1])
    except Exception:
        return 0.0


def query_range(query_string, start_ts, end_ts, step="30s"):
    try:
        response = requests.get(
            f"{PROM_URL}/api/v1/query_range",
            params={
                "query": query_string,
                "start": start_ts,
                "end": end_ts,
                "step": step,
            },
            timeout=8,
        )
        response.raise_for_status()
        return response.json()["data"]["result"]
    except Exception:
        return []


def measure_latency(url):
    if not url:
        return 0.0

    try:
        start = time.time()
        requests.get(url, timeout=3)
        end = time.time()
        return end - start
    except Exception:
        # Treat probe failure as severe latency so full outages become detectable.
        return 999.0


def measure_latency_from_prometheus(service_config):
    latency_query = service_config.get("latency_query")
    if not latency_query:
        return None

    value = query(latency_query)
    return value if value > 0 else None


def collect_system_metrics(service_config=None):
    if service_config is None:
        service_config = {
            "namespace": "default",
            "deployment": "cartservice",
            "pod_regex": "cartservice.*",
            "latency_url": DEFAULT_FRONTEND_URL,
            "latency_query": None,
        }

    queries = build_queries(service_config)
    prometheus_latency = measure_latency_from_prometheus(service_config)
    request_latency = (
        prometheus_latency
        if prometheus_latency is not None
        else measure_latency(service_config.get("latency_url", DEFAULT_FRONTEND_URL))
    )

    return {
        "timestamp": time.time(),
        "cpu_usage": query(queries["cpu"]),
        "memory_usage": query(queries["memory"]),
        "pod_restarts": query(queries["restarts"]),
        "ready_pods": query(queries["ready"]),
        "total_pods": query(queries["total"]),
        "request_latency": request_latency,
        "latency_source": "prometheus" if prometheus_latency is not None else "http_probe",
    }


def collect_failure_peaks(service_config, window_minutes=15):
    queries = build_queries(service_config)
    now = time.time()
    start = now - (window_minutes * 60)

    peak_queries = {
        "cpu_peak": f"max_over_time(({queries['cpu']})[{window_minutes}m:30s])",
        "memory_peak": f"max_over_time(({queries['memory']})[{window_minutes}m:30s])",
        "restart_peak": f"max_over_time(({queries['restarts']})[{window_minutes}m:30s])",
        "min_ready_replicas": f"min_over_time(({queries['ready']})[{window_minutes}m:30s])",
        "desired_replicas": queries["total"],
    }

    peaks = {name: query(promql) for name, promql in peak_queries.items()}
    peaks["window_minutes"] = window_minutes
    peaks["window_start"] = start
    peaks["window_end"] = now
    return peaks


def build_grafana_explore_url(service_config, promql, from_minutes=30):
    title = service_config.get("grafana_title") or service_config["service"]
    left = (
        "{"
        f'"datasource":"Prometheus","queries":[{{"refId":"A","expr":"{promql}"}}],'
        f'"range":{{"from":"now-{from_minutes}m","to":"now"}}'
        "}"
    )
    return (
        f"{DEFAULT_GRAFANA_URL}/explore?orgId=1&left="
        f"{quote(left, safe='')}&title={quote(title, safe='')}"
    )


def build_grafana_links(service_config):
    queries = build_queries(service_config)
    return {
        "cpu": build_grafana_explore_url(service_config, queries["cpu"]),
        "memory": build_grafana_explore_url(service_config, queries["memory"]),
        "restarts": build_grafana_explore_url(service_config, queries["restarts"]),
        "ready_replicas": build_grafana_explore_url(service_config, queries["ready"]),
    }
