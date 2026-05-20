#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PIDS=()

start_pf() {
  local namespace="$1"
  local resource="$2"
  local local_port="$3"
  local remote_port="$4"
  local context="${KUBECTL_CONTEXT:-kind-resilience-platform}"

  if ! kubectl --context "${context}" get "${resource}" -n "${namespace}" >/dev/null 2>&1; then
    echo "Skipping ${resource}: not found in ${namespace} on context ${context}"
    return
  fi

  echo "Starting ${resource} on http://127.0.0.1:${local_port}"
  "$SCRIPT_DIR/keep_port_forward.sh" "$namespace" "$resource" "$local_port" "$remote_port" &
  local pid=$!
  PIDS+=("$pid")
  echo "  pid=${pid}"
}

cleanup() {
  echo
  echo "Stopping demo port-forwards..."
  for pid in "${PIDS[@]}"; do
    kill "$pid" >/dev/null 2>&1 || true
  done
}

trap cleanup INT TERM EXIT

echo "Starting resilient port-forwards for demo services..."

start_pf default svc/prometheus-kube-prometheus-prometheus 9090 9090
start_pf default svc/prometheus-grafana 3000 80
start_pf default svc/cartservice 8080 80
start_pf default svc/checkoutservice 8081 80
start_pf default svc/productcatalogservice 8082 80
start_pf default svc/paymentservice 8083 80
start_pf default svc/recommendationservice 8084 80
start_pf default svc/api-gateway 8085 80
start_pf default svc/userservice 8086 80
start_pf default svc/orderservice 8087 80

echo
echo "All demo port-forwards started."
echo "Keep this terminal open during experiments."
echo
echo "Ports:"
echo "  Prometheus:        http://127.0.0.1:9090"
echo "  Grafana:           http://127.0.0.1:3000"
echo "  cartservice:       http://127.0.0.1:8080"
echo "  checkoutservice:   http://127.0.0.1:8081"
echo "  productcatalog:    http://127.0.0.1:8082"
echo "  paymentservice:    http://127.0.0.1:8083"
echo "  recommendation:    http://127.0.0.1:8084"
echo "  api-gateway:       http://127.0.0.1:8085"
echo "  userservice:       http://127.0.0.1:8086"
echo "  orderservice:      http://127.0.0.1:8087"
echo
echo "If one service restarts, its keep_port_forward loop will reconnect automatically."
echo "Before running brain.py, verify readiness with: ./check_demo_ready.sh"

wait
