#!/usr/bin/env bash
set -euo pipefail

check_url() {
  local name="$1"
  local url="$2"
  echo "Checking ${name}: ${url}"
  if curl -fsS --max-time 3 "$url" >/dev/null; then
    echo "  OK"
  else
    echo "  FAIL"
  fi
}

check_url "Prometheus" "http://127.0.0.1:9090/-/ready"
check_url "Grafana" "http://127.0.0.1:3000/login"
check_url "api-gateway" "http://127.0.0.1:8085"
check_url "userservice" "http://127.0.0.1:8086"
check_url "orderservice" "http://127.0.0.1:8087"
