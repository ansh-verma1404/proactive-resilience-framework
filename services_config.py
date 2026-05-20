def build_service(service, deployment, latency_port=None, namespace="default", latency_query=None):
    config = {
        "service": service,
        "namespace": namespace,
        "deployment": deployment,
        "pod_regex": f"{deployment}.*",
        "latency_url": f"http://localhost:{latency_port}" if latency_port else None,
        "latency_query": latency_query,
        "grafana_title": service.replace("-", " ").title(),
    }
    return config


SERVICES = {
    "cartservice": build_service("cartservice", "cartservice", None),
    "checkoutservice": build_service("checkoutservice", "checkoutservice", 8081),
    "productcatalogservice": build_service("productcatalogservice", "productcatalogservice", 8082),
    "paymentservice": build_service("paymentservice", "paymentservice", 8083),
    "recommendationservice": build_service("recommendationservice", "recommendationservice", 8084),
    "api-gateway": build_service("api-gateway", "api-gateway", 8085),
    "userservice": build_service("userservice", "userservice", 8086),
    "orderservice": build_service("orderservice", "orderservice", 8087),
}


def list_services():
    return sorted(SERVICES)


def get_service_config(service_name):
    if service_name not in SERVICES:
        available = ", ".join(list_services())
        raise ValueError(f"Unknown service '{service_name}'. Available services: {available}")

    return SERVICES[service_name].copy()
