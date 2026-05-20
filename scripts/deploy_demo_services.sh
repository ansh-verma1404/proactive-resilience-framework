#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

kubectl apply -f "$SCRIPT_DIR/../k8s/k8s-demo-microservices.yaml"
kubectl get deploy,svc -n default | grep -E 'api-gateway|checkoutservice|orderservice|paymentservice|productcatalogservice|recommendationservice|userservice'
